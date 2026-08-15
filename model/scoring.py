"""Moteur de scoring de risque des apprenants.

Le scoring repose sur des regles explicites (pas de modele statistique) afin que
chaque score puisse etre justifie aupres d'un coach pedagogique.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from enum import Enum

# --- Seuils des regles metier ------------------------------------------------

SEUIL_ABSENCES_ROUGE = 3  # nombre d'absences sur 30 jours
SEUIL_ABSENCES_ORANGE = 2

SEUIL_INACTIVITE_ROUGE = 7  # jours depuis la derniere connexion
SEUIL_INACTIVITE_ORANGE = 4

SEUIL_PROGRESSION_ROUGE = 20  # progression des modules en %
SEUIL_PROGRESSION_ORANGE = 50


class Score(str, Enum):
    """Niveau de risque d'un apprenant."""

    ROUGE = "rouge"
    ORANGE = "orange"
    VERT = "vert"


@dataclass(frozen=True)
class Raison:
    """Explication d'un score : la regle declenchee et sa valeur observee."""

    code: str
    libelle: str
    niveau: Score


@dataclass(frozen=True)
class ResultatScore:
    score: Score
    raisons: list[Raison]
    jours_depuis_connexion: int


def jours_depuis(derniere_connexion: date, reference: date | None = None) -> int:
    """Nombre de jours ecoules depuis la derniere connexion (0 si aujourd'hui)."""
    reference = reference or date.today()
    return (reference - derniere_connexion).days


def evaluer(
    nb_absences: int,
    progression_modules: float,
    derniere_connexion: date,
    reference: date | None = None,
) -> ResultatScore:
    """Applique les regles de scoring et retourne le niveau + ses justifications.

    Regles (la premiere categorie declenchee l'emporte) :
      - rouge  : 3+ absences OU 7+ jours sans connexion OU progression < 20%
      - orange : 2 absences  OU 4+ jours sans connexion OU progression < 50%
      - vert   : tout le reste
    """
    inactivite = jours_depuis(derniere_connexion, reference)

    raisons_rouges: list[Raison] = []
    if nb_absences >= SEUIL_ABSENCES_ROUGE:
        raisons_rouges.append(
            Raison(
                code="absences_elevees",
                libelle=f"{nb_absences} absences sur les 30 derniers jours "
                f"(seuil critique : {SEUIL_ABSENCES_ROUGE})",
                niveau=Score.ROUGE,
            )
        )
    if inactivite >= SEUIL_INACTIVITE_ROUGE:
        raisons_rouges.append(
            Raison(
                code="inactivite_prolongee",
                libelle=f"Aucune connexion depuis {inactivite} jours "
                f"(seuil critique : {SEUIL_INACTIVITE_ROUGE})",
                niveau=Score.ROUGE,
            )
        )
    if progression_modules < SEUIL_PROGRESSION_ROUGE:
        raisons_rouges.append(
            Raison(
                code="progression_faible",
                libelle=f"Progression de {progression_modules:.0f}% "
                f"(seuil critique : {SEUIL_PROGRESSION_ROUGE}%)",
                niveau=Score.ROUGE,
            )
        )

    if raisons_rouges:
        return ResultatScore(Score.ROUGE, raisons_rouges, inactivite)

    raisons_orange: list[Raison] = []
    if nb_absences >= SEUIL_ABSENCES_ORANGE:
        raisons_orange.append(
            Raison(
                code="absences_moderees",
                libelle=f"{nb_absences} absences sur les 30 derniers jours "
                f"(seuil de vigilance : {SEUIL_ABSENCES_ORANGE})",
                niveau=Score.ORANGE,
            )
        )
    if inactivite >= SEUIL_INACTIVITE_ORANGE:
        raisons_orange.append(
            Raison(
                code="inactivite_moderee",
                libelle=f"Aucune connexion depuis {inactivite} jours "
                f"(seuil de vigilance : {SEUIL_INACTIVITE_ORANGE})",
                niveau=Score.ORANGE,
            )
        )
    if progression_modules < SEUIL_PROGRESSION_ORANGE:
        raisons_orange.append(
            Raison(
                code="progression_moderee",
                libelle=f"Progression de {progression_modules:.0f}% "
                f"(seuil de vigilance : {SEUIL_PROGRESSION_ORANGE}%)",
                niveau=Score.ORANGE,
            )
        )

    if raisons_orange:
        return ResultatScore(Score.ORANGE, raisons_orange, inactivite)

    return ResultatScore(
        Score.VERT,
        [
            Raison(
                code="aucun_signal_faible",
                libelle=f"Aucun signal d'alerte : {nb_absences} absence(s), "
                f"derniere connexion il y a {inactivite} jour(s), "
                f"progression de {progression_modules:.0f}%",
                niveau=Score.VERT,
            )
        ],
        inactivite,
    )
