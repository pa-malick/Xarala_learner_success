# Données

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
inactivité. En ligne, le mode démo s'en charge (voir
[deploiement.md](deploiement.md)). En local, régénérez-le :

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
set LEARNER_SUCCESS_ALERTES=C:\chemin\vers\alertes.json
set LEARNER_SUCCESS_SCORES_OBSERVES=C:\chemin\vers\scores_observes.json
set LEARNER_SUCCESS_MENTORS=C:\chemin\vers\mentors.csv
```

(`export` au lieu de `set` sur macOS / Linux.)

## PostgreSQL

```bash
# 1. Une base (ici en local, jetable)
docker run -d --name learner-success-pg -p 55433:5432 \
    -e POSTGRES_PASSWORD=test -e POSTGRES_DB=learner_success postgres:16

export DATABASE_URL=postgresql://postgres:test@127.0.0.1:55433/learner_success

# 2. Schéma + chargement du dataset
python -m db.importer --vider

# 3. L'API bascule toute seule
uvicorn api.main:app --reload
```

Retirer `DATABASE_URL` suffit à revenir aux CSV. Aucun autre changement : les
dépôts PostgreSQL exposent exactement les méthodes de leurs équivalents dans
`model/`, et ni l'API ni le moteur de scoring ne savent lequel ils utilisent.

### Ce que le schéma ne stocke pas

Absences, connexions, progression et projets livrés **ne sont pas des
colonnes** : ils se recalculent à chaque lecture, depuis `presence`,
`connexion`, `module_termine` et `livrable`.

```sql
-- Les indicateurs à une date donnée
SELECT * FROM indicateurs_apprenant(DATE '2026-08-15');

-- Raccourci : les indicateurs du jour
SELECT * FROM apprenant_indicateurs;
```

La fonction prend la date de référence en argument plutôt que d'appeler
`CURRENT_DATE` : sans cela, impossible de rejouer un calcul à une date passée,
ni de tester sur un jeu de données figé.

Le détail du modèle et les raisons de chaque choix sont dans
[`modele-de-donnees.md`](modele-de-donnees.md).

### L'import reconstitue les faits

Les CSV portent des données **déjà agrégées** (`nb_absences`, progression en
%), alors que le schéma ne stocke que la saisie. `db/importer.py` fait donc le
chemin inverse : une séance par cohorte et par jour, une ligne de `connexion`
par connexion, un `module_termine` par point de progression.

Une seule perte de précision, et elle est propre au dataset synthétique : la
progression du CSV a des décimales (`25.6 %`), alors qu'un module vaut 1 % —
elle est donc arrondie à l'entier. Sur des données réelles la question ne se
pose pas : la progression *est* un nombre de modules terminés.

### Tester avec une vraie base

```bash
export LEARNER_SUCCESS_TEST_DATABASE_URL=postgresql://postgres:test@127.0.0.1:55433/learner_success_test
pytest
```

Sans cette variable, les tests PostgreSQL sont ignorés (pas échoués) et le
reste de la suite tourne normalement. La CI GitHub, elle, les lance toujours,
contre un PostgreSQL 16 de service.
