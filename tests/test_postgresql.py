"""Tests de la persistance PostgreSQL.

Ils exigent une vraie base : sans `LEARNER_SUCCESS_TEST_DATABASE_URL`, tout le
module est ignore. Une base de test jetable suffit :

    docker run -d --name learner-success-pg -p 5433:5432 \\
        -e POSTGRES_PASSWORD=test -e POSTGRES_DB=learner_success_test postgres:16
    set LEARNER_SUCCESS_TEST_DATABASE_URL=postgresql://postgres:test@localhost:5433/learner_success_test

Ce que ces tests verifient avant tout : **les indicateurs recalcules par la base
retombent exactement sur ceux du CSV**. Le schema ne stocke plus ni absences, ni
progression, ni projets livres -- si le calcul derive, tous les scores derivent
avec lui.
"""

from __future__ import annotations

import os
from datetime import date, datetime, timedelta, timezone

import pandas as pd
import pytest

from model import historique as historique_module
from model import loader
from model.auth import hacher
from model.mentors import (
    IdentifiantsInvalides,
    MentorDejaExistant,
    MentorIntrouvable,
    SaisieInvalide,
)
from model.alertes import AucuneAlerteOuverte, MotifCloture, scanner
from model.scoring import Score
from model.suivi import (
    AucuneSituationOuverte,
    Cause,
    SituationDejaOuverte,
    TypeAction,
)

VARIABLE_TEST = "LEARNER_SUCCESS_TEST_DATABASE_URL"

pytestmark = pytest.mark.skipif(
    not os.environ.get(VARIABLE_TEST),
    reason=f"{VARIABLE_TEST} non defini : aucune base de test disponible",
)

REFERENCE = date(2025, 6, 15)

# Trois apprenants sur deux cohortes, taillees pour les regles du scoring.
LIGNES_APPRENANTS = """\
apprenant_id,nom,cohorte,nb_absences,nb_connexions,progression_modules,projets_livres,derniere_connexion
APP001,Vert Parfait,Cohorte A,0,6,80,3,2025-06-15
APP002,Rouge Absences,Cohorte A,3,4,90,2,2025-06-14
APP003,Orange Progression,Cohorte B,1,5,45,0,2025-06-15
"""

# Cinq jours d'historique, du 11 au 15 juin.
LIGNES_HISTORIQUE = """\
apprenant_id,date,present,connexions,progression
APP001,2025-06-11,1,1,76.0
APP001,2025-06-12,1,1,77.0
APP001,2025-06-13,1,2,78.0
APP001,2025-06-14,1,1,79.0
APP001,2025-06-15,1,1,80.0
APP002,2025-06-11,0,1,90.0
APP002,2025-06-12,0,1,90.0
APP002,2025-06-13,0,1,90.0
APP002,2025-06-14,1,1,90.0
APP002,2025-06-15,1,0,90.0
APP003,2025-06-11,1,1,41.0
APP003,2025-06-12,1,1,42.0
APP003,2025-06-13,0,1,43.0
APP003,2025-06-14,1,1,44.0
APP003,2025-06-15,1,1,45.0
"""

LIGNES_MENTORS = """\
mentor_id,nom,cohortes,mot_de_passe_hash
papa.malick,Papa Malick,Cohorte A|Cohorte B,{hachage}
mono.cohorte,Mono Cohorte,Cohorte A,{hachage}
sans.cohorte,Sans Cohorte,,{hachage}
"""

MOT_DE_PASSE = "mot-de-passe-de-test"


# --- Fixtures ----------------------------------------------------------------


@pytest.fixture(scope="module")
def base_configuree():
    """Pointe le module de connexion vers la base de test, le temps du module."""
    from db import connexion as base

    ancienne = os.environ.get(base.VARIABLE_URL)
    os.environ[base.VARIABLE_URL] = os.environ[VARIABLE_TEST]
    base.fermer_pool()

    base.creer_schema()
    yield base

    base.fermer_pool()
    if ancienne is None:
        os.environ.pop(base.VARIABLE_URL, None)
    else:
        os.environ[base.VARIABLE_URL] = ancienne


@pytest.fixture
def donnees(base_configuree, tmp_path, monkeypatch):
    """Base vide, puis import du jeu de test. Chaque test repart au propre."""
    from db import importer

    chemins = {}
    for nom, contenu in [
        ("apprenants.csv", LIGNES_APPRENANTS),
        ("historique.csv", LIGNES_HISTORIQUE),
        ("mentors.csv", LIGNES_MENTORS.format(hachage=hacher(MOT_DE_PASSE))),
    ]:
        chemin = tmp_path / nom
        chemin.write_text(contenu, encoding="utf-8")
        chemins[nom] = chemin

    loader.vider_cache()
    historique_module.vider_cache()

    base_configuree.vider()
    resume = importer.importer_tout(
        chemin_apprenants=chemins["apprenants.csv"],
        chemin_historique=chemins["historique.csv"],
        chemin_mentors=chemins["mentors.csv"],
        dossier_suivi=tmp_path,
    )

    yield resume

    loader.vider_cache()
    historique_module.vider_cache()


@pytest.fixture
def repo(donnees):
    from db.repositories import ApprenantRepositoryPG

    return ApprenantRepositoryPG(reference=REFERENCE)


@pytest.fixture
def historique(donnees):
    from db.repositories import HistoriqueRepositoryPG

    return HistoriqueRepositoryPG(reference=REFERENCE)


@pytest.fixture
def mentors(donnees):
    from db.repositories import MentorRepositoryPG

    return MentorRepositoryPG()


@pytest.fixture
def suivi(donnees):
    from db.repositories import SuiviRepositoryPG

    return SuiviRepositoryPG()


@pytest.fixture
def alertes(donnees):
    from db.repositories import AlerteRepositoryPG

    return AlerteRepositoryPG()


# --- Import ------------------------------------------------------------------


def test_import_cree_tout_le_referentiel(donnees):
    assert donnees["cohortes"] == 2
    assert donnees["apprenants"] == 3
    assert donnees["mentors"] == 3
    # 6 + 4 + 5 connexions dans l'historique de test.
    assert donnees["connexions"] == 15


def test_import_est_rejouable(donnees, base_configuree, tmp_path):
    """Reimporter ne duplique rien : tous les INSERT sont idempotents."""
    from db import importer

    avant = importer.importer_tout(
        chemin_apprenants=tmp_path / "apprenants.csv",
        chemin_historique=tmp_path / "historique.csv",
        chemin_mentors=tmp_path / "mentors.csv",
        dossier_suivi=tmp_path,
    )
    with base_configuree.curseur() as cur:
        cur.execute("SELECT COUNT(*) AS n FROM apprenant")
        assert cur.fetchone()["n"] == 3
        cur.execute("SELECT COUNT(*) AS n FROM presence")
        assert cur.fetchone()["n"] == 15
    assert avant["apprenants"] == 3


def test_base_vide_avant_import(base_configuree):
    """Sans apprenant, la base est declaree vide : c'est le signal d'amorcage."""
    from db import importer

    base_configuree.vider()
    assert importer.base_vide() is True


def test_base_peuplee_apres_import(donnees):
    from db import importer

    assert importer.base_vide() is False


def test_l_amorcage_ne_touche_pas_une_base_peuplee(donnees, base_configuree, monkeypatch):
    """Redemarrer ne doit jamais recharger le dataset par-dessus le suivi mentor.

    C'est la garantie qui rend la base utile : une intervention saisie par un
    mentor survit au redemarrage du service.
    """
    from api import main
    from db import importer

    appels = []
    monkeypatch.setattr(importer, "importer_tout", lambda *a, **k: appels.append(1))

    main._amorcer_base_si_vide()

    assert appels == []
    with base_configuree.curseur() as cur:
        cur.execute("SELECT COUNT(*) AS n FROM apprenant")
        assert cur.fetchone()["n"] == 3


def test_l_amorcage_charge_des_dates_du_jour(base_configuree, monkeypatch):
    """Le dataset amorce doit dater du jour du chargement.

    C'est la garantie que la demonstration ne part pas deja rouge : les dates
    du dataset sont relatives a leur generation, et un CSV versionne vieillit
    entre deux deploiements.
    """
    from api import main

    monkeypatch.delenv(main.VARIABLE_REAMORCAGE, raising=False)
    base_configuree.vider()
    main._amorcer_base_si_vide()

    with base_configuree.curseur() as cur:
        cur.execute("SELECT MAX(connecte_le)::date AS derniere FROM connexion")
        assert cur.fetchone()["derniere"] == date.today()


def test_l_amorcage_ne_reecrit_pas_les_csv_du_depot(base_configuree, monkeypatch):
    """Demarrer l'API ne doit modifier aucun fichier versionne."""
    from api import main
    from model import loader

    monkeypatch.delenv(main.VARIABLE_REAMORCAGE, raising=False)
    chemin = loader.chemin_csv()
    avant = chemin.read_bytes()

    base_configuree.vider()
    main._amorcer_base_si_vide()

    assert chemin.read_bytes() == avant


def test_le_reamorcage_force_recharge_une_base_peuplee(donnees, base_configuree, monkeypatch):
    """La variable de reamorcage vide la base et la recharge, meme peuplee."""
    from api import main

    monkeypatch.setenv(main.VARIABLE_REAMORCAGE, "1")
    with pytest.warns(RuntimeWarning, match=main.VARIABLE_REAMORCAGE):
        main._amorcer_base_si_vide()

    with base_configuree.curseur() as cur:
        # Le jeu de test compte 3 apprenants, le dataset complet en compte 50.
        cur.execute("SELECT COUNT(*) AS n FROM apprenant")
        assert cur.fetchone()["n"] == 50


# --- Les indicateurs recalcules ---------------------------------------------


def test_les_indicateurs_retombent_sur_le_csv(repo, tmp_path):
    """Le point critique : rien n'est stocke, tout est recalcule.

    Absences, progression et projets livres ne sont plus des colonnes. Si la
    vue derive du CSV d'origine, tous les scores derivent avec elle.
    """
    attendu = pd.read_csv(tmp_path / "apprenants.csv").set_index("apprenant_id")

    for apprenant in repo.lister():
        ligne = attendu.loc[apprenant["apprenant_id"]]
        assert apprenant["nb_absences"] == ligne["nb_absences"]
        assert apprenant["progression_modules"] == ligne["progression_modules"]
        assert apprenant["projets_livres"] == ligne["projets_livres"]
        assert apprenant["nom"] == ligne["nom"]
        assert apprenant["cohorte"] == ligne["cohorte"]


def test_le_score_est_calcule_comme_sur_csv(repo):
    par_id = {a["apprenant_id"]: a for a in repo.lister()}
    assert par_id["APP001"]["score"] == Score.VERT
    assert par_id["APP002"]["score"] == Score.ROUGE   # 3 absences
    assert par_id["APP003"]["score"] == Score.ORANGE  # progression 45 %


def test_les_raisons_accompagnent_le_score(repo):
    rouge = repo.obtenir("APP002")
    assert rouge["raisons"]
    assert any("absence" in r["libelle"].casefold() for r in rouge["raisons"])


def test_ajouter_un_livrable_change_le_compte_sans_migration(repo, base_configuree):
    """La demonstration que le champ est calcule : on rend un projet de plus."""
    assert repo.obtenir("APP003")["projets_livres"] == 0

    with base_configuree.curseur() as cur:
        cur.execute(
            """
            INSERT INTO livrable (apprenant_id, projet_id, livre_le)
            SELECT a.id, p.id, CURRENT_DATE
              FROM apprenant a, projet p
              JOIN cohorte c ON c.id = p.cohorte_id
             WHERE a.reference = 'APP003' AND c.nom = 'Cohorte B'
             LIMIT 1
            """
        )

    assert repo.obtenir("APP003")["projets_livres"] == 1


def test_apprenant_inconnu(repo):
    assert repo.obtenir("APP999") is None


def test_liste_restreinte_aux_cohortes(repo):
    assert {a["apprenant_id"] for a in repo.lister(cohortes=["Cohorte A"])} == {
        "APP001",
        "APP002",
    }
    assert repo.lister(cohortes=[]) == []


def test_filtre_par_score(repo):
    rouges = repo.lister(score=Score.ROUGE)
    assert [a["apprenant_id"] for a in rouges] == ["APP002"]


def test_cohortes_disponibles(repo):
    assert repo.cohortes() == ["Cohorte A", "Cohorte B"]
    assert repo.cohortes(cohortes=["Cohorte B"]) == ["Cohorte B"]


def test_repartition_couvre_les_trois_niveaux(repo):
    assert repo.repartition(repo.lister()) == {"rouge": 1, "orange": 1, "vert": 1}


# --- Le journal reconstitue --------------------------------------------------


def test_le_journal_reproduit_l_historique(historique):
    journal = historique.journal("APP001")
    assert len(journal) == 5
    assert [j["date"] for j in journal] == [
        date(2025, 6, 11), date(2025, 6, 12), date(2025, 6, 13),
        date(2025, 6, 14), date(2025, 6, 15),
    ]
    assert [j["connexions"] for j in journal] == [1, 1, 2, 1, 1]
    assert all(j["present"] for j in journal)


def test_la_progression_du_journal_est_croissante(historique):
    progressions = [j["progression"] for j in historique.journal("APP001")]
    assert progressions == sorted(progressions)
    assert progressions[-1] == 80.0


def test_le_journal_retient_les_absences(historique):
    journal = historique.journal("APP002")
    assert [j["present"] for j in journal] == [False, False, False, True, True]


def test_activite_recente_borne_la_periode(historique):
    debut, fin, journal = historique.activite_recente("APP001", jours=3)
    assert (debut, fin) == (date(2025, 6, 13), REFERENCE)
    assert len(journal) == 3


def test_activite_depuis_exclut_le_jour_de_reference(historique):
    journal = historique.activite_depuis("APP001", date(2025, 6, 13))
    assert [j["date"] for j in journal] == [date(2025, 6, 14), date(2025, 6, 15)]


def test_journal_vide_pour_un_inconnu(historique):
    assert historique.journal("APP999") == []


# --- Mentors -----------------------------------------------------------------


def test_les_cohortes_du_mentor(mentors):
    assert mentors.cohortes("papa.malick") == ["Cohorte A", "Cohorte B"]
    assert mentors.cohortes("mono.cohorte") == ["Cohorte A"]
    assert mentors.cohortes("sans.cohorte") == []


def test_lister_les_mentors(mentors):
    assert [m.mentor_id for m in mentors.lister()] == [
        "mono.cohorte",
        "papa.malick",
        "sans.cohorte",
    ]


def test_peut_acceder(mentors):
    assert mentors.peut_acceder("mono.cohorte", "Cohorte A") is True
    assert mentors.peut_acceder("mono.cohorte", "Cohorte B") is False


def test_authentification_en_base(mentors):
    assert mentors.authentifier("papa.malick", MOT_DE_PASSE).nom == "Papa Malick"


def test_authentification_refusee(mentors):
    with pytest.raises(IdentifiantsInvalides):
        mentors.authentifier("papa.malick", "pas-le-bon")
    with pytest.raises(IdentifiantsInvalides):
        mentors.authentifier("inconnu", MOT_DE_PASSE)


def test_la_connexion_est_enregistree_sur_l_utilisateur(mentors, base_configuree):
    """« La connexion doit etre dans la table utilisateur » : elle y est."""
    mentors.authentifier("papa.malick", MOT_DE_PASSE)

    with base_configuree.curseur() as cur:
        cur.execute(
            "SELECT derniere_connexion_le FROM utilisateur WHERE identifiant = 'papa.malick'"
        )
        derniere = cur.fetchone()["derniere_connexion_le"]
        assert derniere is not None
        assert datetime.now(timezone.utc) - derniere < timedelta(minutes=5)


# --- Creation de compte ------------------------------------------------------


def test_creer_un_mentor_en_base(mentors):
    cree = mentors.creer(
        "fatou.sarr", "Fatou Sarr", "un-mot-de-passe", ["Cohorte B"]
    )
    assert cree.mentor_id == "fatou.sarr"
    assert cree.cohortes == ["Cohorte B"]
    assert mentors.authentifier("fatou.sarr", "un-mot-de-passe").nom == "Fatou Sarr"


def test_la_creation_ecrit_les_trois_tables(mentors, base_configuree):
    """utilisateur, mentor et mentor_cohorte, en une seule transaction."""
    mentors.creer("fatou.sarr", "Fatou Sarr", "un-mot-de-passe", ["Cohorte B"])

    with base_configuree.curseur() as cur:
        cur.execute(
            """
            SELECT u.identifiant, u.mot_de_passe_hash, c.nom AS cohorte
              FROM mentor m
              JOIN utilisateur u    ON u.id = m.utilisateur_id
              JOIN mentor_cohorte mc ON mc.mentor_id = m.id
              JOIN cohorte c        ON c.id = mc.cohorte_id
             WHERE u.identifiant = 'fatou.sarr'
            """
        )
        lignes = cur.fetchall()

    assert len(lignes) == 1
    assert lignes[0]["cohorte"] == "Cohorte B"
    assert lignes[0]["mot_de_passe_hash"].startswith("$2b$")


def test_creer_un_identifiant_deja_pris(mentors):
    with pytest.raises(MentorDejaExistant):
        mentors.creer("papa.malick", "Homonyme", "un-mot-de-passe")


def test_un_refus_ne_laisse_rien_derriere(mentors, base_configuree):
    """Trois tables a ecrire : soit les trois, soit aucune."""
    with pytest.raises(SaisieInvalide):
        mentors.creer("fatou.sarr", "Fatou Sarr", "court")

    with base_configuree.curseur() as cur:
        cur.execute(
            "SELECT COUNT(*) AS n FROM utilisateur WHERE identifiant = 'fatou.sarr'"
        )
        assert cur.fetchone()["n"] == 0


def test_un_identifiant_deja_utilisateur_est_refuse(mentors, base_configuree):
    """Un apprenant porte deja un identifiant : on ne lui greffe pas un role."""
    with base_configuree.curseur() as cur:
        cur.execute("SELECT identifiant FROM utilisateur WHERE identifiant = 'app001'")
        assert cur.fetchone() is not None

    with pytest.raises(MentorDejaExistant):
        mentors.creer("app001", "Faux Mentor", "un-mot-de-passe")


def test_changer_le_mot_de_passe_en_base(mentors):
    mentors.changer_mot_de_passe("papa.malick", "nouveau-mot-de-passe")
    assert mentors.authentifier("papa.malick", "nouveau-mot-de-passe")
    with pytest.raises(IdentifiantsInvalides):
        mentors.authentifier("papa.malick", MOT_DE_PASSE)


def test_changer_le_mot_de_passe_conserve_les_cohortes(mentors):
    mentors.changer_mot_de_passe("papa.malick", "nouveau-mot-de-passe")
    assert mentors.cohortes("papa.malick") == ["Cohorte A", "Cohorte B"]


def test_changer_le_mot_de_passe_d_un_inconnu_en_base(mentors):
    with pytest.raises(MentorIntrouvable):
        mentors.changer_mot_de_passe("fantome", "nouveau-mot-de-passe")


# --- Suivi mentor ------------------------------------------------------------


def test_enregistrer_une_intervention(suivi):
    intervention = suivi.enregistrer_intervention(
        "APP001", TypeAction.APPEL, auteur="papa.malick",
        note="Injoignable", cause=Cause.TECHNIQUE,
    )
    assert intervention.auteur == "papa.malick"
    assert intervention.cause == Cause.TECHNIQUE
    assert intervention.note == "Injoignable"
    assert intervention.intervention_id


def test_l_intervention_survit_a_un_nouveau_depot(suivi):
    """Le point de la migration : la donnee ne vit plus dans le processus."""
    from db.repositories import SuiviRepositoryPG

    suivi.enregistrer_intervention("APP001", TypeAction.ENTRETIEN, auteur="papa.malick")
    assert len(SuiviRepositoryPG().interventions("APP001")) == 1


def test_les_interventions_sont_de_la_plus_recente_a_la_plus_ancienne(suivi):
    ancien = datetime(2025, 6, 1, 10, 0, tzinfo=timezone.utc)
    suivi.enregistrer_intervention(
        "APP001", TypeAction.APPEL, auteur="papa.malick", date_intervention=ancien
    )
    recent = suivi.enregistrer_intervention(
        "APP001", TypeAction.ENTRETIEN, auteur="papa.malick"
    )
    assert suivi.interventions("APP001")[0].intervention_id == recent.intervention_id
    assert suivi.derniere_intervention("APP001").intervention_id == recent.intervention_id


def test_intervention_sans_cause_ni_note(suivi):
    intervention = suivi.enregistrer_intervention(
        "APP001", TypeAction.APPEL, auteur="papa.malick"
    )
    assert intervention.cause is None
    assert intervention.note is None


def test_aucune_intervention_au_depart(suivi):
    assert suivi.interventions("APP002") == []
    assert suivi.derniere_intervention("APP002") is None


def test_ouvrir_et_cloturer_une_situation(suivi):
    ouverte = suivi.ouvrir_situation("APP001", motif="Deplacement", note="Retour lundi")
    assert ouverte.en_cours is True
    assert suivi.situation_en_cours("APP001").situation_id == ouverte.situation_id

    cloturee = suivi.cloturer_situation("APP001")
    assert cloturee.en_cours is False
    assert suivi.situation_en_cours("APP001") is None
    assert len(suivi.situations("APP001")) == 1


def test_une_seule_situation_ouverte_a_la_fois(suivi):
    """La regle est tenue par l'index partiel, pas par une verification Python."""
    suivi.ouvrir_situation("APP001", motif="Deplacement")
    with pytest.raises(SituationDejaOuverte):
        suivi.ouvrir_situation("APP001", motif="Panne de machine")


def test_rouvrir_apres_cloture_est_permis(suivi):
    suivi.ouvrir_situation("APP001", motif="Deplacement")
    suivi.cloturer_situation("APP001")
    seconde = suivi.ouvrir_situation("APP001", motif="Panne de machine")
    assert seconde.en_cours is True


def test_cloturer_sans_situation_ouverte(suivi):
    with pytest.raises(AucuneSituationOuverte):
        suivi.cloturer_situation("APP001")


def test_renseigner_l_adresse_d_un_mentor_en_base(mentors):
    """Ce qui debloque les notifications sur une base deja remplie."""
    mentor = mentors.changer_email("papa.malick", "papa.malick@xarala.example")

    assert mentor.email == "papa.malick@xarala.example"
    assert mentors.obtenir("papa.malick").email == "papa.malick@xarala.example"


def test_retirer_l_adresse_en_base(mentors):
    mentors.changer_email("papa.malick", "papa.malick@xarala.example")

    assert mentors.changer_email("papa.malick", "").email is None


def test_changer_l_adresse_d_un_inconnu_en_base(mentors):
    with pytest.raises(MentorIntrouvable):
        mentors.changer_email("fantome", "fantome@xarala.example")


# --- Alertes automatiques ----------------------------------------------------


def amorcer(repo, alertes):
    """Premier passage : la detection prend son repere, tout le monde au vert.

    Sans ce repere, rien ne peut etre signale -- c'est la regle du moteur, et
    elle vaut en base comme sur les fichiers.
    """
    alertes.enregistrer_scores(
        {a["apprenant_id"]: Score.VERT for a in repo.lister()}
    )


def test_le_premier_passage_en_base_ne_signale_rien(repo, alertes, suivi):
    rapport = scanner(repo, alertes, suivi)

    assert rapport.premier_passage is True
    assert rapport.ouvertes == []
    assert alertes.scores_observes()["APP002"] is Score.ROUGE


def test_le_scan_en_base_signale_les_apprenants_a_risque(repo, alertes, suivi):
    """Meme moteur que sur les fichiers : seul le stockage change."""
    amorcer(repo, alertes)

    rapport = scanner(repo, alertes, suivi)

    assert rapport.apprenants_examines == 3
    signales = {a.apprenant_id: a.score for a in rapport.ouvertes}
    assert signales == {"APP002": Score.ROUGE, "APP003": Score.ORANGE}


def test_un_second_scan_en_base_ne_duplique_rien(repo, alertes, suivi):
    amorcer(repo, alertes)
    scanner(repo, alertes, suivi)
    rapport = scanner(repo, alertes, suivi)

    assert rapport.ouvertes == []
    assert len(alertes.lister()) == 2


def test_une_seule_alerte_ouverte_par_apprenant_en_base(repo, alertes):
    """La regle est tenue par l'index partiel, pas seulement par le moteur."""
    from psycopg.errors import UniqueViolation


    alertes.ouvrir({"apprenant_id": "APP002", "score": "rouge", "raisons": []})
    with pytest.raises(UniqueViolation):
        alertes.ouvrir({"apprenant_id": "APP002", "score": "rouge", "raisons": []})


def test_l_alerte_porte_le_nom_et_la_cohorte_de_l_apprenant(repo, alertes, suivi):
    amorcer(repo, alertes)
    scanner(repo, alertes, suivi)

    rouge = alertes.ouverte("APP002")
    assert rouge.nom == "Rouge Absences"
    assert rouge.cohorte == "Cohorte A"
    assert {r["code"] for r in rouge.raisons} == {"absences_elevees"}


def test_les_alertes_sont_filtrees_par_cohorte(repo, alertes, suivi):
    amorcer(repo, alertes)
    scanner(repo, alertes, suivi)

    assert [a.apprenant_id for a in alertes.lister(cohortes=["Cohorte B"])] == ["APP003"]
    assert alertes.lister(cohortes=[]) == []


def test_les_alertes_en_base_sortent_du_plus_grave_au_moins_grave(
    repo, alertes, suivi
):
    amorcer(repo, alertes)
    scanner(repo, alertes, suivi)

    assert [a.score for a in alertes.lister()] == [Score.ROUGE, Score.ORANGE]


def test_cloturer_enregistre_le_mentor_et_le_motif(repo, alertes, suivi):
    amorcer(repo, alertes)
    scanner(repo, alertes, suivi)

    cloturee = alertes.cloturer("APP002", MotifCloture.INTERVENTION, par="papa.malick")
    assert cloturee.en_cours is False
    assert cloturee.traitee_par == "papa.malick"
    assert cloturee.motif_cloture is MotifCloture.INTERVENTION
    assert alertes.ouverte("APP002") is None


def test_cloturer_sans_alerte_ouverte_retourne_none(alertes):
    assert alertes.cloturer("APP001", MotifCloture.RETOUR_AU_VERT) is None


def test_l_aggravation_remonte_l_alerte_en_base(repo, alertes, suivi):
    amorcer(repo, alertes)
    scanner(repo, alertes, suivi)

    aggravee = alertes.aggraver(
        "APP003", {"apprenant_id": "APP003", "score": "rouge", "raisons": []}
    )
    assert aggravee.score is Score.ROUGE
    assert aggravee.score_precedent is Score.ORANGE
    assert aggravee.mise_a_jour_le is not None
    assert len(alertes.lister()) == 2, "aggravee, pas dupliquee"


def test_aggraver_sans_alerte_ouverte_leve(alertes):
    with pytest.raises(AucuneAlerteOuverte):
        alertes.aggraver(
            "APP001", {"apprenant_id": "APP001", "score": "rouge", "raisons": []}
        )


def test_les_scores_observes_survivent_au_scan(repo, alertes, suivi):
    amorcer(repo, alertes)
    scanner(repo, alertes, suivi)

    assert alertes.scores_observes() == {
        "APP001": Score.VERT,
        "APP002": Score.ROUGE,
        "APP003": Score.ORANGE,
    }


def test_une_alerte_inconnue_ou_mal_formee_retourne_none(alertes):
    assert alertes.obtenir("999999") is None
    assert alertes.obtenir("pas-un-entier") is None
