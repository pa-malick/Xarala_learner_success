"""Tests du suivi mentor : interventions et situations temporaires."""

from __future__ import annotations

from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient

from tests.conftest import entete_mentor

from model.suivi import (
    AucuneSituationOuverte,
    SituationDejaOuverte,
    SuiviRepository,
    TypeAction,
)

# Le client de test porte deja le jeton de papa.malick : plus rien a passer
# dans l'URL. Cet en-tete sert aux tests qui changent de mentor.
AUTRE_MENTOR = entete_mentor("mono.cohorte")


# --- Modele : interventions --------------------------------------------------


def test_enregistrer_horodate_et_attribue(suivi: SuiviRepository):
    avant = datetime.now(timezone.utc)
    intervention = suivi.enregistrer_intervention(
        "APP001", TypeAction.APPEL, auteur="papa.malick", note="Injoignable"
    )

    assert intervention.auteur == "papa.malick"
    assert intervention.date >= avant.replace(microsecond=0)
    assert intervention.intervention_id


def test_interventions_isolees_par_apprenant(suivi: SuiviRepository):
    suivi.enregistrer_intervention("APP001", TypeAction.APPEL, auteur="m1")
    suivi.enregistrer_intervention("APP002", TypeAction.ENTRETIEN, auteur="m2")

    assert len(suivi.interventions("APP001")) == 1
    assert len(suivi.interventions("APP002")) == 1
    assert suivi.interventions("APP999") == []


def test_interventions_triees_de_la_plus_recente_a_la_plus_ancienne(
    suivi: SuiviRepository,
):
    ancienne = suivi.enregistrer_intervention(
        "APP001",
        TypeAction.APPEL,
        auteur="m1",
        date_intervention=datetime(2025, 6, 1, tzinfo=timezone.utc),
    )
    recente = suivi.enregistrer_intervention(
        "APP001",
        TypeAction.ENTRETIEN,
        auteur="m1",
        date_intervention=datetime(2025, 6, 10, tzinfo=timezone.utc),
    )

    interventions = suivi.interventions("APP001")
    assert [i.intervention_id for i in interventions] == [
        recente.intervention_id,
        ancienne.intervention_id,
    ]
    assert suivi.derniere_intervention("APP001").intervention_id == recente.intervention_id


def test_derniere_intervention_absente(suivi: SuiviRepository):
    assert suivi.derniere_intervention("APP001") is None


def test_dates_sans_fuseau_normalisees_en_utc(suivi: SuiviRepository):
    """Melanger dates naives et aware ne doit pas casser le tri chronologique."""
    suivi.enregistrer_intervention(
        "APP001",
        TypeAction.APPEL,
        auteur="m1",
        date_intervention=datetime(2025, 6, 1),  # naive
    )
    suivi.enregistrer_intervention(
        "APP001",
        TypeAction.ENTRETIEN,
        auteur="m1",
        date_intervention=datetime(2025, 6, 10, tzinfo=timezone.utc),  # aware
    )

    interventions = suivi.interventions("APP001")
    assert all(i.date.tzinfo is not None for i in interventions)
    assert interventions[0].type_action == TypeAction.ENTRETIEN


def test_persistance_entre_deux_instances(suivi: SuiviRepository):
    """Une nouvelle instance doit relire ce que la precedente a ecrit."""
    suivi.enregistrer_intervention("APP001", TypeAction.APPEL, auteur="m1")

    relu = SuiviRepository(
        chemin_interventions=suivi._chemin_interventions,
        chemin_situations=suivi._chemin_situations,
    )
    assert len(relu.interventions("APP001")) == 1


# --- Modele : situations temporaires -----------------------------------------


def test_ouvrir_puis_cloturer(suivi: SuiviRepository):
    ouverte = suivi.ouvrir_situation("APP001", motif="Deplacement", note="2 semaines")
    assert ouverte.en_cours is True
    assert suivi.situation_en_cours("APP001") is not None

    cloturee = suivi.cloturer_situation("APP001")
    assert cloturee.en_cours is False
    assert cloturee.date_cloture is not None
    assert suivi.situation_en_cours("APP001") is None


def test_une_seule_situation_en_cours(suivi: SuiviRepository):
    suivi.ouvrir_situation("APP001", motif="Deplacement")
    with pytest.raises(SituationDejaOuverte):
        suivi.ouvrir_situation("APP001", motif="Panne de machine")


def test_reouverture_possible_apres_cloture(suivi: SuiviRepository):
    suivi.ouvrir_situation("APP001", motif="Deplacement")
    suivi.cloturer_situation("APP001")
    suivi.ouvrir_situation("APP001", motif="Panne de machine")

    assert len(suivi.situations("APP001")) == 2
    assert suivi.situation_en_cours("APP001").motif == "Panne de machine"


def test_cloture_sans_situation_ouverte(suivi: SuiviRepository):
    with pytest.raises(AucuneSituationOuverte):
        suivi.cloturer_situation("APP001")


# --- API : interventions -----------------------------------------------------


def test_post_intervention(client: TestClient):
    reponse = client.post(
        "/apprenants/APP001/interventions",
        json={"type_action": "appel", "note": "Message laisse a sa soeur."},
    )
    assert reponse.status_code == 201

    corps = reponse.json()
    assert corps["apprenant_id"] == "APP001"
    assert corps["type_action"] == "appel"
    assert corps["note"] == "Message laisse a sa soeur."
    assert corps["intervention_id"]


def test_auteur_vient_du_jeton_pas_du_corps(client: TestClient):
    """Le corps ne peut pas usurper l'auteur : seul le jeton fait foi."""
    corps = client.post(
        "/apprenants/APP001/interventions",
        json={"type_action": "appel", "auteur": "imposteur"},
    ).json()
    assert corps["auteur"] == "papa.malick"


def test_auteur_suit_le_jeton_utilise(client: TestClient):
    """Changer de jeton change l'auteur enregistre, sans rien changer d'autre."""
    corps = client.post(
        "/apprenants/APP001/interventions",
        headers=AUTRE_MENTOR,
        json={"type_action": "appel"},
    ).json()
    assert corps["auteur"] == "mono.cohorte"


def test_date_horodatee_automatiquement(client: TestClient):
    corps = client.post(
        "/apprenants/APP001/interventions",
        json={"type_action": "entretien"},
    ).json()
    assert corps["date"] is not None


def test_jeton_obligatoire_pour_enregistrer(client_anonyme: TestClient):
    reponse = client_anonyme.post(
        "/apprenants/APP001/interventions", json={"type_action": "appel"}
    )
    assert reponse.status_code == 401


def test_type_action_invalide(client: TestClient):
    reponse = client.post(
        "/apprenants/APP001/interventions",
        json={"type_action": "sms"},
    )
    assert reponse.status_code == 422


@pytest.mark.parametrize("type_action", ["appel", "entretien", "autre"])
def test_types_action_du_mvp_acceptes(client: TestClient, type_action: str):
    reponse = client.post(
        "/apprenants/APP001/interventions",
        json={"type_action": type_action},
    )
    assert reponse.status_code == 201


def test_intervention_sur_apprenant_inconnu(client: TestClient):
    reponse = client.post(
        "/apprenants/APP999/interventions",
        json={"type_action": "appel"},
    )
    assert reponse.status_code == 404


def test_get_interventions_apres_creation(client: TestClient):
    client.post(
        "/apprenants/APP001/interventions",
        json={"type_action": "appel", "note": "Premier contact"},
    )
    corps = client.get("/apprenants/APP001/interventions").json()

    assert corps["total"] == 1
    assert corps["nom"] == "Vert Parfait"
    assert corps["interventions"][0]["note"] == "Premier contact"
    assert corps["interventions"][0]["auteur"] == "papa.malick"


def test_get_interventions_vide(client: TestClient):
    corps = client.get("/apprenants/APP002/interventions").json()
    assert corps["total"] == 0
    assert corps["interventions"] == []


# --- API : cause identifiee --------------------------------------------------


@pytest.mark.parametrize(
    "cause",
    ["financiere", "technique", "personnelle", "familiale", "motivationnelle", "autre"],
)
def test_causes_du_mvp_acceptees(client: TestClient, cause: str):
    reponse = client.post(
        "/apprenants/APP001/interventions",
        json={"type_action": "entretien", "cause": cause},
    )
    assert reponse.status_code == 201
    assert reponse.json()["cause"] == cause


def test_cause_invalide_refusee(client: TestClient):
    reponse = client.post(
        "/apprenants/APP001/interventions",
        json={"type_action": "entretien", "cause": "meteo"},
    )
    assert reponse.status_code == 422


def test_cause_seule(client: TestClient):
    corps = client.post(
        "/apprenants/APP001/interventions",
        json={"type_action": "entretien", "cause": "financiere"},
    ).json()
    assert corps["cause"] == "financiere"
    assert corps["note"] is None


def test_note_seule(client: TestClient):
    corps = client.post(
        "/apprenants/APP001/interventions",
        json={"type_action": "appel", "note": "Rappeler lundi"},
    ).json()
    assert corps["cause"] is None
    assert corps["note"] == "Rappeler lundi"


def test_cause_et_note_ensemble(client: TestClient):
    corps = client.post(
        "/apprenants/APP001/interventions",
        json={
            "type_action": "entretien",
            "cause": "technique",
            "note": "Pas de connexion a la maison",
        },
    ).json()
    assert corps["cause"] == "technique"
    assert corps["note"] == "Pas de connexion a la maison"


def test_ni_cause_ni_note(client: TestClient):
    """Un appel sans reponse : rien a qualifier, mais la trace existe."""
    corps = client.post(
        "/apprenants/APP001/interventions",
        json={"type_action": "appel"},
    ).json()
    assert corps["cause"] is None
    assert corps["note"] is None
    assert corps["intervention_id"]


def test_cause_persistee_dans_l_historique(client: TestClient):
    client.post(
        "/apprenants/APP001/interventions",
        json={"type_action": "entretien", "cause": "familiale", "note": "Deuil"},
    )
    intervention = client.get("/apprenants/APP001/interventions").json()[
        "interventions"
    ][0]
    assert intervention["cause"] == "familiale"
    assert intervention["note"] == "Deuil"


# --- API : situations temporaires --------------------------------------------


def test_post_situation_temporaire(client: TestClient):
    reponse = client.post(
        "/apprenants/APP001/situation-temporaire",
        json={"motif": "Deplacement temporaire", "note": "Retour le 30"},
    )
    assert reponse.status_code == 201

    corps = reponse.json()
    assert corps["motif"] == "Deplacement temporaire"
    assert corps["en_cours"] is True
    assert corps["date_cloture"] is None


def test_situation_en_double_refusee(client: TestClient):
    client.post(
        "/apprenants/APP001/situation-temporaire", json={"motif": "Deplacement"}
    )
    reponse = client.post(
        "/apprenants/APP001/situation-temporaire", json={"motif": "Panne"}
    )
    assert reponse.status_code == 409


def test_delete_cloture_la_situation(client: TestClient):
    client.post(
        "/apprenants/APP001/situation-temporaire", json={"motif": "Deplacement"}
    )
    reponse = client.delete("/apprenants/APP001/situation-temporaire")

    assert reponse.status_code == 200
    assert reponse.json()["en_cours"] is False
    assert reponse.json()["date_cloture"] is not None


def test_delete_sans_situation_ouverte(client: TestClient):
    assert client.delete("/apprenants/APP001/situation-temporaire").status_code == 404


def test_get_situation_expose_en_cours_et_historique(client: TestClient):
    client.post("/apprenants/APP001/situation-temporaire", json={"motif": "Deplacement"})
    client.delete("/apprenants/APP001/situation-temporaire")
    client.post("/apprenants/APP001/situation-temporaire", json={"motif": "Panne"})

    corps = client.get("/apprenants/APP001/situation-temporaire").json()
    assert corps["situation_en_cours"]["motif"] == "Panne"
    assert len(corps["historique"]) == 2


def test_get_situation_aucune(client: TestClient):
    corps = client.get("/apprenants/APP001/situation-temporaire").json()
    assert corps["situation_en_cours"] is None
    assert corps["historique"] == []


def test_motif_trop_court_refuse(client: TestClient):
    reponse = client.post(
        "/apprenants/APP001/situation-temporaire", json={"motif": "a"}
    )
    assert reponse.status_code == 422


def test_situation_sur_apprenant_inconnu(client: TestClient):
    reponse = client.post(
        "/apprenants/APP999/situation-temporaire", json={"motif": "Deplacement"}
    )
    assert reponse.status_code == 404


def test_situation_n_altere_pas_le_score(client: TestClient):
    """Une situation temporaire explique le risque, elle ne le masque pas."""
    avant = client.get("/apprenants/APP002").json()["score"]
    client.post("/apprenants/APP002/situation-temporaire", json={"motif": "Panne"})
    apres = client.get("/apprenants/APP002").json()["score"]

    assert avant == apres == "rouge"
