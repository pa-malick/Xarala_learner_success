"""Mode demo : une base de demonstration qui ne vieillit pas.

Exige une vraie base, comme `test_postgresql.py` : sans
`LEARNER_SUCCESS_TEST_DATABASE_URL`, le module est ignore.
"""

from __future__ import annotations

import os
from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient

VARIABLE_TEST = "LEARNER_SUCCESS_TEST_DATABASE_URL"

pytestmark = pytest.mark.skipif(
    not os.environ.get(VARIABLE_TEST),
    reason=f"{VARIABLE_TEST} non defini : aucune base de test disponible",
)


@pytest.fixture
def base_demo(monkeypatch):
    from db import connexion as base

    monkeypatch.setenv(base.VARIABLE_URL, os.environ[VARIABLE_TEST])
    monkeypatch.setenv("LEARNER_SUCCESS_MODE_DEMO", "1")
    monkeypatch.delenv("LEARNER_SUCCESS_REAMORCER", raising=False)
    base.reactiver()
    base.fermer_pool()
    base.creer_schema()
    base.vider()
    yield base
    base.vider()
    base.fermer_pool()


def _vieillir_les_donnees(base, jours: int) -> None:
    """Simule le passage du temps : tout le dataset recule de `jours` jours."""
    with base.connexion() as conn:
        conn.execute("UPDATE seance SET date = date - %s::int", (jours,))


def test_le_demarrage_charge_un_dataset_du_jour(base_demo):
    from api.main import app
    from db import importer

    with TestClient(app) as client:
        assert client.get("/").json()["mode_demo"] is True

    assert importer.date_des_donnees() == date.today()


def test_la_demo_a_des_alertes_a_montrer_des_le_premier_jour(base_demo):
    """Sans repere, le premier passage se tairait et la demo resterait vide."""
    from api.main import app
    from db.repositories import AlerteRepositoryPG, ApprenantRepositoryPG
    from model.alertes import scanner

    with TestClient(app):
        pass

    rapport = scanner(ApprenantRepositoryPG(), AlerteRepositoryPG())
    assert rapport.premier_passage is False
    assert rapport.ouvertes, "le repere a J-3 doit laisser apparaitre des degradations"


def test_des_donnees_perimees_sont_rechargees(base_demo):
    from api.main import _rafraichir_demo_si_perime, app
    from db import importer

    with TestClient(app):
        pass
    _vieillir_les_donnees(base_demo, 5)
    assert importer.date_des_donnees() == date.today() - timedelta(days=5)

    assert _rafraichir_demo_si_perime() is True
    assert importer.date_des_donnees() == date.today()


def test_des_donnees_du_jour_ne_sont_pas_rechargees(base_demo):
    from api.main import _rafraichir_demo_si_perime, app

    with TestClient(app):
        pass

    assert _rafraichir_demo_si_perime() is False


def test_hors_mode_demo_rien_n_est_recharge(base_demo, monkeypatch):
    from api.main import _rafraichir_demo_si_perime, app

    monkeypatch.delenv("LEARNER_SUCCESS_MODE_DEMO")
    with TestClient(app):
        pass
    _vieillir_les_donnees(base_demo, 5)

    assert _rafraichir_demo_si_perime() is False
