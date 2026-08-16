"""Tests de l'association mentors / cohortes et de la restriction d'acces."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from model import mentors as mentors_module
from model.mentors import MentorIntrouvable, MentorRepository

MULTI = {"mentor_id": "papa.malick"}    # Cohorte A + Cohorte B
MONO = {"mentor_id": "mono.cohorte"}    # Cohorte A seulement
SANS = {"mentor_id": "sans.cohorte"}    # aucune cohorte


# --- Referentiel -------------------------------------------------------------


def test_cohortes_d_un_mentor_multi(mentors: MentorRepository):
    assert mentors.cohortes("papa.malick") == ["Cohorte A", "Cohorte B"]


def test_cohortes_d_un_mentor_mono(mentors: MentorRepository):
    assert mentors.cohortes("mono.cohorte") == ["Cohorte A"]


def test_mentor_sans_cohorte(mentors: MentorRepository):
    assert mentors.cohortes("sans.cohorte") == []


def test_mentor_inconnu_leve(mentors: MentorRepository):
    with pytest.raises(MentorIntrouvable):
        mentors.cohortes("inconnu")


def test_identifiant_insensible_a_la_casse(mentors: MentorRepository):
    assert mentors.obtenir("PAPA.MALICK").mentor_id == "papa.malick"


def test_peut_acceder(mentors: MentorRepository):
    assert mentors.peut_acceder("mono.cohorte", "Cohorte A") is True
    assert mentors.peut_acceder("mono.cohorte", "Cohorte B") is False


def test_erreur_si_referentiel_absent(tmp_path: Path):
    mentors_module.vider_cache()
    with pytest.raises(FileNotFoundError):
        mentors_module.charger_mentors(tmp_path / "inexistant.csv")


def test_erreur_si_colonne_manquante(tmp_path: Path):
    chemin = tmp_path / "incomplet.csv"
    chemin.write_text("mentor_id,nom\nm1,Test\n", encoding="utf-8")
    mentors_module.vider_cache()
    with pytest.raises(ValueError, match="Colonnes manquantes"):
        mentors_module.charger_mentors(chemin)


# --- API : liste des mentors -------------------------------------------------


def test_lister_les_mentors(client: TestClient):
    corps = client.get("/mentors").json()
    assert corps["total"] == 3
    assert corps["mentors"][0]["mentor_id"] == "mono.cohorte"


# --- API : cohortes accessibles au mentor connecte ---------------------------


def test_cohortes_sans_mentor_retourne_tout(client: TestClient):
    """Sans mentor identifie, le comportement precedent est conserve."""
    corps = client.get("/cohortes").json()
    assert corps["total"] == 2
    assert corps["mentor_id"] is None


def test_cohortes_du_mentor_mono(client: TestClient):
    corps = client.get("/cohortes", params=MONO).json()
    assert corps["cohortes"] == ["Cohorte A"]
    assert corps["mentor_id"] == "mono.cohorte"


def test_cohortes_du_mentor_multi(client: TestClient):
    corps = client.get("/cohortes", params=MULTI).json()
    assert corps["cohortes"] == ["Cohorte A", "Cohorte B"]


def test_cohortes_du_mentor_sans_cohorte(client: TestClient):
    corps = client.get("/cohortes", params=SANS).json()
    assert corps["total"] == 0
    assert corps["cohortes"] == []


def test_cohortes_mentor_inconnu(client: TestClient):
    reponse = client.get("/cohortes", params={"mentor_id": "inconnu"})
    assert reponse.status_code == 404


# --- API : liste des apprenants restreinte -----------------------------------


def test_liste_apprenants_restreinte_au_mentor(client: TestClient):
    """Le mentor mono-cohorte ne voit que les 4 apprenants de la Cohorte A."""
    corps = client.get("/apprenants", params=MONO).json()
    assert corps["total"] == 4
    assert {a["cohorte"] for a in corps["apprenants"]} == {"Cohorte A"}


def test_liste_apprenants_mentor_multi(client: TestClient):
    corps = client.get("/apprenants", params=MULTI).json()
    assert corps["total"] == 7


def test_liste_apprenants_sans_mentor(client: TestClient):
    assert client.get("/apprenants").json()["total"] == 7


def test_liste_apprenants_mentor_sans_cohorte(client: TestClient):
    corps = client.get("/apprenants", params=SANS).json()
    assert corps["total"] == 0
    assert corps["repartition"] == {"rouge": 0, "orange": 0, "vert": 0}


def test_restriction_se_cumule_avec_le_filtre_score(client: TestClient):
    corps = client.get("/apprenants", params={**MONO, "score": "rouge"}).json()
    assert {a["cohorte"] for a in corps["apprenants"]} == {"Cohorte A"}
    assert all(a["score"] == "rouge" for a in corps["apprenants"])


# --- API : acces direct a une cohorte non attribuee --------------------------


def test_acces_a_sa_propre_cohorte(client: TestClient):
    reponse = client.get("/cohortes/Cohorte A/apprenants", params=MONO)
    assert reponse.status_code == 200


def test_acces_direct_a_une_cohorte_non_attribuee_refuse(client: TestClient):
    """Taper l'URL directement ne contourne pas la restriction."""
    reponse = client.get("/cohortes/Cohorte B/apprenants", params=MONO)
    assert reponse.status_code == 403
    assert "mono.cohorte" in reponse.json()["detail"]


def test_mentor_multi_accede_a_ses_deux_cohortes(client: TestClient):
    for cohorte in ("Cohorte A", "Cohorte B"):
        assert (
            client.get(f"/cohortes/{cohorte}/apprenants", params=MULTI).status_code
            == 200
        )


def test_mentor_sans_cohorte_n_accede_a_rien(client: TestClient):
    reponse = client.get("/cohortes/Cohorte A/apprenants", params=SANS)
    assert reponse.status_code == 403


def test_acces_cohorte_mentor_inconnu(client: TestClient):
    reponse = client.get("/cohortes/Cohorte A/apprenants", params={"mentor_id": "x.y"})
    assert reponse.status_code == 404


def test_acces_sans_mentor_reste_ouvert(client: TestClient):
    assert client.get("/cohortes/Cohorte B/apprenants").status_code == 200


def test_refus_avant_toute_lecture_de_donnees(client: TestClient):
    """Une cohorte inexistante ET non attribuee renvoie 403, pas 404.

    Le controle d'acces passe avant la recherche : on ne revele pas si une
    cohorte existe a quelqu'un qui n'y a pas droit.
    """
    reponse = client.get("/cohortes/Cohorte Z/apprenants", params=MONO)
    assert reponse.status_code == 403
