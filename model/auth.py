"""Authentification des mentors : mot de passe hache et jeton signe.

Deux briques independantes, volontairement sans dependance au stockage :

- le **mot de passe** est verifie contre un hachage bcrypt ; le mot de passe en
  clair n'est jamais conserve, ni en memoire au-dela de la verification, ni en
  base ;
- le **jeton** est un JWT signe (HS256) qui porte l'identifiant du mentor. Le
  serveur n'a donc pas de session a stocker : il relit le jeton a chaque appel.

Le referentiel (CSV aujourd'hui, PostgreSQL demain) appelle ces fonctions ; il
ne connait rien de bcrypt ni de JWT.
"""

from __future__ import annotations

import os
from datetime import datetime, timedelta, timezone

import bcrypt
import jwt

ALGORITHME = "HS256"

# Duree de vie d'un jeton. Assez longue pour une journee de suivi, assez courte
# pour qu'un jeton egare cesse de valoir quelque chose.
DUREE_JETON = timedelta(hours=12)

# Secret de developpement : utilisable en local et dans les tests, jamais en
# production. `secret_configure()` dit si l'environnement fournit le vrai.
SECRET_DEVELOPPEMENT = "learner-success-secret-de-developpement"

VARIABLE_SECRET = "LEARNER_SUCCESS_SECRET"


# Hachage d'un mot de passe qu'aucun mentor n'utilise. Sert de comparaison de
# repli quand l'identifiant est inconnu : bcrypt travaille alors le meme temps
# que pour un mentor existant.
HACHAGE_LEURRE = (
    "$2b$12$C6UzMDM.H6dfI/f/IKcEe.Le0LnMcv3DiF6Fs.Qqvr2Aq7RQ.tqcW"
)


class JetonInvalide(Exception):
    """Jeton absent, mal signe, expire ou sans identifiant exploitable."""


def secret() -> str:
    """Secret de signature, surchargeable via LEARNER_SUCCESS_SECRET."""
    return os.environ.get(VARIABLE_SECRET) or SECRET_DEVELOPPEMENT


def secret_configure() -> bool:
    """False quand le secret de developpement sert encore : a signaler au demarrage."""
    return bool(os.environ.get(VARIABLE_SECRET))


# En dessous de cette longueur, signer en HS256 ne protege plus grand-chose :
# la RFC 7518 demande une cle au moins aussi longue que le condensat, soit 32
# octets pour SHA-256.
LONGUEUR_SECRET_MINIMALE = 32


def faiblesse_du_secret() -> str | None:
    """Decrit le probleme quand le secret configure ne protege rien, sinon None.

    Un secret absent se remarque : le demarrage le signale. Un secret present
    mais devinable ne se remarque nulle part -- l'API signe et verifie sans
    broncher, et rien ne dit que n'importe qui peut forger un jeton valide.
    C'est exactement ce qui s'est produit en ligne : la phrase qui *decrit* la
    variable dans le fichier de deploiement avait ete recopiee a sa place.
    """
    valeur = os.environ.get(VARIABLE_SECRET)
    if not valeur:
        # Absence deja signalee par secret_configure() : rien a ajouter.
        return None
    if len(valeur) < LONGUEUR_SECRET_MINIMALE:
        return (
            f"il ne fait que {len(valeur)} caracteres, contre "
            f"{LONGUEUR_SECRET_MINIMALE} attendus au minimum"
        )
    if " " in valeur:
        # Un secret tire au hasard n'a jamais d'espace : c'est une phrase, et
        # une phrase se devine.
        return "il contient des espaces : c'est une phrase, pas un secret"
    return None


# --- Mots de passe -----------------------------------------------------------


def hacher(mot_de_passe: str) -> str:
    """Hachage bcrypt, sel compris, pret a etre stocke tel quel."""
    return bcrypt.hashpw(mot_de_passe.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def verifier_mot_de_passe(mot_de_passe: str, hachage: str) -> bool:
    """Compare un mot de passe a son hachage, sans jamais lever sur un hash invalide.

    Un hachage vide ou mal forme (colonne absente, ligne CSV incomplete) doit
    refuser la connexion, pas faire tomber l'API en erreur 500.
    """
    if not mot_de_passe or not hachage:
        return False
    try:
        return bcrypt.checkpw(mot_de_passe.encode("utf-8"), hachage.encode("utf-8"))
    except ValueError:
        return False


# --- Jetons ------------------------------------------------------------------


def creer_jeton(mentor_id: str, duree: timedelta = DUREE_JETON) -> str:
    """Jeton signe portant l'identifiant du mentor et sa date d'expiration."""
    emis_le = datetime.now(timezone.utc)
    charge = {
        "sub": mentor_id,
        "iat": emis_le,
        "exp": emis_le + duree,
    }
    return jwt.encode(charge, secret(), algorithm=ALGORITHME)


def lire_jeton(jeton: str) -> str:
    """Identifiant du mentor porte par le jeton. Leve JetonInvalide sinon."""
    try:
        charge = jwt.decode(jeton, secret(), algorithms=[ALGORITHME])
    except jwt.ExpiredSignatureError as erreur:
        raise JetonInvalide("Jeton expire") from erreur
    except jwt.InvalidTokenError as erreur:
        raise JetonInvalide("Jeton invalide") from erreur

    mentor_id = charge.get("sub")
    if not mentor_id:
        raise JetonInvalide("Jeton sans identifiant de mentor")
    return str(mentor_id)


def duree_en_secondes(duree: timedelta = DUREE_JETON) -> int:
    return int(duree.total_seconds())
