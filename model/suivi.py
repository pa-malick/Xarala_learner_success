"""Suivi mentor : interventions et situations temporaires.

Ce sont les seules donnees *ecrites* par l'application (le reste est lu depuis
des CSV). Elles sont persistees en JSON, sans base de donnees, conformement au
cadrage MVP : un fichier par collection, ecrit de facon atomique.
"""

from __future__ import annotations

import json
import os
import threading
import uuid
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from enum import Enum
from pathlib import Path
from typing import Any

RACINE_PROJET = Path(__file__).resolve().parent.parent
CHEMIN_INTERVENTIONS_DEFAUT = RACINE_PROJET / "data" / "interventions.json"
CHEMIN_SITUATIONS_DEFAUT = RACINE_PROJET / "data" / "situations.json"

# Un seul verrou pour les deux fichiers : les ecritures sont rares et courtes,
# et cela evite tout entrelacement lecture/ecriture entre requetes.
_verrou = threading.Lock()


class TypeAction(str, Enum):
    """Types d'intervention retenus pour le MVP."""

    APPEL = "appel"
    ENTRETIEN = "entretien"
    AUTRE = "autre"


class Cause(str, Enum):
    """Causes de desengagement remontees du terrain.

    `AUTRE` est indispensable : le terrain fait toujours remonter des cas qui
    n'entrent dans aucune categorie, et les forcer fausserait l'analyse.
    """

    FINANCIERE = "financiere"
    TECHNIQUE = "technique"
    PERSONNELLE = "personnelle"
    FAMILIALE = "familiale"
    MOTIVATIONNELLE = "motivationnelle"
    AUTRE = "autre"


class SituationDejaOuverte(Exception):
    """Une situation temporaire est deja en cours pour cet apprenant."""


class AucuneSituationOuverte(Exception):
    """Aucune situation temporaire a cloturer pour cet apprenant."""


@dataclass(frozen=True)
class Intervention:
    """Trace d'une action menee par un mentor aupres d'un apprenant.

    `cause` et `note` sont le resultat de l'echange : l'un, l'autre, les deux
    ou aucun des deux. Un mentor qui n'a pas joint l'apprenant enregistre son
    appel sans pouvoir encore qualifier la cause.
    """

    intervention_id: str
    apprenant_id: str
    type_action: TypeAction
    date: datetime
    auteur: str
    note: str | None = None
    cause: Cause | None = None


@dataclass(frozen=True)
class SituationTemporaire:
    """Contrainte passagere connue (deplacement, panne de machine, ...).

    Elle n'annule pas le score de risque : elle l'explique. `date_cloture` a
    None tant que la situation est en cours.
    """

    situation_id: str
    apprenant_id: str
    motif: str
    date_enregistrement: datetime
    note: str | None = None
    date_cloture: datetime | None = None

    @property
    def en_cours(self) -> bool:
        return self.date_cloture is None


def _maintenant() -> datetime:
    return datetime.now(timezone.utc).replace(microsecond=0)


def _normaliser(valeur: datetime) -> datetime:
    """Ramene tout horodatage en UTC.

    Une date fournie sans fuseau est supposee UTC : sans cette normalisation,
    melanger dates naives et aware rend le tri chronologique impossible.
    """
    if valeur.tzinfo is None:
        return valeur.replace(tzinfo=timezone.utc)
    return valeur.astimezone(timezone.utc)


def _serialiser(valeur: Any) -> Any:
    if isinstance(valeur, datetime):
        return valeur.isoformat()
    if isinstance(valeur, Enum):
        return valeur.value
    return valeur


def _parser_datetime(valeur: str | None) -> datetime | None:
    return _normaliser(datetime.fromisoformat(valeur)) if valeur else None


class SuiviRepository:
    """Lecture / ecriture des interventions et des situations temporaires."""

    def __init__(
        self,
        chemin_interventions: Path | str | None = None,
        chemin_situations: Path | str | None = None,
    ) -> None:
        self._chemin_interventions = Path(
            chemin_interventions
            or os.environ.get("LEARNER_SUCCESS_INTERVENTIONS")
            or CHEMIN_INTERVENTIONS_DEFAUT
        )
        self._chemin_situations = Path(
            chemin_situations
            or os.environ.get("LEARNER_SUCCESS_SITUATIONS")
            or CHEMIN_SITUATIONS_DEFAUT
        )

    # --- persistance ---------------------------------------------------------

    @staticmethod
    def _lire(chemin: Path) -> list[dict[str, Any]]:
        """Retourne le contenu du fichier, ou une liste vide s'il n'existe pas."""
        if not chemin.exists():
            return []
        contenu = chemin.read_text(encoding="utf-8").strip()
        return json.loads(contenu) if contenu else []

    @staticmethod
    def _ecrire(chemin: Path, elements: list[dict[str, Any]]) -> None:
        """Ecriture atomique : on passe par un fichier temporaire puis on remplace.

        Sans cela, une interruption en cours d'ecriture laisserait un JSON
        tronque, donc un fichier de suivi illisible.
        """
        chemin.parent.mkdir(parents=True, exist_ok=True)
        temporaire = chemin.with_suffix(chemin.suffix + ".tmp")
        temporaire.write_text(
            json.dumps(elements, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        temporaire.replace(chemin)

    # --- interventions -------------------------------------------------------

    @staticmethod
    def _vers_intervention(brut: dict[str, Any]) -> Intervention:
        return Intervention(
            intervention_id=brut["intervention_id"],
            apprenant_id=brut["apprenant_id"],
            type_action=TypeAction(brut["type_action"]),
            date=_parser_datetime(brut["date"]),
            auteur=brut["auteur"],
            note=brut.get("note"),
            cause=Cause(brut["cause"]) if brut.get("cause") else None,
        )

    def interventions(self, apprenant_id: str) -> list[Intervention]:
        """Historique d'un apprenant, de la plus recente a la plus ancienne."""
        brutes = self._lire(self._chemin_interventions)
        interventions = [
            self._vers_intervention(b)
            for b in brutes
            if b["apprenant_id"].casefold() == apprenant_id.casefold()
        ]
        return sorted(interventions, key=lambda i: i.date, reverse=True)

    def derniere_intervention(self, apprenant_id: str) -> Intervention | None:
        interventions = self.interventions(apprenant_id)
        return interventions[0] if interventions else None

    def enregistrer_intervention(
        self,
        apprenant_id: str,
        type_action: TypeAction,
        auteur: str,
        note: str | None = None,
        cause: Cause | None = None,
        date_intervention: datetime | None = None,
    ) -> Intervention:
        """Enregistre une intervention.

        `auteur` et `date` ne sont jamais fournis par le corps de la requete :
        l'auteur vient du mentor identifie, la date est horodatee ici. Une date
        explicite reste acceptee pour reprendre l'historique tenu sur Excel.
        """
        intervention = Intervention(
            intervention_id=uuid.uuid4().hex[:12],
            apprenant_id=apprenant_id,
            type_action=type_action,
            date=_normaliser(date_intervention) if date_intervention else _maintenant(),
            auteur=auteur,
            note=note or None,
            cause=cause,
        )

        with _verrou:
            brutes = self._lire(self._chemin_interventions)
            brutes.append({k: _serialiser(v) for k, v in asdict(intervention).items()})
            self._ecrire(self._chemin_interventions, brutes)

        return intervention

    # --- situations temporaires ----------------------------------------------

    @staticmethod
    def _vers_situation(brut: dict[str, Any]) -> SituationTemporaire:
        return SituationTemporaire(
            situation_id=brut["situation_id"],
            apprenant_id=brut["apprenant_id"],
            motif=brut["motif"],
            date_enregistrement=_parser_datetime(brut["date_enregistrement"]),
            note=brut.get("note"),
            date_cloture=_parser_datetime(brut.get("date_cloture")),
        )

    def situations(self, apprenant_id: str) -> list[SituationTemporaire]:
        """Situations d'un apprenant, de la plus recente a la plus ancienne."""
        brutes = self._lire(self._chemin_situations)
        situations = [
            self._vers_situation(b)
            for b in brutes
            if b["apprenant_id"].casefold() == apprenant_id.casefold()
        ]
        return sorted(situations, key=lambda s: s.date_enregistrement, reverse=True)

    def situation_en_cours(self, apprenant_id: str) -> SituationTemporaire | None:
        return next(
            (s for s in self.situations(apprenant_id) if s.en_cours), None
        )

    def ouvrir_situation(
        self, apprenant_id: str, motif: str, note: str | None = None
    ) -> SituationTemporaire:
        """Declare une situation temporaire.

        Une seule peut etre en cours a la fois : deux pauses simultanees pour le
        meme apprenant n'auraient pas de sens et rendraient la cloture ambigue.
        """
        situation = SituationTemporaire(
            situation_id=uuid.uuid4().hex[:12],
            apprenant_id=apprenant_id,
            motif=motif,
            date_enregistrement=_maintenant(),
            note=note or None,
        )

        with _verrou:
            brutes = self._lire(self._chemin_situations)
            deja_ouverte = any(
                b["apprenant_id"].casefold() == apprenant_id.casefold()
                and not b.get("date_cloture")
                for b in brutes
            )
            if deja_ouverte:
                raise SituationDejaOuverte(apprenant_id)

            brutes.append({k: _serialiser(v) for k, v in asdict(situation).items()})
            self._ecrire(self._chemin_situations, brutes)

        return situation

    def cloturer_situation(self, apprenant_id: str) -> SituationTemporaire:
        """Cloture la situation en cours et retourne sa version cloturee."""
        with _verrou:
            brutes = self._lire(self._chemin_situations)
            cible = next(
                (
                    b
                    for b in brutes
                    if b["apprenant_id"].casefold() == apprenant_id.casefold()
                    and not b.get("date_cloture")
                ),
                None,
            )
            if cible is None:
                raise AucuneSituationOuverte(apprenant_id)

            cible["date_cloture"] = _serialiser(_maintenant())
            self._ecrire(self._chemin_situations, brutes)

        return self._vers_situation(cible)
