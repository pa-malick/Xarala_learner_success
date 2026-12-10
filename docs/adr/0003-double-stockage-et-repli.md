# 0003 — Deux stockages derrière la même interface, avec repli

## Contexte

Le projet a commencé sur des CSV, puis est passé à PostgreSQL. En septembre
2026, la base gratuite de Render a expiré : l'API ne démarrait plus, et la
démonstration est restée hors ligne.

## Décision

Les dépôts PostgreSQL (`db/repositories.py`) exposent exactement les méthodes
de leurs équivalents fichiers (`model/`). L'API choisit à chaque requête :
PostgreSQL si `DATABASE_URL` est définie et la base joignable, fichiers sinon.

Au démarrage, une base injoignable est écartée après 15 s, au lieu de faire
échouer le démarrage. `GET /` indique le stockage actif.

## Conséquences

- Une panne de base dégrade le service au lieu de l'éteindre.
- Les tests vérifient qu'à données égales, les deux stockages donnent les
  mêmes scores : c'est la garantie que l'interface est vraiment commune.
- Deux implémentations à maintenir. Le coût est réel, mais limité aux dépôts :
  ni l'API ni le moteur de scoring ne savent lequel ils utilisent.
