"""Depots PostgreSQL : memes interfaces que les depots CSV/JSON.

L'API ne sait pas d'ou viennent les donnees. Chaque classe ici expose
exactement les methodes de son equivalent dans `model/`, avec les memes types
de retour -- c'est ce qui permet de basculer d'un stockage a l'autre sans
toucher a `api/main.py` ni au moteur de scoring.

Le schema ne stocke aucun agregat : les indicateurs viennent de la vue
`apprenant_indicateurs`, et le journal quotidien est reconstitue par requete
depuis `presence`, `connexion` et `module_termine`.
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import date, datetime, timedelta
from typing import Any

from db import connexion as base
from model.auth import HACHAGE_LEURRE, hacher, verifier_mot_de_passe
from model.historique import PERIODE_RECENTE_JOURS
from model.mentors import (
    LONGUEUR_MOT_DE_PASSE_MINIMALE,
    IdentifiantsInvalides,
    Mentor,
    MentorDejaExistant,
    MentorIntrouvable,
    SaisieInvalide,
    valider_saisie,
)
from model.repository import repartition, scorer
from model.scoring import Score
from model.suivi import (
    AucuneSituationOuverte,
    Cause,
    Intervention,
    SituationDejaOuverte,
    SituationTemporaire,
    TypeAction,
)


# --- Apprenants --------------------------------------------------------------


class ApprenantRepositoryPG:
    """Apprenants scores, lus depuis la vue des indicateurs."""

    def __init__(self, reference: date | None = None) -> None:
        self._reference = reference

    @property
    def reference(self) -> date:
        return self._reference or date.today()

    def _lignes(self, conditions: list[str], parametres: list[Any]) -> list[dict[str, Any]]:
        """Lignes de la fonction d'indicateurs, filtrees.

        La date de reference est passee a la fonction : la fenetre de 30 jours
        se calcule depuis elle, pas depuis le jour courant du serveur. C'est ce
        qui rend le resultat reproductible.
        """
        ou = f"WHERE {' AND '.join(conditions)}" if conditions else ""
        with base.curseur() as cur:
            cur.execute(
                f"SELECT * FROM indicateurs_apprenant(%s) {ou} ORDER BY apprenant_id",
                [self.reference, *parametres],
            )
            return cur.fetchall()

    def lister(
        self,
        score: Score | None = None,
        cohorte: str | None = None,
        cohortes: Sequence[str] | None = None,
    ) -> list[dict[str, Any]]:
        conditions: list[str] = []
        parametres: list[Any] = []

        if cohortes is not None:
            # Une liste vide doit ne rien retourner, pas tout retourner : un
            # mentor sans cohorte ne voit personne.
            if not cohortes:
                return []
            conditions.append("LOWER(cohorte) = ANY(%s)")
            parametres.append([c.casefold() for c in cohortes])
        if cohorte is not None:
            conditions.append("LOWER(cohorte) = %s")
            parametres.append(cohorte.casefold())

        apprenants = [scorer(ligne, self.reference) for ligne in self._lignes(conditions, parametres)]
        if score is not None:
            apprenants = [a for a in apprenants if a["score"] == score]
        return apprenants

    def obtenir(self, apprenant_id: str) -> dict[str, Any] | None:
        lignes = self._lignes(["LOWER(apprenant_id) = %s"], [apprenant_id.casefold()])
        return scorer(lignes[0], self.reference) if lignes else None

    def cohortes(self, cohortes: Sequence[str] | None = None) -> list[str]:
        with base.curseur() as cur:
            cur.execute("SELECT nom FROM cohorte ORDER BY nom")
            toutes = [ligne["nom"] for ligne in cur.fetchall()]
        if cohortes is None:
            return toutes
        autorisees = {c.casefold() for c in cohortes}
        return [c for c in toutes if c.casefold() in autorisees]

    def repartition(self, apprenants: list[dict[str, Any]]) -> dict[str, int]:
        return repartition(apprenants)


# --- Activite quotidienne ----------------------------------------------------

# Le journal jour par jour n'existe plus comme table : il se reconstitue.
# Chaque jour observe est une seance de la cohorte de l'apprenant ; la presence
# vient de `presence`, les connexions de `connexion`, et la progression du
# nombre de modules termines a cette date.
_REQUETE_JOURNAL = """
WITH programme AS (
    SELECT c.id AS cohorte_id,
           (SELECT COUNT(*) FROM module m WHERE m.cohorte_id = c.id) AS total_modules
      FROM cohorte c
),
jours AS (
    SELECT s.date, p.present, a.id AS apprenant_id, u.id AS utilisateur_id,
           pr.total_modules
      FROM apprenant a
      JOIN utilisateur u  ON u.id = a.utilisateur_id
      JOIN inscription i  ON i.apprenant_id = a.id AND i.sortie_le IS NULL
      JOIN programme pr   ON pr.cohorte_id = i.cohorte_id
      JOIN seance s       ON s.cohorte_id = i.cohorte_id
      JOIN presence p     ON p.seance_id = s.id AND p.apprenant_id = a.id
     WHERE LOWER(a.reference) = %(reference)s
       AND (%(depuis)s::date IS NULL OR s.date >= %(depuis)s::date)
       AND (%(jusqu_a)s::date IS NULL OR s.date <= %(jusqu_a)s::date)
)
SELECT
    j.date,
    j.present,
    (SELECT COUNT(*) FROM connexion x
      WHERE x.utilisateur_id = j.utilisateur_id
        AND x.connecte_le::date = j.date)                       AS connexions,
    COALESCE(ROUND(100.0 * (
        SELECT COUNT(*) FROM module_termine mt
         WHERE mt.apprenant_id = j.apprenant_id AND mt.termine_le <= j.date
    ) / NULLIF(j.total_modules, 0), 2), 0)                      AS progression
FROM jours j
ORDER BY j.date
"""


class HistoriqueRepositoryPG:
    """Journal d'activite reconstitue depuis la presence et les connexions."""

    def __init__(self, reference: date | None = None) -> None:
        self._reference = reference

    @property
    def reference(self) -> date:
        return self._reference or date.today()

    def journal(
        self,
        apprenant_id: str,
        depuis: date | None = None,
        jusqu_a: date | None = None,
    ) -> list[dict[str, Any]]:
        with base.curseur() as cur:
            cur.execute(
                _REQUETE_JOURNAL,
                {
                    "reference": apprenant_id.casefold(),
                    "depuis": depuis,
                    "jusqu_a": jusqu_a,
                },
            )
            return [
                {
                    "date": ligne["date"],
                    "present": bool(ligne["present"]),
                    "connexions": int(ligne["connexions"]),
                    "progression": float(ligne["progression"]),
                }
                for ligne in cur.fetchall()
            ]

    def activite_recente(
        self, apprenant_id: str, jours: int = PERIODE_RECENTE_JOURS
    ) -> tuple[date, date, list[dict[str, Any]]]:
        fin = self.reference
        debut = fin - timedelta(days=jours - 1)
        return debut, fin, self.journal(apprenant_id, depuis=debut, jusqu_a=fin)

    def activite_depuis(self, apprenant_id: str, depuis: date) -> list[dict[str, Any]]:
        return self.journal(
            apprenant_id, depuis=depuis + timedelta(days=1), jusqu_a=self.reference
        )

    def activite_avant(
        self, apprenant_id: str, avant: date, jours: int
    ) -> list[dict[str, Any]]:
        return self.journal(
            apprenant_id, depuis=avant - timedelta(days=jours - 1), jusqu_a=avant
        )


# --- Mentors -----------------------------------------------------------------


class MentorRepositoryPG:
    """Referentiel des mentors : `utilisateur` joint a `mentor_cohorte`."""

    @staticmethod
    def _vers_mentor(ligne: dict[str, Any]) -> Mentor:
        return Mentor(
            mentor_id=ligne["identifiant"],
            nom=ligne["nom"],
            cohortes=list(ligne["cohortes"] or []),
            mot_de_passe_hash=ligne["mot_de_passe_hash"] or "",
        )

    def _requete(self, condition: str = "", parametres: tuple = ()) -> list[dict[str, Any]]:
        with base.curseur() as cur:
            cur.execute(
                f"""
                SELECT u.identifiant, u.nom, u.mot_de_passe_hash,
                       COALESCE(ARRAY_AGG(c.nom ORDER BY c.nom)
                                FILTER (WHERE c.nom IS NOT NULL), '{{}}') AS cohortes
                  FROM mentor m
                  JOIN utilisateur u      ON u.id = m.utilisateur_id
                  LEFT JOIN mentor_cohorte mc ON mc.mentor_id = m.id
                  LEFT JOIN cohorte c     ON c.id = mc.cohorte_id
                 {condition}
                 GROUP BY u.identifiant, u.nom, u.mot_de_passe_hash
                 ORDER BY u.identifiant
                """,
                parametres,
            )
            return cur.fetchall()

    def obtenir(self, mentor_id: str) -> Mentor | None:
        lignes = self._requete("WHERE LOWER(u.identifiant) = %s", (mentor_id.casefold(),))
        return self._vers_mentor(lignes[0]) if lignes else None

    def lister(self) -> list[Mentor]:
        return [self._vers_mentor(ligne) for ligne in self._requete()]

    def cohortes(self, mentor_id: str) -> list[str]:
        mentor = self.obtenir(mentor_id)
        if mentor is None:
            raise MentorIntrouvable(mentor_id)
        return mentor.cohortes

    def peut_acceder(self, mentor_id: str, cohorte: str) -> bool:
        return cohorte.casefold() in {c.casefold() for c in self.cohortes(mentor_id)}

    # --- Ecritures ------------------------------------------------------

    def creer(
        self,
        mentor_id: str,
        nom: str,
        mot_de_passe: str,
        cohortes: list[str] | None = None,
    ) -> Mentor:
        """Cree l'utilisateur, le mentor et ses rattachements en une transaction.

        Trois tables sont touchees : si l'une echoue, aucune n'est ecrite. C'est
        ce que le CSV ne pouvait pas garantir.
        """
        mentor_id = mentor_id.strip().casefold()
        nom = nom.strip()
        valider_saisie(mentor_id, nom, mot_de_passe)

        if self.obtenir(mentor_id) is not None:
            raise MentorDejaExistant(mentor_id)

        with base.curseur() as cur:
            # Un identifiant peut exister comme utilisateur sans etre mentor
            # (un apprenant, par exemple) : on refuse plutot que de lui greffer
            # un role qu'il n'a pas demande.
            cur.execute(
                "SELECT 1 FROM utilisateur WHERE LOWER(identifiant) = %s",
                (mentor_id,),
            )
            if cur.fetchone() is not None:
                raise MentorDejaExistant(mentor_id)

            cur.execute(
                """
                INSERT INTO utilisateur (identifiant, nom, mot_de_passe_hash)
                VALUES (%s, %s, %s) RETURNING id
                """,
                (mentor_id, nom, hacher(mot_de_passe)),
            )
            utilisateur_id = cur.fetchone()["id"]

            cur.execute(
                "INSERT INTO mentor (utilisateur_id) VALUES (%s) RETURNING id",
                (utilisateur_id,),
            )
            interne = cur.fetchone()["id"]

            for nom_cohorte in cohortes or []:
                cur.execute(
                    """
                    INSERT INTO mentor_cohorte (mentor_id, cohorte_id)
                    SELECT %s, id FROM cohorte WHERE LOWER(nom) = %s
                    ON CONFLICT DO NOTHING
                    """,
                    (interne, nom_cohorte.casefold()),
                )

        return self.obtenir(mentor_id)

    def changer_mot_de_passe(self, mentor_id: str, mot_de_passe: str) -> Mentor:
        """Remplace le mot de passe d'un mentor existant."""
        if len(mot_de_passe) < LONGUEUR_MOT_DE_PASSE_MINIMALE:
            raise SaisieInvalide(
                f"Mot de passe trop court : {LONGUEUR_MOT_DE_PASSE_MINIMALE} "
                "caracteres minimum."
            )
        if self.obtenir(mentor_id) is None:
            raise MentorIntrouvable(mentor_id)

        with base.curseur() as cur:
            cur.execute(
                """
                UPDATE utilisateur SET mot_de_passe_hash = %s
                 WHERE LOWER(identifiant) = %s
                """,
                (hacher(mot_de_passe), mentor_id.casefold()),
            )

        return self.obtenir(mentor_id)

    def authentifier(self, mentor_id: str, mot_de_passe: str) -> Mentor:
        """Identique au referentiel CSV, y compris le hachage leurre.

        Le mot de passe est verifie meme quand le mentor est inconnu : le temps
        de reponse ne doit pas trahir l'existence du compte.
        """
        mentor = self.obtenir(mentor_id)
        hachage = mentor.mot_de_passe_hash if mentor else ""
        correct = verifier_mot_de_passe(mot_de_passe, hachage or HACHAGE_LEURRE)
        if mentor is None or not correct:
            raise IdentifiantsInvalides(mentor_id)

        # `derniere_connexion_le` vit sur l'utilisateur : c'est ici qu'elle se
        # met a jour, a chaque authentification reussie.
        with base.curseur() as cur:
            cur.execute(
                "UPDATE utilisateur SET derniere_connexion_le = now() WHERE LOWER(identifiant) = %s",
                (mentor_id.casefold(),),
            )
            cur.execute(
                """
                INSERT INTO connexion (utilisateur_id)
                SELECT id FROM utilisateur WHERE LOWER(identifiant) = %s
                """,
                (mentor_id.casefold(),),
            )
        return mentor


# --- Suivi mentor ------------------------------------------------------------


class SuiviRepositoryPG:
    """Interventions et situations temporaires, persistees en base.

    C'est ce que le stockage JSON ne pouvait pas offrir : sur Render, le disque
    est ephemere et tout ce qui etait saisi disparaissait au redemarrage.
    """

    @staticmethod
    def _vers_intervention(ligne: dict[str, Any]) -> Intervention:
        return Intervention(
            intervention_id=str(ligne["id"]),
            apprenant_id=ligne["apprenant_id"],
            type_action=TypeAction(ligne["type_action"]),
            date=ligne["enregistree_le"],
            auteur=ligne["auteur"],
            note=ligne["note"],
            cause=Cause(ligne["cause"]) if ligne["cause"] else None,
        )

    @staticmethod
    def _vers_situation(ligne: dict[str, Any]) -> SituationTemporaire:
        return SituationTemporaire(
            situation_id=str(ligne["id"]),
            apprenant_id=ligne["apprenant_id"],
            motif=ligne["motif"],
            note=ligne["note"],
            date_enregistrement=ligne["ouverte_le"],
            date_cloture=ligne["cloturee_le"],
        )

    # --- Interventions ---

    def interventions(self, apprenant_id: str) -> list[Intervention]:
        """Interventions de l'apprenant, de la plus recente a la plus ancienne."""
        with base.curseur() as cur:
            cur.execute(
                """
                SELECT i.id, a.reference AS apprenant_id, i.type_action, i.cause,
                       i.note, i.enregistree_le, u.identifiant AS auteur
                  FROM intervention i
                  JOIN apprenant a   ON a.id = i.apprenant_id
                  JOIN mentor m      ON m.id = i.mentor_id
                  JOIN utilisateur u ON u.id = m.utilisateur_id
                 WHERE LOWER(a.reference) = %s
                 ORDER BY i.enregistree_le DESC, i.id DESC
                """,
                (apprenant_id.casefold(),),
            )
            return [self._vers_intervention(ligne) for ligne in cur.fetchall()]

    def derniere_intervention(self, apprenant_id: str) -> Intervention | None:
        interventions = self.interventions(apprenant_id)
        return interventions[0] if interventions else None

    def enregistrer_intervention(
        self,
        apprenant_id: str,
        type_action: TypeAction,
        auteur: str,
        note: str | None = None,
        cause: Cause | None = None,
        date_intervention: datetime | None = None,
    ) -> Intervention:
        with base.curseur() as cur:
            cur.execute(
                """
                INSERT INTO intervention
                       (apprenant_id, mentor_id, type_action, cause, note, enregistree_le)
                SELECT a.id, m.id, %s, %s, %s, COALESCE(%s, now())
                  FROM apprenant a,
                       mentor m JOIN utilisateur u ON u.id = m.utilisateur_id
                 WHERE LOWER(a.reference) = %s AND LOWER(u.identifiant) = %s
                RETURNING id, type_action, cause, note, enregistree_le
                """,
                (
                    TypeAction(type_action).value,
                    Cause(cause).value if cause else None,
                    note or None,
                    date_intervention,
                    apprenant_id.casefold(),
                    auteur.casefold(),
                ),
            )
            ligne = cur.fetchone()

        if ligne is None:
            # Apprenant ou mentor absent : l'API a deja verifie les deux, donc
            # y arriver signale une incoherence, pas une saisie invalide.
            raise ValueError(
                f"Impossible d'enregistrer l'intervention : apprenant "
                f"'{apprenant_id}' ou mentor '{auteur}' introuvable."
            )

        return self._vers_intervention({**ligne, "apprenant_id": apprenant_id, "auteur": auteur})

    # --- Situations temporaires ---

    def situations(self, apprenant_id: str) -> list[SituationTemporaire]:
        """Situations de l'apprenant, de la plus recente a la plus ancienne."""
        with base.curseur() as cur:
            cur.execute(
                """
                SELECT s.id, a.reference AS apprenant_id, s.motif, s.note,
                       s.ouverte_le, s.cloturee_le
                  FROM situation_temporaire s
                  JOIN apprenant a ON a.id = s.apprenant_id
                 WHERE LOWER(a.reference) = %s
                 ORDER BY s.ouverte_le DESC, s.id DESC
                """,
                (apprenant_id.casefold(),),
            )
            return [self._vers_situation(ligne) for ligne in cur.fetchall()]

    def situation_en_cours(self, apprenant_id: str) -> SituationTemporaire | None:
        return next((s for s in self.situations(apprenant_id) if s.en_cours), None)

    def ouvrir_situation(
        self, apprenant_id: str, motif: str, note: str | None = None
    ) -> SituationTemporaire:
        import psycopg

        try:
            with base.curseur() as cur:
                cur.execute(
                    """
                    INSERT INTO situation_temporaire (apprenant_id, motif, note)
                    SELECT a.id, %s, %s FROM apprenant a WHERE LOWER(a.reference) = %s
                    RETURNING id, motif, note, ouverte_le, cloturee_le
                    """,
                    (motif, note or None, apprenant_id.casefold()),
                )
                ligne = cur.fetchone()
        except psycopg.errors.UniqueViolation as erreur:
            # L'index partiel `situation_ouverte_unique` a parle : c'est la base
            # qui garantit la regle, pas une verification prealable en Python.
            raise SituationDejaOuverte(apprenant_id) from erreur

        if ligne is None:
            raise ValueError(f"Apprenant '{apprenant_id}' introuvable.")

        return self._vers_situation({**ligne, "apprenant_id": apprenant_id})

    def cloturer_situation(self, apprenant_id: str) -> SituationTemporaire:
        with base.curseur() as cur:
            cur.execute(
                """
                UPDATE situation_temporaire s
                   SET cloturee_le = now()
                  FROM apprenant a
                 WHERE a.id = s.apprenant_id
                   AND LOWER(a.reference) = %s
                   AND s.cloturee_le IS NULL
                RETURNING s.id, s.motif, s.note, s.ouverte_le, s.cloturee_le
                """,
                (apprenant_id.casefold(),),
            )
            ligne = cur.fetchone()

        if ligne is None:
            raise AucuneSituationOuverte(apprenant_id)

        return self._vers_situation({**ligne, "apprenant_id": apprenant_id})
