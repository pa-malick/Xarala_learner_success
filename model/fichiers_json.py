"""Petite persistance JSON partagee par le suivi mentor et les alertes.

Un fichier par collection, ecrit de facon atomique. Ces trois fonctions vivaient
dans `model/suivi.py` ; les alertes en ont besoin des memes, avec exactement les
memes garanties -- d'ou l'extraction plutot qu'une copie.
"""

from __future__ import annotations

import json
import threading
from datetime import datetime
from enum import Enum
from pathlib import Path
from typing import Any

# Un seul verrou pour tous les fichiers : les ecritures sont rares et courtes,
# et cela evite tout entrelacement lecture/ecriture entre requetes.
VERROU = threading.Lock()


def lire(chemin: Path) -> list[dict[str, Any]]:
    """Contenu du fichier, ou une liste vide s'il n'existe pas encore."""
    if not chemin.exists():
        return []
    contenu = chemin.read_text(encoding="utf-8").strip()
    return json.loads(contenu) if contenu else []


def ecrire(chemin: Path, elements: Any) -> None:
    """Ecriture atomique : fichier temporaire, puis remplacement.

    Sans cela, une interruption en cours d'ecriture laisserait un JSON tronque,
    donc un fichier de suivi illisible.
    """
    chemin.parent.mkdir(parents=True, exist_ok=True)
    temporaire = chemin.with_suffix(chemin.suffix + ".tmp")
    temporaire.write_text(
        json.dumps(elements, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    temporaire.replace(chemin)


def serialiser(valeur: Any) -> Any:
    """Rend serialisables les types que le JSON ne connait pas."""
    if isinstance(valeur, datetime):
        return valeur.isoformat()
    if isinstance(valeur, Enum):
        return valeur.value
    return valeur
