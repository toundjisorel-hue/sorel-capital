# Sorel Capital — Saison 1

Championnat de stratégies d'investissement **en simulation sur le marché réel** :
argent fictif, mais vrais prix, vrais frais, vrais dividendes, et aucun chiffre inventé.

- **Saison 1** : du 14 décembre 2026 au 14 février 2027.
- **5 000 $ fictifs** par stratégie. Le S&P 500 sert de référence à battre.
- Une exécution chaque soir vers 22 h 35 (heure de Rome), après la clôture de Wall Street,
  dans GitHub Actions : rien ne dépend d'un ordinateur allumé.

| Stratégie | Règle |
|---|---|
| Tendance 8 actifs | Actions US, monde, émergents, obligations 7-10 ans et 20 ans, or, matières premières, immobilier : chaque actif reçoit 12,5 % s'il est au-dessus de sa moyenne 200 jours (bande de ±1 %), sinon cette part va en quasi-cash (SHY). |
| Double momentum | Chaque mois : actions US ou actions monde (la meilleure sur 12 mois, dividendes compris) si elles battent le quasi-cash, sinon obligations 7-10 ans. |
| Bitcoin filtré | 100 % bitcoin au-dessus de sa moyenne 200 jours (bande de ±2 %), sinon 100 % liquidités. |
| Gérant IA | Chaque semaine, un LLM (Groq, puis Gemini, puis OpenRouter) lit les données de marché et l'actualité, puis compose un portefeuille (30 % maximum par ligne). Sa réponse est vérifiée avant exécution. |
| S&P 500 (référence) | Acheté au départ et gardé. |

## Comment les chiffres sont produits

1. Les décisions sont prises sur des séances **terminées** (aucun regard vers le futur).
2. Les ordres sont exécutés à **l'ouverture suivante** de Wall Street (bitcoin : prix en direct au moment de la décision).
3. Chaque ordre paie **0,10 % de frais** et **0,05 % de glissement de prix**.
4. Les **dividendes** réellement versés par les ETF sont encaissés.
5. Si un prix manque, **rien n'est exécuté** ce jour-là.
6. Tout est enregistré à chaque exécution et versionné dans ce dépôt :
   - `data/trades.csv` : chaque ordre, avec la date et l'origine du prix ;
   - `data/equity.csv` : le capital de chaque stratégie, jour par jour ;
   - `data/journal.jsonl` : chaque décision, expliquée ;
   - `data/state.json` : les portefeuilles en cours ;
   - `data/backtest.json` : ce que les mêmes règles auraient donné de 2019 à 2026.

Ce sont des résultats de simulation, pas des conseils d'investissement.

## Réglages GitHub (une seule fois)

1. **Settings → Pages → Source : GitHub Actions** (pour publier le dashboard).
2. **Settings → Secrets and variables → Actions → New repository secret**, un par valeur :
   `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID`, `GROQ_API_KEY`, `GEMINI_API_KEY`, `OPENROUTER_API_KEY`.
   Sans eux, le championnat tourne quand même ; seuls le rapport Telegram et le gérant IA attendent.
3. **Actions → Sorel Capital → Run workflow** pour lancer une exécution à la main.

## En local

```bash
pip install -r requirements.txt
python -m pytest tests -q          # tests sans réseau
python -m sorel run --no-telegram  # une exécution
python -m sorel backtest           # rejoue les règles depuis 2019
```

Le dashboard est un site statique (`site/`) qui lit `site/data/dashboard.json`.
