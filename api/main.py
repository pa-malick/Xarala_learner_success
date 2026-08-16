"""API FastAPI de Learner Success : scoring de risque et suivi mentor."""

from __future__ import annotations

import os
from contextlib import asynccontextmanager
from typing import Annotated

from fastapi import Body, Depends, FastAPI, HTTPException, Path, Query, status
from fastapi.middleware.cors import CORSMiddleware

from api.schemas import (
    ActivitePostInterventionOut,
    ActiviteRecenteOut,
    ApprenantDetailOut,
    CohortesOut,
    InterventionIn,
    InterventionOut,
    ListeApprenantsCohorteOut,
    ListeApprenantsOut,
    ListeInterventionsOut,
    ListeMentorsOut,
    MentorOut,
    ReengagementOut,
    SituationTemporaireIn,
    SituationTemporaireOut,
    SuiviSituationsOut,
)
from model import reengagement as moteur_reengagement
from model.historique import (
    PERIODE_RECENTE_JOURS,
    HistoriqueRepository,
    resumer,
)
from model.mentors import MentorIntrouvable, MentorRepository
from model.repository import ApprenantRepository
from model.scoring import Score
from model.suivi import (
    AucuneSituationOuverte,
    SituationDejaOuverte,
    SituationTemporaire,
    SuiviRepository,
)

def _regenerer_datasets() -> None:
    """Regenere les datasets synthetiques a partir du jour courant.

    Les dates du dataset sont relatives au jour de generation : sans cela, une
    instance deployee vieillit et finit par afficher tout le monde en rouge pour
    inactivite. On regenere donc au demarrage, avec la meme graine, pour que la
    demonstration publique reste representative.
    """
    from data import generate_dataset, generate_historique
    from model import historique as historique_module
    from model import loader

    chemin_apprenants = loader.chemin_csv()
    chemin_historique = historique_module.chemin_csv()

    apprenants = generate_dataset.generer(seed=42)
    generate_dataset.ecrire_csv(apprenants, chemin_apprenants)
    generate_historique.ecrire_csv(
        generate_historique.generer(apprenants, seed=42), chemin_historique
    )

    loader.vider_cache()
    historique_module.vider_cache()


@asynccontextmanager
async def cycle_de_vie(app: FastAPI):
    if os.environ.get("LEARNER_SUCCESS_REGENERER_AU_DEMARRAGE") == "1":
        _regenerer_datasets()
    yield


app = FastAPI(
    lifespan=cycle_de_vie,
    title="Learner Success",
    description=(
        "Systeme de scoring de risque des apprenants base sur des regles "
        "explicites (assiduite, connexions, progression), complete du suivi "
        "mentor : interventions, situations temporaires et reengagement. "
        "Donnees lues depuis des CSV, suivi persiste en JSON, sans base de "
        "donnees."
    ),
    version="0.2.0",
)

# L'API est consommee par un front servi depuis une autre origine (poste de dev
# ou hebergement distinct) : sans CORS, le navigateur bloque tous les appels.
# Aucune donnee personnelle ni authentification par cookie n'est en jeu a ce
# stade, d'ou l'ouverture a toutes les origines.
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


def get_repository() -> ApprenantRepository:
    """Dependance injectable : surchargeable dans les tests."""
    return ApprenantRepository()


def get_historique() -> HistoriqueRepository:
    return HistoriqueRepository()


def get_suivi() -> SuiviRepository:
    return SuiviRepository()


def get_mentors() -> MentorRepository:
    return MentorRepository()


Repo = Annotated[ApprenantRepository, Depends(get_repository)]
Historique = Annotated[HistoriqueRepository, Depends(get_historique)]
Suivi = Annotated[SuiviRepository, Depends(get_suivi)]
Mentors = Annotated[MentorRepository, Depends(get_mentors)]

IdApprenant = Annotated[str, Path(examples=["APP001"])]

MentorId = Annotated[
    str,
    Query(
        min_length=2,
        max_length=60,
        description="Identifiant du mentor connecte, associe comme auteur.",
        examples=["papa.malick"],
    ),
]

MentorIdOptionnel = Annotated[
    str | None,
    Query(
        min_length=2,
        max_length=60,
        description=(
            "Identifiant du mentor connecte. Fourni, il restreint la reponse "
            "aux cohortes qui lui sont attribuees."
        ),
        examples=["papa.malick"],
    ),
]


def _cohortes_autorisees(
    mentors: MentorRepository, mentor_id: str | None
) -> list[str] | None:
    """Cohortes visibles par ce mentor, ou None si aucun mentor n'est identifie.

    None signifie "pas de restriction" : sans mentor connecte, l'API se
    comporte comme avant. C'est un choix MVP, pas une frontiere de securite
    (voir les limites connues du README).
    """
    if mentor_id is None:
        return None
    try:
        return mentors.cohortes(mentor_id)
    except MentorIntrouvable:
        raise HTTPException(status_code=404, detail=f"Mentor {mentor_id} introuvable")


def _verifier_acces_cohorte(
    mentors: MentorRepository, mentor_id: str | None, cohorte: str
) -> None:
    """Interrompt la requete si le mentor n'a pas cette cohorte en charge."""
    if mentor_id is None:
        return
    try:
        autorise = mentors.peut_acceder(mentor_id, cohorte)
    except MentorIntrouvable:
        raise HTTPException(status_code=404, detail=f"Mentor {mentor_id} introuvable")

    if not autorise:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=(
                f"La cohorte '{cohorte}' n'est pas attribuee au mentor {mentor_id}"
            ),
        )


def _apprenant_ou_404(repo: ApprenantRepository, apprenant_id: str) -> dict:
    """Recupere l'apprenant ou interrompt la requete : garde commune aux routes."""
    apprenant = repo.obtenir(apprenant_id)
    if apprenant is None:
        raise HTTPException(
            status_code=404, detail=f"Apprenant {apprenant_id} introuvable"
        )
    return apprenant


def _vers_situation_out(situation: SituationTemporaire) -> dict:
    return {
        "situation_id": situation.situation_id,
        "apprenant_id": situation.apprenant_id,
        "motif": situation.motif,
        "note": situation.note,
        "date_enregistrement": situation.date_enregistrement,
        "date_cloture": situation.date_cloture,
        "en_cours": situation.en_cours,
    }


@app.get("/", tags=["meta"], summary="Informations sur l'API")
def racine() -> dict:
    return {
        "service": "Learner Success",
        "version": app.version,
        "endpoints": [
            "/apprenants",
            "/apprenants/{apprenant_id}",
            "/apprenants/{apprenant_id}/activite-recente",
            "/apprenants/{apprenant_id}/interventions",
            "/apprenants/{apprenant_id}/situation-temporaire",
            "/apprenants/{apprenant_id}/reengagement",
            "/apprenants/{apprenant_id}/activite-post-intervention",
            "/cohortes",
            "/cohortes/{cohorte}/apprenants",
            "/mentors",
            "/docs",
        ],
    }


@app.get(
    "/apprenants",
    response_model=ListeApprenantsOut,
    tags=["apprenants"],
    summary="Liste tous les apprenants avec leur score",
)
def lister_apprenants(
    repo: Repo,
    mentors: Mentors,
    score: Annotated[
        Score | None, Query(description="Filtre optionnel sur le niveau de score")
    ] = None,
    mentor_id: MentorIdOptionnel = None,
) -> ListeApprenantsOut:
    apprenants = repo.lister(
        score=score, cohortes=_cohortes_autorisees(mentors, mentor_id)
    )
    return ListeApprenantsOut(
        total=len(apprenants),
        date_reference=repo.reference,
        repartition=repo.repartition(apprenants),
        apprenants=apprenants,
    )


@app.get(
    "/apprenants/{apprenant_id}",
    response_model=ApprenantDetailOut,
    tags=["apprenants"],
    summary="Detail d'un apprenant avec les raisons de son score",
)
def detail_apprenant(
    repo: Repo,
    apprenant_id: Annotated[str, Path(examples=["APP001"])],
) -> ApprenantDetailOut:
    apprenant = repo.obtenir(apprenant_id)
    if apprenant is None:
        raise HTTPException(status_code=404, detail=f"Apprenant {apprenant_id} introuvable")
    return ApprenantDetailOut(**apprenant)


@app.get(
    "/cohortes",
    response_model=CohortesOut,
    tags=["cohortes"],
    summary="Liste des cohortes disponibles",
)
def lister_cohortes(
    repo: Repo, mentors: Mentors, mentor_id: MentorIdOptionnel = None
) -> CohortesOut:
    """Cohortes du dataset, limitees a celles du mentor s'il est identifie."""
    cohortes = repo.cohortes(cohortes=_cohortes_autorisees(mentors, mentor_id))
    return CohortesOut(total=len(cohortes), cohortes=cohortes, mentor_id=mentor_id)


@app.get(
    "/mentors",
    response_model=ListeMentorsOut,
    tags=["cohortes"],
    summary="Mentors et cohortes qui leur sont attribuees",
)
def lister_mentors(mentors: Mentors) -> ListeMentorsOut:
    tous = mentors.lister()
    return ListeMentorsOut(
        total=len(tous), mentors=[MentorOut(**vars(m)) for m in tous]
    )


@app.get(
    "/cohortes/{cohorte}/apprenants",
    response_model=ListeApprenantsCohorteOut,
    tags=["cohortes"],
    summary="Apprenants d'une cohorte avec leur score",
)
def apprenants_par_cohorte(
    repo: Repo,
    mentors: Mentors,
    cohorte: Annotated[str, Path(examples=["Dev Web - Dakar 2025"])],
    score: Annotated[
        Score | None, Query(description="Filtre optionnel sur le niveau de score")
    ] = None,
    mentor_id: MentorIdOptionnel = None,
) -> ListeApprenantsCohorteOut:
    """Apprenants d'une cohorte.

    Un mentor identifie ne peut pas atteindre une cohorte qui ne lui est pas
    attribuee, meme en tapant l'URL directement : la verification est faite
    ici, avant toute lecture de donnees.
    """
    _verifier_acces_cohorte(mentors, mentor_id, cohorte)

    apprenants = repo.lister(score=score, cohorte=cohorte)
    if not apprenants and cohorte.casefold() not in {
        c.casefold() for c in repo.cohortes()
    }:
        raise HTTPException(status_code=404, detail=f"Cohorte '{cohorte}' introuvable")
    return ListeApprenantsCohorteOut(
        cohorte=cohorte,
        total=len(apprenants),
        date_reference=repo.reference,
        repartition=repo.repartition(apprenants),
        apprenants=apprenants,
    )


# --- Activite recente --------------------------------------------------------


@app.get(
    "/apprenants/{apprenant_id}/activite-recente",
    response_model=ActiviteRecenteOut,
    tags=["activite"],
    summary="Activite quotidienne recente d'un apprenant",
)
def activite_recente(
    repo: Repo,
    historique: Historique,
    apprenant_id: IdApprenant,
    jours: Annotated[
        int,
        Query(
            ge=1,
            le=PERIODE_RECENTE_JOURS,
            description="Profondeur de la periode observee, en jours",
        ),
    ] = PERIODE_RECENTE_JOURS,
) -> ActiviteRecenteOut:
    """Presence, connexions et progression jour par jour sur la periode."""
    apprenant = _apprenant_ou_404(repo, apprenant_id)
    debut, fin, journal = historique.activite_recente(apprenant_id, jours=jours)

    return ActiviteRecenteOut(
        apprenant_id=apprenant["apprenant_id"],
        nom=apprenant["nom"],
        periode_debut=debut,
        periode_fin=fin,
        historique_disponible=bool(journal),
        resume=resumer(journal),
        journal=journal,
    )


# --- Interventions -----------------------------------------------------------


@app.get(
    "/apprenants/{apprenant_id}/interventions",
    response_model=ListeInterventionsOut,
    tags=["suivi"],
    summary="Historique des interventions d'un apprenant",
)
def lister_interventions(
    repo: Repo, suivi: Suivi, apprenant_id: IdApprenant
) -> ListeInterventionsOut:
    apprenant = _apprenant_ou_404(repo, apprenant_id)
    interventions = suivi.interventions(apprenant_id)

    return ListeInterventionsOut(
        apprenant_id=apprenant["apprenant_id"],
        nom=apprenant["nom"],
        total=len(interventions),
        interventions=[InterventionOut(**vars(i)) for i in interventions],
    )


@app.post(
    "/apprenants/{apprenant_id}/interventions",
    response_model=InterventionOut,
    status_code=status.HTTP_201_CREATED,
    tags=["suivi"],
    summary="Enregistrer une intervention aupres d'un apprenant",
)
def enregistrer_intervention(
    repo: Repo,
    suivi: Suivi,
    apprenant_id: IdApprenant,
    mentor_id: MentorId,
    intervention: Annotated[InterventionIn, Body()],
) -> InterventionOut:
    """Enregistre une action de suivi.

    L'auteur n'est pas dans le corps de la requete : il vient du mentor
    identifie, et la date est horodatee au moment de l'enregistrement.
    """
    apprenant = _apprenant_ou_404(repo, apprenant_id)

    enregistree = suivi.enregistrer_intervention(
        apprenant_id=apprenant["apprenant_id"],
        type_action=intervention.type_action,
        auteur=mentor_id,
        note=intervention.note,
        cause=intervention.cause,
        date_intervention=intervention.date,
    )
    return InterventionOut(**vars(enregistree))


# --- Situations temporaires --------------------------------------------------


@app.get(
    "/apprenants/{apprenant_id}/situation-temporaire",
    response_model=SuiviSituationsOut,
    tags=["suivi"],
    summary="Situation temporaire en cours et historique",
)
def consulter_situation(
    repo: Repo, suivi: Suivi, apprenant_id: IdApprenant
) -> SuiviSituationsOut:
    apprenant = _apprenant_ou_404(repo, apprenant_id)
    en_cours = suivi.situation_en_cours(apprenant_id)

    return SuiviSituationsOut(
        apprenant_id=apprenant["apprenant_id"],
        nom=apprenant["nom"],
        situation_en_cours=(
            SituationTemporaireOut(**_vers_situation_out(en_cours))
            if en_cours
            else None
        ),
        historique=[
            SituationTemporaireOut(**_vers_situation_out(s))
            for s in suivi.situations(apprenant_id)
        ],
    )


@app.post(
    "/apprenants/{apprenant_id}/situation-temporaire",
    response_model=SituationTemporaireOut,
    status_code=status.HTTP_201_CREATED,
    tags=["suivi"],
    summary="Signaler une situation temporaire",
)
def ouvrir_situation(
    repo: Repo,
    suivi: Suivi,
    apprenant_id: IdApprenant,
    situation: Annotated[SituationTemporaireIn, Body()],
) -> SituationTemporaireOut:
    """Declare une contrainte passagere (deplacement, panne de machine, ...).

    Elle ne modifie pas le score de risque : elle l'explique.
    """
    apprenant = _apprenant_ou_404(repo, apprenant_id)

    try:
        ouverte = suivi.ouvrir_situation(
            apprenant_id=apprenant["apprenant_id"],
            motif=situation.motif,
            note=situation.note,
        )
    except SituationDejaOuverte:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                f"Une situation temporaire est deja en cours pour "
                f"{apprenant['apprenant_id']} : cloturez-la avant d'en ouvrir une autre."
            ),
        )

    return SituationTemporaireOut(**_vers_situation_out(ouverte))


@app.delete(
    "/apprenants/{apprenant_id}/situation-temporaire",
    response_model=SituationTemporaireOut,
    tags=["suivi"],
    summary="Cloturer la situation temporaire en cours",
)
def cloturer_situation(
    repo: Repo, suivi: Suivi, apprenant_id: IdApprenant
) -> SituationTemporaireOut:
    apprenant = _apprenant_ou_404(repo, apprenant_id)

    try:
        cloturee = suivi.cloturer_situation(apprenant["apprenant_id"])
    except AucuneSituationOuverte:
        raise HTTPException(
            status_code=404,
            detail=(
                f"Aucune situation temporaire en cours pour "
                f"{apprenant['apprenant_id']}"
            ),
        )

    return SituationTemporaireOut(**_vers_situation_out(cloturee))


# --- Reengagement ------------------------------------------------------------


@app.get(
    "/apprenants/{apprenant_id}/reengagement",
    response_model=ReengagementOut,
    tags=["reengagement"],
    summary="L'activite a-t-elle repris apres la derniere intervention ?",
)
def suivre_reengagement(
    repo: Repo, historique: Historique, suivi: Suivi, apprenant_id: IdApprenant
) -> ReengagementOut:
    """Compare l'activite avant et apres la derniere intervention."""
    apprenant = _apprenant_ou_404(repo, apprenant_id)
    derniere = suivi.derniere_intervention(apprenant_id)

    resultat = moteur_reengagement.evaluer(
        historique=historique,
        apprenant_id=apprenant_id,
        date_intervention=derniere.date.date() if derniere else None,
    )

    return ReengagementOut(
        apprenant_id=apprenant["apprenant_id"],
        nom=apprenant["nom"],
        etat=resultat.etat,
        libelle=resultat.libelle,
        date_intervention=resultat.date_intervention,
        jours_observes_avant=resultat.jours_observes_avant,
        jours_observes_apres=resultat.jours_observes_apres,
        signaux=[vars(s) for s in resultat.signaux],
        resume_avant=resultat.resume_avant,
        resume_apres=resultat.resume_apres,
    )


@app.get(
    "/apprenants/{apprenant_id}/activite-post-intervention",
    response_model=ActivitePostInterventionOut,
    tags=["reengagement"],
    summary="Activite observee depuis la derniere intervention",
)
def activite_post_intervention(
    repo: Repo, historique: Historique, suivi: Suivi, apprenant_id: IdApprenant
) -> ActivitePostInterventionOut:
    """Journal brut depuis la derniere intervention, sans interpretation."""
    apprenant = _apprenant_ou_404(repo, apprenant_id)
    derniere = suivi.derniere_intervention(apprenant_id)

    journal = (
        historique.activite_depuis(apprenant_id, derniere.date.date())
        if derniere
        else []
    )

    return ActivitePostInterventionOut(
        apprenant_id=apprenant["apprenant_id"],
        nom=apprenant["nom"],
        derniere_intervention=(
            InterventionOut(**vars(derniere)) if derniere else None
        ),
        periode_debut=journal[0]["date"] if journal else None,
        periode_fin=historique.reference,
        resume=resumer(journal),
        journal=journal,
    )
