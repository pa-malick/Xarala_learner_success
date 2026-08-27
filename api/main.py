"""API FastAPI de Learner Success : scoring de risque et suivi mentor."""

from __future__ import annotations

import os
import warnings
from contextlib import asynccontextmanager
from typing import Annotated, Any

from fastapi import Body, Depends, FastAPI, HTTPException, Path, Query, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from api.schemas import (
    ActivitePostInterventionOut,
    ActiviteRecenteOut,
    ApprenantDetailOut,
    CohortesOut,
    ConnexionIn,
    InterventionIn,
    InterventionOut,
    JetonOut,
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
from db import connexion as base_de_donnees
from model import auth
from model import reengagement as moteur_reengagement
from model.historique import (
    PERIODE_RECENTE_JOURS,
    HistoriqueRepository,
    resumer,
)
from model.mentors import IdentifiantsInvalides, Mentor, MentorRepository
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


VARIABLE_REAMORCAGE = "LEARNER_SUCCESS_REAMORCER"


def _amorcer_base_si_vide() -> None:
    """Charge un dataset frais dans une base encore vide, une seule fois.

    Sur le plan gratuit de Render il n'y a pas de shell : sans cet amorcage au
    demarrage, la base creee par le blueprint reste vide, aucun mentor n'existe
    et personne ne peut se connecter. Une base deja peuplee n'est jamais
    touchee : les interventions saisies par les mentors survivent aux
    redemarrages, c'est precisement ce que la base apporte.

    Le dataset est genere dans un dossier temporaire, jamais par-dessus les CSV
    du depot. Deux raisons : demarrer l'API ne doit modifier aucun fichier
    versionne, et les dates doivent etre relatives au jour du chargement.
    Conditionner cette fraicheur a une variable d'environnement, comme c'etait
    le cas, laissait une faute de frappe dans le tableau de bord produire une
    base entierement rouge -- sans message, sans erreur, sans rien.
    """
    import tempfile

    # `Path` designe ici le parametre d'URL de FastAPI, importe plus haut :
    # le chemin de fichier voyage donc sous un autre nom.
    from pathlib import Path as Chemin

    from data import generate_dataset, generate_historique
    from db import importer

    if os.environ.get(VARIABLE_REAMORCAGE) == "1":
        # Echappatoire de deploiement : sans terminal sur le plan gratuit,
        # c'est le seul moyen de recharger une base partie avec de mauvaises
        # donnees. DESTRUCTIF -- efface aussi les interventions des mentors,
        # et se retire du tableau de bord juste apres usage.
        warnings.warn(
            f"{VARIABLE_REAMORCAGE}=1 : la base est videe puis rechargee. "
            "Retirez cette variable apres le redemarrage.",
            RuntimeWarning,
            stacklevel=2,
        )
        base_de_donnees.vider()
    elif not importer.base_vide():
        return

    with tempfile.TemporaryDirectory() as dossier:
        chemin_apprenants = Chemin(dossier) / "apprenants.csv"
        chemin_historique = Chemin(dossier) / "historique.csv"

        apprenants = generate_dataset.generer(seed=42)
        generate_dataset.ecrire_csv(apprenants, chemin_apprenants)
        generate_historique.ecrire_csv(
            generate_historique.generer(apprenants, seed=42), chemin_historique
        )

        importer.importer_tout(
            chemin_apprenants=chemin_apprenants,
            chemin_historique=chemin_historique,
        )


@asynccontextmanager
async def cycle_de_vie(app: FastAPI):
    if base_de_donnees.est_configuree():
        # Le schema est idempotent : l'appliquer au demarrage evite une etape
        # de migration manuelle a chaque deploiement.
        base_de_donnees.creer_schema()
        _amorcer_base_si_vide()
    elif os.environ.get("LEARNER_SUCCESS_REGENERER_AU_DEMARRAGE") == "1":
        # Sans base, les dates du dataset vieillissent et tout le monde finit
        # en rouge : on regenere. En base, les donnees sont reelles.
        _regenerer_datasets()
    if not auth.secret_configure():
        # Sans secret propre, quiconque connait le depot peut forger un
        # jeton valide. Acceptable en local, jamais en ligne.
        warnings.warn(
            f"{auth.VARIABLE_SECRET} n'est pas defini : les jetons sont signes "
            "avec le secret de developpement.",
            RuntimeWarning,
            stacklevel=2,
        )
    elif (faiblesse := auth.faiblesse_du_secret()) is not None:
        # Un secret present mais devinable est plus dangereux qu'un secret
        # absent : rien dans les logs ne le trahit, l'API signe et verifie
        # normalement. On le dit donc a voix haute au demarrage.
        warnings.warn(
            f"{auth.VARIABLE_SECRET} est defini mais {faiblesse}. "
            "Les jetons peuvent etre forges : remplacez-le par une valeur "
            "tiree au hasard, par exemple `python -c \"import secrets; "
            "print(secrets.token_urlsafe(48))\"`.",
            RuntimeWarning,
            stacklevel=2,
        )
    yield


app = FastAPI(
    lifespan=cycle_de_vie,
    title="Learner Success",
    description=(
        "Systeme de scoring de risque des apprenants base sur des regles "
        "explicites (assiduite, connexions, progression), complete du suivi "
        "mentor : interventions, situations temporaires et reengagement. "
        "Toutes les routes de donnees exigent un jeton obtenu via "
        "POST /auth/login : le mentor connecte ne voit que ses cohortes."
    ),
    version="0.2.0",
)

# L'API est consommee par un front servi depuis une autre origine (poste de dev
# ou hebergement distinct) : sans CORS, le navigateur bloque tous les appels.
# L'authentification passe par un en-tete Authorization, pas par un cookie :
# `allow_credentials=False` suffit, et le navigateur n'ajoute donc de lui-meme
# aucune identite aux appels vers cette origine.
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


# Un seul aiguillage pour les quatre depots : `DATABASE_URL` presente, on lit
# PostgreSQL ; absente, on lit les CSV et les JSON comme avant. Le repli n'est
# pas un reliquat -- sur le plan gratuit de Render une base expire au bout de
# 30 jours, et une demonstration ne doit pas dependre de cela.
#
# Les deux familles de depots exposent les memes methodes : l'API ne sait pas
# laquelle elle utilise, et le moteur de scoring non plus.


def _en_base() -> bool:
    return base_de_donnees.est_configuree()


def get_repository():
    """Dependance injectable : surchargeable dans les tests."""
    if _en_base():
        from db.repositories import ApprenantRepositoryPG

        return ApprenantRepositoryPG()
    return ApprenantRepository()


def get_historique():
    if _en_base():
        from db.repositories import HistoriqueRepositoryPG

        return HistoriqueRepositoryPG()
    return HistoriqueRepository()


def get_suivi():
    if _en_base():
        from db.repositories import SuiviRepositoryPG

        return SuiviRepositoryPG()
    return SuiviRepository()


def get_mentors():
    if _en_base():
        from db.repositories import MentorRepositoryPG

        return MentorRepositoryPG()
    return MentorRepository()


schema_jeton = HTTPBearer(
    description="Jeton obtenu via POST /auth/login, en-tete `Authorization: Bearer ...`"
)


def mentor_connecte(
    mentors: Annotated[Any, Depends(get_mentors)],
    identifiants: Annotated[HTTPAuthorizationCredentials, Depends(schema_jeton)],
) -> Mentor:
    """Mentor porte par le jeton. C'est la seule source d'identite de l'API.

    Aucune route ne lit plus l'identifiant du mentor dans l'URL : il ne peut
    venir que d'un jeton signe, donc infalsifiable sans le secret.
    """
    try:
        mentor_id = auth.lire_jeton(identifiants.credentials)
    except auth.JetonInvalide as erreur:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=str(erreur),
            headers={"WWW-Authenticate": "Bearer"},
        )

    mentor = mentors.obtenir(mentor_id)
    if mentor is None:
        # Jeton bien signe, mais mentor retire du referentiel depuis son emission.
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=f"Mentor {mentor_id} introuvable",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return mentor


Repo = Annotated[Any, Depends(get_repository)]
Historique = Annotated[Any, Depends(get_historique)]
Suivi = Annotated[Any, Depends(get_suivi)]
Mentors = Annotated[Any, Depends(get_mentors)]
Connecte = Annotated[Mentor, Depends(mentor_connecte)]

IdApprenant = Annotated[str, Path(examples=["APP001"])]

def _verifier_acces_cohorte(mentor: Mentor, cohorte: str) -> None:
    """Interrompt la requete si le mentor n'a pas cette cohorte en charge."""
    if cohorte.casefold() not in {c.casefold() for c in mentor.cohortes}:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=(
                f"La cohorte '{cohorte}' n'est pas attribuee au mentor "
                f"{mentor.mentor_id}"
            ),
        )


def _apprenant_autorise(repo: Any, mentor: Mentor, apprenant_id: str) -> dict:
    """Apprenant demande, a condition qu'il soit dans une cohorte du mentor.

    Garde commune a toutes les routes d'un apprenant : le controle porte sur la
    fiche elle-meme, pas seulement sur la liste. Un mentor qui tape une URL au
    hasard tombe donc sur un 403, meme s'il connait l'identifiant.
    """
    apprenant = repo.obtenir(apprenant_id)
    if apprenant is None:
        raise HTTPException(
            status_code=404, detail=f"Apprenant {apprenant_id} introuvable"
        )
    _verifier_acces_cohorte(mentor, apprenant["cohorte"])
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


@app.post(
    "/auth/login",
    response_model=JetonOut,
    tags=["authentification"],
    summary="Ouvrir une session mentor",
)
def connexion(mentors: Mentors, identifiants: Annotated[ConnexionIn, Body()]) -> JetonOut:
    """Echange un couple identifiant / mot de passe contre un jeton signe.

    Le meme 401 repond a un identifiant inconnu et a un mot de passe faux :
    l'appelant n'apprend pas si le compte existe.
    """
    try:
        mentor = mentors.authentifier(
            identifiants.mentor_id, identifiants.mot_de_passe
        )
    except IdentifiantsInvalides:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Identifiant ou mot de passe incorrect",
            headers={"WWW-Authenticate": "Bearer"},
        )

    return JetonOut(
        access_token=auth.creer_jeton(mentor.mentor_id),
        expires_in=auth.duree_en_secondes(),
        mentor=MentorOut(
            mentor_id=mentor.mentor_id, nom=mentor.nom, cohortes=mentor.cohortes
        ),
    )


@app.get(
    "/auth/moi",
    response_model=MentorOut,
    tags=["authentification"],
    summary="Mentor associe au jeton fourni",
)
def mentor_courant(mentor: Connecte) -> MentorOut:
    """Permet au front de verifier qu'un jeton stocke est toujours valide."""
    return MentorOut(
        mentor_id=mentor.mentor_id, nom=mentor.nom, cohortes=mentor.cohortes
    )


@app.get("/", tags=["meta"], summary="Informations sur l'API")
def racine() -> dict:
    return {
        "service": "Learner Success",
        "version": app.version,
        "endpoints": [
            "/auth/login",
            "/auth/moi",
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
    mentor: Connecte,
    score: Annotated[
        Score | None, Query(description="Filtre optionnel sur le niveau de score")
    ] = None,
) -> ListeApprenantsOut:
    """Apprenants des cohortes du mentor connecte, et d'elles seules."""
    apprenants = repo.lister(score=score, cohortes=mentor.cohortes)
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
    mentor: Connecte,
    apprenant_id: Annotated[str, Path(examples=["APP001"])],
) -> ApprenantDetailOut:
    return ApprenantDetailOut(**_apprenant_autorise(repo, mentor, apprenant_id))


@app.get(
    "/cohortes",
    response_model=CohortesOut,
    tags=["cohortes"],
    summary="Liste des cohortes disponibles",
)
def lister_cohortes(repo: Repo, mentor: Connecte) -> CohortesOut:
    """Cohortes du dataset attribuees au mentor connecte."""
    cohortes = repo.cohortes(cohortes=mentor.cohortes)
    return CohortesOut(
        total=len(cohortes), cohortes=cohortes, mentor_id=mentor.mentor_id
    )


@app.get(
    "/mentors",
    response_model=ListeMentorsOut,
    tags=["cohortes"],
    summary="Mentors et cohortes qui leur sont attribuees",
)
def lister_mentors(mentors: Mentors, mentor: Connecte) -> ListeMentorsOut:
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
    mentor: Connecte,
    cohorte: Annotated[str, Path(examples=["Dev Web - Dakar 2025"])],
    score: Annotated[
        Score | None, Query(description="Filtre optionnel sur le niveau de score")
    ] = None,
) -> ListeApprenantsCohorteOut:
    """Apprenants d'une cohorte.

    Le mentor connecte ne peut pas atteindre une cohorte qui ne lui est pas
    attribuee, meme en tapant l'URL directement : la verification est faite
    ici, avant toute lecture de donnees.
    """
    _verifier_acces_cohorte(mentor, cohorte)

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
    mentor: Connecte,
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
    apprenant = _apprenant_autorise(repo, mentor, apprenant_id)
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
    repo: Repo, suivi: Suivi, mentor: Connecte, apprenant_id: IdApprenant
) -> ListeInterventionsOut:
    apprenant = _apprenant_autorise(repo, mentor, apprenant_id)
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
    mentor: Connecte,
    apprenant_id: IdApprenant,
    intervention: Annotated[InterventionIn, Body()],
) -> InterventionOut:
    """Enregistre une action de suivi.

    L'auteur n'est ni dans le corps ni dans l'URL : il vient du jeton, donc
    personne ne peut signer une intervention au nom d'un autre mentor. La date
    est horodatee au moment de l'enregistrement.
    """
    apprenant = _apprenant_autorise(repo, mentor, apprenant_id)

    enregistree = suivi.enregistrer_intervention(
        apprenant_id=apprenant["apprenant_id"],
        type_action=intervention.type_action,
        auteur=mentor.mentor_id,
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
    repo: Repo, suivi: Suivi, mentor: Connecte, apprenant_id: IdApprenant
) -> SuiviSituationsOut:
    apprenant = _apprenant_autorise(repo, mentor, apprenant_id)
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
    mentor: Connecte,
    apprenant_id: IdApprenant,
    situation: Annotated[SituationTemporaireIn, Body()],
) -> SituationTemporaireOut:
    """Declare une contrainte passagere (deplacement, panne de machine, ...).

    Elle ne modifie pas le score de risque : elle l'explique.
    """
    apprenant = _apprenant_autorise(repo, mentor, apprenant_id)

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
    repo: Repo, suivi: Suivi, mentor: Connecte, apprenant_id: IdApprenant
) -> SituationTemporaireOut:
    apprenant = _apprenant_autorise(repo, mentor, apprenant_id)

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
    repo: Repo,
    historique: Historique,
    suivi: Suivi,
    mentor: Connecte,
    apprenant_id: IdApprenant,
) -> ReengagementOut:
    """Compare l'activite avant et apres la derniere intervention."""
    apprenant = _apprenant_autorise(repo, mentor, apprenant_id)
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
    repo: Repo,
    historique: Historique,
    suivi: Suivi,
    mentor: Connecte,
    apprenant_id: IdApprenant,
) -> ActivitePostInterventionOut:
    """Journal brut depuis la derniere intervention, sans interpretation."""
    apprenant = _apprenant_autorise(repo, mentor, apprenant_id)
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
