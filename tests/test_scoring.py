"""Tests unitaires des regles de scoring."""

from __future__ import annotations

from datetime import date, timedelta

import pytest

from model.scoring import Score, evaluer, jours_depuis

REFERENCE = date(2025, 6, 15)


def _evaluer(absences=0, progression=80, inactivite=0):
    return evaluer(
        nb_absences=absences,
        progression_modules=progression,
        derniere_connexion=REFERENCE - timedelta(days=inactivite),
        reference=REFERENCE,
    )


# --- Rouge -------------------------------------------------------------------


@pytest.mark.parametrize("absences", [3, 4, 10])
def test_rouge_si_trois_absences_ou_plus(absences):
    resultat = _evaluer(absences=absences)
    assert resultat.score is Score.ROUGE
    assert "absences_elevees" in {r.code for r in resultat.raisons}


@pytest.mark.parametrize("inactivite", [7, 8, 30])
def test_rouge_si_sept_jours_sans_connexion(inactivite):
    resultat = _evaluer(inactivite=inactivite)
    assert resultat.score is Score.ROUGE
    assert "inactivite_prolongee" in {r.code for r in resultat.raisons}


@pytest.mark.parametrize("progression", [0, 10, 19.9])
def test_rouge_si_progression_sous_vingt(progression):
    resultat = _evaluer(progression=progression)
    assert resultat.score is Score.ROUGE
    assert "progression_faible" in {r.code for r in resultat.raisons}


def test_rouge_cumule_toutes_les_raisons():
    resultat = _evaluer(absences=5, progression=10, inactivite=12)
    assert resultat.score is Score.ROUGE
    assert {r.code for r in resultat.raisons} == {
        "absences_elevees",
        "inactivite_prolongee",
        "progression_faible",
    }


def test_rouge_prime_sur_orange():
    """Un critere rouge l'emporte meme si des criteres orange sont presents."""
    resultat = _evaluer(absences=2, progression=45, inactivite=7)
    assert resultat.score is Score.ROUGE
    assert all(r.niveau is Score.ROUGE for r in resultat.raisons)


# --- Orange ------------------------------------------------------------------


def test_orange_si_deux_absences():
    resultat = _evaluer(absences=2)
    assert resultat.score is Score.ORANGE
    assert "absences_moderees" in {r.code for r in resultat.raisons}


@pytest.mark.parametrize("inactivite", [4, 5, 6])
def test_orange_si_quatre_a_six_jours_sans_connexion(inactivite):
    resultat = _evaluer(inactivite=inactivite)
    assert resultat.score is Score.ORANGE
    assert "inactivite_moderee" in {r.code for r in resultat.raisons}


@pytest.mark.parametrize("progression", [20, 35, 49.9])
def test_orange_si_progression_entre_vingt_et_cinquante(progression):
    resultat = _evaluer(progression=progression)
    assert resultat.score is Score.ORANGE
    assert "progression_moderee" in {r.code for r in resultat.raisons}


# --- Vert --------------------------------------------------------------------


def test_vert_si_aucun_signal():
    resultat = _evaluer(absences=1, progression=75, inactivite=3)
    assert resultat.score is Score.VERT
    assert len(resultat.raisons) == 1
    assert resultat.raisons[0].code == "aucun_signal_faible"


def test_vert_aux_limites_des_seuils():
    """Juste sous chaque seuil orange : 1 absence, 3 jours, progression 50."""
    resultat = _evaluer(absences=1, progression=50, inactivite=3)
    assert resultat.score is Score.VERT


# --- Utilitaires -------------------------------------------------------------


def test_jours_depuis_compte_les_jours_ecoules():
    assert jours_depuis(date(2025, 6, 8), REFERENCE) == 7
    assert jours_depuis(REFERENCE, REFERENCE) == 0


def test_jours_depuis_utilise_aujourdhui_par_defaut():
    assert jours_depuis(date.today() - timedelta(days=2)) == 2


def test_resultat_expose_les_jours_dinactivite():
    assert _evaluer(inactivite=5).jours_depuis_connexion == 5
