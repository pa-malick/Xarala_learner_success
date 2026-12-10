"""Tests de l'historique d'activite : generation, chargement et API."""

from __future__ import annotations

from datetime import date, timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from data.generate_historique import FENETRE_JOURS, generer
from model import historique as historique_module
from model.historique import resumer

REFERENCE = date(2025, 6, 15)

APPRENANTS_SOURCE = [
    {
        "apprenant_id": "APP001",
        "nb_absences": 2,
        "nb_connexions": 12,
        "progression_modules": 60,
        "derniere_connexion": "2025-06-14",
    },
    {
        "apprenant_id": "APP002",
        "nb_absences": 0,
        "nb_connexions": 0,
        "progression_modules": 10,
        "derniere_connexion": "2025-04-01",  # anterieure a la fenetre
    },
]


# --- Generation --------------------------------------------------------------


def test_generation_deterministe():
    assert generer(APPRENANTS_SOURCE, seed=42, aujourdhui=REFERENCE) == generer(
        APPRENANTS_SOURCE, seed=42, aujourdhui=REFERENCE
    )


def test_generation_produit_une_ligne_par_jour_et_par_apprenant():
    lignes = generer(APPRENANTS_SOURCE, seed=42, aujourdhui=REFERENCE)
    assert len(lignes) == len(APPRENANTS_SOURCE) * FENETRE_JOURS


def test_historique_coherent_avec_les_agregats():
    """L'historique doit raconter exactement ce que dit apprenants.csv."""
    lignes = generer(APPRENANTS_SOURCE, seed=42, aujourdhui=REFERENCE)
    app001 = [ligne for ligne in lignes if ligne["apprenant_id"] == "APP001"]

    assert sum(ligne["connexions"] for ligne in app001) == 12
    assert sum(1 for ligne in app001 if ligne["present"] == 0) == 2
    assert app001[-1]["progression"] == 60


def test_aucune_connexion_apres_la_derniere_connexion():
    lignes = generer(APPRENANTS_SOURCE, seed=42, aujourdhui=REFERENCE)
    for ligne in lignes:
        if date.fromisoformat(ligne["date"]) > date(2025, 6, 14):
            assert ligne["connexions"] == 0


def test_apprenant_inactif_hors_fenetre_n_a_aucune_connexion():
    """Derniere connexion trop ancienne : la fenetre est vide, c'est exact."""
    lignes = generer(APPRENANTS_SOURCE, seed=42, aujourdhui=REFERENCE)
    app002 = [ligne for ligne in lignes if ligne["apprenant_id"] == "APP002"]
    assert sum(ligne["connexions"] for ligne in app002) == 0


def test_progression_toujours_croissante():
    lignes = generer(APPRENANTS_SOURCE, seed=7, aujourdhui=REFERENCE)
    app001 = [ligne for ligne in lignes if ligne["apprenant_id"] == "APP001"]
    progressions = [ligne["progression"] for ligne in app001]
    assert progressions == sorted(progressions)


# --- Chargement --------------------------------------------------------------


def test_erreur_si_historique_absent(tmp_path: Path):
    historique_module.vider_cache()
    with pytest.raises(FileNotFoundError):
        historique_module.charger_historique(tmp_path / "inexistant.csv")


def test_erreur_si_colonne_manquante(tmp_path: Path):
    chemin = tmp_path / "incomplet.csv"
    chemin.write_text("apprenant_id,date\nAPP001,2025-06-15\n", encoding="utf-8")
    historique_module.vider_cache()
    with pytest.raises(ValueError, match="Colonnes manquantes"):
        historique_module.charger_historique(chemin)


# --- Resume ------------------------------------------------------------------


def test_resume_vide_retourne_none():
    assert resumer([]) is None


def test_resume_calcule_les_indicateurs():
    journal = [
        {"date": REFERENCE, "present": True, "connexions": 2, "progression": 10.0},
        {"date": REFERENCE, "present": False, "connexions": 0, "progression": 10.0},
        {"date": REFERENCE, "present": True, "connexions": 4, "progression": 20.0},
    ]
    resume = resumer(journal)

    assert resume["jours_observes"] == 3
    assert resume["jours_presents"] == 2
    assert resume["jours_absents"] == 1
    assert resume["taux_presence"] == 66.7
    assert resume["total_connexions"] == 6
    assert resume["moyenne_connexions_par_jour"] == 2.0
    assert resume["jours_avec_connexion"] == 2
    assert resume["progression_gagnee"] == 10.0


# --- Repository --------------------------------------------------------------


def test_journal_trie_du_plus_ancien_au_plus_recent(historique):
    journal = historique.journal("APP001")
    dates = [j["date"] for j in journal]
    assert dates == sorted(dates)


def test_activite_depuis_exclut_le_jour_de_reference(historique):
    """"Depuis" veut dire *apres* : le jour pivot lui-meme n'est pas compte."""
    pivot = REFERENCE - timedelta(days=4)
    journal = historique.activite_depuis("APP001", pivot)
    assert all(j["date"] > pivot for j in journal)
    assert len(journal) == 4


def test_activite_avant_inclut_le_jour_pivot(historique):
    pivot = REFERENCE - timedelta(days=4)
    journal = historique.activite_avant("APP001", pivot, jours=3)
    assert len(journal) == 3
    assert journal[-1]["date"] == pivot


def test_journal_inconnu_est_vide(historique):
    assert historique.journal("APP999") == []


# --- API ---------------------------------------------------------------------


def test_activite_recente(client: TestClient):
    reponse = client.get("/apprenants/APP001/activite-recente")
    assert reponse.status_code == 200

    corps = reponse.json()
    assert corps["apprenant_id"] == "APP001"
    assert corps["nom"] == "Vert Parfait"
    assert corps["historique_disponible"] is True
    assert corps["periode_fin"] == REFERENCE.isoformat()
    assert len(corps["journal"]) == 10
    assert corps["resume"]["progression_gagnee"] == 30.0


def test_activite_recente_expose_le_detail_quotidien(client: TestClient):
    journee = client.get("/apprenants/APP001/activite-recente").json()["journal"][0]
    assert set(journee) == {"date", "present", "connexions", "progression"}


def test_activite_recente_limitee_par_le_parametre_jours(client: TestClient):
    corps = client.get("/apprenants/APP001/activite-recente", params={"jours": 3}).json()
    assert len(corps["journal"]) == 3
    assert corps["periode_debut"] == (REFERENCE - timedelta(days=2)).isoformat()


def test_activite_recente_sans_historique(client: TestClient):
    """APP003 existe mais n'a aucune ligne d'historique : etat clair, pas d'erreur."""
    corps = client.get("/apprenants/APP003/activite-recente").json()
    assert corps["historique_disponible"] is False
    assert corps["resume"] is None
    assert corps["journal"] == []


def test_activite_recente_apprenant_inconnu(client: TestClient):
    assert client.get("/apprenants/APP999/activite-recente").status_code == 404


@pytest.mark.parametrize("jours", [0, 31, -1])
def test_activite_recente_parametre_jours_invalide(client: TestClient, jours: int):
    reponse = client.get("/apprenants/APP001/activite-recente", params={"jours": jours})
    assert reponse.status_code == 422
