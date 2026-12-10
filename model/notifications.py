"""Notification des mentors par courriel, apres une passe de detection.

Sans cela, la detection est muette : les alertes existent, mais il faut ouvrir
le tableau de bord pour les decouvrir -- ce qui n'automatise rien du point de
vue du mentor. Le mail est ce qui fait la difference entre « la liste est a
jour » et « on m'a prevenu ».

Trois choix qui expliquent la forme du module :

  - **Un seul mail par mentor et par passe**, listant tous ses apprenants
    signales. Un mail par alerte remplirait la boite du mentor le jour ou une
    cohorte entiere decroche, et serait lu comme du bruit.
  - **Aucune configuration, aucun envoi.** Sans transport configure, `notifier`
    ne fait rien et le dit dans son rapport. La detection continue de tourner :
    elle ne depend d'aucun service tiers.
  - **L'echec d'envoi n'interrompt jamais le scan.** Une alerte enregistree mais
    non notifiee reste visible dans l'application ; un scan interrompu, lui,
    perdrait la detection elle-meme.

Deux transports, au choix, tous deux dans la bibliotheque standard :

  - **SMTP** (`LEARNER_SUCCESS_SMTP_HOTE`) : n'importe quel fournisseur, Gmail
    compris avec un mot de passe d'application. Rien a creer, rien a verifier.
  - **Resend** (`LEARNER_SUCCESS_RESEND_CLE`) : une requete HTTP, pas de
    serveur de mail a configurer, mais un compte tiers de plus.

SMTP l'emporte s'il est configure. Aucun des deux : rien n'est envoye, et le
scan le dit -- il ne tombe jamais en panne pour autant.
"""

from __future__ import annotations

import json
import os
import smtplib
import ssl
import urllib.error
import urllib.request
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from email.message import EmailMessage
from typing import Any

from model.alertes import Alerte, RapportScan
from model.scoring import Score

VARIABLE_CLE = "LEARNER_SUCCESS_RESEND_CLE"
VARIABLE_EXPEDITEUR = "LEARNER_SUCCESS_EXPEDITEUR"
VARIABLE_URL_APP = "LEARNER_SUCCESS_URL_APP"

VARIABLE_SMTP_HOTE = "LEARNER_SUCCESS_SMTP_HOTE"
VARIABLE_SMTP_PORT = "LEARNER_SUCCESS_SMTP_PORT"
VARIABLE_SMTP_UTILISATEUR = "LEARNER_SUCCESS_SMTP_UTILISATEUR"
VARIABLE_SMTP_MOT_DE_PASSE = "LEARNER_SUCCESS_SMTP_MOT_DE_PASSE"

URL_RESEND = "https://api.resend.com/emails"
DELAI_ENVOI = 10  # secondes

# 587 + STARTTLS : le port de soumission standard, celui de Gmail et de la
# plupart des fournisseurs. Le 465 (SSL implicite) demanderait un autre appel.
PORT_SMTP_DEFAUT = 587


@dataclass(frozen=True)
class Message:
    """Un courriel pret a partir, adresse a un mentor."""

    destinataire: str
    mentor_id: str
    sujet: str
    texte: str
    alertes: list[Alerte] = field(default_factory=list)


@dataclass
class RapportNotifications:
    """Ce qui a ete envoye, et ce qui ne l'a pas ete.

    `raison` porte la cause quand rien n'est parti : c'est ce qui evite de
    chercher pendant une heure pourquoi aucun mail n'arrive.

    `a_envoyer` porte les messages rediges mais non expedies, faute de
    transport configure. C'est ce qui permet a un automate (Make, n8n)
    d'envoyer lui-meme, avec sa propre connexion : la redaction et le tri par
    mentor restent ici, testes, et l'automate ne fait que poster.
    """

    envoyes: int = 0
    echecs: int = 0
    destinataires: list[str] = field(default_factory=list)
    raison: str | None = None
    a_envoyer: list[Message] = field(default_factory=list)


def cle_api() -> str | None:
    return _variable(VARIABLE_CLE)


def smtp_configure() -> bool:
    return _variable(VARIABLE_SMTP_HOTE) is not None


def _variable(nom: str) -> str | None:
    return (os.environ.get(nom) or "").strip() or None


def expediteur() -> str:
    """Adresse d'envoi.

    En SMTP, le compte qui envoie fait l'affaire par defaut : la plupart des
    fournisseurs refusent d'expedier au nom d'une autre adresse. Sinon, le
    domaine doit etre verifie chez Resend.
    """
    return (
        _variable(VARIABLE_EXPEDITEUR)
        or _variable(VARIABLE_SMTP_UTILISATEUR)
        or "Learner Success <onboarding@resend.dev>"
    )


def url_application() -> str:
    return (_variable(VARIABLE_URL_APP) or "").rstrip("/")


def _ligne_alerte(alerte: Alerte) -> str:
    """Une ligne par apprenant : le niveau, le nom, et pourquoi."""
    motif = alerte.raisons[0]["libelle"] if alerte.raisons else "Score degrade"
    marque = "[ROUGE] " if alerte.score is Score.ROUGE else "[ORANGE]"
    transition = (
        f" (etait {alerte.score_precedent.value})" if alerte.score_precedent else ""
    )
    return f"{marque} {alerte.nom} — {alerte.cohorte}{transition}\n    {motif}"


def rediger(mentor: Any, alertes: Sequence[Alerte]) -> Message:
    """Compose le mail d'un mentor a partir de ses alertes.

    Le sujet porte le compte et le niveau : un mentor doit pouvoir decider s'il
    ouvre maintenant ou ce soir sans ouvrir le message.
    """
    rouges = sum(1 for a in alertes if a.score is Score.ROUGE)
    nombre = len(alertes)
    accord = "s" if nombre > 1 else ""

    sujet = f"{nombre} apprenant{accord} signalé{accord}"
    if rouges:
        sujet += f" — dont {rouges} en risque élevé"

    corps = [
        f"Bonjour {mentor.nom},",
        "",
        f"La détection automatique a signalé {nombre} apprenant{accord} "
        f"dans vos cohortes depuis le dernier passage :",
        "",
        *[_ligne_alerte(a) for a in alertes],
        "",
    ]

    adresse = url_application()
    if adresse:
        corps.append(f"Ouvrir le tableau de bord : {adresse}/learner-success")
        corps.append("")
    corps.append(
        "Enregistrer une intervention referme l'alerte : elle sort de votre "
        "liste à traiter."
    )

    return Message(
        destinataire=mentor.email,
        mentor_id=mentor.mentor_id,
        sujet=sujet,
        texte="\n".join(corps),
        alertes=list(alertes),
    )


def preparer(rapport: RapportScan, mentors: Any) -> list[Message]:
    """Repartit les alertes du scan entre les mentors concernes.

    Un apprenant peut relever de plusieurs mentors (cohortes partagees) : chacun
    recoit alors le signalement. Un mentor sans adresse est ignore, sans erreur
    -- il verra ses alertes dans l'application comme avant.
    """
    a_notifier = rapport.ouvertes + rapport.aggravees
    if not a_notifier:
        return []

    messages: list[Message] = []
    for mentor in mentors.lister():
        if not getattr(mentor, "email", None):
            continue
        cohortes = {c.casefold() for c in mentor.cohortes}
        siennes = [a for a in a_notifier if a.cohorte.casefold() in cohortes]
        if siennes:
            messages.append(rediger(mentor, siennes))
    return messages


def _vers_mime(message: Message) -> EmailMessage:
    """Message SMTP complet : sans en-tetes, la plupart des boites le classent
    en indesirable, ou l'affichent sans objet ni expediteur lisible."""
    mail = EmailMessage()
    mail["From"] = expediteur()
    mail["To"] = message.destinataire
    mail["Subject"] = message.sujet
    mail.set_content(message.texte)
    return mail


def envoyer_smtp(message: Message) -> None:
    """Envoie via un serveur SMTP. Leve en cas d'echec.

    STARTTLS systematique : les identifiants ne partent jamais en clair, meme
    sur un reseau de confiance.
    """
    hote = _variable(VARIABLE_SMTP_HOTE)
    port = int(_variable(VARIABLE_SMTP_PORT) or PORT_SMTP_DEFAUT)
    utilisateur = _variable(VARIABLE_SMTP_UTILISATEUR)
    mot_de_passe = _variable(VARIABLE_SMTP_MOT_DE_PASSE)

    with smtplib.SMTP(hote, port, timeout=DELAI_ENVOI) as serveur:
        serveur.starttls(context=ssl.create_default_context())
        if utilisateur and mot_de_passe:
            serveur.login(utilisateur, mot_de_passe)
        serveur.send_message(_vers_mime(message))


def envoyer(message: Message) -> None:
    """Envoie un message via Resend. Leve en cas d'echec HTTP."""
    corps = json.dumps(
        {
            "from": expediteur(),
            "to": [message.destinataire],
            "subject": message.sujet,
            "text": message.texte,
        }
    ).encode("utf-8")

    requete = urllib.request.Request(
        URL_RESEND,
        data=corps,
        headers={
            "Authorization": f"Bearer {cle_api()}",
            "Content-Type": "application/json",
        },
        method="POST",
    )
    with urllib.request.urlopen(requete, timeout=DELAI_ENVOI) as reponse:
        reponse.read()


def transport() -> tuple[Callable[[Message], None] | None, str | None]:
    """Fonction d'envoi a utiliser, ou la raison pour laquelle il n'y en a pas.

    SMTP passe devant : quand les deux sont configures, c'est le canal le plus
    direct, sans intermediaire a qui les donnees des apprenants transitent.
    """
    if smtp_configure():
        return envoyer_smtp, None
    if cle_api() is not None:
        return envoyer, None
    return None, (
        f"aucun transport configure ({VARIABLE_SMTP_HOTE} ou {VARIABLE_CLE}) : "
        "notifications desactivees"
    )


def notifier(
    rapport: RapportScan,
    mentors: Any,
    envoi: Callable[[Message], None] | None = None,
) -> RapportNotifications:
    """Prévient par mail les mentors concernes par ce scan.

    `envoi` est injectable : les tests verifient le contenu des messages sans
    toucher au reseau, et un troisieme canal (WhatsApp, SMS) se brancherait ici
    sans rien changer au reste.
    """
    if rapport.premier_passage:
        # Le passage de reference ne signale rien : il n'y a rien a annoncer,
        # et un mail « 0 apprenant » serait le pire premier contact possible.
        return RapportNotifications(raison="premier passage : aucun signalement")

    if envoi is None:
        envoi, indisponible = transport()
        if envoi is None:
            # Rien pour expedier : on rend les messages rediges plutot que de
            # les jeter. L'appelant les envoie avec ses propres moyens, ou les
            # ignore -- dans les deux cas, aucun signalement n'est perdu.
            return RapportNotifications(
                raison=indisponible, a_envoyer=preparer(rapport, mentors)
            )

    messages = preparer(rapport, mentors)
    if not messages:
        return RapportNotifications(raison="aucun mentor a prevenir")

    resultat = RapportNotifications()
    for message in messages:
        try:
            envoi(message)
        except (urllib.error.URLError, smtplib.SMTPException, OSError, ValueError) as erreur:
            # Un mail perdu ne doit pas faire perdre l'alerte : elle est deja
            # enregistree, le mentor la verra dans l'application.
            resultat.echecs += 1
            resultat.raison = f"echec d'envoi : {erreur}"
            continue
        resultat.envoyes += 1
        resultat.destinataires.append(message.destinataire)

    return resultat
