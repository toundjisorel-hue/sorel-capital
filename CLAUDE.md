# Sorel Capital : règles du projet

Championnat de stratégies d'investissement en **argent fictif**, sur le **vrai marché**, avec des produits achetables depuis l'Italie. Le propriétaire débute en Bourse et en GitHub.
Saison 2027 : du 28/12/2026 au 31/12/2027 (prolongée de deux mois à un an par le propriétaire le 28/12/2026, avant le premier ordre). Aucun argent réel avant 2028. But : savoir ce qui vaut le coup avant d'investir pour de vrai. Tout s'écrit en français simple.

## Ce qui ne bouge jamais pendant la saison (du 28/12/2026 à 9 h au 31/12/2027)
- Les stratégies, leurs poids et leurs seuils (`sorel/config.py`), les frais, les impôts et les règles de verdict (`sorel/verdict.py`). Sinon le test ne prouve plus rien.
- Une **nouvelle** stratégie peut entrer le 1er avril, le 1er juillet ou le 1er octobre 2027, avec 5 000 € fictifs et sa propre date de départ, sans toucher aux huit premières.
- Les fichiers du robot : `data/state.json`, `data/2027/*` (sauf `historique.json`), `site/index.html`, `site/data/`. Seul le robot les écrit.
- Le workflow `.github/workflows/`.

## Interdits
- Argent réel, ordre réel, ouverture de compte. Aucune clé ni jeton, ni lu, ni affiché, ni déplacé. Le dépôt est public : aucune information personnelle.
- Chiffre inventé ou non vérifié. Chaque chiffre affiché vient d'un calcul reproductible (dossier `labo/`) ou d'une source citée.
- Effacer un fichier du propriétaire, réécrire l'historique Git, forcer un envoi.

## Avant chaque envoi sur `main`
1. `pip install -r requirements.txt pytest` puis `python -m pytest tests -q` : tout doit passer. Le robot lance ces tests avant de travailler : un test cassé l'arrête.
2. Moteur modifié : `python labo/repetition.py 1` et `python labo/repetition.py 2`, zéro alerte et zéro écart. Page modifiée : `node --check site/app.js`, puis `labo/ecrans.py`.
3. `git pull --rebase` puis un seul commit clair en français, et `git push origin HEAD:main`. Vérifier ensuite que le passage suivant du robot est vert.

## Les attaques
Le propriétaire veut qu'on démonte le projet une fois par semaine, le dimanche soir, sans ménagement, pour qu'il progresse. Session courte : son quota est partagé avec d'autres projets. Le carnet est `docs/attaques.json`, affiché sur la page « Attaques » du dashboard.
- Lire le carnet d'abord, choisir un angle **nouveau** (idées dans `docs/pistes.md`, à compléter), chercher ce qui ferait vraiment perdre de l'argent ou croire une chose fausse.
- Ne jamais exécuter un ordre au prix du signal : décision à la clôture du jour J, exécution au plus tôt à la clôture de J+1 dans les tests (`EXEC` dans `labo/outils.py`).
- Prouver par un test sur de vraies données (`labo/`, outils dans `labo/outils.py`). Une attaque sans test n'est pas une attaque.
- Un résultat trop beau est d'abord une erreur : le recalculer par un autre chemin avant de l'écrire.
- Dire la vérité, même quand elle fait mal. Une attaque repoussée se note aussi.
- Ajouter une entrée : `id` suivant, `date`, `level` (haute, moyenne, basse), `status` (réparée, a résisté, ouverte, limite connue), `test`, `title`, `attack`, `result`, `action`. Phrases courtes, sans jargon.
- Un vrai bug (chiffre faux, robot en panne) se répare tout de suite, avec un test qui l'aurait attrapé. Les améliorations d'affichage se publient avec l'attaque de la semaine.
- Une idée de stratégie attend la prochaine date d'entrée (1er avril, 1er juillet, 1er octobre). Elle doit tenir sur des périodes et des pays jamais vus, impôts italiens payés, et être achetable en Italie (Trade Republic).
