# Learner Success

[![CI](https://github.com/pa-malick/Xarala_learner_success/actions/workflows/ci.yml/badge.svg)](https://github.com/pa-malick/Xarala_learner_success/actions/workflows/ci.yml)

**Repérer les apprenants qui décrochent, dire pourquoi, et prévenir leur
mentor avant qu'il ne soit trop tard.**

Projet mené pendant le Xarala Talent Camp par la Squad Djoloff, de l'enquête
terrain jusqu'au déploiement.

## Démo en ligne

| | |
|---|---|
| Application | <https://learner-success-front.onrender.com> |
| API (Swagger) | <https://learner-success-api.onrender.com/docs> |
| Compte de démonstration | `papa.malick` / `xarala2026` |

Les données sont synthétiques et rechargées chaque jour. L'hébergement est
gratuit : après un quart d'heure sans visite, le premier chargement peut
prendre jusqu'à une minute.

## Le problème

Dans une formation, un apprenant ne décroche pas d'un coup : il manque une
séance, puis se connecte moins, puis cesse d'avancer. Les signaux existent,
mais ils sont éparpillés. Le mentor découvre la situation quand il est déjà
trop tard pour la rattraper.

## Ce que fait l'outil

- **Un score par apprenant**, rouge, orange ou vert, à partir de trois
  signaux : absences, inactivité, progression. Chaque score affiche ses
  raisons (« aucune connexion depuis 9 jours, seuil critique : 7 »).
- **Des alertes sur changement.** Une détection quotidienne compare chaque
  score au précédent, ouvre une alerte quand un apprenant se dégrade et
  envoie un mail récapitulatif à son mentor.
- **Le suivi du mentor.** Il enregistre ses interventions (appel, entretien)
  et la cause identifiée, signale une situation temporaire, puis voit si
  l'activité de l'apprenant reprend.
- **Un accès cloisonné.** Chaque mentor se connecte et ne voit que ses
  cohortes, jusque dans l'API.

## Architecture

```
 Navigateur ──► Front React (Render, statique)
                    │  HTTPS + jeton JWT
                    ▼
              API FastAPI (Render) ──► PostgreSQL 16 (Neon)
                    │                    └ repli : CSV / JSON
                    ▲
  Planificateur ────┘  POST /alertes/scan, chaque matin
  (Make, cron)         └► mail aux mentors concernés
```

| Couche | Technologies |
|---|---|
| Backend | Python 3.12, FastAPI, Pydantic, psycopg 3, pandas, PyJWT, bcrypt |
| Base | PostgreSQL 16 : schéma normalisé, indicateurs calculés en SQL |
| Frontend | React 19, Vite 7, React Router |
| Qualité | pytest, Vitest, ruff, ESLint, GitHub Actions |
| Exploitation | Render, Neon, Docker Compose, Make |

Les choix qui surprennent à la première lecture sont expliqués dans les
[notes de décision](docs/adr/README.md). Par exemple : pourquoi des règles
plutôt qu'un modèle statistique, pourquoi l'API survit à la perte de sa base.

## Qualité

- **355 tests backend** (pytest), dont 67 contre une vraie base PostgreSQL,
  et **106 tests frontend** (Vitest).
- **Intégration continue** à chaque push : lint, tests avec un PostgreSQL de
  service, build du front.
- **Un script de recette**, [`scripts/verifier_deploiement.py`](scripts/verifier_deploiement.py),
  rejoue le parcours d'un mentor sur l'environnement en ligne : connexion,
  liste, alerte, intervention, fermeture de l'alerte.

## Lancer le projet en local

Avec Docker, tout le projet en une commande :

```bash
docker compose up --build
```

Puis <http://localhost:5173>, avec le compte de démonstration.

Sans Docker :

```bash
python -m venv .venv
.venv\Scripts\activate             # macOS / Linux : source .venv/bin/activate
pip install -r requirements-dev.txt
uvicorn api.main:app --reload      # http://127.0.0.1:8000/docs

cd frontend
npm ci
npm run dev                        # http://localhost:5173
```

Sans `DATABASE_URL`, l'API lit les CSV de `data/` et écrit le suivi en JSON.

```bash
python -m pytest       # backend
cd frontend && npm test  # frontend
```

## Structure

```
api/        routes FastAPI et schémas des réponses
model/      scoring, alertes, notifications, suivi, authentification
db/         schéma PostgreSQL, import, dépôts (même interface que model/)
data/       dataset synthétique et ses générateurs
outils/     création de comptes mentor en ligne de commande
scripts/    recette d'un déploiement
frontend/   tableau de bord React
tests/      tests backend
docs/       documentation détaillée et notes de décision
```

## Documentation

| Document | Contenu |
|---|---|
| [Fonctionnement](docs/fonctionnement.md) | Règles de scoring, détection, mails, suivi mentor |
| [API](docs/api.md) | Authentification, routes, exemples |
| [Données](docs/donnees.md) | Dataset, PostgreSQL, import |
| [Modèle de données](docs/modele-de-donnees.md) | Schéma et raisons de chaque table |
| [Déploiement](docs/deploiement.md) | Render, Neon, mode démo, CI, variables |
| [Notes de décision](docs/adr/README.md) | Les six choix structurants |
| [Livrables](docs/livrables/README.md) | Persona, MoSCoW, user stories, contrat d'API, rapport, présentation (PDF) |

## Équipe

**Squad Djoloff**, Xarala Talent Camp.

| Membre | Rôle |
|---|---|
| Papa Malick NDIAYE | Développeur principal : moteur de scoring, modèle de données et PostgreSQL, API, alertes et notifications, authentification, déploiement et CI |
| Cheikh Massamba Dia | Interface : parcours mentor complet, design system, accessibilité, tests frontend |
| Kiné DIALLO | Produit et terrain : entretiens, persona, besoins classés, suivi des livrables |

## Limites connues

- **Données synthétiques.** Les seuils n'ont pas encore été confrontés à de
  vraies cohortes : c'est la prochaine étape avant toute pondération.
- **Pas de révocation de jeton.** Un jeton reste valable 12 h ; changer le
  secret les invalide tous.
- **Comptes en ligne de commande.** Créer un mentor ou réinitialiser un mot
  de passe passe par `python -m outils.creer_mentor`, pas par l'interface.

## Pistes

- Historiser les scores pour suivre l'évolution du risque dans le temps.
- Pondérer les critères, une fois des données réelles disponibles.
- Ajouter un canal WhatsApp aux notifications : une fonction `envoyer` à
  écrire, le reste ne bouge pas.
