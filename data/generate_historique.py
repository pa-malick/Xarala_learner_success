"""Genere l'historique d'activite quotidien des apprenants (30 jours).

L'historique n'est pas tire au hasard : il est *derive* du dataset agrege
`data/apprenants.csv`, de sorte que les deux fichiers racontent la meme
histoire. Pour un apprenant dont la derniere connexion tombe dans la fenetre :

  - le nombre de jours absents         == `nb_absences`
  - la somme des connexions quotidiennes == `nb_connexions`
  - la progression du dernier jour     == `progression_modules`

Un apprenant dont la derniere connexion est anterieure a la fenetre n'a
aucune connexion dans l'historique : c'est exact, il a ete inactif tout du long.

Usage :
    python data/generate_historique.py [--seed 42] [--sortie data/historique.csv]
"""

from __future__ import annotations

import argparse
import csv
import random
from datetime import date, timedelta
from pathlib import Path

import pandas as pd

FENETRE_JOURS = 30

# Plafond de connexions sur une meme journee : au-dela, la repartition
# deviendrait irrealiste (un apprenant ne se connecte pas 15 fois par jour).
CONNEXIONS_MAX_PAR_JOUR = 5

# Part de la progression deja acquise au premier jour de la fenetre : le reste
# est gagne au fil des connexions observees.
PART_PROGRESSION_INITIALE = (0.55, 0.85)

COLONNES = ["apprenant_id", "date", "present", "connexions", "progression"]


def _repartir_connexions(
    rng: random.Random, jours_connectables: list[date], total: int, dernier_jour: date
) -> dict[date, int]:
    """Repartit `total` connexions sur les jours ou l'apprenant pouvait se connecter.

    Le jour de la derniere connexion recoit au moins une connexion : sans cela,
    `derniere_connexion` ne serait pas coherente avec l'historique.
    """
    connexions = {jour: 0 for jour in jours_connectables}
    if not jours_connectables or total <= 0:
        return connexions

    connexions[dernier_jour] = 1
    restantes = total - 1

    while restantes > 0:
        disponibles = [
            jour
            for jour in jours_connectables
            if connexions[jour] < CONNEXIONS_MAX_PAR_JOUR
        ]
        if not disponibles:  # fenetre saturee : on s'arrete la
            break
        connexions[rng.choice(disponibles)] += 1
        restantes -= 1

    return connexions


def _choisir_absences(
    rng: random.Random, jours: list[date], connexions: dict[date, int], nb_absences: int
) -> set[date]:
    """Choisit les jours d'absence, en privilegiant les jours sans connexion.

    Etre absent en cours tout en s'etant connecte le meme jour reste possible,
    mais c'est le cas le moins frequent : on ne l'utilise qu'en dernier recours.
    """
    if nb_absences <= 0:
        return set()

    sans_connexion = [j for j in jours if connexions.get(j, 0) == 0]
    avec_connexion = [j for j in jours if connexions.get(j, 0) > 0]
    rng.shuffle(sans_connexion)
    rng.shuffle(avec_connexion)

    candidats = sans_connexion + avec_connexion
    return set(candidats[:nb_absences])


def _progressions(
    jours: list[date],
    connexions: dict[date, int],
    progression_finale: float,
    part_initiale: float,
) -> dict[date, float]:
    """Progression cumulee, croissante, calee sur les connexions du jour.

    La progression avance proportionnellement aux connexions : un jour sans
    connexion ne fait pas progresser. Le dernier jour connecte atteint donc
    exactement `progression_finale`, et la courbe reste plate ensuite.
    """
    total_connexions = sum(connexions.values())
    if total_connexions == 0:
        return {jour: progression_finale for jour in jours}

    depart = round(progression_finale * part_initiale, 1)
    gain = progression_finale - depart

    valeurs: dict[date, float] = {}
    cumul = 0
    for jour in jours:
        cumul += connexions.get(jour, 0)
        valeurs[jour] = round(depart + gain * (cumul / total_connexions), 1)
    return valeurs


def generer(
    apprenants: list[dict],
    seed: int = 42,
    aujourdhui: date | None = None,
) -> list[dict]:
    """Construit l'historique quotidien de chaque apprenant sur la fenetre."""
    rng = random.Random(seed)
    aujourdhui = aujourdhui or date.today()
    jours = [
        aujourdhui - timedelta(days=n) for n in range(FENETRE_JOURS - 1, -1, -1)
    ]

    lignes: list[dict] = []
    for apprenant in apprenants:
        derniere_connexion = apprenant["derniere_connexion"]
        if isinstance(derniere_connexion, str):
            derniere_connexion = date.fromisoformat(derniere_connexion)

        jours_connectables = [j for j in jours if j <= derniere_connexion]
        connexions = _repartir_connexions(
            rng,
            jours_connectables,
            int(apprenant["nb_connexions"]),
            derniere_connexion,
        )
        absences = _choisir_absences(
            rng, jours, connexions, int(apprenant["nb_absences"])
        )
        progressions = _progressions(
            jours,
            connexions,
            float(apprenant["progression_modules"]),
            rng.uniform(*PART_PROGRESSION_INITIALE),
        )

        for jour in jours:
            lignes.append(
                {
                    "apprenant_id": apprenant["apprenant_id"],
                    "date": jour.isoformat(),
                    "present": 0 if jour in absences else 1,
                    "connexions": connexions.get(jour, 0),
                    "progression": progressions[jour],
                }
            )
    return lignes


def lire_apprenants(chemin: Path) -> list[dict]:
    if not chemin.exists():
        raise FileNotFoundError(
            f"Dataset introuvable : {chemin}. "
            "Generez-le d'abord avec `python data/generate_dataset.py`."
        )
    return pd.read_csv(chemin).to_dict("records")


def ecrire_csv(lignes: list[dict], sortie: Path) -> None:
    sortie.parent.mkdir(parents=True, exist_ok=True)
    with sortie.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=COLONNES)
        writer.writeheader()
        writer.writerows(lignes)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument(
        "--apprenants",
        type=Path,
        default=Path(__file__).resolve().parent / "apprenants.csv",
    )
    parser.add_argument(
        "--sortie",
        type=Path,
        default=Path(__file__).resolve().parent / "historique.csv",
    )
    args = parser.parse_args()

    lignes = generer(lire_apprenants(args.apprenants), seed=args.seed)
    ecrire_csv(lignes, args.sortie)
    print(
        f"{len(lignes)} lignes d'historique "
        f"({len(lignes) // FENETRE_JOURS} apprenants x {FENETRE_JOURS} jours) "
        f"ecrites dans {args.sortie}"
    )


if __name__ == "__main__":
    main()
