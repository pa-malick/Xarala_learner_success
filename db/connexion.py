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

# Raison pour laquelle la base a ete ecartee au demarrage, ou None. Une base
# configuree mais injoignable (base gratuite expiree, mot de passe change) ne
# doit pas empecher l'API de demarrer : elle bascule sur les fichiers.
_desactivee: str | None = None

# Delai accorde a la premiere connexion. Assez long pour une base qui se
# reveille (Neon met quelques secondes), assez court pour que l'API demarre
# quand meme avant que l'hebergeur ne la declare en echec.
DELAI_CONNEXION_SECONDES = 15


class BaseIndisponible(RuntimeError):
    """La base est configuree mais injoignable, ou le pilote est absent."""


def url() -> str | None:
    """URL de connexion, ou None si la base n'est pas configuree.

    La valeur est nettoyee de ses espaces de bord : coller une URL dans le
    champ multiligne d'un hebergeur y laisse volontiers un retour a la ligne,
    qui part alors dans le mot de passe et fait echouer l'authentification sans
    que rien ne le laisse voir.
    """
    return (os.environ.get(VARIABLE_URL) or "").strip() or None


def est_configuree() -> bool:
    """True quand la base doit etre utilisee : DATABASE_URL renseignee, et la
    base n'a pas ete ecartee au demarrage parce qu'injoignable."""
    return url() is not None and _desactivee is None


def desactiver(raison: str) -> None:
    """Ecarte la base pour la duree du processus : l'API lira les fichiers."""
    global _desactivee
    _desactivee = raison
    fermer_pool()


def reactiver() -> None:
    """Annule `desactiver`. Sert aux tests, et a rien d'autre."""
    global _desactivee
    _desactivee = None


def raison_desactivation() -> str | None:
    return _desactivee


# Une URL PostgreSQL commence par l'un de ces deux schemas. Tout le reste est
# lu par psycopg comme une suite de `cle=valeur`, avec un message d'erreur
# obscur -- typiquement quand on colle le texte d'aide de l'hebergeur, et non
# l'adresse, dans la variable d'environnement.
SCHEMAS_ATTENDUS = ("postgresql://", "postgres://")


def _verifier_url(adresse: str) -> None:
    """Rejette tout de suite une valeur qui n'est pas une URL PostgreSQL.

    Sans cette verification, psycopg tente de se connecter, echoue par timeout
    apres 30 secondes, et l'application meurt sur une erreur qui ne dit pas
    quoi corriger.
    """
    if adresse.startswith(SCHEMAS_ATTENDUS):
        return
    apercu = adresse[:40] + ("..." if len(adresse) > 40 else "")
    raise BaseIndisponible(
        f"{VARIABLE_URL} ne contient pas une URL PostgreSQL mais : {apercu!r}\n"
        "Valeur attendue : postgresql://utilisateur:mot_de_passe@hote:port/base\n"
        "Sur Render, c'est l'Internal Database URL de la base, a copier depuis "
        "l'onglet Connections."
    )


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
    _verifier_url(adresse)

    try:
        from psycopg_pool import ConnectionPool
    except ImportError as erreur:  # pragma: no cover - depend de l'installation
        raise BaseIndisponible(
            "Le pilote PostgreSQL est absent. Installez-le avec "
            "`pip install \"psycopg[binary,pool]\"`."
        ) from erreur

    from psycopg_pool import PoolTimeout

    # `open=True` puis `wait()` etablissent la premiere connexion tout de
    # suite : mieux vaut echouer au demarrage, vite et avec un message clair,
    # qu'a la premiere requete apres 30 secondes d'attente.
    pool = ConnectionPool(adresse, min_size=1, max_size=5, open=True)
    try:
        pool.wait(timeout=DELAI_CONNEXION_SECONDES)
    except PoolTimeout as erreur:
        pool.close()
        raise BaseIndisponible(
            f"Base injoignable apres {DELAI_CONNEXION_SECONDES} s "
            "(base expiree, hote ou mot de passe errone ?)"
        ) from erreur
    _pool = pool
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
                     situation_temporaire, alerte, score_observe
            RESTART IDENTITY CASCADE
            """
        )
