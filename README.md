# Sorel Capital — Saison 2027

Des stratégies d'investissement testées avec de l'**argent fictif**, sur le **marché réel**, uniquement avec des produits
**achetables depuis l'Italie**. Saison du 28 décembre 2026 au 31 décembre 2027.

- Dashboard : https://toundjisorel-hue.github.io/sorel-capital/
- Telegram : un message quand un ordre est décidé ou passé (sans son la nuit), et le bilan complet chaque samedi.
- Simulation pédagogique, pas un conseil d'investissement.

## Comment ça marche

1. Le soir, après la clôture de Wall Street, chaque stratégie regarde le marché et décide : garder, acheter ou vendre.
2. Le lendemain à 9 h, l'ordre est exécuté au vrai prix d'ouverture de Xetra. Si un prix manque, rien n'est exécuté.
3. Chaque portefeuille est valorisé à la vraie clôture de chaque séance, en euros, frais et impôts compris.
4. À la fin de la saison, chaque stratégie reçoit un verdict selon des règles écrites avant le départ (`sorel/verdict.py`) : son passé décide
   (rapporte-t-elle plus que le S&P 500 gardé ? protège-t-elle ?), le direct vérifie qu'elle se comporte normalement. Les gérants IA
   n'ont pas de passé : ils doivent battre le S&P 500 gardé et 95 portefeuilles sur 100 tirés au sort (`sorel/luck.py`).

## Les attaques

Le projet est attaqué exprès, plusieurs fois par mois au moins, sur de vraies données : `docs/attaques.json` tient le carnet (page « Attaques » du
dashboard) et `labo/` contient les tests. Les règles de travail sont dans `CLAUDE.md`.

## Les stratégies (5 000 € fictifs chacune)

| Stratégie | Ce qu'elle fait |
| --- | --- |
| **Sorel 2027** (principale) | 30 % S&P 500, 30 % or, 40 % S&P 500 ×2 seulement quand la tendance est bonne |
| Sorel Turbo | 20 % Nasdaq, 30 % or, 40 % S&P 500 ×2 et 10 % bitcoin seulement quand leur tendance est bonne |
| S&P ×2 filtré | Tout sur le S&P 500 ×2 quand la tendance est bonne, sinon compte rémunéré |
| Bitcoin filtré | Tout sur le bitcoin quand la tendance est bonne, sinon compte rémunéré |
| Les 3 plus forts | Chaque mois, les 3 actifs les plus forts parmi 15 |
| Gérant IA prudent, Gérant IA offensif | Une IA compose un portefeuille chaque vendredi |
| S&P 500 gardé | La référence : on achète le premier jour et on n'y touche plus |

**Tendance** : bonne au-dessus de la moyenne des 200 dernières séances + 3 % (bitcoin : + 5 %), cassée en dessous de la moyenne − 3 %.
Entre les deux, rien ne change : peu d'ordres, donc peu d'impôts.

## Les conditions simulées

Celles d'un compte Trade Republic en Italie (« regime amministrato »), réglables dans `sorel/config.py` :

- 1 € par ordre, écart de prix de 0,11 % (0,8 % pour le bitcoin acheté en direct).
- Impôt retenu à chaque vente : 26 % sur les gains d'ETF sans compensation avec les pertes, 26 % sur l'or avec compensation,
  12,5 % sur les obligations d'État, 33 % sur le bitcoin. Timbre de 0,2 % par an.
- L'argent en attente suit le rendement réel d'un ETF monétaire en euros, proche du taux versé par le compte.
- Tous les produits figurent au catalogue italien de Trade Republic (consulté le 26/12/2026) ; le bitcoin y est vendu en direct.

## Les données

Prix Yahoo Finance. Les ETF américains servent seulement de thermomètre pour lire la tendance. Chaque journée européenne est
recoupée avec ses échanges heure par heure : un trou ou une journée fausse est reconstitué à partir des vrais échanges.

Tout est enregistré dans `data/2027/` à chaque exécution : `ordres.csv`, `valeur.csv`, `journal.jsonl`, `runs.jsonl`, `state.json`.
`historique.json` contient les règles rejouées depuis 2005 (`python -m sorel historique`).
La première saison, en dollars, reste archivée dans `data/`.

## Commandes

```bash
pip install -r requirements.txt pytest
python -m pytest tests -q
python -m sorel run --no-telegram   # une exécution
python -m sorel historique          # rejoue les règles depuis 2005 (une minute)
```

L'exécution automatique est décrite dans `.github/workflows/sorel.yml`. Les clés (Telegram, IA) sont des secrets GitHub : elles
n'apparaissent ni dans le code ni dans les journaux.
