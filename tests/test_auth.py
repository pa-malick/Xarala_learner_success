"""Tests du module d'authentification : hachage des mots de passe et jetons."""

from __future__ import annotations

from datetime import timedelta

import pytest

from model.auth import (
    HACHAGE_LEURRE,
    VARIABLE_SECRET,
    JetonInvalide,
    creer_jeton,
    duree_en_secondes,
    hacher,
    lire_jeton,
    secret,
    secret_configure,
    verifier_mot_de_passe,
)

MOT_DE_PASSE = "un-mot-de-passe-solide"


# --- Mots de passe -----------------------------------------------------------


def test_le_hachage_ne_contient_pas_le_mot_de_passe():
    hachage = hacher(MOT_DE_PASSE)
    assert MOT_DE_PASSE not in hachage
    assert hachage.startswith("$2b$")


def test_le_hachage_verifie_le_bon_mot_de_passe():
    assert verifier_mot_de_passe(MOT_DE_PASSE, hacher(MOT_DE_PASSE)) is True


def test_le_hachage_refuse_un_autre_mot_de_passe():
    assert verifier_mot_de_passe("autre-chose", hacher(MOT_DE_PASSE)) is False


def test_deux_hachages_du_meme_mot_de_passe_different():
    """Le sel rend chaque hachage unique : deux fuites ne se recoupent pas."""
    assert hacher(MOT_DE_PASSE) != hacher(MOT_DE_PASSE)


@pytest.mark.parametrize(
    "mot_de_passe,hachage",
    [
        ("", hacher(MOT_DE_PASSE)),  # mot de passe vide
        (MOT_DE_PASSE, ""),          # fiche sans hachage
        (MOT_DE_PASSE, "pas-un-hachage-bcrypt"),  # colonne corrompue
    ],
)
def test_la_verification_refuse_sans_jamais_lever(mot_de_passe, hachage):
    """Une entree invalide se traduit par un refus, pas par une erreur 500."""
    assert verifier_mot_de_passe(mot_de_passe, hachage) is False


def test_le_hachage_leurre_ne_correspond_a_rien():
    assert verifier_mot_de_passe(MOT_DE_PASSE, HACHAGE_LEURRE) is False


# --- Jetons ------------------------------------------------------------------


def test_le_jeton_restitue_l_identifiant():
    assert lire_jeton(creer_jeton("papa.malick")) == "papa.malick"


def test_un_jeton_expire_est_refuse():
    perime = creer_jeton("papa.malick", duree=timedelta(seconds=-1))
    with pytest.raises(JetonInvalide, match="expire"):
        lire_jeton(perime)


def test_un_jeton_bricole_est_refuse():
    """Modifier la charge utile invalide la signature : pas de jeton "corrige"."""
    entete, charge, signature = creer_jeton("papa.malick").split(".")
    charge_modifiee = ("A" if charge[0] != "A" else "B") + charge[1:]
    with pytest.raises(JetonInvalide):
        lire_jeton(f"{entete}.{charge_modifiee}.{signature}")


def test_une_chaine_quelconque_est_refusee():
    with pytest.raises(JetonInvalide):
        lire_jeton("pas-du-tout-un-jeton")


def test_un_jeton_signe_avec_un_autre_secret_est_refuse(monkeypatch):
    """Changer le secret invalide les jetons deja emis : c'est voulu."""
    monkeypatch.setenv(VARIABLE_SECRET, "premier-secret")
    jeton = creer_jeton("papa.malick")

    monkeypatch.setenv(VARIABLE_SECRET, "second-secret")
    with pytest.raises(JetonInvalide):
        lire_jeton(jeton)


def test_la_duree_est_positive():
    assert duree_en_secondes() > 0


# --- Secret de signature -----------------------------------------------------


def test_le_secret_vient_de_l_environnement(monkeypatch):
    monkeypatch.setenv(VARIABLE_SECRET, "secret-de-production")
    assert secret() == "secret-de-production"
    assert secret_configure() is True


def test_sans_variable_le_secret_de_developpement_est_signale(monkeypatch):
    monkeypatch.delenv(VARIABLE_SECRET, raising=False)
    assert secret_configure() is False
