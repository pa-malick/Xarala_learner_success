# Learner Success

API de **scoring de risque des apprenants** : chaque apprenant reçoit un feu
🔴 rouge / 🟠 orange / 🟢 vert calculé à partir de règles explicites
(assiduité, connexions, progression), afin qu'un coach pédagogique puisse
repérer en un coup d'œil qui relancer — et savoir **pourquoi**.

S'y ajoute le **suivi mentor** : consulter l'évolution récente d'un apprenant,
enregistrer les interventions menées, signaler une situation temporaire, et
vérifier si l'activité repart après l'intervention.

Pas de base de données : les données d'activité sont lues depuis des CSV, le
suivi mentor est persisté en JSON.

> **Périmètre de cette branche : backend uniquement.** Le tableau de bord
> (React + Vite) vit sur une autre lignée du dépôt et n'est pas inclus ici.

## Structure

```
learner-success/
├── data/
│   ├── apprenants.csv          # dataset synthétique de 50 apprenants
│   ├── historique.csv          # activité quotidienne sur 30 jours
│   ├── mentors.csv             # mentors et cohortes attribuées
│   ├── generate_dataset.py     # génération du dataset (seed fixe)
│   ├── generate_historique.py  # génération de l'historique (seed fixe)
│   ├── interventions.json      # suivi mentor (créé à l'exécution)
│   └── situations.json         # situations temporaires (créé à l'exécution)
├── model/
│   ├── scoring.py              # règles de scoring + justifications
│   ├── loader.py               # lecture / validation du CSV (pandas)
│   ├── repository.py           # apprenants enrichis de leur score
│   ├── mentors.py              # association mentors → cohortes
│   ├── historique.py           # activité quotidienne + résumés
│   ├── suivi.py                # interventions et situations temporaires
│   └── reengagement.py         # comparaison avant / après intervention
├── api/
│   ├── main.py                 # endpoints FastAPI
│   └── schemas.py              # schémas Pydantic des réponses
├── tests/                      # tests unitaires (pytest)
├── pytest.ini                  # pythonpath + testpaths
├── requirements.txt
└── README.md
```

## Installation

```bash
cd learner-success
python -m venv .venv
.venv\Scripts\activate          # Windows (PowerShell : .venv\Scripts\Activate.ps1)
# source .venv/bin/activate     # macOS / Linux
pip install -r requirements.txt
```

## Lancer l'API

```bash
uvicorn api.main:app --reload
```

- API : http://127.0.0.1:8000
- Documentation interactive (Swagger) : http://127.0.0.1:8000/docs

## Endpoints

| Méthode | Route | Description |
|---|---|---|
| `GET` | `/` | Informations sur le service |
| `GET` | `/apprenants` | Tous les apprenants avec leur score |
| `GET` | `/apprenants/{apprenant_id}` | Détail d'un apprenant + raisons du score |
| `GET` | `/cohortes` | Cohortes accessibles au mentor connecté |
| `GET` | `/cohortes/{cohorte}/apprenants` | Apprenants d'une cohorte avec leur score |
| `GET` | `/mentors` | Mentors et cohortes qui leur sont attribuées |
| `GET` | `/apprenants/{id}/activite-recente` | Activité jour par jour + résumé |
| `GET` | `/apprenants/{id}/interventions` | Historique des interventions |
| `POST` | `/apprenants/{id}/interventions` | Enregistrer une intervention |
| `GET` | `/apprenants/{id}/situation-temporaire` | Situation en cours + historique |
| `POST` | `/apprenants/{id}/situation-temporaire` | Signaler une situation temporaire |
| `DELETE` | `/apprenants/{id}/situation-temporaire` | Clôturer la situation en cours |
| `GET` | `/apprenants/{id}/reengagement` | L'activité a-t-elle repris ? |
| `GET` | `/apprenants/{id}/activite-post-intervention` | Activité depuis la dernière intervention |

Les deux routes de liste acceptent un filtre optionnel `?score=rouge|orange|vert`.
`/activite-recente` accepte `?jours=1..30` (30 par défaut).

`/apprenants`, `/cohortes` et `/cohortes/{cohorte}/apprenants` acceptent
`?mentor_id=` : la réponse est alors limitée aux cohortes attribuées à ce
mentor. Voir « Périmètre d'un mentor » plus bas.

### Exemples

```bash
curl http://127.0.0.1:8000/apprenants
curl "http://127.0.0.1:8000/apprenants?score=rouge"
curl http://127.0.0.1:8000/apprenants/APP002
curl "http://127.0.0.1:8000/cohortes/Dev%20Web%20-%20Dakar%202025/apprenants"
```

Détail d'un apprenant (valeurs indicatives : elles dépendent de la date de
génération du dataset — voir « Dataset » plus bas) :

```json
{
  "apprenant_id": "APP002",
  "nom": "Moussa Ndiaye",
  "cohorte": "Dev Web - Dakar 2025",
  "nb_absences": 3,
  "nb_connexions": 7,
  "progression_modules": 43.0,
  "projets_livres": 2,
  "derniere_connexion": "2026-08-13",
  "jours_depuis_connexion": 2,
  "score": "rouge",
  "raisons": [
    {
      "code": "absences_elevees",
      "libelle": "3 absences sur les 30 derniers jours (seuil critique : 3)",
      "niveau": "rouge"
    }
  ]
}
```

Les listes renvoient aussi un récapitulatif :

```json
{
  "total": 50,
  "date_reference": "2026-08-15",
  "repartition": { "rouge": 17, "orange": 12, "vert": 21 },
  "apprenants": [ ... ]
}
```

## Règles de scoring

Les règles sont évaluées dans cet ordre ; **la première catégorie déclenchée
l'emporte** (un critère rouge prime toujours sur un critère orange).

| Score | Condition (l'une suffit) |
|---|---|
| 🔴 **rouge** — risque élevé | `nb_absences >= 3` **OU** dernière connexion il y a `>= 7` jours **OU** `progression_modules < 20 %` |
| 🟠 **orange** — risque modéré | `nb_absences >= 2` **OU** dernière connexion il y a `>= 4` jours **OU** `progression_modules < 50 %` |
| 🟢 **vert** — ok | tout le reste |

Chaque score est accompagné de ses `raisons` : le ou les critères réellement
déclenchés, avec la valeur observée et le seuil. Un apprenant vert reçoit lui
aussi une justification (`aucun_signal_faible`).

Les seuils sont des constantes en tête de `model/scoring.py`
(`SEUIL_ABSENCES_ROUGE`, `SEUIL_INACTIVITE_ORANGE`, …) : les ajuster ne demande
aucune modification de l'API.

L'inactivité est calculée par rapport à **la date du jour** (champ
`date_reference` dans les réponses).

## Suivi mentor

### Enregistrer une intervention

L'auteur **ne se met pas dans le corps de la requête** : il vient du mentor
identifié, passé en paramètre `mentor_id`. La date est horodatée côté serveur.

```bash
curl -X POST "http://127.0.0.1:8000/apprenants/APP002/interventions?mentor_id=papa.malick" \
  -H "Content-Type: application/json" \
  -d '{"type_action": "appel", "note": "Injoignable, message laissé à sa sœur."}'
```

Types d'action du MVP : `appel`, `entretien`, `autre`.

Le champ `date` du corps est optionnel et sert **uniquement** à reprendre un
suivi tenu ailleurs (l'équipe pédagogique le gérait sur Excel). Laissé vide, il
est horodaté automatiquement.

### Identifier la cause

Après l'échange, le mentor peut qualifier ce qui bloque. Six catégories issues
du terrain :

| Cause | Exemple |
|---|---|
| `financiere` | Ne peut plus payer le transport |
| `technique` | Pas de machine, pas de connexion |
| `personnelle` | Santé, situation personnelle |
| `familiale` | Événement familial |
| `motivationnelle` | Perte de sens, découragement |
| `autre` | Tout ce qui n'entre pas dans les cinq précédentes |

```bash
curl -X POST "http://127.0.0.1:8000/apprenants/APP002/interventions?mentor_id=papa.malick" \
  -H "Content-Type: application/json" \
  -d '{"type_action": "entretien", "cause": "technique", "note": "Pas de connexion chez lui."}'
```

`cause` et `note` sont **indépendantes** : une cause seule, une note seule, les
deux, ou aucune des deux. Un appel resté sans réponse s'enregistre sans rien
qualifier — la trace du suivi existe quand même.

### Périmètre d'un mentor

`data/mentors.csv` rattache chaque mentor à ses cohortes. Comme un apprenant
appartient déjà à une cohorte, la chaîne **mentor → cohorte → apprenant** est
complète, sans table d'association supplémentaire.

```bash
curl "http://127.0.0.1:8000/cohortes?mentor_id=awa.ndiaye"
curl "http://127.0.0.1:8000/apprenants?mentor_id=awa.ndiaye"
curl "http://127.0.0.1:8000/cohortes/Dev%20Mobile%20-%20Thies%202025/apprenants?mentor_id=awa.ndiaye"  # 403
```

| Situation | Réponse |
|---|---|
| `mentor_id` absent | Aucune restriction — comportement historique |
| Cohorte attribuée au mentor | `200` |
| Cohorte non attribuée, même en tapant l'URL | `403` |
| `mentor_id` inconnu | `404` |

Le contrôle d'accès passe **avant** la lecture des données : une cohorte qui
n'existe pas et n'est pas attribuée renvoie `403`, pas `404` — on ne révèle pas
l'existence d'une cohorte à qui n'y a pas droit.

`GET /mentors` liste les mentors et leurs cohortes (utile pour peupler un
sélecteur côté front).

### Signaler une situation temporaire

Un déplacement ou une panne de machine explique une baisse d'activité sans être
un abandon. La situation **ne modifie pas le score** : elle l'accompagne.

```bash
curl -X POST http://127.0.0.1:8000/apprenants/APP002/situation-temporaire \
  -H "Content-Type: application/json" \
  -d '{"motif": "Panne de machine", "note": "PC en réparation, retour le 30."}'

curl -X DELETE http://127.0.0.1:8000/apprenants/APP002/situation-temporaire
```

Une seule situation peut être en cours à la fois : en ouvrir une seconde
renvoie `409`, clôturer sans situation ouverte renvoie `404`.

### Vérifier le réengagement

```bash
curl http://127.0.0.1:8000/apprenants/APP002/reengagement
```

La règle compare l'activité observée **après** la dernière intervention à celle
de la **même durée avant** elle, sur trois signaux : taux de présence,
connexions par jour, progression gagnée.

| État | Signification |
|---|---|
| `reprise_detectee` | Au moins un des trois signaux est en hausse |
| `pas_encore_de_reprise` | Aucun signal en hausse |
| `donnees_insuffisantes` | Moins de 2 jours observés depuis l'intervention |
| `aucune_intervention` | Rien à comparer : aucune intervention enregistrée |

Chaque réponse porte un `libelle` affichable tel quel et le détail `avant` /
`apres` de chaque signal, pour que le mentor voie sur quoi repose le verdict.

## Dataset

`data/apprenants.csv` — 50 apprenants, 4 cohortes.

| Colonne | Description |
|---|---|
| `apprenant_id` | Identifiant (`APP001` …) |
| `nom` | Nom complet |
| `cohorte` | Cohorte de rattachement |
| `nb_absences` | Absences sur les 30 derniers jours |
| `nb_connexions` | Connexions à la plateforme sur les 30 derniers jours |
| `progression_modules` | Progression pédagogique, 0-100 % |
| `projets_livres` | Nombre de projets rendus |
| `derniere_connexion` | Date de dernière connexion (ISO `AAAA-MM-JJ`) |

Le générateur tire d'abord un **profil** par apprenant (assidu, régulier,
irrégulier, décrocheur) puis ses métriques dans les plages correspondantes :
les indicateurs restent cohérents entre eux (peu de connexions ⇒ faible
progression, et jamais plus de connexions que de jours réellement actifs).

Comme les dates sont générées relativement au jour de génération, le dataset
« vieillit » : au bout de quelques jours, tout le monde bascule en rouge pour
inactivité. Régénérez-le pour repartir d'une situation fraîche :

```bash
python data/generate_dataset.py            # seed 42 par défaut
python data/generate_dataset.py --seed 7   # autre tirage
python data/generate_historique.py         # à relancer après le dataset
```

⚠️ `generate_historique.py` **dérive** du dataset : régénérer `apprenants.csv`
sans régénérer l'historique désaligne les deux fichiers.

### Historique quotidien

`data/historique.csv` — 50 apprenants × 30 jours = 1 500 lignes.

| Colonne | Description |
|---|---|
| `apprenant_id` | Identifiant de l'apprenant |
| `date` | Jour observé (ISO `AAAA-MM-JJ`) |
| `present` | Présence en cours ce jour-là (0/1) |
| `connexions` | Connexions à la plateforme ce jour-là |
| `progression` | Progression cumulée à cette date, 0-100 % |

L'historique n'est pas tiré indépendamment : il est **dérivé** de
`apprenants.csv`, de sorte que les deux fichiers racontent la même histoire.
Pour chaque apprenant dont la dernière connexion tombe dans la fenêtre :

- nombre de jours absents = `nb_absences`
- somme des connexions quotidiennes = `nb_connexions`
- progression du dernier jour = `progression_modules`

La progression n'avance que les jours de connexion, et aucune connexion
n'apparaît après `derniere_connexion`.

### Chemins surchargeables

Pour pointer vers d'autres fichiers sans toucher au code :

```bash
set LEARNER_SUCCESS_CSV=C:\chemin\vers\apprenants.csv        # Windows
set LEARNER_SUCCESS_HISTORIQUE=C:\chemin\vers\historique.csv
set LEARNER_SUCCESS_INTERVENTIONS=C:\chemin\vers\interventions.json
set LEARNER_SUCCESS_SITUATIONS=C:\chemin\vers\situations.json
set LEARNER_SUCCESS_MENTORS=C:\chemin\vers\mentors.csv
```

(`export` au lieu de `set` sur macOS / Linux.)

## Tests

```bash
python -m pytest
```

150 tests couvrent les règles de scoring (chaque seuil et ses limites), les
endpoints (via `TestClient`, sur un dataset figé à une date de référence fixe),
la génération des deux datasets, le suivi mentor (interventions, situations
temporaires, causes, persistance JSON), les quatre états du réengagement et la
restriction des cohortes par mentor.

## Déploiement (Render)

Le fichier `render.yaml` décrit le service. Sur Render : **New → Blueprint**,
choisir le dépôt, la branche `dev-clean`, puis *Apply*.

| Réglage | Valeur |
|---|---|
| Build | `pip install -r requirements.txt` |
| Start | `uvicorn api.main:app --host 0.0.0.0 --port $PORT` |
| Python | 3.12.8 |

Une fois en ligne, la documentation interactive est sur `/docs` : n'importe qui
peut tester l'API depuis son navigateur, sans rien installer.

### Deux points à connaître

**Le disque est éphémère.** Les interventions et situations temporaires sont
écrites dans des fichiers JSON : elles sont **perdues au redémarrage** du
service. Sur le plan gratuit, l'instance s'endort après 15 minutes d'inactivité
— et le premier appel suivant met ~30 secondes à répondre, le temps du réveil.
C'est acceptable pour une démonstration ; la persistance durable passera par une
base de données.

**Les datasets sont régénérés à chaque démarrage.** Les dates du dataset sont
relatives au jour de génération : sans cela, une instance déployée vieillirait
et afficherait tout le monde en rouge pour inactivité au bout de quelques jours.
La variable `LEARNER_SUCCESS_REGENERER_AU_DEMARRAGE=1` déclenche la
régénération ; elle est activée sur Render uniquement, jamais en local.

### CORS

Toutes les origines sont autorisées : le front est servi depuis une autre
origine que l'API. Aucune donnée personnelle ni authentification par cookie
n'est en jeu à ce stade.

## Limites connues

- **`mentor_id` n'est pas authentifié** : c'est un paramètre de requête, pas une
  identité vérifiée. N'importe quel appelant peut se déclarer n'importe quel
  mentor, ou simplement omettre le paramètre pour lever la restriction. La
  chaîne mentor → cohorte → apprenant est en place et testée, mais elle ne
  devient une vraie frontière de sécurité qu'une fois `mentor_id` remplacé par
  un jeton signé et rendu obligatoire.
- **`GET /apprenants` retourne tout le monde**, verts compris ; c'est le filtre
  `?score=` ou le front qui restreint aux apprenants signalés.

## Prochaines étapes possibles

- Persistance en base (PostgreSQL) à la place des CSV et des fichiers JSON
- Authentification réelle des mentors (jeton signé) rendant `mentor_id` obligatoire
- Historisation des scores pour suivre l'évolution du risque dans le temps
- Alertes automatiques vers les coachs pour les apprenants passés en rouge
- Pondération des critères plutôt qu'une règle « le premier déclenché gagne »
