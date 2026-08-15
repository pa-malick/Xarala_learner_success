"""Suivi du reengagement : l'intervention du mentor a-t-elle porte ses fruits ?

La regle est volontairement simple et lisible : on compare l'activite observee
*apres* la derniere intervention a celle de la meme duree *avant* elle. Si au
moins un des trois signaux (presence, connexions, progression) s'ameliore, on
considere qu'une reprise est amorcee.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from enum import Enum
from typing import Any

from model.historique import HistoriqueRepository, resumer

# En deca de ce nombre de jours observes apres l'intervention, on ne conclut
# pas : une seule journee ne dit rien d'une reprise durable.
JOURS_MINIMUM_APRES = 2


class EtatReengagement(str, Enum):
    """Etat de suivi du reengagement d'un apprenant."""

    AUCUNE_INTERVENTION = "aucune_intervention"
    DONNEES_INSUFFISANTES = "donnees_insuffisantes"
    REPRISE_DETECTEE = "reprise_detectee"
    PAS_ENCORE_DE_REPRISE = "pas_encore_de_reprise"


LIBELLES = {
    EtatReengagement.AUCUNE_INTERVENTION: (
        "Aucune intervention enregistree : il n'y a rien a comparer pour l'instant."
    ),
    EtatReengagement.DONNEES_INSUFFISANTES: (
        "Pas encore assez de donnees depuis l'intervention pour conclure."
    ),
    EtatReengagement.REPRISE_DETECTEE: "Reprise detectee",
    EtatReengagement.PAS_ENCORE_DE_REPRISE: "Pas encore de reprise",
}


@dataclass(frozen=True)
class Signal:
    """Un indicateur compare de part et d'autre de l'intervention."""

    code: str
    libelle: str
    avant: float
    apres: float
    en_hausse: bool


@dataclass(frozen=True)
class ResultatReengagement:
    etat: EtatReengagement
    libelle: str
    date_intervention: date | None
    jours_observes_avant: int
    jours_observes_apres: int
    signaux: list[Signal]
    resume_avant: dict[str, Any] | None
    resume_apres: dict[str, Any] | None


def _comparer(resume_avant: dict[str, Any], resume_apres: dict[str, Any]) -> list[Signal]:
    """Construit les trois signaux de reprise a partir des deux resumes."""
    definitions = [
        ("presence", "Taux de presence", "taux_presence"),
        ("connexions", "Connexions par jour", "moyenne_connexions_par_jour"),
        ("progression", "Progression gagnee", "progression_gagnee"),
    ]

    signaux = []
    for code, libelle, cle in definitions:
        avant = float(resume_avant[cle])
        apres = float(resume_apres[cle])
        signaux.append(
            Signal(
                code=code,
                libelle=libelle,
                avant=avant,
                apres=apres,
                en_hausse=apres > avant,
            )
        )
    return signaux


def evaluer(
    historique: HistoriqueRepository,
    apprenant_id: str,
    date_intervention: date | None,
) -> ResultatReengagement:
    """Compare l'activite avant / apres l'intervention et qualifie la reprise."""
    if date_intervention is None:
        return ResultatReengagement(
            etat=EtatReengagement.AUCUNE_INTERVENTION,
            libelle=LIBELLES[EtatReengagement.AUCUNE_INTERVENTION],
            date_intervention=None,
            jours_observes_avant=0,
            jours_observes_apres=0,
            signaux=[],
            resume_avant=None,
            resume_apres=None,
        )

    apres = historique.activite_depuis(apprenant_id, date_intervention)
    # Fenetre symetrique : on compare des durees comparables.
    avant = historique.activite_avant(
        apprenant_id, date_intervention, jours=max(len(apres), 1)
    )

    resume_apres = resumer(apres)
    resume_avant = resumer(avant)

    if (
        resume_apres is None
        or resume_avant is None
        or len(apres) < JOURS_MINIMUM_APRES
    ):
        return ResultatReengagement(
            etat=EtatReengagement.DONNEES_INSUFFISANTES,
            libelle=LIBELLES[EtatReengagement.DONNEES_INSUFFISANTES],
            date_intervention=date_intervention,
            jours_observes_avant=len(avant),
            jours_observes_apres=len(apres),
            signaux=[],
            resume_avant=resume_avant,
            resume_apres=resume_apres,
        )

    signaux = _comparer(resume_avant, resume_apres)
    etat = (
        EtatReengagement.REPRISE_DETECTEE
        if any(signal.en_hausse for signal in signaux)
        else EtatReengagement.PAS_ENCORE_DE_REPRISE
    )

    return ResultatReengagement(
        etat=etat,
        libelle=LIBELLES[etat],
        date_intervention=date_intervention,
        jours_observes_avant=len(avant),
        jours_observes_apres=len(apres),
        signaux=signaux,
        resume_avant=resume_avant,
        resume_apres=resume_apres,
    )
