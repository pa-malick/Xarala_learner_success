"""Tests de la detection automatique : moteur, depot JSON et routes /alertes."""

from __future__ import annotations

from typing import Any

import pytest
from fastapi.testclient import TestClient

from model.alertes import (
    AlerteRepository,
    MotifCloture,
    est_une_degradation,
    scanner,
)
from model.repository import ApprenantRepository
from model.scoring import Score
from model.suivi import SuiviRepository
from tests.conftest import entete_mentor


class RepoFictif:
    """Depot d'apprenants pilote a la main, pour faire bouger les scores.

    Le dataset de test est fige : sans cela, impossible de rejouer un scan sur
    un apprenant qui vient de passer de l'orange au rouge.
    """

    def __init__(self, apprenants: list[dict[str, Any]]) -> None:
        self.apprenants = apprenants

    def lister(self, **_: Any) -> list[dict[str, Any]]:
        return list(self.apprenants)


def apprenant(apprenant_id: str, score: str, cohorte: str = "Cohorte A") -> dict:
    return {
        "apprenant_id": apprenant_id,
        "nom": f"Apprenant {apprenant_id}",
        "cohorte": cohorte,
        "score": score,
        "raisons": [
            {"code": "inactivite_prolongee", "libelle": "9 jours", "niveau": score}
        ],
    }


def amorcer(depot: AlerteRepository, *apprenant_ids: str, suivi: Any = None) -> None:
    """Fait passer la detection une premiere fois, tout le monde au vert.

    C'est l'etat de depart de presque tous les scenarios : la detection ne
    signale que des changements, il faut donc un point de comparaison avant de
    pouvoir degrader quoi que ce soit.
    """
    repo = RepoFictif([apprenant(a, "vert") for a in apprenant_ids])
    scanner(repo, depot, suivi)


# --- Regle de degradation ----------------------------------------------------


def test_un_apprenant_jamais_observe_et_a_risque_est_une_degradation():
    """Un inscrit arrive apres coup et deja a risque doit remonter."""
    assert est_une_degradation(None, Score.ROUGE) is True
    assert est_une_degradation(None, Score.ORANGE) is True


def test_le_vert_n_est_jamais_une_degradation():
    assert est_une_degradation(None, Score.VERT) is False
    assert est_une_degradation(Score.ROUGE, Score.VERT) is False


def test_seule_une_aggravation_compte():
    assert est_une_degradation(Score.ORANGE, Score.ROUGE) is True
    assert est_une_degradation(Score.ROUGE, Score.ORANGE) is False
    assert est_une_degradation(Score.ROUGE, Score.ROUGE) is False


# --- Premier passage ---------------------------------------------------------


def test_le_premier_passage_prend_un_repere_sans_signaler(alertes: AlerteRepository):
    """Sinon la mise en service recopierait la liste de priorite dans un encadre."""
    repo = RepoFictif([apprenant("APP002", "orange"), apprenant("APP003", "rouge")])

    rapport = scanner(repo, alertes)

    assert rapport.premier_passage is True
    assert rapport.ouvertes == []
    assert alertes.lister() == []
    assert alertes.scores_observes() == {
        "APP002": Score.ORANGE,
        "APP003": Score.ROUGE,
    }


def test_le_passage_suivant_signale_ce_qui_a_change(alertes: AlerteRepository):
    repo = RepoFictif([apprenant("APP002", "orange"), apprenant("APP003", "rouge")])
    scanner(repo, alertes)

    repo.apprenants = [apprenant("APP002", "rouge"), apprenant("APP003", "rouge")]
    rapport = scanner(repo, alertes)

    assert rapport.premier_passage is False
    # APP003 etait deja rouge au repere : rien de neuf. Seul APP002 a bascule.
    assert [a.apprenant_id for a in rapport.ouvertes] == ["APP002"]


def test_un_apprenant_arrive_apres_le_repere_est_signale(alertes: AlerteRepository):
    """Nouvelle cohorte importee : ses apprenants a risque doivent remonter."""
    repo = RepoFictif([apprenant("APP001", "vert")])
    scanner(repo, alertes)

    repo.apprenants = [apprenant("APP001", "vert"), apprenant("APP009", "rouge")]
    rapport = scanner(repo, alertes)

    assert [a.apprenant_id for a in rapport.ouvertes] == ["APP009"]


# --- Moteur de scan ----------------------------------------------------------


def test_un_second_scan_sans_changement_ne_signale_rien(alertes: AlerteRepository):
    """Sans cela, le mentor recevrait la meme alerte a chaque consultation."""
    amorcer(alertes, "APP003")
    repo = RepoFictif([apprenant("APP003", "rouge")])
    scanner(repo, alertes)

    rapport = scanner(repo, alertes)

    assert rapport.ouvertes == []
    assert len(alertes.lister()) == 1


def test_une_aggravation_remonte_l_alerte_existante(alertes: AlerteRepository):
    amorcer(alertes, "APP002")
    repo = RepoFictif([apprenant("APP002", "orange")])
    scanner(repo, alertes)

    repo.apprenants = [apprenant("APP002", "rouge")]
    rapport = scanner(repo, alertes)

    assert len(rapport.aggravees) == 1
    ouvertes = alertes.lister()
    assert len(ouvertes) == 1, "l'alerte est remontee, pas dupliquee"
    assert ouvertes[0].score is Score.ROUGE
    assert ouvertes[0].score_precedent is Score.ORANGE
    assert ouvertes[0].mise_a_jour_le is not None


def test_le_retour_au_vert_cloture_l_alerte(alertes: AlerteRepository):
    amorcer(alertes, "APP003")
    repo = RepoFictif([apprenant("APP003", "rouge")])
    scanner(repo, alertes)

    repo.apprenants = [apprenant("APP003", "vert")]
    rapport = scanner(repo, alertes)

    assert len(rapport.cloturees) == 1
    assert alertes.lister() == []
    historique = alertes.lister(ouvertes_seulement=False)
    assert historique[0].motif_cloture is MotifCloture.RETOUR_AU_VERT


def test_une_alerte_traitee_ne_revient_pas_sans_nouvelle_degradation(
    alertes: AlerteRepository,
):
    amorcer(alertes, "APP003")
    repo = RepoFictif([apprenant("APP003", "rouge")])
    scanner(repo, alertes)
    alertes.cloturer("APP003", MotifCloture.INTERVENTION, par="papa.malick")

    rapport = scanner(repo, alertes)

    assert rapport.ouvertes == [], "le mentor s'en est deja occupe"


def test_une_alerte_traitee_revient_si_la_situation_empire(
    alertes: AlerteRepository,
):
    amorcer(alertes, "APP002")
    repo = RepoFictif([apprenant("APP002", "orange")])
    scanner(repo, alertes)
    alertes.cloturer("APP002", MotifCloture.INTERVENTION, par="papa.malick")

    repo.apprenants = [apprenant("APP002", "rouge")]
    rapport = scanner(repo, alertes)

    assert len(rapport.ouvertes) == 1
    assert rapport.ouvertes[0].score is Score.ROUGE


def test_une_situation_temporaire_en_cours_evite_l_alerte(
    alertes: AlerteRepository, suivi: SuiviRepository
):
    """Le mentor connait deja la contrainte : l'alerte serait un faux positif."""
    amorcer(alertes, "APP003", suivi=suivi)
    suivi.ouvrir_situation("APP003", motif="Deplacement familial")
    repo = RepoFictif([apprenant("APP003", "rouge")])

    rapport = scanner(repo, alertes, suivi)

    assert rapport.ouvertes == []
    assert alertes.lister() == []


def test_la_cloture_de_la_situation_laisse_l_alerte_repartir(
    alertes: AlerteRepository, suivi: SuiviRepository
):
    amorcer(alertes, "APP003", suivi=suivi)
    suivi.ouvrir_situation("APP003", motif="Deplacement familial")
    repo = RepoFictif([apprenant("APP003", "rouge")])
    scanner(repo, alertes, suivi)

    suivi.cloturer_situation("APP003")
    rapport = scanner(repo, alertes, suivi)

    assert len(rapport.ouvertes) == 1


def test_les_alertes_sont_triees_du_plus_grave_au_moins_grave(
    alertes: AlerteRepository,
):
    amorcer(alertes, "APP002", "APP003")
    repo = RepoFictif([apprenant("APP002", "orange"), apprenant("APP003", "rouge")])
    scanner(repo, alertes)

    assert [a.score for a in alertes.lister()] == [Score.ROUGE, Score.ORANGE]


def test_le_depot_survit_a_un_redemarrage(alertes: AlerteRepository, tmp_path):
    """Le fichier JSON est relu tel quel : rien ne vit en memoire."""
    amorcer(alertes, "APP003")
    scanner(RepoFictif([apprenant("APP003", "rouge")]), alertes)

    relu = AlerteRepository(
        chemin_alertes=tmp_path / "alertes.json",
        chemin_scores=tmp_path / "scores_observes.json",
    )
    assert len(relu.lister()) == 1
    assert relu.scores_observes() == {"APP003": Score.ROUGE}


# --- Routes ------------------------------------------------------------------


@pytest.fixture
def hier_tout_allait_bien(alertes: AlerteRepository, repo: ApprenantRepository):
    """Repere deja pris, tout le monde au vert.

    Les routes ne peuvent rien signaler tant que la detection n'a pas de point
    de comparaison. Ce raccourci evite de simuler deux journees dans chaque
    test des routes.
    """
    alertes.enregistrer_scores(
        {a["apprenant_id"]: Score.VERT for a in repo.lister()}
    )


def test_ouvrir_le_tableau_de_bord_declenche_la_detection(
    client: TestClient, hier_tout_allait_bien
):
    client.get("/apprenants")

    corps = client.get("/alertes").json()
    # Six apprenants a risque dans le dataset de test, un seul vert.
    assert corps["ouvertes"] == 6
    assert corps["rouges"] == 3


def test_sans_repere_le_tableau_de_bord_ne_signale_rien(client: TestClient):
    """Mise en service : la premiere lecture n'invente pas quatorze alertes."""
    client.get("/apprenants")

    assert client.get("/alertes").json()["alertes"] == []


def test_les_alertes_sont_limitees_aux_cohortes_du_mentor(
    client: TestClient, hier_tout_allait_bien
):
    client.get("/apprenants")

    corps = client.get("/alertes", headers=entete_mentor("mono.cohorte")).json()
    cohortes = {a["cohorte"] for a in corps["alertes"]}
    assert cohortes == {"Cohorte A"}
    assert corps["ouvertes"] == 3


def test_un_mentor_sans_cohorte_ne_voit_aucune_alerte(
    client: TestClient, hier_tout_allait_bien
):
    client.get("/apprenants")

    corps = client.get("/alertes", headers=entete_mentor("sans.cohorte")).json()
    assert corps["alertes"] == []


def test_l_alerte_porte_les_raisons_du_signalement(
    client: TestClient, hier_tout_allait_bien
):
    client.get("/apprenants")

    alertes = client.get("/alertes").json()["alertes"]
    rouge = next(a for a in alertes if a["apprenant_id"] == "APP003")
    assert rouge["score"] == "rouge"
    assert rouge["score_precedent"] == "vert"
    assert {r["code"] for r in rouge["raisons"]} == {"inactivite_prolongee"}


def test_les_alertes_exigent_un_jeton(client_anonyme: TestClient):
    assert client_anonyme.get("/alertes").status_code == 401


def test_enregistrer_une_intervention_cloture_l_alerte(
    client: TestClient, hier_tout_allait_bien
):
    client.get("/apprenants")
    assert any(
        a["apprenant_id"] == "APP003" for a in client.get("/alertes").json()["alertes"]
    )

    client.post(
        "/apprenants/APP003/interventions",
        json={"type_action": "appel", "note": "Joint par telephone"},
    )

    restantes = client.get("/alertes").json()["alertes"]
    assert not any(a["apprenant_id"] == "APP003" for a in restantes)

    historique = client.get("/alertes", params={"ouvertes_seulement": False}).json()
    traitee = next(a for a in historique["alertes"] if a["apprenant_id"] == "APP003")
    assert traitee["motif_cloture"] == "intervention"
    assert traitee["traitee_par"] == "papa.malick"


def test_l_apprenant_reste_rouge_apres_l_intervention(
    client: TestClient, hier_tout_allait_bien
):
    """Ce que la liste de priorite ne sait pas faire : distinguer traite ou non.

    Le score, lui, ne bouge pas parce qu'un mentor a appele -- l'apprenant reste
    donc en tete de la liste de priorite, alerte fermee ou pas.
    """
    client.get("/apprenants")
    client.post("/apprenants/APP003/interventions", json={"type_action": "appel"})

    assert client.get("/apprenants/APP003").json()["score"] == "rouge"
    restantes = {a["apprenant_id"] for a in client.get("/alertes").json()["alertes"]}
    assert "APP003" not in restantes


def test_traiter_une_alerte_a_la_main(client: TestClient, hier_tout_allait_bien):
    client.get("/apprenants")
    alerte = client.get("/alertes").json()["alertes"][0]

    reponse = client.post(f"/alertes/{alerte['alerte_id']}/traiter")
    assert reponse.status_code == 200
    assert reponse.json()["en_cours"] is False
    # Rien n'a ete enregistre : l'historique ne doit pas compter une
    # intervention qui n'a pas eu lieu.
    assert reponse.json()["motif_cloture"] == "manuelle"

    # Deuxieme appel : l'alerte est deja fermee.
    assert client.post(f"/alertes/{alerte['alerte_id']}/traiter").status_code == 409


def test_traiter_une_alerte_d_une_autre_cohorte_est_refuse(
    client: TestClient, hier_tout_allait_bien
):
    client.get("/apprenants")
    alertes = client.get("/alertes").json()["alertes"]
    cohorte_b = next(a for a in alertes if a["cohorte"] == "Cohorte B")

    reponse = client.post(
        f"/alertes/{cohorte_b['alerte_id']}/traiter",
        headers=entete_mentor("mono.cohorte"),
    )
    assert reponse.status_code == 403


def test_traiter_une_alerte_inconnue_retourne_404(client: TestClient):
    assert client.post("/alertes/inconnue/traiter").status_code == 404


# --- Scan planifie -----------------------------------------------------------


def test_le_premier_scan_le_dit_franchement(client: TestClient):
    corps = client.post("/alertes/scan").json()

    assert corps["premier_passage"] is True
    assert corps["apprenants_examines"] == 7
    assert corps["nouvelles"] == 0


def test_le_scan_retourne_ce_qu_il_a_change(
    client: TestClient, hier_tout_allait_bien
):
    corps = client.post("/alertes/scan").json()
    assert corps["premier_passage"] is False
    assert corps["apprenants_examines"] == 7
    assert corps["nouvelles"] == 6
    assert len(corps["alertes"]) == 6

    # Deuxieme passe : rien n'a bouge entre les deux.
    assert client.post("/alertes/scan").json()["nouvelles"] == 0


def test_le_scan_accepte_la_cle_du_planificateur(
    client_anonyme: TestClient,
    hier_tout_allait_bien,
    monkeypatch: pytest.MonkeyPatch,
):
    """Un cron n'a pas de session : il presente une cle dediee."""
    monkeypatch.setenv("LEARNER_SUCCESS_CLE_SCAN", "cle-de-test")

    reponse = client_anonyme.post(
        "/alertes/scan", headers={"X-Cle-Scan": "cle-de-test"}
    )
    assert reponse.status_code == 200
    assert reponse.json()["nouvelles"] == 6


def test_le_scan_refuse_une_mauvaise_cle(
    client_anonyme: TestClient, monkeypatch: pytest.MonkeyPatch
):
    monkeypatch.setenv("LEARNER_SUCCESS_CLE_SCAN", "cle-de-test")

    reponse = client_anonyme.post("/alertes/scan", headers={"X-Cle-Scan": "au-hasard"})
    assert reponse.status_code == 401


def test_le_scan_refuse_un_appel_anonyme(client_anonyme: TestClient):
    """Sans cle configuree, seul un mentor connecte peut declencher un scan."""
    assert client_anonyme.post("/alertes/scan").status_code == 401
