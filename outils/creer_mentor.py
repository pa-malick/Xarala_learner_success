"""Cree un compte mentor, ou remet son mot de passe a zero.

Il n'y a **pas** de route d'inscription dans l'API, et c'est voulu : un compte
mentor donne acces aux donnees d'apprenants reels, il se donne, il ne se prend
pas. Ce script est donc le seul chemin -- et pour le lancer, il faut deja avoir
acces au serveur ou au depot.

Il ecrit la ou l'API lit : dans PostgreSQL si `DATABASE_URL` est definie, dans
`data/mentors.csv` sinon. Aucune raison de se demander lequel des deux : le
script le dit avant d'ecrire.

    # Creer un mentor (le script pose les questions)
    python -m outils.creer_mentor

    # Ou tout donner d'un coup
    python -m outils.creer_mentor --identifiant fatou.sarr --nom "Fatou Sarr" \\
                           --cohortes "Data Analyse - Dakar 2025"

    # Mot de passe oublie : on en remet un
    python -m outils.creer_mentor --reinitialiser fatou.sarr

    # Adresse de notification d'un mentor existant (vide = la retirer)
    python -m outils.creer_mentor --changer-email fatou.sarr \\
                           --email fatou.sarr@xarala.sn

`--generer` tire un mot de passe au hasard et l'affiche une seule fois. C'est
le mode conseille : rien ne reste dans l'historique du terminal, contrairement
a `--mot-de-passe`. L'un des deux est obligatoire des que le script recoit des
arguments -- il ne pose de questions que lance seul.
"""

from __future__ import annotations

import argparse
import getpass
import secrets
import string
import sys

from model.mentors import (
    LONGUEUR_MOT_DE_PASSE_MINIMALE,
    MentorDejaExistant,
    MentorIntrouvable,
    SaisieInvalide,
)

# Sans caracteres ambigus (l/1/I, O/0) : ce mot de passe se transmet souvent a
# l'oral ou par message, et « zero ou O ? » fait perdre plus de temps que les
# deux bits gagnes.
ALPHABET = (
    string.ascii_lowercase.replace("l", "").replace("o", "")
    + string.ascii_uppercase.replace("I", "").replace("O", "")
    + "23456789"
)


def mot_de_passe_temporaire(longueur: int = 14) -> str:
    return "".join(secrets.choice(ALPHABET) for _ in range(longueur))


def depot():
    """Le referentiel que l'API utilise, PostgreSQL ou CSV.

    On passe par `api.main.get_mentors` plutot que de refaire le choix ici :
    ecrire ailleurs que la ou l'API lit serait le pire des bugs possibles.
    """
    from api.main import get_mentors

    return get_mentors()


def _stockage() -> str:
    from db import connexion as base

    return f"PostgreSQL ({base.url()})" if base.est_configuree() else "data/mentors.csv"


def _sans_terminal(manquant: str) -> None:
    """Interrompt proprement plutot que de lire une saisie qui n'arrivera pas.

    Le script tourne aussi bien a la main que depuis un autre script ou une
    tache planifiee. Sans reponse possible, `input()` leve un EOFError
    illisible : on dit plutot quel argument ajouter.
    """
    raise SystemExit(
        f"Aucune reponse possible pour {manquant} : pas de saisie disponible. "
        "Passez-le en argument (voir --help). Rien n'a ete ecrit."
    )


def _demander(question: str, manquant: str, defaut: str = "") -> str:
    """Pose une question, ou explique quel argument fournir si personne ne repond.

    On attrape EOFError plutot que de tester `isatty()` : selon le terminal,
    l'entree peut se declarer interactive tout en etant vide. Le seul test
    fiable est de lire et de voir ce qui arrive.
    """
    try:
        reponse = input(f"{question}{f' [{defaut}]' if defaut else ''} : ").strip()
    except EOFError:
        _sans_terminal(manquant)
    return reponse or defaut


def _demander_mot_de_passe() -> str:
    """Mot de passe saisi deux fois, jamais affiche, ou tire au hasard.

    Sans terminal (script appele par un autre script, tache planifiee), on
    n'attend pas une saisie qui n'arrivera jamais : on dit quoi faire.
    """
    try:
        premier = getpass.getpass(
            f"Mot de passe ({LONGUEUR_MOT_DE_PASSE_MINIMALE} caracteres min., "
            "vide = en generer un) : "
        )
    except EOFError:
        raise SystemExit(
            "Aucune saisie possible pour le mot de passe. Ajoutez --generer "
            "pour en tirer un au hasard, ou --mot-de-passe pour le fournir."
        ) from None
    if not premier:
        return ""
    if premier != getpass.getpass("Confirmer le mot de passe : "):
        raise SystemExit("Les deux saisies different. Rien n'a ete ecrit.")
    return premier


def _cohortes_connues(mentors) -> list[str]:
    """Cohortes deja attribuees a au moins un mentor, pour guider la saisie."""
    return sorted({c for m in mentors.lister() for c in m.cohortes})


def _resoudre_mot_de_passe(arguments) -> tuple[str, bool]:
    """Le mot de passe a poser, et s'il a ete genere (donc a afficher).

    Le mot de passe n'est demande qu'en mode pleinement interactif (le script
    lance sans aucun argument). Des qu'il y a des arguments, il faut --generer
    ou --mot-de-passe : `getpass` lit la console directement et resterait
    bloque indefiniment dans un script ou une tache planifiee, sans message.
    """
    if arguments.generer:
        return mot_de_passe_temporaire(), True
    if arguments.mot_de_passe:
        return arguments.mot_de_passe, False

    if arguments.identifiant or arguments.reinitialiser:
        raise SystemExit(
            "Precisez le mot de passe : --generer pour en tirer un au hasard "
            "(conseille), ou --mot-de-passe pour le fournir. Rien n'a ete ecrit."
        )

    saisi = _demander_mot_de_passe()
    return (saisi, False) if saisi else (mot_de_passe_temporaire(), True)


def creer(arguments, mentors) -> None:
    identifiant = arguments.identifiant or _demander(
        "Identifiant (ex. fatou.sarr)", "l'identifiant"
    )

    # Verifie avant de poser les autres questions : personne n'a envie de
    # saisir un nom, des cohortes et un mot de passe pour s'entendre dire a la
    # fin que l'identifiant etait deja pris.
    if mentors.obtenir(identifiant.strip().casefold()) is not None:
        raise MentorDejaExistant(identifiant.strip().casefold())

    nom = arguments.nom or _demander("Nom complet", "le nom")

    # L'adresse ne sert qu'aux notifications : un mentor sans adresse travaille
    # normalement, il n'est simplement pas prevenu par mail.
    email = arguments.email
    if email is None:
        email = _demander("Adresse e-mail (vide = pas de notification)", "l'e-mail")

    cohortes = arguments.cohortes
    if cohortes is None:
        connues = _cohortes_connues(mentors)
        if connues:
            print("\nCohortes connues :")
            for cohorte in connues:
                print(f"  - {cohorte}")
        saisie = _demander(
            "\nCohortes attribuees (separees par ' | ', vide = aucune)",
            "les cohortes",
        )
        cohortes = [c.strip() for c in saisie.split("|") if c.strip()]

    mot_de_passe, genere = _resoudre_mot_de_passe(arguments)
    mentor = mentors.creer(identifiant, nom, mot_de_passe, cohortes)

    print(f"\nMentor cree dans {_stockage()}")
    print(f"  identifiant : {mentor.mentor_id}")
    print(f"  nom         : {mentor.nom}")
    print(f"  cohortes    : {', '.join(mentor.cohortes) or '(aucune)'}")
    _afficher_mot_de_passe(mot_de_passe, genere)


def changer_email(arguments, mentors) -> None:
    """Renseigne l'adresse d'un mentor deja cree.

    Utile apres coup : les mentors importes avant l'arrivee des notifications
    n'ont pas d'adresse, et sans elle le scan ne leur prepare aucun mail.
    """
    identifiant = arguments.changer_email
    email = arguments.email
    if email is None:
        email = _demander(
            "Adresse e-mail (vide = retirer l'adresse)", "l'e-mail"
        )

    mentor = mentors.changer_email(identifiant, email)

    print(f"\nAdresse mise a jour dans {_stockage()}")
    print(f"  identifiant : {mentor.mentor_id}")
    print(f"  e-mail      : {mentor.email or '(aucun, pas de notification)'}")


def reinitialiser(arguments, mentors) -> None:
    identifiant = arguments.reinitialiser
    mot_de_passe, genere = _resoudre_mot_de_passe(arguments)
    mentor = mentors.changer_mot_de_passe(identifiant, mot_de_passe)

    print(f"\nMot de passe remplace dans {_stockage()}")
    print(f"  identifiant : {mentor.mentor_id}")
    _afficher_mot_de_passe(mot_de_passe, genere)


def _afficher_mot_de_passe(mot_de_passe: str, genere: bool) -> None:
    if genere:
        print(f"  mot de passe : {mot_de_passe}")
        print("\n  A transmettre au mentor : il ne sera plus jamais affiche.")
    else:
        print("  mot de passe : celui que vous avez saisi")
    # Les jetons deja emis restent valables jusqu'a leur expiration : le dire
    # evite de croire qu'un changement de mot de passe deconnecte quelqu'un.
    print("  Note : les sessions ouvertes restent valables jusqu'a expiration (12 h).")


def main() -> None:
    parseur = argparse.ArgumentParser(
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parseur.add_argument("--identifiant", help="ex. fatou.sarr")
    parseur.add_argument("--nom", help='ex. "Fatou Sarr"')
    parseur.add_argument(
        "--email",
        help="adresse pour les notifications d'alertes. Sans elle, le mentor "
        "voit ses alertes dans l'application mais ne recoit aucun mail.",
    )
    parseur.add_argument(
        "--cohortes",
        type=lambda v: [c.strip() for c in v.split("|") if c.strip()],
        help="cohortes attribuees, separees par '|'",
    )
    parseur.add_argument(
        "--mot-de-passe",
        dest="mot_de_passe",
        help="a eviter : reste dans l'historique du terminal. Sans lui, le "
        "script le demande ou en genere un.",
    )
    parseur.add_argument(
        "--generer",
        action="store_true",
        help="tire un mot de passe au hasard et l'affiche une fois "
        "(conseille : rien ne reste dans l'historique du terminal)",
    )
    parseur.add_argument(
        "--reinitialiser",
        metavar="IDENTIFIANT",
        help="ne cree rien : remplace le mot de passe d'un mentor existant",
    )
    parseur.add_argument(
        "--changer-email",
        dest="changer_email",
        metavar="IDENTIFIANT",
        help="ne cree rien : renseigne l'adresse de notification d'un mentor "
        "existant. La valeur vient de --email ; vide, elle retire l'adresse.",
    )
    arguments = parseur.parse_args()

    mentors = depot()
    print(f"Stockage : {_stockage()}\n")

    try:
        if arguments.changer_email:
            changer_email(arguments, mentors)
        elif arguments.reinitialiser:
            reinitialiser(arguments, mentors)
        else:
            creer(arguments, mentors)
    except MentorDejaExistant as erreur:
        raise SystemExit(
            f"L'identifiant '{erreur}' est deja pris. "
            f"Pour lui remettre un mot de passe : "
            f"python -m outils.creer_mentor --reinitialiser {erreur}"
        ) from None
    except MentorIntrouvable as erreur:
        raise SystemExit(f"Aucun mentor '{erreur}'. Rien n'a ete modifie.") from None
    except SaisieInvalide as erreur:
        raise SystemExit(f"{erreur}\nRien n'a ete ecrit.") from None
    finally:
        from db import connexion as base

        # Sans cela les threads du pool survivent au script et psycopg proteste.
        base.fermer_pool()


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\nAnnule. Rien n'a ete ecrit.")
        sys.exit(1)
