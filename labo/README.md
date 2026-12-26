# Labo

Scripts d'attaque du projet, sur de vraies données, avec le même moteur que la saison (règles, frais, impôts italiens).

```
pip install -r requirements.txt
python labo/a01_deux_mois.py          # le premier lancement télécharge l'historique (une minute), gardé ensuite dans /tmp
```

- `outils.py` : historique, banc d'essai, courbes. Rien ici ne lit ni ne modifie les données du robot.
- `aNN_*.py` : une attaque par fichier. La question est en première ligne ; les résultats sont repris dans `docs/attaques.json`.
- `repetition.py` : répétition générale avant de publier un changement du moteur. Le vrai programme tourne sur la suite du marché, fabriquée,
  à partir d'une copie de l'état réel. À lancer avec deux graines différentes, puis une fois jusqu'à la fin de la saison (`python labo/repetition.py 3 0`).
- `ecrans.py` : photos du dashboard sur iPhone et PC, avec les débordements et les erreurs.
