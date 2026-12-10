"""Tests de la notification des mentors : contenu, ciblage, et pannes."""

from __future__ import annotations

from datetime import UTC, datetime

import pytest
from fastapi.testclient import TestClient

from model import notifications
from model.alertes import Alerte, AlerteRepository, RapportScan
from model.mentors import MentorRepository
from model.repository import ApprenantRepository
from model.scoring import Score


def alerte(
    apprenant_id: str,
    nom: str,
    cohorte: str,
    score: Score = Score.ROUGE,
    precedent: Score | None = None,
) -> Alerte:
    return Alerte(
        alerte_id=apprenant_id,
        apprenant_id=apprenant_id,
        nom=nom,
        cohorte=cohorte,
        score=score,
        score_precedent=precedent,
        declenchee_le=datetime(2026, 8, 30, 6, 0, tzinfo=UTC),
        raisons=[
            {
                "code": "inactivite_prolongee",
                "libelle": "Aucune connexion depuis 9 jours (seuil critique : 7)",
                "niveau": score.value,
            }
        ],
    )


def rapport(ouvertes=(), aggravees=(), premier_passage=False) -> RapportScan:
    return RapportScan(
        date_scan=datetime(2026, 8, 30, 6, 0, tzinfo=UTC),
        apprenants_examines=7,
        premier_passage=premier_passage,
        ouvertes=list(ouvertes),
        aggravees=list(aggravees),
    )


@pytest.fixture(autouse=True)
def sans_transport(monkeypatch: pytest.MonkeyPatch):
    """Aucune configuration d'envoi heritee de la machine qui lance les tests.

    Sans cela, une variable presente dans l'environnement du developpeur
    ferait passer les tests par un vrai serveur de mail.
    """
    for variable in (
        notifications.VARIABLE_CLE,
        notifications.VARIABLE_SMTP_HOTE,
        notifications.VARIABLE_SMTP_PORT,
        notifications.VARIABLE_SMTP_UTILISATEUR,
        notifications.VARIABLE_SMTP_MOT_DE_PASSE,
        notifications.VARIABLE_EXPEDITEUR,
        notifications.VARIABLE_URL_APP,
    ):
        monkeypatch.delenv(variable, raising=False)


@pytest.fixture
def boite():
    """Boite d'envoi de test : on inspecte ce qui serait parti sur le reseau."""
    envoyes = []
    return envoyes, envoyes.append


# --- Contenu du message ------------------------------------------------------


def test_le_sujet_annonce_le_nombre_et_le_niveau(mentors: MentorRepository):
    mentor = mentors.obtenir("papa.malick")
    message = notifications.rediger(
        mentor,
        [
            alerte("APP002", "Rouge Absences", "Cohorte A"),
            alerte("APP005", "Orange Absences", "Cohorte B", Score.ORANGE),
        ],
    )

    assert message.sujet == "2 apprenants signalés — dont 1 en risque élevé"
    assert message.destinataire == "papa.malick@xarala.example"


def test_le_sujet_reste_lisible_pour_un_seul_apprenant(mentors: MentorRepository):
    message = notifications.rediger(
        mentors.obtenir("papa.malick"), [alerte("APP002", "Rouge Absences", "Cohorte A")]
    )

    assert message.sujet == "1 apprenant signalé — dont 1 en risque élevé"


def test_le_corps_porte_le_nom_la_cohorte_et_la_raison(mentors: MentorRepository):
    """Un mentor doit pouvoir decider d'agir sans ouvrir l'application."""
    message = notifications.rediger(
        mentors.obtenir("papa.malick"),
        [alerte("APP003", "Rouge Inactif", "Cohorte A", precedent=Score.ORANGE)],
    )

    assert "Rouge Inactif" in message.texte
    assert "Cohorte A" in message.texte
    assert "Aucune connexion depuis 9 jours" in message.texte
    assert "etait orange" in message.texte


def test_le_corps_renvoie_vers_l_application_si_l_adresse_est_connue(
    mentors: MentorRepository, monkeypatch: pytest.MonkeyPatch
):
    monkeypatch.setenv("LEARNER_SUCCESS_URL_APP", "https://suivi.xarala.example/")
    message = notifications.rediger(
        mentors.obtenir("papa.malick"), [alerte("APP002", "Rouge Absences", "Cohorte A")]
    )

    assert "https://suivi.xarala.example/learner-success" in message.texte


# --- Ciblage -----------------------------------------------------------------


def test_chaque_mentor_ne_recoit_que_ses_cohortes(mentors: MentorRepository):
    messages = notifications.preparer(
        rapport(
            ouvertes=[
                alerte("APP002", "Rouge Absences", "Cohorte A"),
                alerte("APP005", "Orange Absences", "Cohorte B", Score.ORANGE),
            ]
        ),
        mentors,
    )

    par_mentor = {m.mentor_id: m for m in messages}
    assert set(par_mentor) == {"papa.malick", "mono.cohorte"}
    assert len(par_mentor["papa.malick"].alertes) == 2, "il suit les deux cohortes"
    assert [a.apprenant_id for a in par_mentor["mono.cohorte"].alertes] == ["APP002"]


def test_un_mentor_sans_adresse_est_ignore_sans_erreur(mentors: MentorRepository):
    messages = notifications.preparer(
        rapport(ouvertes=[alerte("APP002", "Rouge Absences", "Cohorte A")]), mentors
    )

    assert "sans.mot.de.passe" not in {m.mentor_id for m in messages}


def test_un_mentor_sans_alerte_ne_recoit_rien(mentors: MentorRepository):
    """Pas de mail « rien a signaler » : il ne serait plus lu au bout d'une semaine."""
    messages = notifications.preparer(
        rapport(ouvertes=[alerte("APP005", "Orange Absences", "Cohorte B", Score.ORANGE)]),
        mentors,
    )

    assert {m.mentor_id for m in messages} == {"papa.malick"}


def test_une_aggravation_est_notifiee_comme_une_nouvelle_alerte(
    mentors: MentorRepository,
):
    messages = notifications.preparer(
        rapport(
            aggravees=[
                alerte("APP002", "Rouge Absences", "Cohorte A", precedent=Score.ORANGE)
            ]
        ),
        mentors,
    )

    assert len(messages) == 2


# --- Envoi -------------------------------------------------------------------


def test_les_mails_partent_une_fois_par_mentor(mentors: MentorRepository, boite):
    envoyes, envoi = boite

    resultat = notifications.notifier(
        rapport(ouvertes=[alerte("APP002", "Rouge Absences", "Cohorte A")]),
        mentors,
        envoi=envoi,
    )

    assert resultat.envoyes == 2
    assert resultat.echecs == 0
    assert len(envoyes) == 2


def test_le_premier_passage_ne_previent_personne(mentors: MentorRepository, boite):
    envoyes, envoi = boite

    resultat = notifications.notifier(rapport(premier_passage=True), mentors, envoi=envoi)

    assert envoyes == []
    assert "premier passage" in resultat.raison


def test_sans_transport_rien_n_est_envoye(
    mentors: MentorRepository, sans_transport
):
    """La detection ne depend d'aucun service tiers : elle tourne sans eux."""
    resultat = notifications.notifier(
        rapport(ouvertes=[alerte("APP002", "Rouge Absences", "Cohorte A")]), mentors
    )

    assert resultat.envoyes == 0
    assert notifications.VARIABLE_CLE in resultat.raison
    assert notifications.VARIABLE_SMTP_HOTE in resultat.raison


def test_sans_transport_les_mails_rediges_sont_rendus(mentors: MentorRepository):
    """Un automate externe peut les expedier : rien n'est perdu."""
    resultat = notifications.notifier(
        rapport(ouvertes=[alerte("APP002", "Rouge Absences", "Cohorte A")]), mentors
    )

    par_mentor = {m.mentor_id: m for m in resultat.a_envoyer}
    assert set(par_mentor) == {"papa.malick", "mono.cohorte"}
    assert "Rouge Absences" in par_mentor["papa.malick"].texte


def test_quand_l_api_envoie_elle_ne_rend_rien_a_envoyer(
    mentors: MentorRepository, boite
):
    """Sinon un automate branche par-dessus enverrait le mail une seconde fois."""
    _, envoi = boite

    resultat = notifications.notifier(
        rapport(ouvertes=[alerte("APP002", "Rouge Absences", "Cohorte A")]),
        mentors,
        envoi=envoi,
    )

    assert resultat.envoyes == 2
    assert resultat.a_envoyer == []


# --- Choix du transport ------------------------------------------------------


def test_sans_configuration_aucun_transport(sans_transport):
    envoi, raison = notifications.transport()

    assert envoi is None
    assert "desactivees" in raison


def test_la_cle_resend_suffit(sans_transport, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv(notifications.VARIABLE_CLE, "cle-de-test")

    assert notifications.transport() == (notifications.envoyer, None)


def test_smtp_passe_devant_resend(sans_transport, monkeypatch: pytest.MonkeyPatch):
    """Le canal direct l'emporte : aucun tiers ne voit passer les donnees."""
    monkeypatch.setenv(notifications.VARIABLE_CLE, "cle-de-test")
    monkeypatch.setenv(notifications.VARIABLE_SMTP_HOTE, "smtp.exemple.test")

    assert notifications.transport() == (notifications.envoyer_smtp, None)


def test_le_message_smtp_porte_ses_entetes(
    mentors: MentorRepository, sans_transport, monkeypatch: pytest.MonkeyPatch
):
    """Sans en-tetes correctes, la plupart des boites classent le mail en spam."""
    monkeypatch.setenv(notifications.VARIABLE_SMTP_UTILISATEUR, "suivi@xarala.example")
    message = notifications.rediger(
        mentors.obtenir("papa.malick"), [alerte("APP002", "Rouge Absences", "Cohorte A")]
    )

    mime = notifications._vers_mime(message)

    assert mime["From"] == "suivi@xarala.example"
    assert mime["To"] == "papa.malick@xarala.example"
    assert mime["Subject"] == message.sujet
    assert "Rouge Absences" in mime.get_content()


def test_l_envoi_smtp_ouvre_une_session_chiffree_et_s_authentifie(
    mentors: MentorRepository, sans_transport, monkeypatch: pytest.MonkeyPatch
):
    """Les identifiants ne doivent jamais partir avant le STARTTLS."""
    appels = []

    class SMTPFictif:
        def __init__(self, hote, port, timeout=None):
            appels.append(("connexion", hote, port))

        def __enter__(self):
            return self

        def __exit__(self, *_):
            return False

        def starttls(self, context=None):
            appels.append(("starttls",))

        def login(self, utilisateur, mot_de_passe):
            appels.append(("login", utilisateur, mot_de_passe))

        def send_message(self, mail):
            appels.append(("envoi", mail["To"]))

    monkeypatch.setattr(notifications.smtplib, "SMTP", SMTPFictif)
    monkeypatch.setenv(notifications.VARIABLE_SMTP_HOTE, "smtp.gmail.com")
    monkeypatch.setenv(notifications.VARIABLE_SMTP_UTILISATEUR, "suivi@xarala.example")
    monkeypatch.setenv(notifications.VARIABLE_SMTP_MOT_DE_PASSE, "mot-de-passe-application")

    notifications.envoyer_smtp(
        notifications.rediger(
            mentors.obtenir("papa.malick"),
            [alerte("APP002", "Rouge Absences", "Cohorte A")],
        )
    )

    assert appels == [
        ("connexion", "smtp.gmail.com", 587),
        ("starttls",),
        ("login", "suivi@xarala.example", "mot-de-passe-application"),
        ("envoi", "papa.malick@xarala.example"),
    ]


def test_un_echec_d_envoi_n_interrompt_pas_les_suivants(mentors: MentorRepository):
    """Une alerte notifiee a moitie vaut mieux qu'un scan interrompu."""
    envoyes = []

    def envoi_capricieux(message):
        if message.mentor_id == "papa.malick":
            raise OSError("serveur injoignable")
        envoyes.append(message)

    resultat = notifications.notifier(
        rapport(ouvertes=[alerte("APP002", "Rouge Absences", "Cohorte A")]),
        mentors,
        envoi=envoi_capricieux,
    )

    assert resultat.echecs == 1
    assert resultat.envoyes == 1
    assert [m.mentor_id for m in envoyes] == ["mono.cohorte"]


# --- Route de scan -----------------------------------------------------------


def test_le_scan_dit_pourquoi_rien_n_est_parti(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
):
    monkeypatch.delenv(notifications.VARIABLE_CLE, raising=False)

    corps = client.post("/alertes/scan").json()

    assert corps["notifications"]["envoyes"] == 0
    assert "premier passage" in corps["notifications"]["raison"]
    assert corps["notifications"]["a_envoyer"] == []


def test_le_scan_rend_les_mails_a_envoyer(
    client: TestClient, alertes: AlerteRepository, repo: ApprenantRepository
):
    """Ce que Make recupere : des mails prets a poster, un par mentor."""
    alertes.enregistrer_scores({a["apprenant_id"]: Score.VERT for a in repo.lister()})

    corps = client.post("/alertes/scan").json()

    par_mentor = {m["mentor_id"]: m for m in corps["notifications"]["a_envoyer"]}
    assert set(par_mentor) == {"papa.malick", "mono.cohorte"}
    assert par_mentor["papa.malick"]["destinataire"] == "papa.malick@xarala.example"
    assert "apprenants signalés" in par_mentor["papa.malick"]["sujet"]


def test_le_scan_previent_les_mentors_concernes(
    client: TestClient,
    alertes: AlerteRepository,
    repo: ApprenantRepository,
    monkeypatch: pytest.MonkeyPatch,
):
    """De bout en bout : des scores qui bougent, un mail par mentor concerne."""
    envoyes = []
    monkeypatch.setattr(notifications, "envoyer", envoyes.append)
    monkeypatch.setenv(notifications.VARIABLE_CLE, "cle-de-test")
    alertes.enregistrer_scores({a["apprenant_id"]: Score.VERT for a in repo.lister()})

    corps = client.post("/alertes/scan").json()

    assert corps["nouvelles"] == 6
    assert corps["notifications"]["envoyes"] == 2
    assert {m.mentor_id for m in envoyes} == {"papa.malick", "mono.cohorte"}
