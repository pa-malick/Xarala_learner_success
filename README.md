# Learner Success

[![CI](https://github.com/pa-malick/Xarala_learner_success/actions/workflows/ci.yml/badge.svg)](https://github.com/pa-malick/Xarala_learner_success/actions/workflows/ci.yml)

API de **scoring de risque des apprenants** : chaque apprenant reçoit un feu
🔴 rouge / 🟠 orange / 🟢 vert calculé à partir de règles explicites
(assiduité, connexions, progression), afin qu'un coach pédagogique puisse
repérer en un coup d'œil qui relancer — et savoir **pourquoi**.

S'y ajoute le **suivi mentor** : consulter l'évolution récente d'un apprenant,
enregistrer les interventions menées, signaler une situation temporaire, et
vérifier si l'activité repart après l'intervention.

Chaque mentor **se connecte** avec un mot de passe et ne voit que les cohortes
qui lui sont attribuées.

**Deux modes de stockage.** Avec `DATABASE_URL`, tout vit dans PostgreSQL.
Sans elle, l'API lit les CSV et écrit le suivi en JSON, exactement comme avant.
Le repli n'est pas un reliquat : sur le plan gratuit de Render une base expire
au bout de 30 jours, et une démonstration ne doit pas en dépendre.

## Structure

```
learner-success/
├── data/
│   ├── apprenants.csv          # dataset synthétique de 50 apprenants
│   ├── historique.csv          # activité quotidienne sur 30 jours
│   ├── mentors.csv             # mentors, cohortes, e-mail, mot de passe haché
│   ├── generate_dataset.py     # génération du dataset (seed fixe)
│   ├── generate_historique.py  # génération de l'historique (seed fixe)
│   ├── interventions.json      # suivi mentor (créé à l'exécution)
│   ├── situations.json         # situations temporaires (créé à l'exécution)
│   ├── alertes.json            # alertes automatiques (créé à l'exécution)
│   └── scores_observes.json    # dernier score vu par la détection (idem)
├── model/
│   ├── scoring.py              # règles de scoring + justifications
│   ├── loader.py               # lecture / validation du CSV (pandas)
│   ├── repository.py           # apprenants enrichis de leur score
│   ├── mentors.py              # association mentors → cohortes + connexion
│   ├── auth.py                 # mots de passe hachés et jetons signés
│   ├── historique.py           # activité quotidienne + résumés
│   ├── suivi.py                # interventions et situations temporaires
│   ├── alertes.py              # détection automatique et signalements
│   ├── notifications.py        # mail aux mentors après une passe de détection
│   ├── fichiers_json.py        # persistance JSON atomique partagée
│   └── reengagement.py         # comparaison avant / après intervention
├── api/
│   ├── main.py                 # endpoints FastAPI
│   └── schemas.py              # schémas Pydantic des réponses
├── outils/
│   └── creer_mentor.py         # création de compte mentor (ligne de commande)
├── db/
│   ├── schema.sql              # schéma PostgreSQL + fonction d'indicateurs
│   ├── connexion.py            # pool, DATABASE_URL, création du schéma
│   ├── importer.py             # chargement des CSV / JSON dans la base
│   └── repositories.py         # dépôts PostgreSQL (mêmes interfaces que model/)
├── frontend/                   # tableau de bord React + Vite
│   ├── src/services/           # appels à l'API et session mentor
│   ├── src/pages/              # liste des apprenants, détail, connexion
│   └── src/components/         # cartes, filtres, formulaires de suivi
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
| `GET` | `/alertes` | Alertes automatiques des cohortes du mentor |
| `POST` | `/alertes/scan` | Déclencher une passe de détection (planificateur) |
| `POST` | `/alertes/{alerte_id}/traiter` | Marquer une alerte comme traitée |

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

## Détection automatique

Le scoring dit *qui* est à risque quand on le lui demande. Il ne dit pas *quand*
la situation a basculé, et il n'avertit personne : tant que le tableau de bord
n'est pas ouvert, un apprenant passe au rouge sans que le mentor le sache.

La détection comble ce manque. À chaque passage, elle rejoue le scoring sur tous
les apprenants, compare chaque score au **dernier score observé**, et agit :

| Transition | Effet |
|---|---|
| vert → orange, vert → rouge, orange → rouge | Une alerte est ouverte |
| Apprenant arrivé après la mise en service, déjà à risque | Une alerte est ouverte |
| Score identique ou en amélioration | Rien : l'alerte existante reste telle quelle |
| Orange → rouge alors qu'une alerte est ouverte | L'alerte est **aggravée**, pas dupliquée |
| Retour au vert | L'alerte est clôturée (`retour_au_vert`) |

Quatre règles, choisies pour qu'un mentor ne soit jamais noyé :

- **Le tout premier passage ne fait que prendre un repère.** Il mémorise les
  scores et se tait. Sans cela, la mise en service signalerait d'un coup tous
  les apprenants déjà à risque — soit exactement la liste de priorité du
  tableau de bord, redite ailleurs. L'intérêt des alertes est de montrer ce qui
  **change** ; elles ne peuvent le faire qu'à partir d'un point de comparaison. La réponse du scan porte `premier_passage: true` ce
  jour-là, pour qu'on ne lise pas « 0 alerte » comme « tout va bien ».

- **Une seule alerte ouverte par apprenant.** Un apprenant rouge depuis trois
  semaines ne génère pas vingt-et-une alertes. En base, la règle est tenue par
  un index partiel : elle vaut même si le code se trompe.
- **Pas de réouverture sans nouvelle dégradation.** Une alerte traitée ne revient
  que si le score empire encore. Sinon le mentor verrait revenir chaque jour un
  cas dont il s'est déjà occupé.
- **Silence pendant une situation temporaire.** Un apprenant en pause connue
  (déplacement, panne de machine) ne déclenche rien : le mentor sait déjà.
  La dégradation n'est pas perdue pour autant — elle n'est pas mémorisée, donc
  l'alerte part dès la clôture de la situation.

Une alerte se ferme de trois façons : le mentor **enregistre une intervention**
(le cas normal — c'est le geste qu'on attendait de lui), il la marque traitée à
la main, ou l'apprenant repasse au vert.

### Quand la détection tourne

Deux moments, et le second existe parce que le premier ne suffit pas :

1. **À chaque consultation** — `GET /apprenants` et `GET /alertes` déclenchent
   une passe. Les données sont de toute façon relues à ce moment-là.
2. **Sur appel d'un planificateur** — `POST /alertes/scan`. Un apprenant qui
   décroche pendant que personne ne se connecte doit être signalé dès le
   lendemain, sans attendre qu'un mentor ouvre son tableau de bord.

Le scan planifié n'a pas de session mentor : il présente une clé dans l'en-tête
`X-Cle-Scan`, comparée à la variable `LEARNER_SUCCESS_CLE_SCAN`. Sans clé
configurée, la route n'accepte qu'un jeton mentor — une route de calcul ne
s'ouvre pas au public.

```bash
# Une fois par jour, depuis n'importe quel planificateur.
curl -X POST https://learner-success-api.onrender.com/alertes/scan \
     -H "X-Cle-Scan: $LEARNER_SUCCESS_CLE_SCAN"
```

La réponse dit ce qui a changé : `apprenants_examines`, `nouvelles`,
`aggravees`, `cloturees`, la liste des alertes ouvertes ou aggravées, et
`premier_passage` (voir la règle du repère plus haut).

Le plan gratuit de Render n'offre pas de cron interne, et les variables CI de
GitLab demandent le rôle Maintainer. Le planificateur est donc **cron-job.org**
(gratuit), configuré ainsi :

| Champ | Valeur |
|---|---|
| URL | `https://learner-success-api.onrender.com/alertes/scan` |
| Méthode | `POST` |
| En-tête | `X-Cle-Scan` = la valeur de `LEARNER_SUCCESS_CLE_SCAN` |
| Horaire | 7 h, du lundi au vendredi (Dakar est à UTC) |
| Délai d'attente | 60 s au minimum |

Le délai généreux n'est pas un luxe : sur le plan gratuit, le service s'endort
après quinze minutes sans requête et met jusqu'à une minute à redémarrer. Un
timeout court ferait conclure à un échec alors que le scan tourne.

Rien à craindre d'un appel en double : les alertes ne s'ouvrent que sur un
changement, un second passage ne trouve rien de neuf. C'est ce qui rend le
planificateur remplaçable sans risque.

### Prévenir les mentors par mail

Sans mail, la détection reste muette : les alertes existent, mais il faut ouvrir
le tableau de bord pour les découvrir — ce qui n'automatise rien du point de vue
du mentor. Le passage planifié (`POST /alertes/scan`, et lui seul) envoie donc
**un mail par mentor concerné**, listant ses apprenants signalés depuis le
dernier passage.

```
Objet : 2 apprenants signalés — dont 1 en risque élevé

Bonjour Papa Malick,

La détection automatique a signalé 2 apprenants dans vos cohortes depuis le
dernier passage :

[ROUGE]  Moussa Ndiaye — Dev Web - Dakar 2025 (etait orange)
    Aucune connexion depuis 9 jours (seuil critique : 7)
[ORANGE] Awa Fall — Dev Web - En ligne 2025
    2 absences sur les 30 derniers jours (seuil de vigilance : 2)

Ouvrir le tableau de bord : https://…/learner-success

Enregistrer une intervention referme l'alerte : elle sort de votre liste à
traiter.
```

Trois choix qui expliquent la forme :

- **Un seul mail par mentor et par passage.** Un mail par alerte remplirait la
  boîte le jour où une cohorte entière décroche, et serait lu comme du bruit.
- **Seul le scan planifié envoie.** Notifier à chaque consultation enverrait un
  message à chaque ouverture du tableau de bord. Une passe par jour, un mail par
  jour au plus.
- **Jamais de mail « rien à signaler ».** Un mentor sans alerte ne reçoit rien,
  et le tout premier passage (celui du repère) n'envoie à personne.

#### Deux transports au choix

Les deux tiennent dans la bibliothèque standard : aucune dépendance ajoutée.
**SMTP passe devant** quand les deux sont configurés — c'est le canal direct,
aucun tiers ne voit passer les noms des apprenants.

**SMTP** — n'importe quel fournisseur, Gmail compris (avec un mot de passe
d'application, pas le mot de passe du compte). STARTTLS systématique : les
identifiants ne partent jamais en clair.

| Variable | Rôle |
|---|---|
| `LEARNER_SUCCESS_SMTP_HOTE` | Serveur, ex. `smtp.gmail.com`. **C'est cette variable qui active le canal SMTP.** |
| `LEARNER_SUCCESS_SMTP_PORT` | `587` par défaut (port de soumission + STARTTLS). |
| `LEARNER_SUCCESS_SMTP_UTILISATEUR` | Compte d'envoi, ex. `suivi@xarala.sn`. Sert aussi d'expéditeur par défaut. |
| `LEARNER_SUCCESS_SMTP_MOT_DE_PASSE` | Mot de passe d'application. Jamais versionné. |

**Resend** ([resend.com](https://resend.com), plan gratuit : 100 mails/jour) —
une requête HTTP, pas de serveur de mail à configurer.

| Variable | Rôle |
|---|---|
| `LEARNER_SUCCESS_RESEND_CLE` | Clé d'API. Active le canal Resend si SMTP n'est pas configuré. |
| `LEARNER_SUCCESS_EXPEDITEUR` | Adresse d'envoi, ex. `Learner Success <alertes@xarala.sn>`. Le domaine doit être vérifié chez Resend. Par défaut `onboarding@resend.dev`, qui n'écrit qu'au propriétaire du compte. |

Commune aux deux :

| Variable | Rôle |
|---|---|
| `LEARNER_SUCCESS_URL_APP` | Adresse publique du front, pour le lien dans le mail. Sans elle, le mail n'en met pas. |

**Aucun des deux configuré : rien n'est envoyé**, et le scan le dit dans
`notifications.raison`. La détection, elle, continue de tourner.

L'adresse du mentor vient du référentiel : colonne `email` de `data/mentors.csv`,
ou colonne `email` de la table `utilisateur` en base. `python -m outils.creer_mentor
--email fatou.sarr@xarala.sn` la renseigne à la création. **Un mentor sans adresse
travaille normalement** — il voit ses alertes dans l'application, il n'est
simplement pas prévenu.

Un échec d'envoi n'interrompt jamais un scan : l'alerte est déjà enregistrée, le
mentor la verra en se connectant. Le compte des envois et des échecs est dans la
réponse du scan.

#### Laisser un automate envoyer (Make, n8n)

Quand aucun transport n'est configuré, la réponse du scan porte les mails déjà
rédigés dans `notifications.a_envoyer` — destinataire, objet, texte, un par
mentor concerné. Un automate n'a plus qu'à les poster avec sa propre connexion
Gmail, sans mot de passe d'application ni domaine à vérifier.

C'est le chemin retenu ici : **un scénario Make**, qui remplace du même coup le
planificateur.

1. *Schedule* : tous les jours à 7 h, du lundi au vendredi.
2. *HTTP → Make a request* : `POST {URL}/alertes/scan`, en-tête
   `X-Cle-Scan`, timeout 90 s (le service Render gratuit met jusqu'à une minute
   à se réveiller).
3. *Iterator* sur `notifications.a_envoyer`.
4. *Gmail → Send an email* : `to` = `destinataire`, `subject` = `sujet`,
   `content` = `texte`.

La rédaction et le tri par mentor restent dans le code, testés. L'automate ne
décide de rien : il poste ce qu'on lui donne. Le jour où une clé SMTP ou Resend
est configurée, `a_envoyer` se vide de lui-même — l'API envoie, et l'itérateur
de Make tourne à vide au lieu d'envoyer les mails en double.

Brancher un troisième canal (WhatsApp, SMS) revient à écrire une fonction
`envoyer(message)` et à l'ajouter à `transport()` : le reste ne bouge pas.

### Ce que l'alerte garde

Une alerte fige les `raisons` du moment. Quand le mentor l'ouvre deux jours plus
tard, il voit **ce qui a alerté ce jour-là**, pas ce qui est vrai maintenant. Le
score courant reste disponible sur la fiche de l'apprenant, à côté.

En mode fichiers, tout cela vit dans `data/alertes.json` et
`data/scores_observes.json`. Avec une base, dans les tables `alerte` et
`score_observe` — les deux seules du schéma qui gardent une trace du passé,
précisément parce qu'elle ne se recalcule pas.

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
set LEARNER_SUCCESS_ALERTES=C:\chemin\vers\alertes.json
set LEARNER_SUCCESS_SCORES_OBSERVES=C:\chemin\vers\scores_observes.json
set LEARNER_SUCCESS_MENTORS=C:\chemin\vers\mentors.csv
```

(`export` au lieu de `set` sur macOS / Linux.)

## Tests

```bash
python -m pytest
```

**217 tests** couvrent les règles de scoring (chaque seuil et ses limites), les
endpoints (via `TestClient`, sur un dataset figé à une date de référence fixe),
la génération des deux datasets, le suivi mentor (interventions, situations
temporaires, causes, persistance JSON), les quatre états du réengagement, la
restriction des cohortes par mentor, l'authentification (mots de passe, jetons,
routes protégées) et la création de compte.

**40 tests de plus** avec une base de test (voir plus bas), soit **257** —
sinon ils sont ignorés, pas échoués.

## Déploiement (Render)

Le fichier `render.yaml` décrit **tout le déploiement** : l'API, le front et la
base. Sur Render : **New → Blueprint**, choisir le dépôt, la branche
`dev-clean`, puis *Apply*. Les trois ressources sont créées ensemble et se
connaissent — il n'y a rien à recopier à la main dans le tableau de bord.

| Ressource | Rôle | Réglages |
|---|---|---|
| `learner-success-api` | API FastAPI | `pip install -r requirements.txt`, puis `uvicorn api.main:app --host 0.0.0.0 --port $PORT`, Python 3.12.8 |
| `learner-success-front` | Build Vite servi en statique | `npm ci && npm run build`, publié depuis `frontend/dist` |
| `learner-success-db` | PostgreSQL | plan gratuit, expire au bout de 30 jours |

Une fois en ligne, la documentation interactive est sur `/docs` : n'importe qui
peut tester l'API depuis son navigateur, sans rien installer.

> **Configurer les services à la main est le meilleur moyen de se tromper.**
> Les valeurs sensibles (`DATABASE_URL`, `LEARNER_SUCCESS_SECRET`) sont
> décrites en commentaire dans `render.yaml` ; recopier la *description* au
> lieu de la *valeur* donne un service qui ne démarre pas — ou, pire, un
> service qui démarre avec un secret devinable. Laisser le blueprint les
> remplir évite les deux.

### Comment le front trouve l'API

Vite fige ses variables **au moment du build** : rien ne se configure après
coup. Render fournit le nom d'hôte de l'API (`fromService`), le build en fait
une URL complète, et `VITE_API_URL` part dans le bundle.

En local la variable est absente : le front appelle `/api`, que le proxy Vite
renvoie vers `http://127.0.0.1:8000`. Rien à régler non plus.

Une réécriture `/*` → `/index.html` accompagne le site statique. Sans elle,
recharger la page sur `/apprenants/APP001` renverrait un 404 du serveur : le
fichier n'existe pas, et React Router n'a jamais la main pour s'en occuper.

### Le premier démarrage remplit la base

Le plan gratuit n'offre pas de terminal : impossible d'y lancer
`python -m db.importer` après coup. L'API s'en charge donc elle-même — elle
applique le schéma, et **si la base est vide**, y charge le dataset.

Ce dataset est **généré au moment du chargement**, dans un dossier temporaire.
Deux raisons : démarrer l'API ne doit réécrire aucun fichier versionné, et les
dates doivent dater du jour. Un CSV versionné vieillit entre deux
déploiements ; importé tel quel, il affiche toute la promotion en rouge pour
inactivité.

Rien de tout cela ne dépend d'une variable d'environnement, et c'est
délibéré : la fraîcheur des données ne doit pas pouvoir se perdre sur une
faute de frappe dans un tableau de bord.

Une base déjà peuplée n'est jamais retouchée. C'est ce qui fait tenir la
promesse de la base : les interventions saisies par les mentors survivent aux
redémarrages.

**Recharger une base partie de travers.** Sans terminal, le seul levier est
`LEARNER_SUCCESS_REAMORCER=1` : au démarrage suivant, l'API vide la base et la
recharge. C'est **destructif** — les interventions des mentors partent avec —
et la variable se retire juste après.

### Deux points à connaître

**L'instance s'endort.** Sur le plan gratuit, après 15 minutes sans trafic. Le
premier appel suivant met une trentaine de secondes à répondre, le temps du
réveil — c'est visible à la première connexion, pas ensuite.

**Sans base, le disque est éphémère.** Si `DATABASE_URL` disparaît (la base
gratuite expire au bout de 30 jours), l'API retombe sur les CSV et les JSON :
elle continue de répondre, mais les interventions sont perdues à chaque
redémarrage. Les datasets sont alors régénérés au démarrage
(`LEARNER_SUCCESS_REGENERER_AU_DEMARRAGE=1`), faute de quoi les dates
vieilliraient et tout le monde finirait en rouge pour inactivité.

### CORS

Toutes les origines sont autorisées : le front est servi depuis une autre
origine que l'API. L'identité voyage dans un en-tête `Authorization`, jamais
dans un cookie : le navigateur n'ajoute donc rien de lui-même, et
`allow_credentials` reste à `false`.

### Le secret de signature

`LEARNER_SUCCESS_SECRET` signe les jetons. Sur Render, Render le génère
(`generateValue: true`) et il n'apparaît nulle part dans le dépôt. **En local,
la variable est absente** : l'API retombe alors sur un secret de développement
et l'affiche au démarrage. C'est voulu, et c'est à ne jamais faire en ligne :
qui lit le dépôt peut forger un jeton valide.

Un secret **présent mais faible** est plus dangereux qu'un secret absent : rien
ne le trahit, l'API signe et vérifie normalement. Le démarrage refuse donc de
laisser passer en silence une valeur trop courte (moins de 32 caractères) ou
contenant des espaces — une phrase se devine, pas un tirage au hasard :

```bash
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

Changer le secret invalide tous les jetons déjà émis — les mentors connectés
devront se reconnecter.


## Authentification

Toutes les routes de données exigent un jeton. Sans en-tête `Authorization`,
l'API répond **401** et ne laisse sortir aucune donnée.

```bash
# 1. Se connecter
curl -X POST http://127.0.0.1:8000/auth/login \
     -H "Content-Type: application/json" \
     -d '{"mentor_id": "papa.malick", "mot_de_passe": "xarala2026"}'
# -> {"access_token": "eyJ...", "token_type": "bearer", "expires_in": 43200,
#     "mentor": {"mentor_id": "papa.malick", "nom": "...", "cohortes": [...]}}

# 2. Appeler l'API avec le jeton
curl -H "Authorization: Bearer eyJ..." http://127.0.0.1:8000/apprenants
```

| Route | Rôle |
|---|---|
| `POST /auth/login` | Échange identifiant + mot de passe contre un jeton (12 h) |
| `GET /auth/moi` | Décrit le mentor du jeton — sert au front à vérifier une session stockée |

**Comptes de démonstration.** Les quatre mentors de `data/mentors.csv` partagent
le mot de passe `xarala2026`. Le mot de passe n'est jamais stocké : seul son
hachage bcrypt figure dans le CSV. Ce sont des comptes de démonstration sur un
dataset synthétique — aucun compte réel n'est concerné.

### Créer un compte mentor

Il n'y a **pas de route d'inscription**, et c'est délibéré : un compte mentor
donne accès aux données d'apprenants réels, il se donne, il ne se prend pas.
Les comptes se créent avec un script — donc uniquement par quelqu'un qui a déjà
accès au serveur ou au dépôt. Aucune route exposée, aucune surface d'attaque
ajoutée.

```bash
# Interactif : le script pose les questions
python -m outils.creer_mentor

# Ou tout d'un coup, avec un mot de passe tiré au hasard
python -m outils.creer_mentor --identifiant fatou.sarr --nom "Fatou Sarr"                               --cohortes "Data Analyse - Dakar 2025" --generer

# Mot de passe oublié
python -m outils.creer_mentor --reinitialiser fatou.sarr --generer
```

`--generer` affiche le mot de passe **une seule fois**, à transmettre au
mentor. C'est le mode conseillé : `--mot-de-passe` laisse le mot de passe dans
l'historique du terminal. L'un des deux est obligatoire dès que le script
reçoit des arguments — il ne pose de questions que lancé seul.

Le script écrit là où l'API lit — PostgreSQL si `DATABASE_URL` est définie,
`data/mentors.csv` sinon — et le dit avant d'écrire. Pas besoin de redémarrer
l'API : le référentiel est relu dès que le fichier change.

### Ce que le jeton garantit

- **L'auteur d'une intervention n'est plus déclaratif.** Il vient du jeton, pas
  de l'URL ni du corps : personne ne peut signer une intervention au nom d'un
  autre mentor.
- **La restriction porte sur la fiche, pas seulement sur la liste.** Chaque
  route d'un apprenant vérifie sa cohorte : connaître un identifiant ne suffit
  plus à ouvrir la fiche. Une cohorte non attribuée renvoie **403**, qu'elle
  existe ou non — on ne révèle pas ce qui existe à qui n'y a pas droit.
- **Un identifiant inconnu et un mauvais mot de passe donnent le même 401**, au
  même mot près : la réponse n'apprend pas quels comptes existent.

## Limites connues

- **Pas de révocation.** Un jeton reste valable jusqu'à son expiration (12 h) ;
  se déconnecter l'efface du navigateur mais ne l'invalide pas côté serveur.
  Seul un changement de `LEARNER_SUCCESS_SECRET` invalide tous les jetons d'un
  coup.
- **Pas de gestion de compte dans l'interface.** Créer un mentor ou remettre
  un mot de passe passe par `outils/creer_mentor.py`, en ligne de commande. Un mentor
  ne peut pas changer son propre mot de passe depuis l'application.
- **`GET /apprenants` retourne tout le monde** des cohortes du mentor, verts
  compris ; c'est le filtre `?score=` ou le front qui restreint aux apprenants
  signalés.
- **En base, le dataset de démonstration vieillit.** Sans base, les CSV sont
  régénérés à chaque démarrage pour que les dates restent fraîches. Avec une
  base, les données sont réelles et ne bougent plus : un dataset synthétique
  importé finit donc par afficher tout le monde en rouge pour inactivité.
  En local, `python -m db.importer --vider` remet les compteurs à zéro. Sur le
  plan gratuit de Render, faute de terminal, il faut vider la base autrement —
  le prochain démarrage la trouve vide et la recharge tout seul.
- **L'amorçage ne rejoue pas.** L'API charge le dataset uniquement quand la
  base est vide. C'est délibéré — un rechargement automatique écraserait les
  interventions des mentors — mais cela veut dire qu'une correction du dataset
  ne se propage pas en ligne d'elle-même.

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
[`MODELE_DE_DONNEES.md`](MODELE_DE_DONNEES.md).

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

Sans cette variable, `tests/test_postgresql.py` est ignoré et le reste de la
suite tourne normalement.

## Prochaines étapes possibles

- Historisation des scores pour suivre l'évolution du risque dans le temps
- Notification hors application (email ou WhatsApp) en plus de la liste à traiter
- Pondération des critères plutôt qu'une règle « le premier déclenché gagne »
