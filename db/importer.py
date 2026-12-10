"""Charge les CSV et les JSON du MVP dans PostgreSQL.

Le point delicat : les CSV portent des donnees **deja agregees** (nb_absences,
progression en %), alors que le schema aligne ne stocke que la saisie. L'import
fait donc le chemin inverse -- il reconstitue les faits qui produisent ces
agregats :

    historique.csv     ->  seance + presence  (une seance par cohorte et par jour)
    colonne connexions ->  connexion          (une ligne par connexion)
    progression en %   ->  module_termine     (100 modules par cohorte, 1 % chacun)
    projets_livres     ->  livrable

Les indicateurs recalcules par la vue `apprenant_indicateurs` retombent alors
exactement sur les valeurs du CSV : c'est ce que verifient les tests d'import.

Utilisation :

    python -m db.importer            # cree le schema puis importe tout
    python -m db.importer --vider    # repart d'une base vide
"""

from __future__ import annotations

import argparse
import json
from datetime import date, datetime, time, timezone
from pathlib import Path
from typing import Any

import pandas as pd

from db import connexion as base
from model import historique as historique_module
from model import loader
from model import mentors as mentors_module

# Un module par point de pourcentage : la progression du CSV est entiere, donc
# `COUNT(module_termine)` retombe dessus exactement, sans arrondi.
MODULES_PAR_COHORTE = 100

# Le dataset ne depasse pas 5 projets livres par apprenant.
PROJETS_PAR_COHORTE = 5

# Heure conventionnelle donnee aux connexions reconstituees : le CSV ne connait
# que le jour, et seul le jour compte pour le scoring.
HEURE_CONNEXION = time(12, 0, tzinfo=timezone.utc)


def _chemin(defaut: Path, surcharge: Path | str | None) -> Path:
    return Path(surcharge) if surcharge else defaut


# --- Referentiels ------------------------------------------------------------


def importer_cohortes(cur, apprenants: pd.DataFrame) -> dict[str, int]:
    """Cree les cohortes du dataset et retourne leur identifiant par nom."""
    noms = sorted(apprenants["cohorte"].unique().tolist())
    identifiants: dict[str, int] = {}
    for nom in noms:
        cur.execute(
            """
            INSERT INTO cohorte (nom) VALUES (%s)
            ON CONFLICT (nom) DO UPDATE SET nom = EXCLUDED.nom
            RETURNING id
            """,
            (nom,),
        )
        identifiants[nom] = cur.fetchone()["id"]
    return identifiants


def _inserer_utilisateur(
    cur,
    identifiant: str,
    nom: str,
    mot_de_passe_hash: str | None = None,
    derniere_connexion: datetime | None = None,
    email: str | None = None,
) -> int:
    cur.execute(
        """
        INSERT INTO utilisateur
               (identifiant, nom, email, mot_de_passe_hash, derniere_connexion_le)
        VALUES (%s, %s, %s, %s, %s)
        ON CONFLICT (identifiant) DO UPDATE
            SET nom = EXCLUDED.nom,
                email = EXCLUDED.email,
                mot_de_passe_hash = EXCLUDED.mot_de_passe_hash,
                derniere_connexion_le = EXCLUDED.derniere_connexion_le
        RETURNING id
        """,
        (identifiant, nom, email, mot_de_passe_hash, derniere_connexion),
    )
    return cur.fetchone()["id"]


def importer_mentors(cur, cohortes: dict[str, int], chemin: Path | str | None = None) -> int:
    """Cree les comptes mentors et leurs rattachements aux cohortes."""
    df = mentors_module.charger_mentors(chemin)
    total = 0
    for _, ligne in df.iterrows():
        utilisateur_id = _inserer_utilisateur(
            cur,
            identifiant=str(ligne["mentor_id"]),
            nom=str(ligne["nom"]),
            mot_de_passe_hash=str(ligne.get(mentors_module.COLONNE_MOT_DE_PASSE, "") or "") or None,
            email=str(ligne.get(mentors_module.COLONNE_EMAIL, "") or "").strip() or None,
        )
        cur.execute(
            """
            INSERT INTO mentor (utilisateur_id) VALUES (%s)
            ON CONFLICT (utilisateur_id) DO UPDATE SET utilisateur_id = EXCLUDED.utilisateur_id
            RETURNING id
            """,
            (utilisateur_id,),
        )
        mentor_id = cur.fetchone()["id"]

        for nom_cohorte in mentors_module.MentorRepository._decouper(ligne["cohortes"]):
            # Un mentor peut suivre une cohorte absente du dataset d'apprenants :
            # on ne cree pas de cohorte fantome pour autant.
            cohorte_id = cohortes.get(nom_cohorte)
            if cohorte_id is None:
                continue
            cur.execute(
                """
                INSERT INTO mentor_cohorte (mentor_id, cohorte_id) VALUES (%s, %s)
                ON CONFLICT DO NOTHING
                """,
                (mentor_id, cohorte_id),
            )
        total += 1
    return total


def importer_programme(cur, cohortes: dict[str, int]) -> None:
    """Cree les modules et les projets de chaque cohorte.

    Le dataset synthetique n'a pas de programme : on en fabrique un regulier,
    dont le seul role est de servir de denominateur a la progression.
    """
    for nom, cohorte_id in cohortes.items():
        for ordre in range(1, MODULES_PAR_COHORTE + 1):
            cur.execute(
                """
                INSERT INTO module (cohorte_id, intitule, ordre) VALUES (%s, %s, %s)
                ON CONFLICT (cohorte_id, ordre) DO NOTHING
                """,
                (cohorte_id, f"Module {ordre}", ordre),
            )
        for numero in range(1, PROJETS_PAR_COHORTE + 1):
            cur.execute(
                """
                INSERT INTO projet (cohorte_id, intitule) VALUES (%s, %s)
                ON CONFLICT (cohorte_id, intitule) DO NOTHING
                """,
                (cohorte_id, f"Projet {numero}"),
            )


# --- Apprenants et activite --------------------------------------------------


def importer_apprenants(
    cur, apprenants: pd.DataFrame, cohortes: dict[str, int]
) -> dict[str, dict[str, int]]:
    """Cree un utilisateur et un apprenant par ligne, inscrits a leur cohorte.

    Retourne, par reference d'apprenant, ses identifiants internes -- les
    imports suivants en ont tous besoin.
    """
    identifiants: dict[str, dict[str, int]] = {}

    for _, ligne in apprenants.iterrows():
        reference = str(ligne["apprenant_id"])
        derniere = datetime.combine(ligne["derniere_connexion"], HEURE_CONNEXION)

        utilisateur_id = _inserer_utilisateur(
            cur,
            identifiant=reference.casefold(),
            nom=str(ligne["nom"]),
            derniere_connexion=derniere,
        )
        cur.execute(
            """
            INSERT INTO apprenant (utilisateur_id, reference) VALUES (%s, %s)
            ON CONFLICT (reference) DO UPDATE SET utilisateur_id = EXCLUDED.utilisateur_id
            RETURNING id
            """,
            (utilisateur_id, reference),
        )
        apprenant_id = cur.fetchone()["id"]

        cur.execute(
            """
            INSERT INTO inscription (apprenant_id, cohorte_id) VALUES (%s, %s)
            ON CONFLICT DO NOTHING
            """,
            (apprenant_id, cohortes[str(ligne["cohorte"])]),
        )

        identifiants[reference] = {
            "apprenant_id": apprenant_id,
            "utilisateur_id": utilisateur_id,
            "cohorte_id": cohortes[str(ligne["cohorte"])],
        }

    return identifiants


def importer_seances_et_presences(
    cur, historique: pd.DataFrame, apprenants: pd.DataFrame, identifiants: dict
) -> None:
    """Une seance par cohorte et par jour observe, avec la presence de chacun."""
    cohorte_par_reference = {
        str(ligne["apprenant_id"]): str(ligne["cohorte"])
        for _, ligne in apprenants.iterrows()
    }

    # Les seances d'abord : chaque jour ou au moins un apprenant de la cohorte
    # a ete observe.
    seances: dict[tuple[int, date], int] = {}
    for _, ligne in historique.iterrows():
        reference = str(ligne["apprenant_id"])
        infos = identifiants.get(reference)
        if infos is None:
            continue
        cle = (infos["cohorte_id"], ligne["date"])
        if cle in seances:
            continue
        cur.execute(
            """
            INSERT INTO seance (cohorte_id, date) VALUES (%s, %s)
            ON CONFLICT (cohorte_id, date) DO UPDATE SET date = EXCLUDED.date
            RETURNING id
            """,
            cle,
        )
        seances[cle] = cur.fetchone()["id"]

    # Les presences ensuite.
    for _, ligne in historique.iterrows():
        reference = str(ligne["apprenant_id"])
        infos = identifiants.get(reference)
        if infos is None:
            continue
        seance_id = seances[(infos["cohorte_id"], ligne["date"])]
        cur.execute(
            """
            INSERT INTO presence (seance_id, apprenant_id, present) VALUES (%s, %s, %s)
            ON CONFLICT (seance_id, apprenant_id) DO UPDATE SET present = EXCLUDED.present
            """,
            (seance_id, infos["apprenant_id"], bool(ligne["present"])),
        )
        # Le nom de cohorte sert de garde-fou : un apprenant du CSV
        # d'historique absent du CSV agrege serait ignore plus haut.
        assert cohorte_par_reference.get(reference) is not None


def importer_connexions(cur, historique: pd.DataFrame, identifiants: dict) -> int:
    """Une ligne de `connexion` par connexion comptee dans l'historique."""
    total = 0
    for _, ligne in historique.iterrows():
        infos = identifiants.get(str(ligne["apprenant_id"]))
        if infos is None:
            continue
        moment = datetime.combine(ligne["date"], HEURE_CONNEXION)
        for _ in range(int(ligne["connexions"])):
            cur.execute(
                "INSERT INTO connexion (utilisateur_id, connecte_le) VALUES (%s, %s)",
                (infos["utilisateur_id"], moment),
            )
            total += 1
    return total


def importer_progression(
    cur, apprenants: pd.DataFrame, historique: pd.DataFrame, identifiants: dict
) -> None:
    """Traduit la progression en pourcentage en modules termines.

    Le nombre de modules vient du CSV agrege (la valeur qui fait foi). Les
    dates viennent de l'historique : le module numero k est date du premier jour
    ou la progression quotidienne atteint k. La courbe de progression est ainsi
    conservee, pas seulement son point d'arrivee.
    """
    journal = {
        reference: groupe.sort_values("date")
        for reference, groupe in historique.groupby("apprenant_id")
    }

    for _, ligne in apprenants.iterrows():
        reference = str(ligne["apprenant_id"])
        infos = identifiants[reference]
        termines = int(ligne["progression_modules"])
        if termines == 0:
            continue

        lignes = journal.get(reference)
        premier_jour = (
            lignes.iloc[0]["date"] if lignes is not None and len(lignes) else date.today()
        )

        cur.execute(
            "SELECT id, ordre FROM module WHERE cohorte_id = %s ORDER BY ordre",
            (infos["cohorte_id"],),
        )
        modules = cur.fetchall()

        for module in modules[:termines]:
            jour = premier_jour
            if lignes is not None:
                atteint = lignes[lignes["progression"] >= module["ordre"]]
                if len(atteint):
                    jour = atteint.iloc[0]["date"]
            cur.execute(
                """
                INSERT INTO module_termine (apprenant_id, module_id, termine_le)
                VALUES (%s, %s, %s)
                ON CONFLICT DO NOTHING
                """,
                (infos["apprenant_id"], module["id"], jour),
            )


def importer_livrables(cur, apprenants: pd.DataFrame, identifiants: dict) -> None:
    """Un livrable par projet rendu, dans l'ordre des projets de la cohorte."""
    for _, ligne in apprenants.iterrows():
        infos = identifiants[str(ligne["apprenant_id"])]
        livres = int(ligne["projets_livres"])
        if livres == 0:
            continue

        cur.execute(
            "SELECT id FROM projet WHERE cohorte_id = %s ORDER BY intitule",
            (infos["cohorte_id"],),
        )
        projets = cur.fetchall()
        for projet in projets[:livres]:
            cur.execute(
                """
                INSERT INTO livrable (apprenant_id, projet_id, livre_le)
                VALUES (%s, %s, %s)
                ON CONFLICT DO NOTHING
                """,
                (infos["apprenant_id"], projet["id"], ligne["derniere_connexion"]),
            )


# --- Suivi mentor ------------------------------------------------------------


def _lire_json(chemin: Path) -> list[dict[str, Any]]:
    if not chemin.exists():
        return []
    contenu = json.loads(chemin.read_text(encoding="utf-8") or "[]")
    return contenu if isinstance(contenu, list) else []


def importer_suivi(cur, identifiants: dict, dossier: Path | None = None) -> tuple[int, int]:
    """Reprend les interventions et situations deja saisies en JSON."""
    dossier = dossier or base.RACINE_PROJET / "data"

    cur.execute(
        """
        SELECT m.id, u.identifiant FROM mentor m
        JOIN utilisateur u ON u.id = m.utilisateur_id
        """
    )
    mentors = {ligne["identifiant"].casefold(): ligne["id"] for ligne in cur.fetchall()}

    interventions = 0
    for brut in _lire_json(dossier / "interventions.json"):
        infos = identifiants.get(str(brut.get("apprenant_id")))
        mentor_id = mentors.get(str(brut.get("auteur", "")).casefold())
        # Une intervention dont l'auteur n'est plus au referentiel n'a plus de
        # place dans un schema ou l'auteur est une cle etrangere.
        if infos is None or mentor_id is None:
            continue
        cur.execute(
            """
            INSERT INTO intervention (apprenant_id, mentor_id, type_action, cause, note, enregistree_le)
            VALUES (%s, %s, %s, %s, %s, %s)
            """,
            (
                infos["apprenant_id"],
                mentor_id,
                brut.get("type_action"),
                brut.get("cause"),
                brut.get("note"),
                brut.get("date"),
            ),
        )
        interventions += 1

    situations = 0
    for brut in _lire_json(dossier / "situations.json"):
        infos = identifiants.get(str(brut.get("apprenant_id")))
        if infos is None:
            continue
        cur.execute(
            """
            INSERT INTO situation_temporaire (apprenant_id, motif, note, ouverte_le, cloturee_le)
            VALUES (%s, %s, %s, %s, %s)
            """,
            (
                infos["apprenant_id"],
                brut.get("motif"),
                brut.get("note"),
                brut.get("date_enregistrement"),
                brut.get("date_cloture"),
            ),
        )
        situations += 1

    return interventions, situations


# --- Orchestration -----------------------------------------------------------


def importer_tout(
    chemin_apprenants: Path | str | None = None,
    chemin_historique: Path | str | None = None,
    chemin_mentors: Path | str | None = None,
    dossier_suivi: Path | None = None,
) -> dict[str, int]:
    """Import complet, dans l'ordre impose par les cles etrangeres."""
    apprenants = loader.charger_apprenants(
        _chemin(loader.chemin_csv(), chemin_apprenants)
    )
    historique = historique_module.charger_historique(
        _chemin(historique_module.chemin_csv(), chemin_historique)
    )

    with base.curseur() as cur:
        cohortes = importer_cohortes(cur, apprenants)
        importer_programme(cur, cohortes)
        nb_mentors = importer_mentors(cur, cohortes, chemin_mentors)
        identifiants = importer_apprenants(cur, apprenants, cohortes)
        importer_seances_et_presences(cur, historique, apprenants, identifiants)
        nb_connexions = importer_connexions(cur, historique, identifiants)
        importer_progression(cur, apprenants, historique, identifiants)
        importer_livrables(cur, apprenants, identifiants)
        nb_interventions, nb_situations = importer_suivi(cur, identifiants, dossier_suivi)

    return {
        "cohortes": len(cohortes),
        "mentors": nb_mentors,
        "apprenants": len(identifiants),
        "connexions": nb_connexions,
        "interventions": nb_interventions,
        "situations": nb_situations,
    }


def date_des_donnees():
    """Dernier jour couvert par les donnees chargees, ou None si la base est vide.

    Sert au mode demo : un jeu de donnees dont le dernier jour n'est pas
    aujourd'hui a vieilli, et doit etre recharge.
    """
    with base.curseur() as cur:
        cur.execute("SELECT MAX(date) AS jour FROM seance")
        return cur.fetchone()["jour"]


def base_vide() -> bool:
    """True tant qu'aucun apprenant n'a ete charge."""
    with base.curseur() as cur:
        cur.execute("SELECT EXISTS (SELECT 1 FROM apprenant) AS peuplee")
        return not cur.fetchone()["peuplee"]


def main() -> None:
    parseur = argparse.ArgumentParser(description=__doc__)
    parseur.add_argument(
        "--vider",
        action="store_true",
        help="vide les tables avant l'import, au lieu de completer l'existant",
    )
    arguments = parseur.parse_args()

    if not base.est_configuree():
        raise SystemExit(
            f"{base.VARIABLE_URL} n'est pas defini : rien a importer.\n"
            "Exemple : DATABASE_URL=postgresql://user:mdp@localhost:5432/learner_success"
        )

    base.creer_schema()
    if arguments.vider:
        base.vider()

    try:
        resume = importer_tout()
    finally:
        # Sans cela, les threads du pool survivent a la fin du script et
        # psycopg se plaint bruyamment a la fermeture.
        base.fermer_pool()

    for cle, valeur in resume.items():
        print(f"{cle:>15} : {valeur}")


if __name__ == "__main__":  # pragma: no cover
    main()
