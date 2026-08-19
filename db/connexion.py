"""Acces a PostgreSQL : une seule porte d'entree pour tout le paquet.

La base est **optionnelle**. Sans `DATABASE_URL`, `est_configuree()` repond
False et l'application retombe sur les CSV et les fichiers JSON. Ce repli n'est
pas un reliquat : sur le plan gratuit de Render, une base expire au bout de 30
jours, et une demonstration ne doit pas dependre de cela.

Le pool est ouvert paresseusement, au premier appel : importer ce module ne
tente aucune connexion.
"""

from __future__ import annotations

import os
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

VARIABLE_URL = "DATABASE_URL"

RACINE_PROJET = Path(__file__).resolve().parent.parent
CHEMIN_SCHEMA = Path(__file__).resolve().parent / "schema.sql"

_pool = None


class BaseIndisponible(RuntimeError):
    """La base est configuree mais injoignable, ou le pilote est absent."""


def url() -> str | None:
    """URL de connexion, ou None si la base n'est pas configuree."""
    return os.environ.get(VARIABLE_URL) or None


def est_configuree() -> bool:
    """True quand DATABASE_URL est renseignee : la base doit alors etre utilisee."""
    return url() is not None


def _pool_psycopg():
    """Pool de connexions, cree au premier appel et reutilise ensuite.

    Un pool plutot qu'une connexion par requete : ouvrir une connexion
    PostgreSQL coute quelques dizaines de millisecondes, ce qui se verrait sur
    une page qui en enchaine cinq.
    """
    global _pool
    if _pool is not None:
        return _pool

    adresse = url()
    if adresse is None:
        raise BaseIndisponible(
            f"{VARIABLE_URL} n'est pas defini : la base n'est pas configuree."
        )

    try:
        from psycopg_pool import ConnectionPool
    except ImportError as erreur:  # pragma: no cover - depend de l'installation
        raise BaseIndisponible(
            "Le pilote PostgreSQL est absent. Installez-le avec "
            "`pip install \"psycopg[binary,pool]\"`."
        ) from erreur

    # `open=True` etablit la premiere connexion tout de suite : mieux vaut
    # echouer au demarrage, avec un message clair, qu'a la premiere requete.
    _pool = ConnectionPool(adresse, min_size=1, max_size=5, open=True)
    return _pool


def fermer_pool() -> None:
    """Referme le pool. Utile entre deux tests, inutile en production."""
    global _pool
    if _pool is not None:
        _pool.close()
        _pool = None


@contextmanager
def connexion() -> Iterator:
    """Connexion empruntee au pool, rendue automatiquement a la sortie.

    La transaction est validee si le bloc se termine normalement, annulee s'il
    leve : une intervention a moitie ecrite n'existe jamais.
    """
    with _pool_psycopg().connection() as conn:
        yield conn


@contextmanager
def curseur(dictionnaire: bool = True) -> Iterator:
    """Curseur pret a l'emploi.

    `dictionnaire=True` retourne des lignes indexables par nom de colonne, ce
    qui evite de compter les positions et rend les requetes relisibles.
    """
    from psycopg.rows import dict_row

    with connexion() as conn:
        with conn.cursor(row_factory=dict_row if dictionnaire else None) as cur:
            yield cur


def creer_schema() -> None:
    """Applique `schema.sql`. Rejouable : le fichier est idempotent."""
    sql = CHEMIN_SCHEMA.read_text(encoding="utf-8")
    with connexion() as conn:
        conn.execute(sql)


def vider() -> None:
    """Vide toutes les tables sans supprimer le schema. Reserve aux tests."""
    with connexion() as conn:
        conn.execute(
            """
            TRUNCATE utilisateur, connexion, mentor, apprenant, cohorte,
                     inscription, mentor_cohorte, seance, presence, module,
                     module_termine, projet, livrable, intervention,
                     situation_temporaire
            RESTART IDENTITY CASCADE
            """
        )
