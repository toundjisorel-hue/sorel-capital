# Raccourci iPhone : lancer Sorel Capital chaque soir à 22 h 40

GitHub saute parfois un horaire planifié. Ce raccourci demande une exécution chaque soir depuis ton iPhone.
Une exécution en trop ne double rien : la journée n'est enregistrée qu'une fois.

Durée : environ 10 minutes, une seule fois.

## 1. Créer un jeton GitHub limité à ce dépôt (sur ton iPhone, dans Brave)

1. Ouvre `https://github.com/settings/personal-access-tokens/new` (connecté à ton compte).
2. **Token name** : `Sorel raccourci`.
3. **Expiration** : 90 jours (GitHub te préviendra avant la fin ; il suffira d'en refaire un).
4. **Repository access** : *Only select repositories* → choisis `sorel-capital`.
5. **Permissions** → *Repository permissions* → **Actions** : *Read and write*. Ne touche à rien d'autre.
6. **Generate token**, puis copie le jeton affiché (il commence par `github_pat_`). Il ne s'affiche qu'une fois.

Ce jeton ne peut que lancer et consulter les exécutions de ce dépôt. Ne l'envoie à personne, pas même dans
une conversation : il reste uniquement dans le raccourci. Téléphone perdu ? Supprime-le sur la même page GitHub.

## 2. Créer le raccourci « Lancer Sorel » (app Raccourcis)

1. Onglet **Raccourcis** → **+** → **Ajouter une action** → cherche **Obtenir le contenu de l'URL**.
2. Dans le champ URL, colle :
   `https://api.github.com/repos/toundjisorel-hue/sorel-capital/actions/workflows/sorel.yml/dispatches`
3. Touche **Afficher plus** :
   - **Méthode** : `POST`
   - **En-têtes** → *Ajouter un nouvel en-tête* :
     - `Authorization` → `Bearer ` suivi de ton jeton (un espace après Bearer)
     - `Accept` → `application/vnd.github+json`
   - **Corps de la requête** : `JSON` → *Ajouter un nouveau champ* → *Texte* → clé `ref`, valeur `main`
4. Renomme le raccourci **Lancer Sorel**, puis **OK**.
5. Teste-le une fois (touche le raccourci) : rien ne s'affiche, c'est normal. Dans l'app GitHub ou dans
   Brave, *Actions* montre une nouvelle exécution « Sorel Capital » dans la minute.

## 3. L'automatiser chaque soir

1. Onglet **Automatisation** → **+** → **Heure de la journée**.
2. **22:40**, **Tous les jours**, puis **Exécuter immédiatement** (pas de confirmation à chaque fois).
3. **Suivant** → choisis **Lancer Sorel** → **OK**.

L'iPhone doit simplement être allumé à 22 h 40. Les horaires GitHub continuent de tourner en parallèle.
