"""Alertes automatiques : signaler un apprenant des qu'il decroche.

Le scoring (`model/scoring.py`) dit *qui* est a risque a l'instant ou on le lui
demande. Il ne dit pas *quand* la situation a bascule, et il n'avertit personne :
tant que le tableau de bord n'est pas ouvert, un apprenant passe au rouge sans
que le mentor le sache.

Ce module comble ce manque. A chaque passage :

  1. il rejoue le scoring sur tous les apprenants,
  2. il compare le score du jour au dernier score observe,
  3. il ouvre une alerte quand la situation se degrade, l'aggrave quand elle
     empire, la cloture quand l'apprenant repasse au vert.

Trois regles, choisies pour qu'un mentor ne soit jamais noye :

  - **Une seule alerte ouverte par apprenant.** Un apprenant rouge depuis trois
    semaines ne genere pas vingt-et-une alertes : la meme reste ouverte.
  - **Pas de reouverture sans nouvelle degradation.** Une alerte traitee ne
    revient que si le score empire encore (orange -> rouge). Sinon le mentor
    verrait revenir chaque jour un cas dont il s'est deja occupe.
  - **Silence pendant une situation temporaire.** Un apprenant en pause connue
    (deplacement, panne de machine) ne declenche rien : le mentor sait deja, et
    l'alerte serait un faux positif.
  - **Le tout premier passage ne fait que prendre un repere.** Il memorise les
    scores et se tait. Sans cela, la mise en service signalerait d'un coup tous
    les apprenants deja a risque -- soit exactement la liste de priorite du
    tableau de bord, recopiee dans un encadre. L'interet des alertes est de
    montrer ce qui *change* ; elles ne peuvent le faire qu'a partir d'un point
    de comparaison. Un apprenant qui apparait *apres* ce premier passage, lui,
    est bien signale : c'est une information neuve pour le mentor.
"""

from __future__ import annotations

import os
import uuid
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from enum import Enum
from pathlib import Path
from typing import Any, Protocol

from model import fichiers_json
from model.scoring import Score

RACINE_PROJET = Path(__file__).resolve().parent.parent
CHEMIN_ALERTES_DEFAUT = RACINE_PROJET / "data" / "alertes.json"
CHEMIN_SCORES_DEFAUT = RACINE_PROJET / "data" / "scores_observes.json"

_verrou = fichiers_json.VERROU

# Gravite comparable des scores : c'est ce qui permet de dire qu'une situation
# se degrade plutot que de simplement changer.
GRAVITE = {Score.VERT: 0, Score.ORANGE: 1, Score.ROUGE: 2}


class AucuneAlerteOuverte(Exception):
    """Aggravation demandee pour un apprenant sans alerte ouverte."""


class MotifCloture(str, Enum):
    """Pourquoi une alerte a ete fermee."""

    INTERVENTION = "intervention"  # un mentor a agi et l'a enregistre
    RETOUR_AU_VERT = "retour_au_vert"  # l'apprenant est ressorti du rouge
    # Le mentor l'a marquee traitee sans rien enregistrer : signalement juge
    # sans objet, ou suivi mene hors de l'outil. A distinguer d'une
    # intervention, sinon l'historique compte des actions qui n'ont pas eu lieu.
    MANUELLE = "manuelle"


@dataclass(frozen=True)
class Alerte:
    """Signalement automatique d'un apprenant en difficulte.

    `raisons` fige les regles declenchees au moment du signalement : le mentor
    voit ce qui a alerte ce jour-la, meme si les indicateurs ont bouge depuis.
    """

    alerte_id: str
    apprenant_id: str
    nom: str
    cohorte: str
    score: Score
    score_precedent: Score | None
    declenchee_le: datetime
    raisons: list[dict[str, Any]] = field(default_factory=list)
    mise_a_jour_le: datetime | None = None
    cloturee_le: datetime | None = None
    motif_cloture: MotifCloture | None = None
    traitee_par: str | None = None

    @property
    def en_cours(self) -> bool:
        return self.cloturee_le is None


@dataclass
class RapportScan:
    """Ce qu'une passe de detection a change."""

    date_scan: datetime
    apprenants_examines: int = 0
    # Vrai quand la detection n'avait encore jamais tourne : elle a pris un
    # repere sans rien signaler. Le distinguer d'un scan ordinaire evite de
    # lire « 0 alerte » comme « tout va bien ».
    premier_passage: bool = False
    ouvertes: list[Alerte] = field(default_factory=list)
    aggravees: list[Alerte] = field(default_factory=list)
    cloturees: list[Alerte] = field(default_factory=list)


def maintenant() -> datetime:
    """Horodatage UTC a la seconde, partage par tout le module."""
    return datetime.now(UTC).replace(microsecond=0)


def _parser_datetime(valeur: str | None) -> datetime | None:
    if not valeur:
        return None
    horodatage = datetime.fromisoformat(valeur)
    if horodatage.tzinfo is None:
        return horodatage.replace(tzinfo=UTC)
    return horodatage.astimezone(UTC)


def est_une_degradation(precedent: Score | None, actuel: Score) -> bool:
    """True si `actuel` est plus grave que `precedent`.

    Un apprenant jamais observe (`precedent` a None) et deja a risque compte
    comme une degradation : un inscrit qui arrive en cours de route et decroche
    tout de suite doit remonter. Le tout premier passage de la detection est le
    seul cas ou cette regle ne s'applique pas -- voir `scanner`.
    """
    if actuel is Score.VERT:
        return False
    if precedent is None:
        return True
    return GRAVITE[actuel] > GRAVITE[precedent]


class DepotAlertes(Protocol):
    """Ce que le moteur attend de son stockage (JSON ou PostgreSQL)."""

    def scores_observes(self) -> dict[str, Score]: ...

    def enregistrer_scores(self, scores: dict[str, Score]) -> None: ...

    def ouverte(self, apprenant_id: str) -> Alerte | None: ...

    def obtenir(self, alerte_id: str) -> Alerte | None: ...

    def ouvrir(
        self, apprenant: dict[str, Any], score_precedent: Score | None = None
    ) -> Alerte: ...

    def aggraver(self, apprenant_id: str, apprenant: dict[str, Any]) -> Alerte: ...

    def cloturer(
        self, apprenant_id: str, motif: MotifCloture, par: str | None = None
    ) -> Alerte | None: ...

    def lister(
        self, cohortes: list[str] | None = None, ouvertes_seulement: bool = True
    ) -> list[Alerte]: ...


def scanner(repo: Any, depot: DepotAlertes, suivi: Any = None) -> RapportScan:
    """Rejoue le scoring sur tous les apprenants et met les alertes a jour.

    Le scan porte sur *tous* les apprenants, pas seulement ceux du mentor qui a
    declenche la lecture : une alerte doit exister meme si le mentor concerne ne
    s'est pas connecte. C'est le filtrage a la lecture qui rend a chacun ses
    cohortes.
    """
    precedents = depot.scores_observes()
    # Aucun score connu : la detection n'a jamais tourne sur ces donnees. On
    # prend un repere en silence plutot que de signaler d'un coup tout ce qui
    # est deja rouge -- ce qui ne serait qu'une copie de la liste de priorite.
    premier_passage = not precedents

    rapport = RapportScan(date_scan=maintenant(), premier_passage=premier_passage)
    observes: dict[str, Score] = {}

    for apprenant in repo.lister():
        apprenant_id = apprenant["apprenant_id"]
        actuel = Score(apprenant["score"])
        precedent = precedents.get(apprenant_id)
        alerte = depot.ouverte(apprenant_id)
        rapport.apprenants_examines += 1

        if premier_passage:
            observes[apprenant_id] = actuel
            continue

        if actuel is Score.VERT:
            observes[apprenant_id] = actuel
            if alerte is not None:
                cloturee = depot.cloturer(apprenant_id, MotifCloture.RETOUR_AU_VERT)
                if cloturee is not None:
                    rapport.cloturees.append(cloturee)
            continue

        if alerte is None:
            if est_une_degradation(precedent, actuel):
                if suivi is not None and suivi.situation_en_cours(apprenant_id):
                    # Pause connue : pas d'alerte, et pas de memorisation non
                    # plus. La degradation reste donc en attente et repart des
                    # la fin de la pause, au lieu d'etre perdue en silence.
                    continue
                rapport.ouvertes.append(depot.ouvrir(apprenant, precedent))
        elif GRAVITE[actuel] > GRAVITE[alerte.score]:
            # L'alerte existe deja mais la situation empire : on la remonte au
            # lieu d'en empiler une seconde sur le meme apprenant.
            rapport.aggravees.append(depot.aggraver(apprenant_id, apprenant))

        observes[apprenant_id] = actuel

    depot.enregistrer_scores(observes)
    return rapport


class AlerteRepository:
    """Alertes et derniers scores observes, persistes en JSON.

    Meme forme que `SuiviRepository` : un fichier par collection. Le depot
    PostgreSQL equivalent vit dans `db/repositories.py`.
    """

    def __init__(
        self,
        chemin_alertes: Path | str | None = None,
        chemin_scores: Path | str | None = None,
    ) -> None:
        self._chemin_alertes = Path(
            chemin_alertes
            or os.environ.get("LEARNER_SUCCESS_ALERTES")
            or CHEMIN_ALERTES_DEFAUT
        )
        self._chemin_scores = Path(
            chemin_scores
            or os.environ.get("LEARNER_SUCCESS_SCORES_OBSERVES")
            or CHEMIN_SCORES_DEFAUT
        )

    # --- derniers scores observes --------------------------------------------
    #
    # Sans cette memoire, impossible de distinguer « rouge depuis trois
    # semaines » de « rouge depuis ce matin » : le premier ne doit rien
    # declencher, le second si.

    def _scores_bruts(self) -> dict[str, Any]:
        brut = fichiers_json.lire(self._chemin_scores)
        # Ce fichier-la est un objet, pas une liste : on valide la forme plutot
        # que de faire confiance a un fichier ecrit a la main.
        return brut if isinstance(brut, dict) else {}

    def scores_observes(self) -> dict[str, Score]:
        return {
            apprenant_id: Score(valeur["score"])
            for apprenant_id, valeur in self._scores_bruts().items()
        }

    def enregistrer_scores(self, scores: dict[str, Score]) -> None:
        horodatage = fichiers_json.serialiser(maintenant())
        with _verrou:
            connus = self._scores_bruts()
            for apprenant_id, score in scores.items():
                connus[apprenant_id] = {
                    "score": Score(score).value,
                    "observe_le": horodatage,
                }
            fichiers_json.ecrire(self._chemin_scores, connus)

    # --- alertes -------------------------------------------------------------

    @staticmethod
    def _vers_alerte(brut: dict[str, Any]) -> Alerte:
        return Alerte(
            alerte_id=brut["alerte_id"],
            apprenant_id=brut["apprenant_id"],
            nom=brut["nom"],
            cohorte=brut["cohorte"],
            score=Score(brut["score"]),
            score_precedent=(
                Score(brut["score_precedent"]) if brut.get("score_precedent") else None
            ),
            declenchee_le=_parser_datetime(brut["declenchee_le"]),
            raisons=brut.get("raisons") or [],
            mise_a_jour_le=_parser_datetime(brut.get("mise_a_jour_le")),
            cloturee_le=_parser_datetime(brut.get("cloturee_le")),
            motif_cloture=(
                MotifCloture(brut["motif_cloture"])
                if brut.get("motif_cloture")
                else None
            ),
            traitee_par=brut.get("traitee_par"),
        )

    def _toutes(self) -> list[dict[str, Any]]:
        brut = fichiers_json.lire(self._chemin_alertes)
        return brut if isinstance(brut, list) else []

    @staticmethod
    def _ouverte_de(brutes: list[dict[str, Any]], apprenant_id: str):
        return next(
            (
                b
                for b in brutes
                if b["apprenant_id"].casefold() == apprenant_id.casefold()
                and not b.get("cloturee_le")
            ),
            None,
        )

    def lister(
        self,
        cohortes: list[str] | None = None,
        ouvertes_seulement: bool = True,
    ) -> list[Alerte]:
        """Alertes, des plus graves aux plus recentes.

        Le tri place le rouge avant l'orange : le mentor lit sa liste de haut en
        bas et traite le plus urgent en premier.
        """
        alertes = [self._vers_alerte(b) for b in self._toutes()]
        if ouvertes_seulement:
            alertes = [a for a in alertes if a.en_cours]
        if cohortes is not None:
            autorisees = {c.casefold() for c in cohortes}
            alertes = [a for a in alertes if a.cohorte.casefold() in autorisees]
        return sorted(
            alertes, key=lambda a: (GRAVITE[a.score], a.declenchee_le), reverse=True
        )

    def ouverte(self, apprenant_id: str) -> Alerte | None:
        brut = self._ouverte_de(self._toutes(), apprenant_id)
        return self._vers_alerte(brut) if brut else None

    def obtenir(self, alerte_id: str) -> Alerte | None:
        return next(
            (
                self._vers_alerte(b)
                for b in self._toutes()
                if b["alerte_id"] == alerte_id
            ),
            None,
        )

    def ouvrir(
        self, apprenant: dict[str, Any], score_precedent: Score | None = None
    ) -> Alerte:
        alerte = Alerte(
            alerte_id=uuid.uuid4().hex[:12],
            apprenant_id=apprenant["apprenant_id"],
            nom=apprenant["nom"],
            cohorte=apprenant["cohorte"],
            score=Score(apprenant["score"]),
            score_precedent=Score(score_precedent) if score_precedent else None,
            declenchee_le=maintenant(),
            raisons=list(apprenant.get("raisons") or []),
        )
        with _verrou:
            brutes = self._toutes()
            brutes.append(
                {k: fichiers_json.serialiser(v) for k, v in asdict(alerte).items()}
            )
            fichiers_json.ecrire(self._chemin_alertes, brutes)
        return alerte

    def aggraver(self, apprenant_id: str, apprenant: dict[str, Any]) -> Alerte:
        """Remonte le niveau d'une alerte deja ouverte (orange -> rouge)."""
        with _verrou:
            brutes = self._toutes()
            cible = self._ouverte_de(brutes, apprenant_id)
            if cible is None:
                raise AucuneAlerteOuverte(apprenant_id)
            cible["score_precedent"] = cible["score"]
            cible["score"] = Score(apprenant["score"]).value
            cible["raisons"] = list(apprenant.get("raisons") or [])
            cible["mise_a_jour_le"] = fichiers_json.serialiser(maintenant())
            fichiers_json.ecrire(self._chemin_alertes, brutes)
        return self._vers_alerte(cible)

    def cloturer(
        self,
        apprenant_id: str,
        motif: MotifCloture,
        par: str | None = None,
    ) -> Alerte | None:
        """Ferme l'alerte ouverte de cet apprenant, ou None s'il n'y en a pas.

        Retourner None plutot que lever : cloturer une alerte inexistante est le
        cas normal quand un mentor enregistre une intervention spontanee.
        """
        with _verrou:
            brutes = self._toutes()
            cible = self._ouverte_de(brutes, apprenant_id)
            if cible is None:
                return None
            cible["cloturee_le"] = fichiers_json.serialiser(maintenant())
            cible["motif_cloture"] = MotifCloture(motif).value
            cible["traitee_par"] = par
            fichiers_json.ecrire(self._chemin_alertes, brutes)
        return self._vers_alerte(cible)
