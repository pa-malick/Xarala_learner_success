"""Tests du dataset synthetique et de son chargement."""

from __future__ import annotations

from datetime import date
from pathlib import Path

import pytest

from data.generate_dataset import COHORTES, FENETRE_JOURS, generer
from model import loader

CHEMIN_DATASET = Path(__file__).resolve().parent.parent / "data" / "apprenants.csv"


def test_generation_deterministe():
    assert generer(seed=42, aujourdhui=date(2025, 6, 15)) == generer(
        seed=42, aujourdhui=date(2025, 6, 15)
    )


def test_generation_produit_cinquante_apprenants_uniques():
    lignes = generer(seed=42, aujourdhui=date(2025, 6, 15))
    assert len(lignes) == 50
    assert len({ligne["apprenant_id"] for ligne in lignes}) == 50
    assert len({ligne["nom"] for ligne in lignes}) == 50


def test_valeurs_generees_dans_les_plages_realistes():
    for ligne in generer(seed=7, aujourdhui=date(2025, 6, 15)):
        assert 0 <= ligne["nb_absences"] <= FENETRE_JOURS
        assert 0 <= ligne["nb_connexions"] <= FENETRE_JOURS
        assert 0 <= ligne["progression_modules"] <= 100
        assert ligne["projets_livres"] >= 0
        assert ligne["cohorte"] in COHORTES
        assert date.fromisoformat(ligne["derniere_connexion"]) <= date(2025, 6, 15)


def test_connexions_coherentes_avec_l_inactivite():
    """Impossible de s'etre connecte plus souvent que de jours actifs restants."""
    aujourdhui = date(2025, 6, 15)
    for ligne in generer(seed=3, aujourdhui=aujourdhui):
        inactivite = (aujourdhui - date.fromisoformat(ligne["derniere_connexion"])).days
        assert ligne["nb_connexions"] <= FENETRE_JOURS - inactivite


@pytest.mark.skipif(
    not CHEMIN_DATASET.exists(), reason="dataset non genere (data/apprenants.csv)"
)
def test_chargement_du_dataset_livre():
    loader.vider_cache()
    df = loader.charger_apprenants(CHEMIN_DATASET)
    assert list(df.columns) == loader.COLONNES_ATTENDUES
    assert len(df) == 50
    assert isinstance(df["derniere_connexion"].iloc[0], date)
    loader.vider_cache()


def test_erreur_si_csv_absent(tmp_path: Path):
    with pytest.raises(FileNotFoundError):
        loader.charger_apprenants(tmp_path / "inexistant.csv")


def test_erreur_si_colonne_manquante(tmp_path: Path):
    chemin = tmp_path / "incomplet.csv"
    chemin.write_text(
        "apprenant_id,nom,derniere_connexion\nAPP001,Test,2025-06-15\n", encoding="utf-8"
    )
    with pytest.raises(ValueError, match="Colonnes manquantes"):
        loader.charger_apprenants(chemin)
