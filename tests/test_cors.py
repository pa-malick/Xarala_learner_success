"""CORS : en ligne, seul le front deploye peut appeler l'API depuis un navigateur."""

from __future__ import annotations

from api.main import VARIABLE_ORIGINES, origines_autorisees


def test_sans_variable_toutes_les_origines_sont_acceptees(monkeypatch):
    monkeypatch.delenv(VARIABLE_ORIGINES, raising=False)
    assert origines_autorisees() == ["*"]


def test_la_variable_restreint_aux_origines_listees(monkeypatch):
    monkeypatch.setenv(
        VARIABLE_ORIGINES,
        " https://learner-success-front.onrender.com/ , http://localhost:5173",
    )
    assert origines_autorisees() == [
        "https://learner-success-front.onrender.com",
        "http://localhost:5173",
    ]


def test_une_variable_vide_ne_ferme_pas_tout(monkeypatch):
    """Une faute de frappe ne doit pas couper le front de son API."""
    monkeypatch.setenv(VARIABLE_ORIGINES, " , ")
    assert origines_autorisees() == ["*"]
