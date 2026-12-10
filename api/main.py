"""API FastAPI de Learner Success : scoring de risque et suivi mentor."""

from __future__ import annotations

import os
import secrets
import threading
import warnings
from contextlib import asynccontextmanager
from datetime import date, timedelta
from typing import Annotated, Any

from fastapi import (
    Body,
    Depends,
    FastAPI,
    Header,
    HTTPException,
    Path,
    Query,
    status,
)
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from api.schemas import (
    ActivitePostInterventionOut,
    ActiviteRecenteOut,
    AlerteOut,
    ApprenantDetailOut,
    CohortesOut,
    ConnexionIn,
    InterventionIn,
    InterventionOut,
    JetonOut,
    ListeAlertesOut,
    ListeApprenantsCohorteOut,
    ListeApprenantsOut,
    ListeInterventionsOut,
    ListeMentorsOut,
    MentorOut,
    MessageOut,
    NotificationsOut,
    RapportScanOut,
    ReengagementOut,
    SituationTemporaireIn,
    SituationTemporaireOut,
    SuiviSituationsOut,
)
from db import connexion as base_de_donnees
from model import alertes as moteur_alertes
from model import auth, notifications
from model import reengagement as moteur_reengagement
from model.alertes import Alerte, AlerteRepository, MotifCloture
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

    _charger_dataset_du_jour()
    if _mode_demo():
        _prendre_repere_demo()


def _charger_dataset_du_jour() -> None:
    """Genere un dataset date du jour et le charge dans la base."""
    import tempfile

    # `Path` designe ici le parametre d'URL de FastAPI, importe plus haut :
    # le chemin de fichier voyage donc sous un autre nom.
    from pathlib import Path as Chemin

    from data import generate_dataset, generate_historique
    from db import importer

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


# --- Mode demo ---------------------------------------------------------------
#
# Une demonstration publique doit montrer la meme chose dans trois mois
# qu'aujourd'hui. Or un dataset synthetique vieillit : sans nouvelle activite,
# tout le monde passe au rouge pour inactivite en une semaine. En mode demo, la
# base est donc rechargee avec un dataset du jour des que le jour change -- et
# les saisies des visiteurs repartent avec, ce qui est le comportement attendu
# d'une demo ouverte a tous.

VARIABLE_MODE_DEMO = "LEARNER_SUCCESS_MODE_DEMO"

# Ecart entre le repere des alertes et aujourd'hui. Sans repere, le premier
# passage se tait (voir model/alertes.py) et la demo n'aurait jamais d'alerte
# a montrer. Rejouer le scoring trois jours plus tot donne de vraies
# degradations, calculees par le moteur, pas inventees.
DECALAGE_REPERE_DEMO = timedelta(days=3)

_verrou_demo = threading.Lock()


def _mode_demo() -> bool:
    return os.environ.get(VARIABLE_MODE_DEMO) == "1"


def _prendre_repere_demo() -> None:
    """Memorise les scores tels qu'ils etaient quelques jours plus tot."""
    from db.repositories import AlerteRepositoryPG, ApprenantRepositoryPG

    moteur_alertes.scanner(
        ApprenantRepositoryPG(reference=date.today() - DECALAGE_REPERE_DEMO),
        AlerteRepositoryPG(),
    )


def _rafraichir_demo_si_perime() -> bool:
    """Recharge la base de demo si ses donnees ne datent pas du jour.

    Appele au demarrage et aux points d'entree d'une journee (liste des
    apprenants, alertes, scan planifie) : une instance qui tourne plusieurs
    jours sans redemarrer se rafraichit quand meme. Le verrou evite que deux
    requetes simultanees vident en meme temps la base.
    """
    if not (_mode_demo() and _en_base()):
        return False

    from db import importer

    if importer.date_des_donnees() == date.today():
        return False
    with _verrou_demo:
        if importer.date_des_donnees() == date.today():
            return False
        base_de_donnees.vider()
        _charger_dataset_du_jour()
        _prendre_repere_demo()
        return True


def _rafraichir_demo_sans_echec() -> None:
    """Comme `_rafraichir_demo_si_perime`, sans jamais casser une lecture."""
    try:
        _rafraichir_demo_si_perime()
    except Exception as erreur:  # pragma: no cover - filet de securite
        warnings.warn(
            f"Rafraichissement de la demo interrompu : {erreur}",
            RuntimeWarning,
            stacklevel=2,
        )


@asynccontextmanager
async def cycle_de_vie(app: FastAPI):
    if base_de_donnees.est_configuree():
        try:
            # Le schema est idempotent : l'appliquer au demarrage evite une
            # etape de migration manuelle a chaque deploiement.
            base_de_donnees.creer_schema()
            _amorcer_base_si_vide()
            _rafraichir_demo_si_perime()
        except Exception as erreur:
            # Une base injoignable ne doit pas faire tomber l'API : c'est
            # exactement ce qui s'est produit a l'expiration de la base
            # gratuite, l'API ne demarrait plus du tout. On bascule sur les
            # fichiers, et on le dit.
            base_de_donnees.desactiver(str(erreur))
            warnings.warn(
                f"Base de donnees ecartee, repli sur les fichiers : {erreur}",
                RuntimeWarning,
                stacklevel=2,
            )
    if not base_de_donnees.est_configuree() and (
        os.environ.get("LEARNER_SUCCESS_REGENERER_AU_DEMARRAGE") == "1"
    ):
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
    # Rendre les connexions a l'arret plutot que de laisser le ramasse-miettes
    # s'en charger, trop tard, pendant la fermeture de l'interpreteur.
    base_de_donnees.fermer_pool()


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
    version="0.3.0",
)

# L'API est consommee par un front servi depuis une autre origine (poste de dev
# ou hebergement distinct) : sans CORS, le navigateur bloque tous les appels.
# L'authentification passe par un en-tete Authorization, pas par un cookie :
# `allow_credentials=False` suffit, et le navigateur n'ajoute donc de lui-meme
# aucune identite aux appels vers cette origine.
#
# En ligne, `LEARNER_SUCCESS_ORIGINES` restreint les appels au seul front
# deploye (liste separee par des virgules). Sans elle -- en local, en test --
# toutes les origines sont acceptees : le jeton reste de toute facon exige.
VARIABLE_ORIGINES = "LEARNER_SUCCESS_ORIGINES"


def origines_autorisees() -> list[str]:
    brut = os.environ.get(VARIABLE_ORIGINES, "")
    origines = [o.strip().rstrip("/") for o in brut.split(",") if o.strip()]
    return origines or ["*"]


app.add_middleware(
    CORSMiddleware,
    allow_origins=origines_autorisees(),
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


def get_alertes():
    if _en_base():
        from db.repositories import AlerteRepositoryPG

        return AlerteRepositoryPG()
    return AlerteRepository()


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
        ) from None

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
Alertes = Annotated[Any, Depends(get_alertes)]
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


def _vers_alerte_out(alerte: Alerte) -> AlerteOut:
    return AlerteOut(**vars(alerte), en_cours=alerte.en_cours)


def _detecter(repo: Any, alertes: Any, suivi: Any) -> moteur_alertes.RapportScan:
    """Passe de detection, silencieuse en cas d'echec.

    La detection est un service rendu par-dessus la lecture : si elle echoue
    (fichier de suivi illisible, base momentanement indisponible), le tableau de
    bord doit quand meme s'afficher. L'erreur ne doit donc pas remonter au front
    -- elle ferait disparaitre la liste des apprenants pour un probleme d'alerte.
    """
    try:
        return moteur_alertes.scanner(repo, alertes, suivi)
    except Exception as erreur:  # pragma: no cover - filet de securite
        warnings.warn(
            f"Detection automatique interrompue : {erreur}",
            RuntimeWarning,
            stacklevel=2,
        )
        return moteur_alertes.RapportScan(date_scan=moteur_alertes.maintenant())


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
        ) from None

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
    # `stockage` permet de verifier de l'exterieur, sans jeton, que le
    # deploiement tourne bien sur la base et pas sur le repli fichiers. La
    # raison d'un repli reste dans les logs : elle peut contenir un nom d'hote.
    if base_de_donnees.est_configuree():
        stockage = "postgresql"
    elif base_de_donnees.raison_desactivation() is not None:
        stockage = "fichiers (repli : base injoignable)"
    else:
        stockage = "fichiers"
    return {
        "service": "Learner Success",
        "version": app.version,
        "stockage": stockage,
        "mode_demo": _mode_demo(),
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
            "/alertes",
            "/alertes/scan",
            "/alertes/{alerte_id}/traiter",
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
    alertes: Alertes,
    suivi: Suivi,
    mentor: Connecte,
    score: Annotated[
        Score | None, Query(description="Filtre optionnel sur le niveau de score")
    ] = None,
) -> ListeApprenantsOut:
    """Apprenants des cohortes du mentor connecte, et d'elles seules.

    L'ouverture du tableau de bord declenche une passe de detection : c'est le
    moment ou les donnees sont de toute facon relues, et cela garantit que les
    alertes sont a jour meme si le scan planifie n'a pas tourne.
    """
    _rafraichir_demo_sans_echec()
    _detecter(repo, alertes, suivi)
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
    summary="Le mentor connecte et ses collegues de cohorte",
)
def lister_mentors(mentors: Mentors, mentor: Connecte) -> ListeMentorsOut:
    """Mentors qui partagent au moins une cohorte avec le mentor connecte.

    Le cloisonnement vaut aussi pour l'annuaire : un mentor n'a pas a
    connaitre les comptes ni les cohortes des autres equipes.
    """
    miennes = {c.casefold() for c in mentor.cohortes}
    visibles = [
        m
        for m in mentors.lister()
        if m.mentor_id == mentor.mentor_id
        or miennes & {c.casefold() for c in m.cohortes}
    ]
    return ListeMentorsOut(
        total=len(visibles), mentors=[MentorOut(**vars(m)) for m in visibles]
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
    alertes: Alertes,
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

    # Le mentor a agi : l'alerte a rempli son role et sort de la liste a
    # traiter. Sans cela, il faudrait la fermer a la main apres chaque appel.
    alertes.cloturer(
        apprenant["apprenant_id"], MotifCloture.INTERVENTION, par=mentor.mentor_id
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
        ) from None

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
        ) from None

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


# --- Alertes automatiques ----------------------------------------------------
#
# La detection tourne a deux moments : quand un mentor ouvre son tableau de bord
# (`GET /apprenants` et `GET /alertes`), et quand un planificateur externe
# appelle `POST /alertes/scan`. Le second existe parce que le premier ne suffit
# pas : un apprenant qui decroche pendant que personne ne se connecte doit quand
# meme etre signale des le lendemain.

VARIABLE_CLE_SCAN = "LEARNER_SUCCESS_CLE_SCAN"

schema_jeton_optionnel = HTTPBearer(auto_error=False)


def autorisation_scan(
    mentors: Mentors,
    identifiants: Annotated[
        HTTPAuthorizationCredentials | None, Depends(schema_jeton_optionnel)
    ] = None,
    cle: Annotated[
        str | None,
        Header(
            alias="X-Cle-Scan",
            description=(
                "Cle du planificateur, comparee a LEARNER_SUCCESS_CLE_SCAN. "
                "Alternative au jeton mentor pour un appel automatise."
            ),
        ),
    ] = None,
) -> str:
    """Auteur du scan : un mentor connecte, ou le planificateur.

    Un cron n'a pas de session : lui demander un jeton mentor obligerait a
    stocker un mot de passe quelque part. Il presente donc une cle dediee,
    comparee en temps constant. Sans cle configuree, seul un mentor connecte
    peut declencher un scan -- une route de calcul ne s'ouvre pas au public.
    """
    attendue = (os.environ.get(VARIABLE_CLE_SCAN) or "").strip()
    if attendue and cle and secrets.compare_digest(cle, attendue):
        return "planificateur"
    if identifiants is not None:
        return mentor_connecte(mentors, identifiants).mentor_id
    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Jeton mentor ou cle de scan requis",
        headers={"WWW-Authenticate": "Bearer"},
    )


@app.get(
    "/alertes",
    response_model=ListeAlertesOut,
    tags=["alertes"],
    summary="Alertes automatiques des cohortes du mentor",
)
def lister_alertes(
    repo: Repo,
    alertes: Alertes,
    suivi: Suivi,
    mentor: Connecte,
    ouvertes_seulement: Annotated[
        bool,
        Query(
            description=(
                "Par defaut, seules les alertes a traiter. False pour "
                "l'historique complet, alertes deja traitees comprises."
            )
        ),
    ] = True,
) -> ListeAlertesOut:
    """Liste a traiter du mentor, rafraichie a l'ouverture.

    Un mentor ne voit que les alertes de ses cohortes : le filtrage est le meme
    que sur la liste des apprenants, et il porte ici sur la cohorte figee dans
    l'alerte au moment du signalement.
    """
    _rafraichir_demo_sans_echec()
    _detecter(repo, alertes, suivi)
    trouvees = alertes.lister(
        cohortes=mentor.cohortes, ouvertes_seulement=ouvertes_seulement
    )
    ouvertes = [a for a in trouvees if a.en_cours]

    return ListeAlertesOut(
        total=len(trouvees),
        ouvertes=len(ouvertes),
        rouges=sum(1 for a in ouvertes if a.score is Score.ROUGE),
        alertes=[_vers_alerte_out(a) for a in trouvees],
    )


@app.post(
    "/alertes/scan",
    response_model=RapportScanOut,
    tags=["alertes"],
    summary="Declencher une passe de detection",
)
def declencher_scan(
    repo: Repo,
    alertes: Alertes,
    suivi: Suivi,
    mentors: Mentors,
    auteur: Annotated[str, Depends(autorisation_scan)],
) -> RapportScanOut:
    """Rejoue la detection sur tout le monde et retourne ce qui a change.

    C'est la route a appeler une fois par jour depuis un planificateur. A la
    difference des lectures, elle laisse remonter une erreur : un scan qui
    echoue silencieusement donnerait un cron vert alors que plus rien n'est
    detecte.

    C'est aussi la seule route qui previent les mentors par mail. Le faire a
    chaque consultation enverrait un message a chaque ouverture du tableau de
    bord ; ici, une passe par jour donne un mail par jour, au plus.
    """
    _rafraichir_demo_si_perime()
    rapport = moteur_alertes.scanner(repo, alertes, suivi)
    envois = notifications.notifier(rapport, mentors)
    return RapportScanOut(
        date_scan=rapport.date_scan,
        apprenants_examines=rapport.apprenants_examines,
        premier_passage=rapport.premier_passage,
        nouvelles=len(rapport.ouvertes),
        aggravees=len(rapport.aggravees),
        cloturees=len(rapport.cloturees),
        alertes=[
            _vers_alerte_out(a) for a in rapport.ouvertes + rapport.aggravees
        ],
        notifications=NotificationsOut(
            envoyes=envois.envoyes,
            echecs=envois.echecs,
            raison=envois.raison,
            a_envoyer=[
                MessageOut(
                    destinataire=m.destinataire,
                    mentor_id=m.mentor_id,
                    sujet=m.sujet,
                    texte=m.texte,
                )
                for m in envois.a_envoyer
            ],
        ),
    )


@app.post(
    "/alertes/{alerte_id}/traiter",
    response_model=AlerteOut,
    tags=["alertes"],
    summary="Marquer une alerte comme traitee",
)
def traiter_alerte(
    repo: Repo,
    alertes: Alertes,
    mentor: Connecte,
    alerte_id: Annotated[str, Path(examples=["3f1c9a2b7d40"])],
) -> AlerteOut:
    """Sortie manuelle de la liste a traiter.

    Enregistrer une intervention ferme deja l'alerte : cette route sert aux cas
    ou il n'y a rien a enregistrer -- un signalement que le mentor juge sans
    objet, ou un apprenant deja suivi hors de l'outil.
    """
    alerte = alertes.obtenir(alerte_id)
    if alerte is None:
        raise HTTPException(status_code=404, detail=f"Alerte {alerte_id} introuvable")
    _verifier_acces_cohorte(mentor, alerte.cohorte)
    if not alerte.en_cours:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Alerte {alerte_id} deja cloturee",
        )

    cloturee = alertes.cloturer(
        alerte.apprenant_id, MotifCloture.MANUELLE, par=mentor.mentor_id
    )
    return _vers_alerte_out(cloturee or alerte)
