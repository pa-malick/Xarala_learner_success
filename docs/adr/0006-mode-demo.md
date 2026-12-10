# 0006 — Une démonstration qui ne vieillit pas

## Contexte

La démonstration publique tourne sur un dataset synthétique, dont les dates
sont relatives au jour de génération. Une base chargée une fois vieillit : au
bout d'une semaine, toute la promotion est rouge pour inactivité, et il n'y a
plus rien à montrer. Par ailleurs, le premier passage de la détection ne fait
que prendre un repère (voir [0004](0004-alertes-sur-changement.md)) : un
visiteur arrivant sur une base neuve ne verrait aucune alerte.

## Décision

Avec `LEARNER_SUCCESS_MODE_DEMO=1`, dès que la date des données n'est plus
celle du jour, la requête suivante recharge un dataset du jour, puis prend un
repère des scores à J-3. Le rechargement est protégé par un verrou, pour que
deux requêtes simultanées ne le lancent pas deux fois.

## Conséquences

- Un visiteur voit toujours un tableau réaliste, avec des alertes à traiter.
- Les saisies des visiteurs disparaissent le lendemain : c'est voulu pour une
  démonstration, et c'est pourquoi le mode est une variable, désactivée par
  défaut.
- Le repère à J-3 n'est possible que parce que les indicateurs se
  recalculent à n'importe quelle date (voir
  [0002](0002-calculer-plutot-que-stocker.md)).
