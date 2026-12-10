# 0005 — Des comptes donnés, pas pris ; un jeton dans l'en-tête

## Contexte

Un compte mentor ouvre l'accès à des données d'apprenants. Le front et l'API
sont servis depuis deux origines différentes.

## Décision

- **Pas de route d'inscription.** Les comptes se créent avec
  `python -m outils.creer_mentor`, donc par quelqu'un qui a déjà accès au
  serveur. Mots de passe hachés avec bcrypt.
- **Un jeton signé (JWT HS256, 12 h) dans l'en-tête `Authorization`**, pas
  de cookie : le navigateur n'ajoute rien de lui-même, et le CORS reste
  simple, restreint à l'origine du front.
- **Le périmètre vient du jeton.** Chaque route d'un apprenant vérifie sa
  cohorte. Une cohorte non attribuée répond 403, qu'elle existe ou non.
- Le démarrage refuse un secret de signature de moins de 32 caractères.

## Conséquences

- L'auteur d'une intervention n'est pas déclaratif : il vient du jeton.
- Pas de révocation : un jeton vit jusqu'à son expiration. Changer le secret
  invalide tous les jetons d'un coup. Acceptable pour une équipe de quelques
  mentors, à revoir au-delà.
