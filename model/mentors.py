"""Association mentors -> cohortes -> apprenants.

Un apprenant appartient deja a une cohorte (colonne `cohorte` du dataset). Il
suffit donc de rattacher chaque mentor a ses cohortes pour savoir quels
apprenants il a le droit de consulter : la chaine mentor -> cohorte -> apprenant
est complete.
"""

from __future__ import annotations

import os
import re
import threading
from dataclasses import dataclass
from pathlib import Path

import pandas as pd

from model.auth import HACHAGE_LEURRE, hacher, verifier_mot_de_passe

RACINE_PROJET = Path(__file__).resolve().parent.parent
CHEMIN_CSV_DEFAUT = RACINE_PROJET / "data" / "mentors.csv"

COLONNES_ATTENDUES = ["mentor_id", "nom", "cohortes"]

# Le hachage du mot de passe est facultatif dans le CSV : un referentiel qui
# n'en a pas encore refuse simplement toute connexion, sans casser la lecture.
COLONNE_MOT_DE_PASSE = "mot_de_passe_hash"

# L'adresse est facultative elle aussi : elle ne sert qu'aux notifications par
# mail. Un mentor sans adresse travaille normalement, il n'est simplement pas
# prevenu hors de l'application.
COLONNE_EMAIL = "email"

# Un mentor suit souvent plusieurs cohortes : elles tiennent dans une seule
# colonne, separees par une barre verticale (absente des noms de cohorte).
SEPARATEUR_COHORTES = "|"

# Cle : le chemin ET la date de derniere modification. Le referentiel des
# mentors change pendant que l'API tourne (creation de compte, mot de passe
# remis a zero) : sans la date, il faudrait redemarrer l'API pour qu'un
# nouveau mentor puisse se connecter.
_cache: dict[tuple[Path, float], pd.DataFrame] = {}

# Un identifiant sert dans une URL, dans un jeton et comme cle de jointure :
# on le veut sobre. Minuscules, chiffres, point, tiret et souligne.
MOTIF_IDENTIFIANT = re.compile(r"^[a-z0-9][a-z0-9._-]{1,59}$")

# Assez long pour ne pas tomber en quelques secondes, assez court pour rester
# dictable au telephone a un mentor qui doit se connecter.
LONGUEUR_MOT_DE_PASSE_MINIMALE = 8

# Le CSV est relu a chaque appel mais reecrit en entier : deux ecritures
# simultanees se perdraient l'une l'autre.
_verrou = threading.Lock()


class MentorIntrouvable(Exception):
    """L'identifiant de mentor fourni ne correspond a aucun mentor connu."""


class IdentifiantsInvalides(Exception):
    """Identifiant inconnu ou mot de passe incorrect.

    Une seule exception pour les deux cas : distinguer les deux reviendrait a
    confirmer a un inconnu qu'un identifiant existe.
    """


class MentorDejaExistant(Exception):
    """Cet identifiant est deja pris."""


class SaisieInvalide(ValueError):
    """Identifiant mal forme, nom vide, mot de passe trop court, adresse invalide."""


# Verification volontairement minimale : un arobase entoure de texte, sans
# espace. Valider une adresse plus finement rejette des adresses valides, et la
# seule preuve qu'une adresse existe reste le mail qui arrive.
MOTIF_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def valider_email(email: str) -> str:
    """Adresse nettoyee, ou leve. Une chaine vide retire l'adresse."""
    email = (email or "").strip()
    if not email:
        return ""
    if not MOTIF_EMAIL.match(email):
        raise SaisieInvalide(
            f"Adresse invalide : '{email}'. Attendu : nom@domaine.tld"
        )
    return email


def valider_saisie(mentor_id: str, nom: str, mot_de_passe: str) -> None:
    """Refuse une saisie avant toute ecriture, avec un message utilisable.

    Les trois controles sont faits ici, et pas dans le script d'administration :
    ils valent quel que soit le stockage, CSV comme PostgreSQL.
    """
    if not MOTIF_IDENTIFIANT.match(mentor_id):
        raise SaisieInvalide(
            f"Identifiant invalide : '{mentor_id}'. Attendu : 2 a 60 caracteres, "
            "minuscules, chiffres, point, tiret ou souligne (ex. fatou.sarr)."
        )
    if not nom.strip():
        raise SaisieInvalide("Le nom ne peut pas etre vide.")
    if len(mot_de_passe) < LONGUEUR_MOT_DE_PASSE_MINIMALE:
        raise SaisieInvalide(
            f"Mot de passe trop court : {LONGUEUR_MOT_DE_PASSE_MINIMALE} "
            "caracteres minimum."
        )


@dataclass(frozen=True)
class Mentor:
    mentor_id: str
    nom: str
    cohortes: list[str]

    # Destinataire des notifications. None quand le referentiel n'en porte
    # pas : la detection saute alors ce mentor plutot que d'echouer.
    email: str | None = None

    # Jamais expose par l'API : les schemas de sortie ne reprennent que les
    # trois premiers champs.
    mot_de_passe_hash: str = ""


def chemin_csv() -> Path:
    """Chemin du CSV, surchargeable via LEARNER_SUCCESS_MENTORS."""
    surcharge = os.environ.get("LEARNER_SUCCESS_MENTORS")
    return Path(surcharge) if surcharge else CHEMIN_CSV_DEFAUT


def vider_cache() -> None:
    _cache.clear()


def charger_mentors(chemin: Path | str | None = None) -> pd.DataFrame:
    chemin = Path(chemin) if chemin else chemin_csv()

    if not chemin.exists():
        raise FileNotFoundError(f"Referentiel des mentors introuvable : {chemin}")

    cle = (chemin, chemin.stat().st_mtime)
    if cle in _cache:
        return _cache[cle]

    df = pd.read_csv(chemin)

    manquantes = [c for c in COLONNES_ATTENDUES if c not in df.columns]
    if manquantes:
        raise ValueError(f"Colonnes manquantes dans {chemin} : {manquantes}")

    df["mentor_id"] = df["mentor_id"].astype(str)
    # Une cellule vide devient NaN, dont le str() vaut "nan" : sans ce
    # remplissage, un mentor sans cohorte se verrait attribuer une cohorte
    # fantome nommee "nan".
    df["cohortes"] = df["cohortes"].fillna("").astype(str)

    for colonne in (COLONNE_MOT_DE_PASSE, COLONNE_EMAIL):
        if colonne not in df.columns:
            df[colonne] = ""
        df[colonne] = df[colonne].fillna("").astype(str)

    _cache[cle] = df
    return df


class MentorRepository:
    """Referentiel des mentors et des cohortes qui leur sont attribuees."""

    def __init__(self, chemin_csv: Path | str | None = None) -> None:
        self._chemin_csv = chemin_csv

    def _df(self) -> pd.DataFrame:
        return charger_mentors(self._chemin_csv)

    @staticmethod
    def _decouper(cohortes: str) -> list[str]:
        return [c.strip() for c in str(cohortes).split(SEPARATEUR_COHORTES) if c.strip()]

    def obtenir(self, mentor_id: str) -> Mentor | None:
        df = self._df()
        correspondances = df[df["mentor_id"].str.casefold() == mentor_id.casefold()]
        if correspondances.empty:
            return None

        return self._vers_mentor(correspondances.iloc[0])

    def lister(self) -> list[Mentor]:
        return [
            self._vers_mentor(ligne)
            for _, ligne in self._df().sort_values("mentor_id").iterrows()
        ]

    def _vers_mentor(self, ligne) -> Mentor:
        return Mentor(
            mentor_id=str(ligne["mentor_id"]),
            nom=str(ligne["nom"]),
            cohortes=self._decouper(ligne["cohortes"]),
            email=str(ligne.get(COLONNE_EMAIL, "") or "").strip() or None,
            mot_de_passe_hash=str(ligne.get(COLONNE_MOT_DE_PASSE, "") or ""),
        )

    # --- Ecritures ------------------------------------------------------

    def _ecrire(self, df: pd.DataFrame) -> None:
        """Reecrit le CSV et vide le cache : la lecture suivante voit le neuf."""
        chemin = Path(self._chemin_csv) if self._chemin_csv else chemin_csv()
        df.to_csv(chemin, index=False, encoding="utf-8", lineterminator="\n")
        vider_cache()

    def creer(
        self,
        mentor_id: str,
        nom: str,
        mot_de_passe: str,
        cohortes: list[str] | None = None,
        email: str | None = None,
    ) -> Mentor:
        """Ajoute un mentor au referentiel. Leve si l'identifiant est pris."""
        mentor_id = mentor_id.strip().casefold()
        nom = nom.strip()
        valider_saisie(mentor_id, nom, mot_de_passe)

        with _verrou:
            if self.obtenir(mentor_id) is not None:
                raise MentorDejaExistant(mentor_id)

            ligne = {
                "mentor_id": mentor_id,
                "nom": nom,
                "cohortes": SEPARATEUR_COHORTES.join(cohortes or []),
                COLONNE_EMAIL: (email or "").strip(),
                COLONNE_MOT_DE_PASSE: hacher(mot_de_passe),
            }
            df = self._df().copy()
            self._ecrire(pd.concat([df, pd.DataFrame([ligne])], ignore_index=True))

        return self.obtenir(mentor_id)

    def changer_email(self, mentor_id: str, email: str) -> Mentor:
        """Renseigne ou retire l'adresse de notification d'un mentor existant."""
        email = valider_email(email)

        with _verrou:
            if self.obtenir(mentor_id) is None:
                raise MentorIntrouvable(mentor_id)

            df = self._df().copy()
            cible = df["mentor_id"].str.casefold() == mentor_id.casefold()
            df.loc[cible, COLONNE_EMAIL] = email
            self._ecrire(df)

        return self.obtenir(mentor_id)

    def changer_mot_de_passe(self, mentor_id: str, mot_de_passe: str) -> Mentor:
        """Remplace le mot de passe d'un mentor existant.

        L'ancien mot de passe n'est pas demande : cette methode sert a un
        administrateur qui a deja acces au referentiel, pas au mentor lui-meme.
        """
        if len(mot_de_passe) < LONGUEUR_MOT_DE_PASSE_MINIMALE:
            raise SaisieInvalide(
                f"Mot de passe trop court : {LONGUEUR_MOT_DE_PASSE_MINIMALE} "
                "caracteres minimum."
            )

        with _verrou:
            if self.obtenir(mentor_id) is None:
                raise MentorIntrouvable(mentor_id)

            df = self._df().copy()
            cible = df["mentor_id"].str.casefold() == mentor_id.casefold()
            df.loc[cible, COLONNE_MOT_DE_PASSE] = hacher(mot_de_passe)
            self._ecrire(df)

        return self.obtenir(mentor_id)

    def authentifier(self, mentor_id: str, mot_de_passe: str) -> Mentor:
        """Mentor correspondant au couple identifiant / mot de passe.

        Leve IdentifiantsInvalides si l'un des deux ne convient pas. Un
        identifiant inconnu est compare a un hachage leurre : la verification
        bcrypt a lieu dans tous les cas, et le temps de reponse ne trahit donc
        pas l'existence du mentor.
        """
        mentor = self.obtenir(mentor_id)
        hachage = mentor.mot_de_passe_hash if mentor else ""
        correct = verifier_mot_de_passe(mot_de_passe, hachage or HACHAGE_LEURRE)
        if mentor is None or not correct:
            raise IdentifiantsInvalides(mentor_id)
        return mentor

    def cohortes(self, mentor_id: str) -> list[str]:
        """Cohortes attribuees a ce mentor. Leve si le mentor est inconnu."""
        mentor = self.obtenir(mentor_id)
        if mentor is None:
            raise MentorIntrouvable(mentor_id)
        return mentor.cohortes

    def peut_acceder(self, mentor_id: str, cohorte: str) -> bool:
        """Ce mentor a-t-il le droit de consulter cette cohorte ?"""
        autorisees = {c.casefold() for c in self.cohortes(mentor_id)}
        return cohorte.casefold() in autorisees
