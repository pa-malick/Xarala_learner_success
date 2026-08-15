"""Genere un dataset synthetique realiste de 50 apprenants.

Les indicateurs ne sont pas tires independamment : chaque apprenant recoit
d'abord un profil (assidu / regulier / irregulier / decrocheur), puis ses
metriques sont tirees dans les plages coherentes avec ce profil. On obtient
ainsi des correlations realistes (peu de connexions => faible progression).

Usage :
    python data/generate_dataset.py [--seed 42] [--sortie data/apprenants.csv]
"""

from __future__ import annotations

import argparse
import csv
import random
from datetime import date, timedelta
from pathlib import Path

FENETRE_JOURS = 30

COHORTES = [
    "Dev Web - Dakar 2025",
    "Data Analyse - Dakar 2025",
    "Dev Mobile - Thies 2025",
    "Dev Web - En ligne 2025",
]

NOMS = [
    "Aminata Diallo", "Moussa Ndiaye", "Fatou Sow", "Ibrahima Fall",
    "Awa Gueye", "Cheikh Sarr", "Mariama Ba", "Ousmane Diop",
    "Khady Cisse", "Modou Faye", "Aissatou Barry", "Lamine Toure",
    "Ndeye Sene", "Abdoulaye Kane", "Sokhna Mbaye", "Pape Diagne",
    "Rokhaya Niang", "Serigne Sy", "Bineta Camara", "Alioune Badara Sall",
    "Coumba Ndoye", "Malick Thiam", "Adama Traore", "Astou Diouf",
    "Babacar Seck", "Nafissatou Balde", "Souleymane Dieng", "Mame Diarra Wade",
    "Cheikhou Diedhiou", "Fatima Sylla", "Amadou Ba", "Dieynaba Kante",
    "Youssoupha Mbengue", "Seynabou Dramé", "El Hadji Samb", "Ramatoulaye Ly",
    "Mohamed Kebe", "Anta Gaye", "Saliou Ndour", "Oumou Sall",
    "Ibrahima Sory Bah", "Mame Fatou Diack", "Ismaila Sagna", "Nogaye Fall",
    "Assane Diakhate", "Marieme Coly", "Abdou Aziz Ndao", "Bousso Tall",
    "Cheikh Ahmed Tidiane Gning", "Penda Diarra",
]

# profil -> (poids, absences, connexions, progression, projets, inactivite)
PROFILS = {
    "assidu": {
        "poids": 30,
        "absences": (0, 1),
        "connexions": (22, 30),
        "progression": (70, 100),
        "projets": (3, 5),
        "inactivite": (0, 2),
    },
    "regulier": {
        "poids": 30,
        "absences": (0, 2),
        "connexions": (14, 24),
        "progression": (50, 78),
        "projets": (2, 4),
        "inactivite": (0, 5),
    },
    "irregulier": {
        "poids": 27,
        "absences": (1, 3),
        "connexions": (6, 15),
        "progression": (25, 55),
        "projets": (1, 3),
        "inactivite": (2, 6),
    },
    "decrocheur": {
        "poids": 15,
        "absences": (3, 8),
        "connexions": (0, 6),
        "progression": (0, 25),
        "projets": (0, 1),
        "inactivite": (7, 21),
    },
}


def generer(seed: int = 42, aujourdhui: date | None = None) -> list[dict]:
    rng = random.Random(seed)
    aujourdhui = aujourdhui or date.today()

    noms = NOMS[:50]
    profils = list(PROFILS)
    poids = [PROFILS[p]["poids"] for p in profils]

    lignes = []
    for i, nom in enumerate(noms, start=1):
        profil = PROFILS[rng.choices(profils, weights=poids, k=1)[0]]

        absences = rng.randint(*profil["absences"])
        connexions = rng.randint(*profil["connexions"])
        progression = rng.randint(*profil["progression"])
        projets = rng.randint(*profil["projets"])
        inactivite = rng.randint(*profil["inactivite"])

        # Un apprenant qui ne s'est pas connecte depuis N jours ne peut pas
        # avoir plus de (30 - N) connexions sur la fenetre de 30 jours.
        connexions = min(connexions, max(0, FENETRE_JOURS - inactivite))
        # Les absences se comptent sur les jours de cours de la fenetre.
        absences = min(absences, FENETRE_JOURS)

        lignes.append(
            {
                "apprenant_id": f"APP{i:03d}",
                "nom": nom,
                "cohorte": rng.choice(COHORTES),
                "nb_absences": absences,
                "nb_connexions": connexions,
                "progression_modules": progression,
                "projets_livres": projets,
                "derniere_connexion": (
                    aujourdhui - timedelta(days=inactivite)
                ).isoformat(),
            }
        )
    return lignes


def ecrire_csv(lignes: list[dict], sortie: Path) -> None:
    sortie.parent.mkdir(parents=True, exist_ok=True)
    with sortie.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(lignes[0]))
        writer.writeheader()
        writer.writerows(lignes)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument(
        "--sortie",
        type=Path,
        default=Path(__file__).resolve().parent / "apprenants.csv",
    )
    args = parser.parse_args()

    lignes = generer(seed=args.seed)
    ecrire_csv(lignes, args.sortie)
    print(f"{len(lignes)} apprenants ecrits dans {args.sortie}")


if __name__ == "__main__":
    main()
