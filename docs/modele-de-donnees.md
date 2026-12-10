# Modèle de données — Learner Success

Le modèle cible, revu le 19 août 2026 après les retours d'Ousseynou.

---

## Ce qui a changé, et pourquoi

Quatre remarques d'Ousseynou sur la première version. Toutes vont dans le même
sens : **ne stocker que ce qui est saisi, calculer le reste.**

| Remarque | Ce que devient le modèle |
|---|---|
| « Entité Activités quotidiennes : je ne pense pas que vous en ayez besoin » | La table **disparaît**. Ses trois colonnes trouvent leur vraie place ci-dessous. |
| « La connexion doit être dans la table utilisateur » | La connexion appartient à l'**utilisateur**, pas à une ligne d'activité journalière. |
| « La présence est gérée dans la table session » | La présence se lit dans les **séances**, là où elle est réellement saisie. |
| « La progression, on la calcule » | Plus de colonne `progression` : elle se déduit des **modules terminés**. |
| « `cohorte_id` ne doit pas être là » (Apprenant) | Le lien apprenant ↔ cohorte passe par une table **`inscription`**. |
| « `projets_livrés`, c'est un champ calculé » | Plus de colonne : le compte se déduit des **livrables rendus**. |

Le fil conducteur : une donnée dupliquée finit toujours par diverger de sa
source. Chaque champ retiré ici était une copie d'une information saisie
ailleurs.

> **Ce qui ne change pas :** les règles métier, l'API et l'interface. Le niveau
> de risque reste calculé à chaque consultation, jamais stocké. Seule la forme
> des données change.

---

## D'où l'on part

Le MVP fonctionne **sans base de données** : l'activité est lue depuis des CSV,
le suivi mentor écrit en JSON. Ce choix a permis de livrer vite, et il tient
parce qu'une seule couche lit les données — tout le reste travaille sur le
résultat.

| Aujourd'hui | Demain |
|---|---|
| `data/apprenants.csv` | `utilisateur` + `apprenant` + `cohorte` + `inscription` |
| `data/historique.csv` | `seance` + `presence` + `connexion` + `module_termine` |
| `data/mentors.csv` | `utilisateur` + `mentor` + `mentor_cohorte` |
| `data/interventions.json` | `intervention` |
| `data/situations.json` | `situation_temporaire` |

---

## Le schéma

```
                        utilisateur
                     (identité, mot de passe,
                      dernière connexion)
                       │              │
              ┌────────┘              └────────┐
              │ 1,1                       1,1  │
           mentor                            apprenant
              │                          ┌──────┼──────────────┐
         mentor_cohorte                  │      │              │
              │ N,1                 inscription │              │
              │                          │ N,1  │              │
           cohorte ────── 1,N ───────────┘      │              │
              │                                 │              │
            seance ──── presence ───────────────┤              │
                                                │              │
            connexion ──────────────────────────┤              │
            module_termine ─────────────────────┤              │
            livrable ───────────────────────────┤              │
                                                │              │
            intervention ───────────────────────┘              │
            situation_temporaire ──────────────────────────────┘
```

L'auteur d'une intervention est un **mentor** : `intervention` porte aussi une
clé étrangère vers `mentor`.

---

## Les tables

### utilisateur

Le compte : qui est la personne, et comment elle se connecte. Mentors et
apprenants sont tous des utilisateurs — c'est ce qui permet à un même compte de
changer de rôle sans changer d'identité.

| Colonne | Type | Contrainte |
|---|---|---|
| `id` | SERIAL | **PK** |
| `identifiant` | VARCHAR(60) | NOT NULL · UNIQUE — ex. `papa.malick` |
| `nom` | VARCHAR(120) | NOT NULL |
| `email` | VARCHAR(160) | UNIQUE · NULL autorisé |
| `mot_de_passe_hash` | VARCHAR(120) | NULL = compte sans connexion possible |
| `derniere_connexion_le` | TIMESTAMPTZ | NULL = ne s'est jamais connecté |

C'est ici que vit **la connexion**, comme demandé. `derniere_connexion_le` est
mis à jour à chaque authentification réussie.

### connexion

Le journal des connexions, une ligne par connexion.

| Colonne | Type | Contrainte |
|---|---|---|
| `id` | BIGSERIAL | **PK** |
| `utilisateur_id` | INTEGER | NOT NULL · FK → `utilisateur` |
| `connecte_le` | TIMESTAMPTZ | NOT NULL · DEFAULT now() |

> ⚠️ **À confirmer avec Ousseynou.** Le scoring compte les connexions sur 30
> jours : `derniere_connexion_le` seule ne suffit pas, il faut un historique.
> Si la plateforme journalise déjà les connexions ailleurs, cette table
> disparaît et on lit la leur. Voir les questions en fin de document.

### mentor

| Colonne | Type | Contrainte |
|---|---|---|
| `id` | SERIAL | **PK** |
| `utilisateur_id` | INTEGER | NOT NULL · UNIQUE · FK → `utilisateur` |

### apprenant

| Colonne | Type | Contrainte |
|---|---|---|
| `id` | SERIAL | **PK** |
| `utilisateur_id` | INTEGER | NOT NULL · UNIQUE · FK → `utilisateur` |
| `reference` | VARCHAR(20) | NOT NULL · UNIQUE — ex. `APP001` |

Ni `cohorte_id`, ni `projets_livres` : les deux ont quitté la table.

### cohorte

| Colonne | Type | Contrainte |
|---|---|---|
| `id` | SERIAL | **PK** |
| `nom` | VARCHAR(120) | NOT NULL · UNIQUE |
| `date_debut` | DATE | NULL autorisé |
| `date_fin` | DATE | NULL autorisé |

### inscription

Le lien apprenant ↔ cohorte, sorti de la table `apprenant`.

| Colonne | Type | Contrainte |
|---|---|---|
| `apprenant_id` | INTEGER | **PK** · FK → `apprenant` |
| `cohorte_id` | INTEGER | **PK** · FK → `cohorte` |
| `inscrit_le` | DATE | NOT NULL · DEFAULT CURRENT_DATE |
| `sortie_le` | DATE | NULL = inscription en cours |

**Pourquoi une table :** un apprenant peut refaire une session, changer de
cohorte, ou en suivre deux. Une colonne `cohorte_id` sur `apprenant` interdit
tout cela et efface l'historique dès qu'on la modifie.

### mentor_cohorte

Un mentor suit plusieurs cohortes, une cohorte peut avoir plusieurs mentors.

| Colonne | Type | Contrainte |
|---|---|---|
| `mentor_id` | INTEGER | **PK** · FK → `mentor` |
| `cohorte_id` | INTEGER | **PK** · FK → `cohorte` |

### seance

Une séance de cours planifiée pour une cohorte.

| Colonne | Type | Contrainte |
|---|---|---|
| `id` | BIGSERIAL | **PK** |
| `cohorte_id` | INTEGER | NOT NULL · FK → `cohorte` |
| `date` | DATE | NOT NULL |
| `intitule` | VARCHAR(160) | NULL autorisé |

### presence

La présence d'un apprenant à une séance — **la présence est gérée ici**, comme
demandé.

| Colonne | Type | Contrainte |
|---|---|---|
| `seance_id` | BIGINT | **PK** · FK → `seance` |
| `apprenant_id` | INTEGER | **PK** · FK → `apprenant` |
| `present` | BOOLEAN | NOT NULL |

Une absence n'est plus une ligne d'activité quotidienne inventée : c'est une
séance réelle à laquelle l'apprenant n'était pas.

### module et module_termine

| `module` | Type | Contrainte |
|---|---|---|
| `id` | SERIAL | **PK** |
| `cohorte_id` | INTEGER | NOT NULL · FK → `cohorte` |
| `intitule` | VARCHAR(160) | NOT NULL |
| `ordre` | SMALLINT | NOT NULL |

| `module_termine` | Type | Contrainte |
|---|---|---|
| `apprenant_id` | INTEGER | **PK** · FK → `apprenant` |
| `module_id` | INTEGER | **PK** · FK → `module` |
| `termine_le` | DATE | NOT NULL |

**La progression se calcule** : modules terminés ÷ modules de la cohorte.

### projet et livrable

| `projet` | Type | Contrainte |
|---|---|---|
| `id` | SERIAL | **PK** |
| `cohorte_id` | INTEGER | NOT NULL · FK → `cohorte` |
| `intitule` | VARCHAR(160) | NOT NULL |

| `livrable` | Type | Contrainte |
|---|---|---|
| `apprenant_id` | INTEGER | **PK** · FK → `apprenant` |
| `projet_id` | INTEGER | **PK** · FK → `projet` |
| `livre_le` | DATE | NOT NULL |

**Les projets livrés se comptent** : `COUNT(*)` sur `livrable`.

### intervention

| Colonne | Type | Contrainte |
|---|---|---|
| `id` | BIGSERIAL | **PK** |
| `apprenant_id` | INTEGER | NOT NULL · FK → `apprenant` |
| `mentor_id` | INTEGER | NOT NULL · FK → `mentor` — l'auteur |
| `type_action` | ENUM | NOT NULL · appel, entretien, autre |
| `cause` | ENUM | NULL autorisé · 6 valeurs |
| `note` | VARCHAR(500) | NULL autorisé |
| `enregistree_le` | TIMESTAMPTZ | NOT NULL · DEFAULT now() |

### situation_temporaire

| Colonne | Type | Contrainte |
|---|---|---|
| `id` | BIGSERIAL | **PK** |
| `apprenant_id` | INTEGER | NOT NULL · FK → `apprenant` |
| `motif` | VARCHAR(120) | NOT NULL · 2 caractères minimum |
| `note` | VARCHAR(500) | NULL autorisé |
| `ouverte_le` | TIMESTAMPTZ | NOT NULL · DEFAULT now() |
| `cloturee_le` | TIMESTAMPTZ | NULL = situation en cours |

### score_observe

Dernier score vu par la détection automatique, un par apprenant.

| Colonne | Type | Contrainte |
|---|---|---|
| `apprenant_id` | INTEGER | **PK** · FK → `apprenant` |
| `score` | niveau_score | NOT NULL · `vert` / `orange` / `rouge` |
| `observe_le` | TIMESTAMPTZ | NOT NULL · DEFAULT now() |

Cette table stocke bien un score — et c'est la seule. Elle ne contredit pas la
règle « le niveau de risque n'est pas stocké » (voir plus bas) : ce n'est pas
*le* score de l'apprenant, celui-là reste recalculé à chaque consultation. C'est
la **mémoire du passage précédent**, qui ne sert qu'à une comparaison. Sans
elle, impossible de distinguer « rouge depuis trois semaines » de « rouge depuis
ce matin » : le premier ne doit rien déclencher, le second si.

### alerte

Le signalement automatique lui-même.

| Colonne | Type | Contrainte |
|---|---|---|
| `id` | BIGSERIAL | **PK** |
| `apprenant_id` | INTEGER | NOT NULL · FK → `apprenant` |
| `score` | niveau_score | NOT NULL · niveau au moment du signalement |
| `score_precedent` | niveau_score | NULL = première détection |
| `raisons` | JSONB | NOT NULL · règles déclenchées, figées |
| `declenchee_le` | TIMESTAMPTZ | NOT NULL · DEFAULT now() |
| `mise_a_jour_le` | TIMESTAMPTZ | NULL tant que l'alerte n'a pas été aggravée |
| `cloturee_le` | TIMESTAMPTZ | NULL = alerte à traiter |
| `motif_cloture` | motif_cloture | `intervention` / `retour_au_vert` / `manuelle` |
| `traitee_par` | INTEGER | FK → `mentor` · NULL si clôture automatique |

Un index partiel `UNIQUE (apprenant_id) WHERE cloturee_le IS NULL` garantit
**une seule alerte ouverte par apprenant** : un apprenant rouge depuis trois
semaines ne peut pas produire vingt-et-une alertes, même si le code se trompe.
Même mécanisme que pour `situation_temporaire`.

`raisons` est le seul champ dérivé conservé du schéma, et c'est délibéré : le
mentor qui ouvre une alerte deux jours plus tard doit voir *ce qui a alerté ce
jour-là*, pas ce qui est vrai maintenant. Recalculé, ce champ raconterait autre
chose que le signalement.

---

## Ce que le scoring lit, et d'où

Les cinq indicateurs du feu rouge / orange / vert. **Aucun n'est stocké** : tous
se calculent depuis les tables ci-dessus.

| Indicateur | Source |
|---|---|
| `nb_absences` | `presence` où `present = false`, sur 30 jours |
| `nb_connexions` | `connexion` sur 30 jours |
| `derniere_connexion` | `utilisateur.derniere_connexion_le` |
| `progression` | `module_termine` ÷ `module` de la cohorte |
| `projets_livres` | `COUNT` sur `livrable` |

```sql
CREATE VIEW apprenant_indicateurs AS
SELECT
    a.id,
    u.derniere_connexion_le::date                       AS derniere_connexion,
    (SELECT COUNT(*) FROM presence p
       JOIN seance s ON s.id = p.seance_id
      WHERE p.apprenant_id = a.id AND NOT p.present
        AND s.date > CURRENT_DATE - INTERVAL '30 days') AS nb_absences,
    (SELECT COUNT(*) FROM connexion c
      WHERE c.utilisateur_id = u.id
        AND c.connecte_le > CURRENT_DATE - INTERVAL '30 days') AS nb_connexions,
    (SELECT COUNT(*) FROM livrable l
      WHERE l.apprenant_id = a.id)                      AS projets_livres,
    COALESCE(ROUND(100.0 * (
        SELECT COUNT(*) FROM module_termine mt WHERE mt.apprenant_id = a.id
    ) / NULLIF((
        SELECT COUNT(*) FROM module m WHERE m.cohorte_id = i.cohorte_id
    ), 0), 2), 0)                                       AS progression
FROM apprenant a
JOIN utilisateur u ON u.id = a.utilisateur_id
JOIN inscription i ON i.apprenant_id = a.id AND i.sortie_le IS NULL;
```

---

## Trois décisions de conception

### 1. Le niveau de risque n'est pas stocké

Aucune colonne `score` ou `niveau_risque`. Le feu est recalculé à chaque
consultation, depuis les règles et les données du moment.

**Pourquoi :** un score stocké se périme dès que l'activité change, et devient
modifiable à la main — donc contestable. Recalculé, il est toujours juste et
toujours justifiable.

**La seule exception**, `score_observe`, ne dit pas où en est l'apprenant mais
où il en était au passage précédent : c'est une trace d'observation, pas un
indicateur. Rien ne l'affiche, rien ne s'en sert pour décider d'un feu — elle
sert uniquement à repérer le *changement*, qui, lui, ne se recalcule pas.

### 2. Rien de dérivé n'est dupliqué

C'est la remarque d'Ousseynou, généralisée. Absences, connexions, progression,
projets livrés : tout se calcule, rien ne se copie.

**Pourquoi :** une donnée dupliquée finit toujours par diverger de sa source.
Ici la saisie est la seule vérité, le reste en découle.

### 3. Une seule situation temporaire ouverte à la fois

Garanti par la base elle-même, pas seulement par le code :

```sql
CREATE UNIQUE INDEX situation_ouverte_unique
    ON situation_temporaire (apprenant_id) WHERE cloturee_le IS NULL;
```

**Pourquoi :** deux pauses simultanées pour le même apprenant n'ont pas de sens,
et rendraient la clôture ambiguë. Un index unique partiel rend la situation
impossible, même si le code se trompe.

> La situation temporaire **n'altère jamais le niveau de risque** — aucune
> colonne ne les relie. Elle l'explique, elle ne le masque pas : l'apprenant
> reste rouge, mais le mentor comprend pourquoi.

---

## Questions restées ouvertes

À confirmer avant de figer le schéma. Chacune change une table.

1. **Le journal des connexions existe-t-il déjà ?** Le scoring compte les
   connexions sur 30 jours. `utilisateur.derniere_connexion_le` donne la
   dernière, pas le nombre. Faut-il créer la table `connexion`, ou la
   plateforme journalise-t-elle déjà les connexions quelque part ?

2. **« La présence est gérée dans la table session » — une séance, ou une
   présence ?** Nous avons compris : `seance` = le cours planifié,
   `presence` = qui y était. Si votre table `session` porte déjà le couple
   apprenant + présence, nous nous alignons sur la vôtre.

3. **Un apprenant peut-il être dans plusieurs cohortes ?** La table
   `inscription` le permet (redoublement, changement de cohorte). Si la règle
   Xarala est « une seule cohorte, définitive », une contrainte d'unicité suffit
   à le garantir.

4. **La progression se mesure-t-elle en modules ?** Nous l'avons supposé
   (modules terminés ÷ modules de la cohorte). Si c'est en pourcentage de
   parcours, en heures, ou en une autre unité, la table `module_termine` change
   de forme.

5. **Avez-vous un schéma de référence de la plateforme ?** Les noms de tables
   ci-dessus (`utilisateur`, `seance`, `module`) sont les nôtres. S'il existe un
   schéma Xarala, nous prenons ses noms plutôt que d'en imposer de nouveaux.

---

## Ce que la migration changerait dans le code

Peu de choses, et c'est voulu : la lecture des données est isolée dans une
seule couche.

| Fichier | Impact |
|---|---|
| `model/loader.py` | **Remplacé** — requêtes SQL au lieu de la lecture CSV |
| `model/historique.py` | **Remplacé** — présence et connexions lues en base |
| `model/suivi.py` | **Remplacé** — INSERT/UPDATE au lieu de l'écriture JSON |
| `model/mentors.py` | **Remplacé** — jointure `utilisateur` + `mentor_cohorte` |
| `model/auth.py` | Inchangé — le hachage et les jetons ne dépendent pas du stockage |
| `model/scoring.py` | Inchangé |
| `model/reengagement.py` | Inchangé |
| `model/alertes.py` | **Remplacé** — tables `alerte` et `score_observe` au lieu des JSON |
| `api/` | Inchangé |
| `frontend/` | Inchangé |

Les règles métier, l'API et l'interface ne bougent pas. **Seule la source des
données change.**
