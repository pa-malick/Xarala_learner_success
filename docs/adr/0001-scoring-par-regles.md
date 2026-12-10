# 0001 — Un score par règles explicites, pas un modèle statistique

## Contexte

Le score est lu par un mentor, qui doit décider en quelques secondes qui
appeler et quoi lui dire. Les entretiens menés auprès de l'équipe pédagogique
l'ont montré : un score qu'on ne sait pas expliquer n'est pas utilisé. Par
ailleurs, il n'existe aucun historique d'abandons étiqueté sur lequel
entraîner un modèle.

## Décision

Trois signaux (absences sur 30 jours, jours depuis la dernière connexion,
progression), deux seuils chacun, trois niveaux. La première catégorie
déclenchée l'emporte : un critère rouge prime sur un critère orange. Chaque
score porte ses `raisons`, avec la valeur observée et le seuil franchi.

Les seuils sont des constantes en tête de `model/scoring.py`.

## Conséquences

- Chaque score se justifie en une phrase, affichable telle quelle.
- Ajuster un seuil ne touche ni l'API ni le front.
- Les règles ne pondèrent pas : un apprenant juste sous trois seuils reste
  vert. C'est la première évolution à envisager quand des données réelles
  permettront de mesurer la qualité des alertes.
