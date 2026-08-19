"""Acces aux apprenants scores : la couche consommee par l'API."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import date
from pathlib import Path
from typing import Any

import pandas as pd

from model import loader, scoring


def scorer(ligne: Any, reference: date) -> dict[str, Any]:
    """Enrichit une ligne d'apprenant de son score et de ses raisons.

    `ligne` est indexable par nom de colonne : une ligne pandas, un dict, ou une
    ligne PostgreSQL. Le scoring est ainsi le meme quelle que soit la source des
    donnees -- c'est ce qui permet de changer de stockage sans toucher aux
    regles metier.
    """
    resultat = scoring.evaluer(
        nb_absences=int(ligne["nb_absences"]),
        progression_modules=float(ligne["progression_modules"]),
        derniere_connexion=ligne["derniere_connexion"],
        reference=reference,
    )
    return {
        "apprenant_id": str(ligne["apprenant_id"]),
        "nom": str(ligne["nom"]),
        "cohorte": str(ligne["cohorte"]),
        "nb_absences": int(ligne["nb_absences"]),
        "nb_connexions": int(ligne["nb_connexions"]),
        "progression_modules": float(ligne["progression_modules"]),
        "projets_livres": int(ligne["projets_livres"]),
        "derniere_connexion": ligne["derniere_connexion"],
        "jours_depuis_connexion": resultat.jours_depuis_connexion,
        "score": resultat.score,
        "raisons": [
            {"code": r.code, "libelle": r.libelle, "niveau": r.niveau}
            for r in resultat.raisons
        ],
    }


def repartition(apprenants: list[dict[str, Any]]) -> dict[str, int]:
    """Compte les apprenants par niveau de score (toujours les 3 cles)."""
    compteurs = {niveau.value: 0 for niveau in scoring.Score}
    for apprenant in apprenants:
        compteurs[scoring.Score(apprenant["score"]).value] += 1
    return compteurs


class ApprenantRepository:
    """Expose le dataset CSV enrichi du score de risque de chaque apprenant."""

    def __init__(
        self,
        chemin_csv: Path | str | None = None,
        reference: date | None = None,
    ) -> None:
        self._chemin_csv = chemin_csv
        self._reference = reference

    @property
    def reference(self) -> date:
        """Date a laquelle l'inactivite est evaluee (aujourd'hui par defaut)."""
        return self._reference or date.today()

    def _df(self) -> pd.DataFrame:
        return loader.charger_apprenants(self._chemin_csv)

    def _scorer(self, ligne: pd.Series) -> dict[str, Any]:
        return scorer(ligne, self.reference)

    def lister(
        self,
        score: scoring.Score | None = None,
        cohorte: str | None = None,
        cohortes: Sequence[str] | None = None,
    ) -> list[dict[str, Any]]:
        """Apprenants scores, filtrables par score et par cohorte(s).

        `cohortes` restreint le perimetre a un ensemble (les cohortes d'un
        mentor) ; `cohorte` cible une cohorte precise. Les deux se cumulent.
        """
        df = self._df()
        if cohortes is not None:
            autorisees = {c.casefold() for c in cohortes}
            df = df[df["cohorte"].str.casefold().isin(autorisees)]
        if cohorte is not None:
            df = df[df["cohorte"].str.casefold() == cohorte.casefold()]
        apprenants = [self._scorer(ligne) for _, ligne in df.iterrows()]
        if score is not None:
            apprenants = [a for a in apprenants if a["score"] == score]
        return apprenants

    def obtenir(self, apprenant_id: str) -> dict[str, Any] | None:
        df = self._df()
        correspondances = df[df["apprenant_id"].str.casefold() == apprenant_id.casefold()]
        if correspondances.empty:
            return None
        return self._scorer(correspondances.iloc[0])

    def cohortes(self, cohortes: Sequence[str] | None = None) -> list[str]:
        """Cohortes du dataset, restreintes a `cohortes` si fourni."""
        toutes = sorted(self._df()["cohorte"].unique().tolist())
        if cohortes is None:
            return toutes
        autorisees = {c.casefold() for c in cohortes}
        return [c for c in toutes if c.casefold() in autorisees]

    def repartition(self, apprenants: list[dict[str, Any]]) -> dict[str, int]:
        return repartition(apprenants)
