"""Tests des endpoints FastAPI."""

from __future__ import annotations

from fastapi.testclient import TestClient


def test_racine_liste_les_endpoints(client: TestClient):
    reponse = client.get("/")
    assert reponse.status_code == 200
    assert "/apprenants" in reponse.json()["endpoints"]


# --- GET /apprenants ---------------------------------------------------------


def test_liste_apprenants(client: TestClient):
    reponse = client.get("/apprenants")
    assert reponse.status_code == 200
    corps = reponse.json()
    assert corps["total"] == 7
    assert corps["repartition"] == {"rouge": 3, "orange": 3, "vert": 1}
    assert len(corps["apprenants"]) == 7


def test_liste_apprenants_porte_le_score_et_l_inactivite(client: TestClient):
    apprenants = {a["apprenant_id"]: a for a in client.get("/apprenants").json()["apprenants"]}
    assert apprenants["APP001"]["score"] == "vert"
    assert apprenants["APP003"]["score"] == "rouge"
    assert apprenants["APP003"]["jours_depuis_connexion"] == 7
    assert apprenants["APP006"]["score"] == "orange"


def test_liste_apprenants_filtree_par_score(client: TestClient):
    corps = client.get("/apprenants", params={"score": "rouge"}).json()
    assert corps["total"] == 3
    assert {a["apprenant_id"] for a in corps["apprenants"]} == {"APP002", "APP003", "APP004"}


def test_liste_apprenants_score_invalide(client: TestClient):
    assert client.get("/apprenants", params={"score": "bleu"}).status_code == 422


# --- GET /apprenants/{id} ----------------------------------------------------


def test_detail_apprenant_expose_les_raisons(client: TestClient):
    reponse = client.get("/apprenants/APP003")
    assert reponse.status_code == 200
    corps = reponse.json()
    assert corps["nom"] == "Rouge Inactif"
    assert corps["score"] == "rouge"
    codes = {r["code"] for r in corps["raisons"]}
    assert codes == {"inactivite_prolongee"}
    assert "7 jours" in corps["raisons"][0]["libelle"]


def test_detail_apprenant_vert_a_une_raison_explicite(client: TestClient):
    corps = client.get("/apprenants/APP001").json()
    assert corps["score"] == "vert"
    assert corps["raisons"][0]["niveau"] == "vert"


def test_detail_apprenant_insensible_a_la_casse(client: TestClient):
    assert client.get("/apprenants/app002").json()["apprenant_id"] == "APP002"


def test_detail_apprenant_inconnu(client: TestClient):
    reponse = client.get("/apprenants/APP999")
    assert reponse.status_code == 404
    assert "APP999" in reponse.json()["detail"]


# --- GET /cohortes/{cohorte}/apprenants --------------------------------------


def test_liste_des_cohortes(client: TestClient):
    corps = client.get("/cohortes").json()
    assert corps["cohortes"] == ["Cohorte A", "Cohorte B"]
    assert corps["total"] == 2


def test_apprenants_par_cohorte(client: TestClient):
    corps = client.get("/cohortes/Cohorte A/apprenants").json()
    assert corps["cohorte"] == "Cohorte A"
    assert corps["total"] == 4
    assert corps["repartition"] == {"rouge": 3, "orange": 0, "vert": 1}
    assert all(a["cohorte"] == "Cohorte A" for a in corps["apprenants"])


def test_apprenants_par_cohorte_filtree_par_score(client: TestClient):
    corps = client.get("/cohortes/Cohorte B/apprenants", params={"score": "orange"}).json()
    assert corps["total"] == 3


def test_apprenants_par_cohorte_inconnue(client: TestClient):
    """Une cohorte inexistante renvoie 403, pas 404.

    Le controle d'acces passe avant la recherche : puisque la cohorte n'est
    attribuee a personne, elle n'est attribuee au demandeur non plus. Ne pas
    distinguer les deux evite de reveler quelles cohortes existent.
    """
    reponse = client.get("/cohortes/Cohorte Z/apprenants")
    assert reponse.status_code == 403


def test_cohorte_sans_apprenant_pour_ce_score(client: TestClient):
    """Une cohorte existante sans resultat renvoie 200 avec une liste vide."""
    reponse = client.get("/cohortes/Cohorte B/apprenants", params={"score": "rouge"})
    assert reponse.status_code == 200
    assert reponse.json()["total"] == 0
