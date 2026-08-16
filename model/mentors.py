"""Association mentors -> cohortes -> apprenants.

Un apprenant appartient deja a une cohorte (colonne `cohorte` du dataset). Il
suffit donc de rattacher chaque mentor a ses cohortes pour savoir quels
apprenants il a le droit de consulter : la chaine mentor -> cohorte -> apprenant
est complete.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

import pandas as pd

RACINE_PROJET = Path(__file__).resolve().parent.parent
CHEMIN_CSV_DEFAUT = RACINE_PROJET / "data" / "mentors.csv"

COLONNES_ATTENDUES = ["mentor_id", "nom", "cohortes"]

# Un mentor suit souvent plusieurs cohortes : elles tiennent dans une seule
# colonne, separees par une barre verticale (absente des noms de cohorte).
SEPARATEUR_COHORTES = "|"

_cache: dict[Path, pd.DataFrame] = {}


class MentorIntrouvable(Exception):
    """L'identifiant de mentor fourni ne correspond a aucun mentor connu."""


@dataclass(frozen=True)
class Mentor:
    mentor_id: str
    nom: str
    cohortes: list[str]


def chemin_csv() -> Path:
    """Chemin du CSV, surchargeable via LEARNER_SUCCESS_MENTORS."""
    surcharge = os.environ.get("LEARNER_SUCCESS_MENTORS")
    return Path(surcharge) if surcharge else CHEMIN_CSV_DEFAUT


def vider_cache() -> None:
    _cache.clear()


def charger_mentors(chemin: Path | str | None = None) -> pd.DataFrame:
    chemin = Path(chemin) if chemin else chemin_csv()
    if chemin in _cache:
        return _cache[chemin]

    if not chemin.exists():
        raise FileNotFoundError(f"Referentiel des mentors introuvable : {chemin}")

    df = pd.read_csv(chemin)

    manquantes = [c for c in COLONNES_ATTENDUES if c not in df.columns]
    if manquantes:
        raise ValueError(f"Colonnes manquantes dans {chemin} : {manquantes}")

    df["mentor_id"] = df["mentor_id"].astype(str)
    # Une cellule vide devient NaN, dont le str() vaut "nan" : sans ce
    # remplissage, un mentor sans cohorte se verrait attribuer une cohorte
    # fantome nommee "nan".
    df["cohortes"] = df["cohortes"].fillna("").astype(str)

    _cache[chemin] = df
    return df


class MentorRepository:
    """Referentiel des mentors et des cohortes qui leur sont attribuees."""

    def __init__(self, chemin_csv: Path | str | None = None) -> None:
        self._chemin_csv = chemin_csv

    def _df(self) -> pd.DataFrame:
        return charger_mentors(self._chemin_csv)

    @staticmethod
    def _decouper(cohortes: str) -> list[str]:
        return [c.strip() for c in str(cohortes).split(SEPARATEUR_COHORTES) if c.strip()]

    def obtenir(self, mentor_id: str) -> Mentor | None:
        df = self._df()
        correspondances = df[df["mentor_id"].str.casefold() == mentor_id.casefold()]
        if correspondances.empty:
            return None

        ligne = correspondances.iloc[0]
        return Mentor(
            mentor_id=str(ligne["mentor_id"]),
            nom=str(ligne["nom"]),
            cohortes=self._decouper(ligne["cohortes"]),
        )

    def lister(self) -> list[Mentor]:
        return [
            Mentor(
                mentor_id=str(ligne["mentor_id"]),
                nom=str(ligne["nom"]),
                cohortes=self._decouper(ligne["cohortes"]),
            )
            for _, ligne in self._df().sort_values("mentor_id").iterrows()
        ]

    def cohortes(self, mentor_id: str) -> list[str]:
        """Cohortes attribuees a ce mentor. Leve si le mentor est inconnu."""
        mentor = self.obtenir(mentor_id)
        if mentor is None:
            raise MentorIntrouvable(mentor_id)
        return mentor.cohortes

    def peut_acceder(self, mentor_id: str, cohorte: str) -> bool:
        """Ce mentor a-t-il le droit de consulter cette cohorte ?"""
        autorisees = {c.casefold() for c in self.cohortes(mentor_id)}
        return cohorte.casefold() in autorisees
