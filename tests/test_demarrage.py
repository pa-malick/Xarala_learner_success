"""Demarrage de l'API : une base injoignable ne doit pas l'empecher de tourner.

Scenario reel : la base gratuite a expire, DATABASE_URL pointait toujours vers
elle, et l'API ne demarrait plus du tout -- le repli sur les fichiers, promis
par la documentation, n'etait jamais atteint.
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from api.main import app
from db import connexion as base


@pytest.fixture
def base_injoignable(monkeypatch):
    # Une valeur qui n'est pas une URL PostgreSQL echoue tout de suite, sans
    # attendre un timeout reseau : le test reste rapide.
    monkeypatch.setenv(base.VARIABLE_URL, "texte colle a la place de l'URL")
    monkeypatch.delenv("LEARNER_SUCCESS_REGENERER_AU_DEMARRAGE", raising=False)
    base.reactiver()
    yield
    base.reactiver()
    base.fermer_pool()


def test_une_base_injoignable_ne_bloque_pas_le_demarrage(base_injoignable):
    with pytest.warns(RuntimeWarning, match="repli sur les fichiers"):
        with TestClient(app) as client:
            reponse = client.get("/")

    assert reponse.status_code == 200
    assert reponse.json()["stockage"] == "fichiers (repli : base injoignable)"


def test_apres_le_repli_les_routes_lisent_les_fichiers(base_injoignable):
    with pytest.warns(RuntimeWarning):
        with TestClient(app):
            pass

    assert base.est_configuree() is False
    assert base.raison_desactivation() is not None


def test_sans_base_le_stockage_annonce_est_fichiers(monkeypatch):
    monkeypatch.delenv(base.VARIABLE_URL, raising=False)
    monkeypatch.delenv("LEARNER_SUCCESS_REGENERER_AU_DEMARRAGE", raising=False)
    base.reactiver()

    with TestClient(app) as client:
        assert client.get("/").json()["stockage"] == "fichiers"
