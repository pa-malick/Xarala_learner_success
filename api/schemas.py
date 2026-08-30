"""Schemas Pydantic des reponses de l'API."""

from __future__ import annotations

from datetime import date, datetime

from pydantic import BaseModel, Field

from model.alertes import MotifCloture
from model.reengagement import EtatReengagement
from model.scoring import Score
from model.suivi import Cause, TypeAction


class RaisonOut(BaseModel):
    code: str = Field(examples=["inactivite_prolongee"])
    libelle: str = Field(examples=["Aucune connexion depuis 9 jours (seuil critique : 7)"])
    niveau: Score


class ApprenantOut(BaseModel):
    apprenant_id: str = Field(examples=["APP001"])
    nom: str
    cohorte: str
    nb_absences: int
    nb_connexions: int
    progression_modules: float
    projets_livres: int
    derniere_connexion: date
    jours_depuis_connexion: int
    score: Score


class ApprenantDetailOut(ApprenantOut):
    raisons: list[RaisonOut]


class ListeApprenantsOut(BaseModel):
    total: int
    date_reference: date
    repartition: dict[str, int] = Field(
        description="Nombre d'apprenants par score",
        examples=[{"rouge": 12, "orange": 18, "vert": 20}],
    )
    apprenants: list[ApprenantOut]


class ListeApprenantsCohorteOut(ListeApprenantsOut):
    cohorte: str


class CohortesOut(BaseModel):
    total: int
    cohortes: list[str]
    mentor_id: str | None = Field(
        default=None,
        description="Renseigne quand la liste est restreinte a un mentor",
    )


class ConnexionIn(BaseModel):
    """Identifiants saisis par le mentor sur l'ecran de connexion."""

    mentor_id: str = Field(min_length=2, max_length=60, examples=["papa.malick"])
    mot_de_passe: str = Field(min_length=1, max_length=200, examples=["xarala2026"])


class MentorOut(BaseModel):
    mentor_id: str = Field(examples=["papa.malick"])
    nom: str
    cohortes: list[str]


class ListeMentorsOut(BaseModel):
    total: int
    mentors: list[MentorOut]


class JetonOut(BaseModel):
    """Reponse de /auth/login : le jeton et le mentor qu'il represente."""

    access_token: str = Field(description="Jeton signe a placer dans l'en-tete Authorization")
    token_type: str = Field(default="bearer", examples=["bearer"])
    expires_in: int = Field(description="Duree de validite du jeton, en secondes")
    mentor: MentorOut


# --- Activite quotidienne ----------------------------------------------------


class JourneeOut(BaseModel):
    date: date
    present: bool = Field(description="Presence en cours ce jour-la")
    connexions: int = Field(description="Connexions a la plateforme ce jour-la")
    progression: float = Field(description="Progression cumulee en %, 0-100")


class ResumeActiviteOut(BaseModel):
    jours_observes: int
    jours_presents: int
    jours_absents: int
    taux_presence: float = Field(description="Part des jours de presence, en %")
    total_connexions: int
    moyenne_connexions_par_jour: float
    jours_avec_connexion: int
    progression_debut: float
    progression_fin: float
    progression_gagnee: float


class ActiviteRecenteOut(BaseModel):
    apprenant_id: str
    nom: str
    periode_debut: date
    periode_fin: date
    historique_disponible: bool = Field(
        description="False si aucune donnee d'activite n'existe sur la periode"
    )
    resume: ResumeActiviteOut | None
    journal: list[JourneeOut]


# --- Interventions -----------------------------------------------------------


class InterventionIn(BaseModel):
    """Corps d'une intervention : ni l'auteur ni la date ne s'y trouvent."""

    type_action: TypeAction = Field(examples=["appel"])
    cause: Cause | None = Field(
        default=None,
        description=(
            "Cause identifiee pendant l'echange. Facultative : une cause, une "
            "note, les deux ou aucune des deux."
        ),
        examples=["technique"],
    )
    note: str | None = Field(
        default=None,
        max_length=500,
        description="Note courte de suivi",
        examples=["Injoignable, message laisse a sa soeur."],
    )
    date: datetime | None = Field(
        default=None,
        description=(
            "Laisser vide : horodate automatiquement. A ne renseigner que pour "
            "reprendre un suivi anterieur tenu hors de l'outil."
        ),
    )


class InterventionOut(BaseModel):
    intervention_id: str
    apprenant_id: str
    type_action: TypeAction
    date: datetime
    auteur: str = Field(description="Mentor identifie au moment de l'enregistrement")
    note: str | None
    cause: Cause | None


class ListeInterventionsOut(BaseModel):
    apprenant_id: str
    nom: str
    total: int
    interventions: list[InterventionOut]


# --- Situations temporaires --------------------------------------------------


class SituationTemporaireIn(BaseModel):
    motif: str = Field(
        min_length=2, max_length=120, examples=["Deplacement temporaire"]
    )
    note: str | None = Field(default=None, max_length=500)


class SituationTemporaireOut(BaseModel):
    situation_id: str
    apprenant_id: str
    motif: str
    note: str | None
    date_enregistrement: datetime
    date_cloture: datetime | None
    en_cours: bool


class SuiviSituationsOut(BaseModel):
    apprenant_id: str
    nom: str
    situation_en_cours: SituationTemporaireOut | None
    historique: list[SituationTemporaireOut]


# --- Reengagement ------------------------------------------------------------


class SignalReengagementOut(BaseModel):
    code: str = Field(examples=["connexions"])
    libelle: str = Field(examples=["Connexions par jour"])
    avant: float
    apres: float
    en_hausse: bool


class ReengagementOut(BaseModel):
    apprenant_id: str
    nom: str
    etat: EtatReengagement
    libelle: str = Field(description="Etat en langage clair, affichable tel quel")
    date_intervention: date | None
    jours_observes_avant: int
    jours_observes_apres: int
    signaux: list[SignalReengagementOut]
    resume_avant: ResumeActiviteOut | None
    resume_apres: ResumeActiviteOut | None


class ActivitePostInterventionOut(BaseModel):
    apprenant_id: str
    nom: str
    derniere_intervention: InterventionOut | None
    periode_debut: date | None
    periode_fin: date
    resume: ResumeActiviteOut | None
    journal: list[JourneeOut]


# --- Alertes automatiques ----------------------------------------------------


class AlerteOut(BaseModel):
    alerte_id: str = Field(examples=["3f1c9a2b7d40"])
    apprenant_id: str = Field(examples=["APP001"])
    nom: str
    cohorte: str
    score: Score = Field(description="Niveau au moment du signalement")
    score_precedent: Score | None = Field(
        default=None,
        description="Niveau observe au scan precedent. Absent a la premiere detection.",
    )
    declenchee_le: datetime
    raisons: list[RaisonOut] = Field(
        description="Regles declenchees au moment du signalement, figees telles quelles"
    )
    mise_a_jour_le: datetime | None = Field(
        default=None, description="Renseigne quand l'alerte a ete aggravee"
    )
    cloturee_le: datetime | None = None
    motif_cloture: MotifCloture | None = None
    traitee_par: str | None = Field(
        default=None, description="Mentor ayant traite l'alerte"
    )
    en_cours: bool


class ListeAlertesOut(BaseModel):
    total: int
    ouvertes: int = Field(description="Alertes encore a traiter, pour le badge du front")
    rouges: int = Field(description="Parmi les ouvertes, celles de niveau rouge")
    alertes: list[AlerteOut]


class MessageOut(BaseModel):
    """Un mail redige, pret a etre expedie par l'appelant."""

    destinataire: str = Field(examples=["fatou.sarr@xarala.sn"])
    mentor_id: str = Field(examples=["fatou.sarr"])
    sujet: str = Field(examples=["2 apprenants signales - dont 1 en risque eleve"])
    texte: str


class NotificationsOut(BaseModel):
    """Ce que la passe a envoye aux mentors, et sinon pourquoi."""

    envoyes: int
    echecs: int
    raison: str | None = Field(
        default=None,
        description=(
            "Renseigne quand rien n'est parti : aucun transport configure, "
            "premier passage, aucun mentor concerne, ou erreur d'envoi."
        ),
    )
    a_envoyer: list[MessageOut] = Field(
        default_factory=list,
        description=(
            "Mails rediges que l'API n'a pas expedies, faute de transport "
            "configure. Un automate (Make, n8n) peut les envoyer avec sa "
            "propre connexion. Vide des que l'API envoie elle-meme."
        ),
    )


class RapportScanOut(BaseModel):
    """Ce qu'une passe de detection a change. Retour de POST /alertes/scan."""

    date_scan: datetime
    apprenants_examines: int
    premier_passage: bool = Field(
        description=(
            "Vrai quand la detection tournait pour la premiere fois : elle a "
            "memorise les scores sans rien signaler, faute de point de "
            "comparaison. Les passages suivants signalent les changements."
        )
    )
    nouvelles: int
    aggravees: int
    cloturees: int
    alertes: list[AlerteOut] = Field(
        description="Alertes ouvertes ou aggravees par cette passe"
    )
    notifications: NotificationsOut
