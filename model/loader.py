"""Chargement du dataset des apprenants depuis le CSV (pas de base de donnees)."""

from __future__ import annotations

import os
from pathlib import Path

import pandas as pd

RACINE_PROJET = Path(__file__).resolve().parent.parent
CHEMIN_CSV_DEFAUT = RACINE_PROJET / "data" / "apprenants.csv"

COLONNES_ATTENDUES = [
    "apprenant_id",
    "nom",
    "cohorte",
    "nb_absences",
    "nb_connexions",
    "progression_modules",
    "projets_livres",
    "derniere_connexion",
]

_cache: dict[Path, pd.DataFrame] = {}


def chemin_csv() -> Path:
    """Chemin du CSV, surchargeable via la variable d'env LEARNER_SUCCESS_CSV."""
    surcharge = os.environ.get("LEARNER_SUCCESS_CSV")
    return Path(surcharge) if surcharge else CHEMIN_CSV_DEFAUT


def vider_cache() -> None:
    _cache.clear()


def charger_apprenants(chemin: Path | str | None = None) -> pd.DataFrame:
    """Charge le CSV en DataFrame (resultat mis en cache par chemin de fichier)."""
    chemin = Path(chemin) if chemin else chemin_csv()
    if chemin in _cache:
        return _cache[chemin]

    if not chemin.exists():
        raise FileNotFoundError(
            f"Dataset introuvable : {chemin}. "
            "Generez-le avec `python data/generate_dataset.py`."
        )

    df = pd.read_csv(chemin, parse_dates=["derniere_connexion"])

    manquantes = [c for c in COLONNES_ATTENDUES if c not in df.columns]
    if manquantes:
        raise ValueError(f"Colonnes manquantes dans {chemin} : {manquantes}")

    df["derniere_connexion"] = df["derniere_connexion"].dt.date
    df["apprenant_id"] = df["apprenant_id"].astype(str)

    _cache[chemin] = df
    return df
