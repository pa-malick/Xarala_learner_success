"""Tests du suivi de reengagement et de l'activite post-intervention."""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone

from fastapi.testclient import TestClient

from model import reengagement
from model.historique import HistoriqueRepository
from model.reengagement import EtatReengagement

# Doit rester alignee sur REFERENCE dans conftest.py.
REFERENCE = date(2025, 6, 15)

MENTOR = {"mentor_id": "papa.malick"}

# Pivot place au milieu de l'historique de test : 5 jours avant, 5 jours apres.
PIVOT = REFERENCE - timedelta(days=5)


def _intervenir(client: TestClient, apprenant_id: str, jour: datetime) -> None:
    client.post(
        f"/apprenants/{apprenant_id}/interventions",
        params=MENTOR,
        json={"type_action": "appel", "date": jour.isoformat()},
    )


# --- Moteur ------------------------------------------------------------------


def test_sans_intervention(historique: HistoriqueRepository):
    resultat = reengagement.evaluer(historique, "APP001", date_intervention=None)
    assert resultat.etat == EtatReengagement.AUCUNE_INTERVENTION
    assert resultat.signaux == []


def test_reprise_detectee(historique: HistoriqueRepository):
    """APP001 est atone avant le pivot puis se reconnecte : c'est une reprise."""
    resultat = reengagement.evaluer(historique, "APP001", date_intervention=PIVOT)

    assert resultat.etat == EtatReengagement.REPRISE_DETECTEE
    assert resultat.libelle == "Reprise detectee"
    assert any(s.en_hausse for s in resultat.signaux)


def test_pas_encore_de_reprise(historique: HistoriqueRepository):
    """APP002 decroche apres le pivot : aucun signal ne remonte."""
    resultat = reengagement.evaluer(historique, "APP002", date_intervention=PIVOT)

    assert resultat.etat == EtatReengagement.PAS_ENCORE_DE_REPRISE
    assert resultat.libelle == "Pas encore de reprise"
    assert not any(s.en_hausse for s in resultat.signaux)


def test_donnees_insuffisantes_si_intervention_trop_recente(
    historique: HistoriqueRepository,
):
    """Intervention le jour meme : rien n'a encore pu etre observe apres."""
    resultat = reengagement.evaluer(historique, "APP001", date_intervention=REFERENCE)
    assert resultat.etat == EtatReengagement.DONNEES_INSUFFISANTES
    assert resultat.jours_observes_apres == 0


def test_donnees_insuffisantes_sans_historique(historique: HistoriqueRepository):
    resultat = reengagement.evaluer(historique, "APP003", date_intervention=PIVOT)
    assert resultat.etat == EtatReengagement.DONNEES_INSUFFISANTES


def test_fenetres_de_comparaison_symetriques(historique: HistoriqueRepository):
    resultat = reengagement.evaluer(historique, "APP001", date_intervention=PIVOT)
    assert resultat.jours_observes_avant == resultat.jours_observes_apres == 5


def test_les_trois_signaux_sont_exposes(historique: HistoriqueRepository):
    resultat = reengagement.evaluer(historique, "APP001", date_intervention=PIVOT)
    assert [s.code for s in resultat.signaux] == [
        "presence",
        "connexions",
        "progression",
    ]


def test_activite_plate_ne_vaut_pas_reprise(historique: HistoriqueRepository):
    """APP004 est rigoureusement identique avant et apres : rien n'a bouge."""
    resultat = reengagement.evaluer(historique, "APP004", date_intervention=PIVOT)
    assert resultat.etat == EtatReengagement.PAS_ENCORE_DE_REPRISE


# --- API : reengagement ------------------------------------------------------


def test_reengagement_sans_intervention(client: TestClient):
    corps = client.get("/apprenants/APP001/reengagement").json()
    assert corps["etat"] == "aucune_intervention"
    assert corps["date_intervention"] is None
    assert corps["signaux"] == []


def test_reengagement_reprise_detectee(client: TestClient):
    _intervenir(client, "APP001", datetime.combine(PIVOT, datetime.min.time()))
    corps = client.get("/apprenants/APP001/reengagement").json()

    assert corps["etat"] == "reprise_detectee"
    assert corps["libelle"] == "Reprise detectee"
    assert corps["date_intervention"] == PIVOT.isoformat()
    assert corps["resume_avant"]["total_connexions"] == 0
    assert corps["resume_apres"]["total_connexions"] == 12


def test_reengagement_pas_encore_de_reprise(client: TestClient):
    _intervenir(client, "APP002", datetime.combine(PIVOT, datetime.min.time()))
    corps = client.get("/apprenants/APP002/reengagement").json()

    assert corps["etat"] == "pas_encore_de_reprise"
    assert corps["libelle"] == "Pas encore de reprise"


def test_reengagement_compare_a_la_derniere_intervention(client: TestClient):
    """Deux interventions : seule la plus recente sert de pivot."""
    _intervenir(client, "APP001", datetime(2025, 6, 1, tzinfo=timezone.utc))
    _intervenir(client, "APP001", datetime.combine(PIVOT, datetime.min.time()))

    corps = client.get("/apprenants/APP001/reengagement").json()
    assert corps["date_intervention"] == PIVOT.isoformat()


def test_reengagement_apprenant_inconnu(client: TestClient):
    assert client.get("/apprenants/APP999/reengagement").status_code == 404


# --- API : activite post-intervention ----------------------------------------


def test_activite_post_intervention(client: TestClient):
    _intervenir(client, "APP001", datetime.combine(PIVOT, datetime.min.time()))
    corps = client.get("/apprenants/APP001/activite-post-intervention").json()

    assert len(corps["journal"]) == 5
    assert corps["periode_debut"] == (PIVOT + timedelta(days=1)).isoformat()
    assert corps["periode_fin"] == REFERENCE.isoformat()
    assert corps["resume"]["total_connexions"] == 12
    assert corps["derniere_intervention"]["auteur"] == "papa.malick"


def test_activite_post_intervention_sans_intervention(client: TestClient):
    corps = client.get("/apprenants/APP001/activite-post-intervention").json()

    assert corps["derniere_intervention"] is None
    assert corps["journal"] == []
    assert corps["resume"] is None
    assert corps["periode_debut"] is None


def test_activite_post_intervention_apprenant_inconnu(client: TestClient):
    reponse = client.get("/apprenants/APP999/activite-post-intervention")
    assert reponse.status_code == 404
