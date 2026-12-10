# 0004 — N'alerter que sur un changement de score

## Contexte

Le tableau de bord dit qui est à risque, mais seulement quand on l'ouvre. Il
fallait prévenir le mentor sans le noyer : une alerte par apprenant rouge et
par jour serait vite ignorée.

## Décision

La détection compare chaque score au dernier score observé, et n'ouvre une
alerte que sur une dégradation. Quatre règles :

- le tout premier passage ne fait que prendre un repère, et le dit
  (`premier_passage`) ;
- une seule alerte ouverte par apprenant, garantie en base par un index
  unique partiel ;
- pas de réouverture sans nouvelle dégradation ;
- silence pendant une situation temporaire signalée.

Un mail par mentor et par passage planifié, jamais de mail « rien à
signaler ». Sans transport configuré, le scan renvoie les mails rédigés
(`a_envoyer`), qu'un automate comme Make peut poster.

## Conséquences

- Un second passage ne trouve rien de neuf : le planificateur peut être
  appelé deux fois sans effet de bord.
- Une alerte fige les raisons du jour où elle s'est ouverte ; le score
  courant reste visible à côté.
- Le motif de clôture distingue une intervention, un traitement manuel et un
  retour au vert : on peut mesurer ce que les mentors font des alertes.
