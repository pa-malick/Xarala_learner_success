"""Tests de l'association mentors / cohortes et de la restriction d'acces."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from model import mentors as mentors_module
from model.auth import creer_jeton
from model.mentors import (
    IdentifiantsInvalides,
    MentorDejaExistant,
    MentorIntrouvable,
    MentorRepository,
    SaisieInvalide,
)
from tests.conftest import MOT_DE_PASSE_TEST, entete_mentor

# L'identite ne circule plus dans l'URL : chaque profil de mentor est un jeton.
MULTI = entete_mentor("papa.malick")     # Cohorte A + Cohorte B
MONO = entete_mentor("mono.cohorte")     # Cohorte A seulement
SANS = entete_mentor("sans.cohorte")     # aucune cohorte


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


# --- Referentiel : authentification ------------------------------------------


def test_authentifier_avec_le_bon_mot_de_passe(mentors: MentorRepository):
    mentor = mentors.authentifier("papa.malick", MOT_DE_PASSE_TEST)
    assert mentor.mentor_id == "papa.malick"
    assert mentor.cohortes == ["Cohorte A", "Cohorte B"]


def test_authentifier_refuse_un_mauvais_mot_de_passe(mentors: MentorRepository):
    with pytest.raises(IdentifiantsInvalides):
        mentors.authentifier("papa.malick", "pas-le-bon")


def test_authentifier_refuse_un_mentor_inconnu(mentors: MentorRepository):
    with pytest.raises(IdentifiantsInvalides):
        mentors.authentifier("inconnu", MOT_DE_PASSE_TEST)


def test_authentifier_refuse_un_mentor_sans_mot_de_passe(mentors: MentorRepository):
    """Une fiche sans hachage ne se connecte pas, meme avec une chaine vide."""
    with pytest.raises(IdentifiantsInvalides):
        mentors.authentifier("sans.mot.de.passe", "")
    with pytest.raises(IdentifiantsInvalides):
        mentors.authentifier("sans.mot.de.passe", MOT_DE_PASSE_TEST)


def test_le_mot_de_passe_n_est_jamais_stocke_en_clair(mentors: MentorRepository):
    hachage = mentors.obtenir("papa.malick").mot_de_passe_hash
    assert hachage.startswith("$2b$")
    assert MOT_DE_PASSE_TEST not in hachage


# --- Referentiel : creation de compte ----------------------------------------

# Il n'y a pas de route d'inscription : les comptes se creent avec
# `outils/creer_mentor.py`, qui appelle ces methodes. Les regles sont donc testees ici.


def test_creer_un_mentor(mentors: MentorRepository):
    cree = mentors.creer(
        "fatou.sarr", "Fatou Sarr", "un-mot-de-passe", ["Cohorte B"]
    )
    assert cree.mentor_id == "fatou.sarr"
    assert cree.nom == "Fatou Sarr"
    assert cree.cohortes == ["Cohorte B"]


def test_le_mentor_cree_peut_se_connecter(mentors: MentorRepository):
    mentors.creer("fatou.sarr", "Fatou Sarr", "un-mot-de-passe", ["Cohorte B"])
    assert mentors.authentifier("fatou.sarr", "un-mot-de-passe").nom == "Fatou Sarr"


def test_le_mot_de_passe_du_nouveau_mentor_est_hache(mentors: MentorRepository):
    mentors.creer("fatou.sarr", "Fatou Sarr", "un-mot-de-passe")
    hachage = mentors.obtenir("fatou.sarr").mot_de_passe_hash
    assert hachage.startswith("$2b$")
    assert "un-mot-de-passe" not in hachage


def test_un_mentor_cree_sans_cohorte_ne_voit_rien(mentors: MentorRepository):
    cree = mentors.creer("fatou.sarr", "Fatou Sarr", "un-mot-de-passe")
    assert cree.cohortes == []
    assert mentors.peut_acceder("fatou.sarr", "Cohorte A") is False


def test_identifiant_deja_pris(mentors: MentorRepository):
    with pytest.raises(MentorDejaExistant):
        mentors.creer("papa.malick", "Homonyme", "un-mot-de-passe")


def test_identifiant_deja_pris_quelle_que_soit_la_casse(mentors: MentorRepository):
    with pytest.raises(MentorDejaExistant):
        mentors.creer("PAPA.MALICK", "Homonyme", "un-mot-de-passe")


@pytest.mark.parametrize(
    "identifiant",
    [
        "a",                  # trop court
        "fatou sarr",         # espace
        "fatou@sarr",         # caractere interdit
        "",                   # vide
    ],
)
def test_identifiant_mal_forme_refuse(mentors: MentorRepository, identifiant: str):
    with pytest.raises(SaisieInvalide):
        mentors.creer(identifiant, "Fatou Sarr", "un-mot-de-passe")


def test_l_identifiant_est_normalise_en_minuscules(mentors: MentorRepository):
    """Une majuscule a la saisie n'est pas une faute : on corrige, on ne refuse pas.

    L'identifiant sert de cle de jointure et voyage dans un jeton : il doit
    etre unique a la casse pres, donc on le range en minuscules une bonne fois.
    """
    cree = mentors.creer("Fatou.SARR", "Fatou Sarr", "un-mot-de-passe")
    assert cree.mentor_id == "fatou.sarr"
    assert mentors.authentifier("FATOU.sarr", "un-mot-de-passe").nom == "Fatou Sarr"


def test_nom_vide_refuse(mentors: MentorRepository):
    with pytest.raises(SaisieInvalide):
        mentors.creer("fatou.sarr", "   ", "un-mot-de-passe")


def test_mot_de_passe_trop_court_refuse(mentors: MentorRepository):
    with pytest.raises(SaisieInvalide):
        mentors.creer("fatou.sarr", "Fatou Sarr", "court")


def test_rien_n_est_ecrit_quand_la_saisie_est_refusee(mentors: MentorRepository):
    """Un refus ne doit pas laisser de compte a moitie cree."""
    avant = len(mentors.lister())
    with pytest.raises(SaisieInvalide):
        mentors.creer("fatou.sarr", "Fatou Sarr", "court")
    assert len(mentors.lister()) == avant
    assert mentors.obtenir("fatou.sarr") is None


# --- Referentiel : mot de passe remis a zero ---------------------------------


def test_changer_le_mot_de_passe(mentors: MentorRepository):
    mentors.changer_mot_de_passe("papa.malick", "nouveau-mot-de-passe")
    assert mentors.authentifier("papa.malick", "nouveau-mot-de-passe")


def test_l_ancien_mot_de_passe_ne_marche_plus(mentors: MentorRepository):
    mentors.changer_mot_de_passe("papa.malick", "nouveau-mot-de-passe")
    with pytest.raises(IdentifiantsInvalides):
        mentors.authentifier("papa.malick", MOT_DE_PASSE_TEST)


def test_changer_le_mot_de_passe_ne_touche_pas_aux_cohortes(mentors: MentorRepository):
    mentors.changer_mot_de_passe("papa.malick", "nouveau-mot-de-passe")
    assert mentors.cohortes("papa.malick") == ["Cohorte A", "Cohorte B"]


def test_changer_le_mot_de_passe_d_un_inconnu(mentors: MentorRepository):
    with pytest.raises(MentorIntrouvable):
        mentors.changer_mot_de_passe("fantome", "nouveau-mot-de-passe")


def test_changer_pour_un_mot_de_passe_trop_court(mentors: MentorRepository):
    with pytest.raises(SaisieInvalide):
        mentors.changer_mot_de_passe("papa.malick", "court")
    # L'ancien tient toujours : rien n'a ete ecrit.
    assert mentors.authentifier("papa.malick", MOT_DE_PASSE_TEST)


def test_le_referentiel_relit_le_fichier_apres_ecriture(mentors: MentorRepository):
    """Le cache est indexe sur la date du fichier.

    Sans cela, l'API garderait l'ancien referentiel en memoire et un mentor
    tout juste cree ne pourrait pas se connecter avant un redemarrage.
    """
    mentors.creer("fatou.sarr", "Fatou Sarr", "un-mot-de-passe")
    # Un depot tout neuf, comme un autre processus : il doit voir le nouveau.
    assert MentorRepository(mentors._chemin_csv).obtenir("fatou.sarr") is not None


# --- API : connexion ---------------------------------------------------------


def test_connexion_rend_un_jeton_et_le_profil(client_anonyme: TestClient):
    reponse = client_anonyme.post(
        "/auth/login",
        json={"mentor_id": "mono.cohorte", "mot_de_passe": MOT_DE_PASSE_TEST},
    )
    assert reponse.status_code == 200
    corps = reponse.json()
    assert corps["token_type"] == "bearer"
    assert corps["expires_in"] > 0
    assert corps["access_token"]
    assert corps["mentor"] == {
        "mentor_id": "mono.cohorte",
        "nom": "Mono Cohorte",
        "cohortes": ["Cohorte A"],
    }


def test_le_jeton_rendu_ouvre_bien_les_routes(client_anonyme: TestClient):
    jeton = client_anonyme.post(
        "/auth/login",
        json={"mentor_id": "mono.cohorte", "mot_de_passe": MOT_DE_PASSE_TEST},
    ).json()["access_token"]

    reponse = client_anonyme.get(
        "/apprenants", headers={"Authorization": f"Bearer {jeton}"}
    )
    assert reponse.status_code == 200
    assert {a["cohorte"] for a in reponse.json()["apprenants"]} == {"Cohorte A"}


def test_connexion_ne_renvoie_jamais_le_hachage(client_anonyme: TestClient):
    corps = client_anonyme.post(
        "/auth/login",
        json={"mentor_id": "papa.malick", "mot_de_passe": MOT_DE_PASSE_TEST},
    ).json()
    assert "mot_de_passe_hash" not in corps["mentor"]


def test_connexion_refusee_avec_un_mauvais_mot_de_passe(client_anonyme: TestClient):
    reponse = client_anonyme.post(
        "/auth/login",
        json={"mentor_id": "papa.malick", "mot_de_passe": "pas-le-bon"},
    )
    assert reponse.status_code == 401


def test_meme_refus_pour_un_identifiant_inconnu(client_anonyme: TestClient):
    """Identifiant inconnu et mot de passe faux donnent le meme message.

    Sinon la reponse dirait a un inconnu quels comptes existent.
    """
    inconnu = client_anonyme.post(
        "/auth/login", json={"mentor_id": "fantome", "mot_de_passe": "peu importe"}
    )
    faux = client_anonyme.post(
        "/auth/login",
        json={"mentor_id": "papa.malick", "mot_de_passe": "pas-le-bon"},
    )
    assert inconnu.status_code == faux.status_code == 401
    assert inconnu.json()["detail"] == faux.json()["detail"]


# --- API : le jeton est exige ------------------------------------------------


ROUTES_PROTEGEES = [
    ("GET", "/apprenants"),
    ("GET", "/apprenants/APP001"),
    ("GET", "/apprenants/APP001/activite-recente"),
    ("GET", "/apprenants/APP001/interventions"),
    ("GET", "/apprenants/APP001/situation-temporaire"),
    ("GET", "/apprenants/APP001/reengagement"),
    ("GET", "/apprenants/APP001/activite-post-intervention"),
    ("GET", "/alertes"),
    ("GET", "/cohortes"),
    ("GET", "/cohortes/Cohorte A/apprenants"),
    ("GET", "/mentors"),
    ("GET", "/auth/moi"),
]


@pytest.mark.parametrize("methode,chemin", ROUTES_PROTEGEES)
def test_sans_jeton_aucune_donnee_ne_sort(
    client_anonyme: TestClient, methode: str, chemin: str
):
    assert client_anonyme.request(methode, chemin).status_code == 401


def test_jeton_mal_signe_refuse(client_anonyme: TestClient):
    reponse = client_anonyme.get(
        "/apprenants", headers={"Authorization": "Bearer pas-un-jeton"}
    )
    assert reponse.status_code == 401


def test_jeton_expire_refuse(client_anonyme: TestClient):
    from datetime import timedelta

    perime = creer_jeton("papa.malick", duree=timedelta(seconds=-1))
    reponse = client_anonyme.get(
        "/apprenants", headers={"Authorization": f"Bearer {perime}"}
    )
    assert reponse.status_code == 401
    assert "expire" in reponse.json()["detail"].casefold()


def test_jeton_d_un_mentor_disparu_refuse(client_anonyme: TestClient):
    """Jeton bien signe, mais le mentor n'est plus au referentiel."""
    jeton = creer_jeton("mentor.supprime")
    reponse = client_anonyme.get(
        "/apprenants", headers={"Authorization": f"Bearer {jeton}"}
    )
    assert reponse.status_code == 401


def test_moi_decrit_le_mentor_du_jeton(client_anonyme: TestClient):
    corps = client_anonyme.get("/auth/moi", headers=MONO).json()
    assert corps == {
        "mentor_id": "mono.cohorte",
        "nom": "Mono Cohorte",
        "cohortes": ["Cohorte A"],
    }


# --- API : liste des mentors -------------------------------------------------


def test_lister_les_mentors(client: TestClient):
    """Le mentor connecte et ceux qui partagent une de ses cohortes."""
    corps = client.get("/mentors").json()
    identifiants = {m["mentor_id"] for m in corps["mentors"]}
    assert identifiants == {"papa.malick", "mono.cohorte", "sans.mot.de.passe"}
    assert corps["total"] == 3


def test_un_mentor_ne_voit_pas_les_autres_equipes(client_anonyme: TestClient):
    corps = client_anonyme.get("/mentors", headers=MONO).json()
    identifiants = {m["mentor_id"] for m in corps["mentors"]}
    assert "sans.cohorte" not in identifiants
    assert "mono.cohorte" in identifiants


def test_un_mentor_sans_cohorte_ne_voit_que_lui(client_anonyme: TestClient):
    corps = client_anonyme.get(
        "/mentors", headers=entete_mentor("sans.cohorte")
    ).json()
    assert [m["mentor_id"] for m in corps["mentors"]] == ["sans.cohorte"]


# --- API : cohortes accessibles au mentor connecte ---------------------------


def test_cohortes_du_mentor_mono(client_anonyme: TestClient):
    corps = client_anonyme.get("/cohortes", headers=MONO).json()
    assert corps["cohortes"] == ["Cohorte A"]
    assert corps["mentor_id"] == "mono.cohorte"


def test_cohortes_du_mentor_multi(client_anonyme: TestClient):
    corps = client_anonyme.get("/cohortes", headers=MULTI).json()
    assert corps["cohortes"] == ["Cohorte A", "Cohorte B"]


def test_cohortes_du_mentor_sans_cohorte(client_anonyme: TestClient):
    corps = client_anonyme.get("/cohortes", headers=SANS).json()
    assert corps["total"] == 0
    assert corps["cohortes"] == []


# --- API : liste des apprenants restreinte -----------------------------------


def test_liste_apprenants_restreinte_au_mentor(client_anonyme: TestClient):
    """Le mentor mono-cohorte ne voit que les 4 apprenants de la Cohorte A."""
    corps = client_anonyme.get("/apprenants", headers=MONO).json()
    assert corps["total"] == 4
    assert {a["cohorte"] for a in corps["apprenants"]} == {"Cohorte A"}


def test_liste_apprenants_mentor_multi(client_anonyme: TestClient):
    corps = client_anonyme.get("/apprenants", headers=MULTI).json()
    assert corps["total"] == 7


def test_liste_apprenants_mentor_sans_cohorte(client_anonyme: TestClient):
    corps = client_anonyme.get("/apprenants", headers=SANS).json()
    assert corps["total"] == 0
    assert corps["repartition"] == {"rouge": 0, "orange": 0, "vert": 0}


def test_restriction_se_cumule_avec_le_filtre_score(client_anonyme: TestClient):
    corps = client_anonyme.get(
        "/apprenants", headers=MONO, params={"score": "rouge"}
    ).json()
    assert {a["cohorte"] for a in corps["apprenants"]} == {"Cohorte A"}
    assert all(a["score"] == "rouge" for a in corps["apprenants"])


# --- API : acces direct a une cohorte non attribuee --------------------------


def test_acces_a_sa_propre_cohorte(client_anonyme: TestClient):
    reponse = client_anonyme.get("/cohortes/Cohorte A/apprenants", headers=MONO)
    assert reponse.status_code == 200


def test_acces_direct_a_une_cohorte_non_attribuee_refuse(client_anonyme: TestClient):
    """Taper l'URL directement ne contourne pas la restriction."""
    reponse = client_anonyme.get("/cohortes/Cohorte B/apprenants", headers=MONO)
    assert reponse.status_code == 403
    assert "mono.cohorte" in reponse.json()["detail"]


def test_mentor_multi_accede_a_ses_deux_cohortes(client_anonyme: TestClient):
    for cohorte in ("Cohorte A", "Cohorte B"):
        reponse = client_anonyme.get(
            f"/cohortes/{cohorte}/apprenants", headers=MULTI
        )
        assert reponse.status_code == 200


def test_mentor_sans_cohorte_n_accede_a_rien(client_anonyme: TestClient):
    reponse = client_anonyme.get("/cohortes/Cohorte A/apprenants", headers=SANS)
    assert reponse.status_code == 403


def test_refus_avant_toute_lecture_de_donnees(client_anonyme: TestClient):
    """Une cohorte inexistante ET non attribuee renvoie 403, pas 404.

    Le controle d'acces passe avant la recherche : on ne revele pas si une
    cohorte existe a quelqu'un qui n'y a pas droit.
    """
    reponse = client_anonyme.get("/cohortes/Cohorte Z/apprenants", headers=MONO)
    assert reponse.status_code == 403


# --- API : la fiche d'un apprenant est protegee aussi ------------------------

# La restriction ne portait que sur les listes : connaitre un identifiant
# suffisait pour ouvrir la fiche. Chaque route d'un apprenant verifie
# maintenant sa cohorte.

ROUTES_APPRENANT = [
    "/apprenants/APP005",
    "/apprenants/APP005/activite-recente",
    "/apprenants/APP005/interventions",
    "/apprenants/APP005/situation-temporaire",
    "/apprenants/APP005/reengagement",
    "/apprenants/APP005/activite-post-intervention",
]


@pytest.mark.parametrize("chemin", ROUTES_APPRENANT)
def test_fiche_d_une_autre_cohorte_refusee(client_anonyme: TestClient, chemin: str):
    """APP005 est en Cohorte B : le mentor mono-cohorte n'y a pas droit."""
    assert client_anonyme.get(chemin, headers=MONO).status_code == 403


def test_fiche_de_sa_propre_cohorte_accessible(client_anonyme: TestClient):
    reponse = client_anonyme.get("/apprenants/APP001", headers=MONO)
    assert reponse.status_code == 200
    assert reponse.json()["cohorte"] == "Cohorte A"


def test_intervention_sur_une_autre_cohorte_refusee(client_anonyme: TestClient):
    reponse = client_anonyme.post(
        "/apprenants/APP005/interventions",
        headers=MONO,
        json={"type_action": "appel"},
    )
    assert reponse.status_code == 403


def test_situation_temporaire_sur_une_autre_cohorte_refusee(
    client_anonyme: TestClient,
):
    reponse = client_anonyme.post(
        "/apprenants/APP005/situation-temporaire",
        headers=MONO,
        json={"motif": "Deplacement"},
    )
    assert reponse.status_code == 403


def test_apprenant_inconnu_reste_un_404(client_anonyme: TestClient):
    """Un identifiant qui n'existe nulle part reste un 404, pas un 403."""
    reponse = client_anonyme.get("/apprenants/APP999", headers=MULTI)
    assert reponse.status_code == 404


# --- Adresse de notification -------------------------------------------------


def test_renseigner_l_adresse_d_un_mentor(mentors: MentorRepository):
    """Cas des mentors importes avant l'arrivee des notifications."""
    assert mentors.obtenir("sans.mot.de.passe").email is None

    mentor = mentors.changer_email("sans.mot.de.passe", " sans.mdp@xarala.example ")

    assert mentor.email == "sans.mdp@xarala.example", "l'adresse est nettoyee"
    assert mentors.obtenir("sans.mot.de.passe").email == "sans.mdp@xarala.example"


def test_une_adresse_vide_retire_la_notification(mentors: MentorRepository):
    mentors.changer_email("papa.malick", "")

    assert mentors.obtenir("papa.malick").email is None


def test_une_adresse_mal_formee_est_refusee(mentors: MentorRepository):
    with pytest.raises(SaisieInvalide):
        mentors.changer_email("papa.malick", "pas-une-adresse")

    assert mentors.obtenir("papa.malick").email == "papa.malick@xarala.example"


def test_changer_l_adresse_d_un_inconnu(mentors: MentorRepository):
    with pytest.raises(MentorIntrouvable):
        mentors.changer_email("fantome", "fantome@xarala.example")
