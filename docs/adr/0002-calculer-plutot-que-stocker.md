# 0002 — Stocker les faits saisis, calculer les indicateurs

## Contexte

La première version du modèle de données avait une table d'activités
quotidiennes, et des colonnes `progression` et `projets_livres`. La revue de
l'encadrant technique l'a fait remarquer : ce sont des agrégats, ils
divergent dès qu'une saisie est corrigée.

## Décision

La base ne stocke que ce qui est réellement saisi : présences par séance,
connexions, modules terminés, livrables rendus. Absences, connexions,
progression et projets se recalculent à la lecture, par la fonction SQL
`indicateurs_apprenant(jour_reference)`.

La date de référence est un argument, pas `CURRENT_DATE` : on peut rejouer
le calcul à n'importe quelle date, et tester sur un jeu figé.

## Conséquences

- Une correction de saisie se répercute partout, sans recalcul à lancer.
- Le score d'hier se recalcule exactement. C'est ce qui permet au mode démo
  de prendre un repère à J-3 (voir [0006](0006-mode-demo.md)).
- Seules les alertes et le dernier score observé gardent une trace du
  passé : ce sont les deux seules choses qui ne se recalculent pas.

Le détail est dans [modele-de-donnees.md](../modele-de-donnees.md).
