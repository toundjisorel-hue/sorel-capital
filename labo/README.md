# Labo

Scripts d'attaque du projet, sur de vraies données, avec le même moteur que la saison (règles, frais, impôts italiens).

```
pip install -r requirements.txt
python labo/a01_deux_mois.py          # le premier lancement télécharge l'historique (une minute), gardé ensuite dans /tmp
```

- `outils.py` : historique, banc d'essai, courbes. Rien ici ne lit ni ne modifie les données du robot.
- `aNN_*.py` : une attaque par fichier. La question est en première ligne ; les résultats sont repris dans `docs/attaques.json`.
