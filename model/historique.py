"""Historique d'activite quotidien : lecture, decoupage et resume.

Le CSV agrege (`apprenants.csv`) dit *ou en est* un apprenant ; l'historique dit
*comment il y est arrive*. C'est ce qui permet de distinguer une difficulte
passagere d'un desengagement progressif.
"""

from __future__ import annotations

import os
from datetime import date, timedelta
from pathlib import Path
from typing import Any

import pandas as pd

RACINE_PROJET = Path(__file__).resolve().parent.parent
CHEMIN_CSV_DEFAUT = RACINE_PROJET / "data" / "historique.csv"

# Fenetre consideree comme "recente" par defaut pour le MVP.
PERIODE_RECENTE_JOURS = 30

COLONNES_ATTENDUES = ["apprenant_id", "date", "present", "connexions", "progression"]

_cache: dict[Path, pd.DataFrame] = {}


def chemin_csv() -> Path:
    """Chemin du CSV, surchargeable via LEARNER_SUCCESS_HISTORIQUE."""
    surcharge = os.environ.get("LEARNER_SUCCESS_HISTORIQUE")
    return Path(surcharge) if surcharge else CHEMIN_CSV_DEFAUT


def vider_cache() -> None:
    _cache.clear()


def charger_historique(chemin: Path | str | None = None) -> pd.DataFrame:
    """Charge l'historique en DataFrame (mis en cache par chemin de fichier)."""
    chemin = Path(chemin) if chemin else chemin_csv()
    if chemin in _cache:
        return _cache[chemin]

    if not chemin.exists():
        raise FileNotFoundError(
            f"Historique introuvable : {chemin}. "
            "Generez-le avec `python data/generate_historique.py`."
        )

    df = pd.read_csv(chemin, parse_dates=["date"])

    manquantes = [c for c in COLONNES_ATTENDUES if c not in df.columns]
    if manquantes:
        raise ValueError(f"Colonnes manquantes dans {chemin} : {manquantes}")

    df["date"] = df["date"].dt.date
    df["apprenant_id"] = df["apprenant_id"].astype(str)

    _cache[chemin] = df
    return df


def resumer(journal: list[dict[str, Any]]) -> dict[str, Any] | None:
    """Agrege un journal quotidien en quelques indicateurs comparables.

    Retourne None sur un journal vide : l'appelant doit alors afficher un etat
    "donnees insuffisantes" plutot qu'une serie de zeros trompeuse.
    """
    if not journal:
        return None

    jours_presents = sum(1 for j in journal if j["present"])
    total_connexions = sum(j["connexions"] for j in journal)
    progressions = [j["progression"] for j in journal]

    return {
        "jours_observes": len(journal),
        "jours_presents": jours_presents,
        "jours_absents": len(journal) - jours_presents,
        "taux_presence": round(jours_presents / len(journal) * 100, 1),
        "total_connexions": total_connexions,
        "moyenne_connexions_par_jour": round(total_connexions / len(journal), 2),
        "jours_avec_connexion": sum(1 for j in journal if j["connexions"] > 0),
        "progression_debut": progressions[0],
        "progression_fin": progressions[-1],
        "progression_gagnee": round(progressions[-1] - progressions[0], 1),
    }


class HistoriqueRepository:
    """Expose l'activite quotidienne d'un apprenant sur une periode donnee."""

    def __init__(
        self,
        chemin_csv: Path | str | None = None,
        reference: date | None = None,
    ) -> None:
        self._chemin_csv = chemin_csv
        self._reference = reference

    @property
    def reference(self) -> date:
        """Date de fin des periodes observees (aujourd'hui par defaut)."""
        return self._reference or date.today()

    def _df(self) -> pd.DataFrame:
        return charger_historique(self._chemin_csv)

    def journal(
        self,
        apprenant_id: str,
        depuis: date | None = None,
        jusqu_a: date | None = None,
    ) -> list[dict[str, Any]]:
        """Activite jour par jour, bornes incluses, triee du plus ancien au plus recent."""
        df = self._df()
        lignes = df[df["apprenant_id"].str.casefold() == apprenant_id.casefold()]
        if depuis is not None:
            lignes = lignes[lignes["date"] >= depuis]
        if jusqu_a is not None:
            lignes = lignes[lignes["date"] <= jusqu_a]

        return [
            {
                "date": ligne["date"],
                "present": bool(ligne["present"]),
                "connexions": int(ligne["connexions"]),
                "progression": float(ligne["progression"]),
            }
            for _, ligne in lignes.sort_values("date").iterrows()
        ]

    def activite_recente(
        self, apprenant_id: str, jours: int = PERIODE_RECENTE_JOURS
    ) -> tuple[date, date, list[dict[str, Any]]]:
        """Journal des `jours` derniers jours, borne sur la date de reference."""
        fin = self.reference
        debut = fin - timedelta(days=jours - 1)
        return debut, fin, self.journal(apprenant_id, depuis=debut, jusqu_a=fin)

    def activite_depuis(
        self, apprenant_id: str, depuis: date
    ) -> list[dict[str, Any]]:
        """Journal a partir d'une date (exclue) : ce qui s'est passe *apres*."""
        return self.journal(
            apprenant_id, depuis=depuis + timedelta(days=1), jusqu_a=self.reference
        )

    def activite_avant(
        self, apprenant_id: str, avant: date, jours: int
    ) -> list[dict[str, Any]]:
        """Journal des `jours` jours precedant une date (incluse).

        Sert de point de comparaison symetrique a `activite_depuis`.
        """
        return self.journal(
            apprenant_id, depuis=avant - timedelta(days=jours - 1), jusqu_a=avant
        )
