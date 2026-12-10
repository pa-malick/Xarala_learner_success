# Déploiement

| Élément | Où | Plan |
|---|---|---|
| API FastAPI | Render, service web Python (Francfort) | gratuit |
| Front React | Render, site statique | gratuit |
| Base PostgreSQL 16 | Neon (Francfort) | gratuit, sans expiration |
| Intégration continue | GitHub Actions | gratuit |

En ligne :

- Front : <https://learner-success-front.onrender.com>
- API : <https://learner-success-api.onrender.com> (Swagger sur `/docs`)

## Lancer tout le projet en local

```bash
docker compose up --build
```

Puis <http://localhost:5173>, identifiant `papa.malick`, mot de passe
`xarala2026`. Compose démarre trois conteneurs : PostgreSQL 16, l'API et le
serveur de développement Vite, qui relaie `/api` vers le conteneur de l'API.
La base démarre vide : l'API y charge un dataset du jour au premier démarrage.

Sans Docker, voir le [README](../README.md#lancer-le-projet-en-local).

## Intégration continue

`.github/workflows/ci.yml` tourne à chaque push sur `main` et à chaque pull
request. Deux jobs en parallèle :

| Job | Étapes |
|---|---|
| Backend | `ruff check`, puis `pytest` contre un **PostgreSQL 16 de service** |
| Frontend | `npm ci`, ESLint, Vitest, build Vite |

La base de service n'est pas un détail : sans elle, les tests PostgreSQL
seraient ignorés, et la CI dirait vert sur une moitié du code seulement.
Avec elle, la suite vérifie entre autres qu'à données égales, la base et les
fichiers donnent les mêmes scores.

## Render

`render.yaml` décrit les deux services, commentés réglage par réglage.

| Service | Build | Démarrage |
|---|---|---|
| `learner-success-api` | `pip install -r requirements.txt` | `uvicorn api.main:app --host 0.0.0.0 --port $PORT` |
| `learner-success-front` | `npm ci && VITE_API_URL="https://$API_HOST" npm run build` | fichiers statiques de `frontend/dist` |

Les déploiements sont **manuels**, depuis la branche `main` du dépôt GitHub :
on déploie ce que la CI a validé.

### Pourquoi Neon plutôt que la base de Render

La base gratuite de Render expire au bout de 30 jours. C'est arrivé en
septembre 2026 : l'hôte a disparu, l'API ne démarrait plus, et la
démonstration est restée hors ligne. Deux corrections, l'une ne suffisant pas
sans l'autre :

1. **La base est chez Neon**, dont le plan gratuit n'expire pas.
2. **L'API ne dépend plus de la base pour démarrer.** Si la base est
   injoignable (hôte disparu, mot de passe faux), elle abandonne après 15 s,
   le note, et retombe sur les CSV et les JSON. `GET /` le dit dans le champ
   `stockage` : `postgresql`, `fichiers`, ou `fichiers (repli : base
   injoignable)`.

### Le mode démo

Le dataset est synthétique, et ses dates sont relatives au jour de
génération. Sans rien faire, il vieillit : au bout d'une semaine, toute la
promotion est rouge pour inactivité, et la démonstration ne montre plus rien.

Avec `LEARNER_SUCCESS_MODE_DEMO=1`, dès que la date des données n'est plus
celle du jour, l'API recharge un dataset du jour à la requête suivante, puis
prend un repère de scores **à J-3**. Le premier passage de la détection trouve
donc de vraies dégradations : un visiteur voit des alertes à traiter dès sa
première connexion, au lieu d'une liste vide.

Le revers est assumé : les interventions saisies par les visiteurs sont
effacées au rechargement du lendemain. C'est ce qu'on attend d'une
démonstration publique ; le jour où l'outil sert avec de vraies données, la
variable se retire.

### Vérifier un déploiement

```bash
python scripts/verifier_deploiement.py https://learner-success-api.onrender.com
```

Le script (bibliothèque standard seule) rejoue le parcours d'un mentor :
stockage PostgreSQL actif, refus sans jeton, connexion, liste et répartition
des scores, alertes ouvertes, fiche avec ses raisons, saisie d'une
intervention, fermeture de l'alerte. Il sort en erreur au premier écart.

### Ce qu'il faut savoir du plan gratuit

**L'instance s'endort** après 15 minutes sans trafic. Le premier appel suivant
peut prendre jusqu'à une minute, le temps du réveil ; les suivants sont
immédiats.

**Pas de terminal.** D'où l'amorçage dans l'application : au démarrage, l'API
applique le schéma (idempotent) et, si la base est vide, y charge le dataset.
Pour recharger une base partie de travers : `LEARNER_SUCCESS_REAMORCER=1`,
redémarrer, retirer la variable. C'est destructif.

## Variables d'environnement

| Variable | Rôle |
|---|---|
| `DATABASE_URL` | Base PostgreSQL. Absente : stockage en fichiers. |
| `LEARNER_SUCCESS_SECRET` | Signe les jetons. Généré par Render, jamais versionné. |
| `LEARNER_SUCCESS_ORIGINES` | Origines autorisées en CORS, séparées par des virgules. Absente : toutes. |
| `LEARNER_SUCCESS_MODE_DEMO` | `1` : dataset rechargé chaque jour (voir plus haut). |
| `LEARNER_SUCCESS_CLE_SCAN` | Clé du planificateur pour `POST /alertes/scan`. |
| `LEARNER_SUCCESS_REAMORCER` | `1` : vide et recharge la base au démarrage. Destructif. |
| `LEARNER_SUCCESS_REGENERER_AU_DEMARRAGE` | `1` : régénère les CSV au démarrage (mode fichiers). |
| `LEARNER_SUCCESS_SMTP_*`, `LEARNER_SUCCESS_RESEND_CLE`, `LEARNER_SUCCESS_EXPEDITEUR`, `LEARNER_SUCCESS_URL_APP` | Mail aux mentors, voir [fonctionnement.md](fonctionnement.md#prévenir-les-mentors-par-mail). |

### CORS

Le front est servi depuis une autre origine que l'API. En ligne, seule son
adresse est autorisée (`LEARNER_SUCCESS_ORIGINES`) : un autre site ne peut pas
appeler l'API depuis le navigateur d'un mentor. L'identité voyage dans un
en-tête `Authorization`, jamais dans un cookie : `allow_credentials` reste à
`false`.

### Le secret de signature

**En local, la variable est absente** : l'API retombe sur un secret de
développement et l'affiche au démarrage. C'est à ne jamais faire en ligne :
qui lit le dépôt peut forger un jeton valide.

Un secret **présent mais faible** est plus dangereux qu'un secret absent, car
rien ne le trahit. Le démarrage refuse donc une valeur de moins de
32 caractères ou contenant des espaces :

```bash
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

Changer le secret invalide tous les jetons émis : les mentors connectés
devront se reconnecter.
