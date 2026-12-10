"""Fixtures partagees : dataset de test deterministe et client HTTP."""

from __future__ import annotations

from datetime import date, timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from api.main import (
    app,
    get_alertes,
    get_historique,
    get_mentors,
    get_repository,
    get_suivi,
)
from model import historique as historique_module
from model import loader
from model import mentors as mentors_module
from model.alertes import AlerteRepository
from model.auth import creer_jeton, hacher
from model.historique import HistoriqueRepository
from model.mentors import MentorRepository
from model.repository import ApprenantRepository
from model.suivi import SuiviRepository

# Date de reference figee : les scores des tests ne dependent pas du jour reel.
REFERENCE = date(2025, 6, 15)

# Chaque ligne cible une regle precise du moteur de scoring.
LIGNES_TEST = """\
apprenant_id,nom,cohorte,nb_absences,nb_connexions,progression_modules,projets_livres,derniere_connexion
APP001,Vert Parfait,Cohorte A,0,25,80,3,2025-06-15
APP002,Rouge Absences,Cohorte A,3,20,90,3,2025-06-14
APP003,Rouge Inactif,Cohorte A,0,18,90,3,2025-06-08
APP004,Rouge Progression,Cohorte A,0,22,15,1,2025-06-15
APP005,Orange Absences,Cohorte B,2,20,90,3,2025-06-14
APP006,Orange Inactif,Cohorte B,0,16,90,2,2025-06-11
APP007,Orange Progression,Cohorte B,1,17,45,2,2025-06-15
"""

# Historique sur 10 jours (2025-06-06 -> 2025-06-15). Les profils sont taillees
# pour les scenarios de reengagement : APP001 decroche puis repart, APP002
# decroche et ne repart pas, APP003 n'a aucun historique du tout.
PROFILS_HISTORIQUE = {
    # apprenant : (present, connexions, progression) jour par jour
    "APP001": [
        (1, 0, 50.0), (1, 0, 50.0), (0, 0, 50.0), (0, 0, 50.0), (1, 0, 50.0),
        (1, 2, 54.0), (1, 3, 60.0), (1, 2, 66.0), (1, 3, 73.0), (1, 2, 80.0),
    ],
    "APP002": [
        (1, 3, 70.0), (1, 2, 74.0), (1, 2, 78.0), (1, 3, 82.0), (1, 2, 86.0),
        (0, 0, 90.0), (0, 0, 90.0), (0, 0, 90.0), (0, 0, 90.0), (0, 0, 90.0),
    ],
    "APP004": [
        (1, 1, 15.0), (1, 1, 15.0), (1, 1, 15.0), (1, 1, 15.0), (1, 1, 15.0),
        (1, 1, 15.0), (1, 1, 15.0), (1, 1, 15.0), (1, 1, 15.0), (1, 1, 15.0),
    ],
}

JOURS_HISTORIQUE = 10

# Mot de passe commun aux mentors de test. Hache une seule fois : bcrypt est
# volontairement lent, et le refaire par test couterait plusieurs secondes.
MOT_DE_PASSE_TEST = "mot-de-passe-de-test"
HACHAGE_TEST = hacher(MOT_DE_PASSE_TEST)

# Quatre profils de mentor : multi-cohortes, mono-cohorte, un mentor sans
# aucune cohorte attribuee (cas limite a ne pas oublier), et un mentor dont le
# referentiel ne porte ni mot de passe ni adresse : il ne doit jamais pouvoir
# se connecter, et aucune notification ne peut l'atteindre.
LIGNES_MENTORS = f"""\
mentor_id,nom,cohortes,email,mot_de_passe_hash
papa.malick,Papa Malick,Cohorte A|Cohorte B,papa.malick@xarala.example,{HACHAGE_TEST}
mono.cohorte,Mono Cohorte,Cohorte A,mono.cohorte@xarala.example,{HACHAGE_TEST}
sans.cohorte,Sans Cohorte,,sans.cohorte@xarala.example,{HACHAGE_TEST}
sans.mot.de.passe,Sans Mot De Passe,Cohorte A,,
"""

# Le mentor par defaut des tests : il couvre les deux cohortes du dataset, donc
# les tests qui ne portent pas sur les droits ne voient aucune restriction.
MENTOR_PAR_DEFAUT = "papa.malick"


def entete_mentor(mentor_id: str = MENTOR_PAR_DEFAUT) -> dict[str, str]:
    """En-tete Authorization pret a l'emploi pour ce mentor."""
    return {"Authorization": f"Bearer {creer_jeton(mentor_id)}"}


def _lignes_historique() -> str:
    debut = REFERENCE - timedelta(days=JOURS_HISTORIQUE - 1)
    lignes = ["apprenant_id,date,present,connexions,progression"]
    for apprenant_id, journees in PROFILS_HISTORIQUE.items():
        for decalage, (present, connexions, progression) in enumerate(journees):
            jour = debut + timedelta(days=decalage)
            lignes.append(
                f"{apprenant_id},{jour.isoformat()},{present},{connexions},{progression}"
            )
    return "\n".join(lignes) + "\n"


@pytest.fixture
def csv_test(tmp_path: Path) -> Path:
    chemin = tmp_path / "apprenants_test.csv"
    chemin.write_text(LIGNES_TEST, encoding="utf-8")
    loader.vider_cache()
    yield chemin
    loader.vider_cache()


@pytest.fixture
def csv_historique(tmp_path: Path) -> Path:
    chemin = tmp_path / "historique_test.csv"
    chemin.write_text(_lignes_historique(), encoding="utf-8")
    historique_module.vider_cache()
    yield chemin
    historique_module.vider_cache()


@pytest.fixture
def csv_mentors(tmp_path: Path) -> Path:
    chemin = tmp_path / "mentors_test.csv"
    chemin.write_text(LIGNES_MENTORS, encoding="utf-8")
    mentors_module.vider_cache()
    yield chemin
    mentors_module.vider_cache()


@pytest.fixture
def repo(csv_test: Path) -> ApprenantRepository:
    return ApprenantRepository(chemin_csv=csv_test, reference=REFERENCE)


@pytest.fixture
def mentors(csv_mentors: Path) -> MentorRepository:
    return MentorRepository(chemin_csv=csv_mentors)


@pytest.fixture
def historique(csv_historique: Path) -> HistoriqueRepository:
    return HistoriqueRepository(chemin_csv=csv_historique, reference=REFERENCE)


@pytest.fixture
def suivi(tmp_path: Path) -> SuiviRepository:
    """Suivi isole par test : les fichiers JSON vivent dans le tmp_path."""
    return SuiviRepository(
        chemin_interventions=tmp_path / "interventions.json",
        chemin_situations=tmp_path / "situations.json",
    )


@pytest.fixture
def alertes(tmp_path: Path) -> AlerteRepository:
    """Alertes isolees par test : rien n'est ecrit dans data/."""
    return AlerteRepository(
        chemin_alertes=tmp_path / "alertes.json",
        chemin_scores=tmp_path / "scores_observes.json",
    )


@pytest.fixture
def client(
    repo: ApprenantRepository,
    historique: HistoriqueRepository,
    suivi: SuiviRepository,
    mentors: MentorRepository,
    alertes: AlerteRepository,
) -> TestClient:
    app.dependency_overrides[get_repository] = lambda: repo
    app.dependency_overrides[get_historique] = lambda: historique
    app.dependency_overrides[get_suivi] = lambda: suivi
    app.dependency_overrides[get_mentors] = lambda: mentors
    app.dependency_overrides[get_alertes] = lambda: alertes
    # Client authentifie par defaut : toutes les routes de donnees exigent un
    # jeton, et la plupart des tests ne portent pas sur l'authentification.
    yield TestClient(app, headers=entete_mentor())
    app.dependency_overrides.clear()


@pytest.fixture
def client_anonyme(
    repo: ApprenantRepository,
    historique: HistoriqueRepository,
    suivi: SuiviRepository,
    mentors: MentorRepository,
    alertes: AlerteRepository,
) -> TestClient:
    """Client sans jeton : pour verifier que les routes protegees refusent."""
    app.dependency_overrides[get_repository] = lambda: repo
    app.dependency_overrides[get_historique] = lambda: historique
    app.dependency_overrides[get_suivi] = lambda: suivi
    app.dependency_overrides[get_mentors] = lambda: mentors
    app.dependency_overrides[get_alertes] = lambda: alertes
    yield TestClient(app)
    app.dependency_overrides.clear()
