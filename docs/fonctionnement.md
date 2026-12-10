# Fonctionnement : score, alertes, suivi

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

Une alerte se ferme de trois façons, et le motif de clôture le dit : le
mentor **enregistre une intervention** (`intervention`, le cas normal), il la
marque traitée à la main sans intervention tracée (`manuelle`), ou
l'apprenant repasse au vert (`retour_au_vert`).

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

Le plan gratuit de Render n'offre pas de cron interne. N'importe quel
planificateur externe convient, par exemple **cron-job.org** (gratuit) :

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

L'auteur **ne se met pas dans la requête** : il vient du jeton du mentor
connecté. La date est horodatée côté serveur.

```bash
curl -X POST http://127.0.0.1:8000/apprenants/APP002/interventions \
  -H "Authorization: Bearer $JETON" -H "Content-Type: application/json" \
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
curl -X POST http://127.0.0.1:8000/apprenants/APP002/interventions \
  -H "Authorization: Bearer $JETON" -H "Content-Type: application/json" \
  -d '{"type_action": "entretien", "cause": "technique", "note": "Pas de connexion chez lui."}'
```

`cause` et `note` sont **indépendantes** : une cause seule, une note seule, les
deux, ou aucune des deux. Un appel resté sans réponse s'enregistre sans rien
qualifier — la trace du suivi existe quand même.

### Périmètre d'un mentor

`data/mentors.csv` rattache chaque mentor à ses cohortes. Comme un apprenant
appartient déjà à une cohorte, la chaîne **mentor → cohorte → apprenant** est
complète, sans table d'association supplémentaire.

Le mentor est celui du jeton : aucun paramètre ne permet d'élargir son
périmètre.

| Situation | Réponse |
|---|---|
| Sans jeton | `401` |
| Cohorte attribuée au mentor | `200` |
| Cohorte non attribuée, même en tapant l'URL | `403` |

Le contrôle d'accès passe **avant** la lecture des données : une cohorte qui
n'existe pas et n'est pas attribuée renvoie `403`, pas `404` — on ne révèle pas
l'existence d'une cohorte à qui n'y a pas droit.

`GET /mentors` ne liste que le mentor connecté et les collègues avec qui il
partage au moins une cohorte : l'annuaire complet n'a pas à sortir.

### Signaler une situation temporaire

Un déplacement ou une panne de machine explique une baisse d'activité sans être
un abandon. La situation **ne modifie pas le score** : elle l'accompagne.

```bash
curl -X POST http://127.0.0.1:8000/apprenants/APP002/situation-temporaire \
  -H "Authorization: Bearer $JETON" -H "Content-Type: application/json" \
  -d '{"motif": "Panne de machine", "note": "PC en réparation, retour le 30."}'

curl -X DELETE -H "Authorization: Bearer $JETON" \
  http://127.0.0.1:8000/apprenants/APP002/situation-temporaire
```

Une seule situation peut être en cours à la fois : en ouvrir une seconde
renvoie `409`, clôturer sans situation ouverte renvoie `404`.

### Vérifier le réengagement

```bash
curl -H "Authorization: Bearer $JETON" http://127.0.0.1:8000/apprenants/APP002/reengagement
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
