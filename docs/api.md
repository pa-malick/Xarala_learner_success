# API

La documentation interactive (Swagger) est servie sur `/docs` : en ligne,
<https://learner-success-api.onrender.com/docs>.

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

## Endpoints

| Méthode | Route | Description |
|---|---|---|
| `POST` | `/auth/login` | Connexion : identifiant + mot de passe → jeton |
| `GET` | `/auth/moi` | Mentor du jeton |
| `GET` | `/` | Informations sur le service (stockage actif, mode démo) |
| `GET` | `/apprenants` | Tous les apprenants avec leur score |
| `GET` | `/apprenants/{apprenant_id}` | Détail d'un apprenant + raisons du score |
| `GET` | `/cohortes` | Cohortes accessibles au mentor connecté |
| `GET` | `/cohortes/{cohorte}/apprenants` | Apprenants d'une cohorte avec leur score |
| `GET` | `/mentors` | Le mentor connecté et ses collègues de cohorte |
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

Toutes les réponses sont limitées aux cohortes du mentor connecté : le
périmètre vient du jeton, jamais d'un paramètre.

### Exemples

```bash
JETON=eyJ...   # obtenu par POST /auth/login
curl -H "Authorization: Bearer $JETON" http://127.0.0.1:8000/apprenants
curl -H "Authorization: Bearer $JETON" "http://127.0.0.1:8000/apprenants?score=rouge"
curl -H "Authorization: Bearer $JETON" http://127.0.0.1:8000/apprenants/APP002
```

Détail d'un apprenant (valeurs indicatives : elles dépendent de la date de
génération du dataset, voir [donnees.md](donnees.md)) :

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
