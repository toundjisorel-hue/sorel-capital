# Sorel Capital — Saison 1

Championnat de stratégies d'investissement **en simulation sur le marché réel** :
argent fictif, mais vrais prix, vrais frais, vrais dividendes, et aucun chiffre inventé.

- **Saison 1** : du 14 décembre 2026 au 14 février 2027, 5 000 $ fictifs par stratégie.
- **Division offensive** : du 21 décembre 2026 au 14 février 2027, 25 000 $ fictifs, classement séparé.
- **Version Italie** : les mêmes décisions, exécutées sur des équivalents achetables depuis l'Italie,
  en euros, avec la fiscalité italienne.
- Le S&P 500 sert de référence à battre.
- Plusieurs exécutions chaque soir (22 h 35 à 0 h 50, heure de Rome) et un rattrapage à 6 h 40,
  dans GitHub Actions : rien ne dépend d'un ordinateur allumé.

## Saison 1

| Stratégie | Règle |
|---|---|
| Tendance 8 actifs | Actions US, monde, émergents, obligations 7-10 ans et 20 ans, or, matières premières, immobilier : chaque actif reçoit 12,5 % s'il est au-dessus de sa moyenne 200 jours (bande de ±1 %), sinon cette part va en quasi-cash (SHY). |
| Double momentum | Chaque mois : actions US ou actions monde (la meilleure sur 12 mois, dividendes compris) si elles battent le quasi-cash, sinon obligations 7-10 ans. |
| Bitcoin filtré | 100 % bitcoin au-dessus de sa moyenne 200 jours (bande de ±2 %), sinon 100 % liquidités. |
| Gérant IA | Chaque semaine, un LLM (Groq, puis Gemini, puis OpenRouter) lit les données de marché et l'actualité, puis compose un portefeuille (30 % maximum par ligne). Sa réponse est vérifiée avant exécution. |
| S&P 500 (référence) | Acheté au départ et gardé. |

## Division offensive

| Stratégie | Capital | Règle |
|---|---|---|
| S&P ×2 + tendance | 8 000 $ | 100 % S&P 500 avec levier ×2 (SSO) tant que le S&P 500 est au-dessus de sa moyenne 200 jours (bande de ±1 %), sinon 100 % quasi-cash. |
| Rotation croissance | 6 000 $ | Chaque mois, les 3 actifs au meilleur score (moyenne des rendements 3, 6 et 12 mois) parmi Nasdaq-100, 9 secteurs US, small caps, monde, émergents, or et obligations longues ; un tiers passe en quasi-cash si son rendement 12 mois ne bat pas le Trésor US 1-3 ans. |
| Bitcoin offensif | 6 000 $ | Mêmes règles que Bitcoin filtré. |
| Gérant IA offensif | 5 000 $ | Mandat croissance : jusqu'à 40 % par ligne, levier possible uniquement via SSO. |

Le levier ne dépasse jamais ×2. Un garde-fou (exposition divisée par deux après une perte de 25 % du holding)
est prêt dans le code mais désactivé : testé sur 2019-2026 avec ce moteur, il coûtait 6 points par an pour une
pire baisse à peine réduite, car il coupe l'exposition au moment des rebonds (`GUARD` dans `sorel/config.py`).

## Version Italie

Les ETF américains ne sont pas achetables par un particulier en Italie (pas de document KID). Chaque
actif a donc un équivalent européen (UCITS, ETC ou ETP), coté à Milan, ou à Xetra pour le Trésor US
20 ans et plus et le bitcoin (`sorel/config.py`, dictionnaire `EU`).

- Exécution à l'ouverture de Milan ou de Xetra (9 h) qui suit la décision, aux prix réels en euros.
- Quasi-cash en euros (XEON) plutôt que des bons du Trésor US.
- Impôt retenu à chaque vente (regime amministrato) : 26 % sur les gains d'ETF, 12,5 % sur les ETF
  d'obligations d'État ; une perte d'ETF ne compense pas un gain d'ETF, elle reste reportable 4 ans
  contre les gains d'ETC, d'ETP ou d'actions ; bitcoin via ETP à 26 % (33 % en direct).
- Impôt de timbre de 0,2 % par an, prélevé chaque trimestre.
- « Net » = ce qu'il resterait si tout était vendu le jour même, impôts et timbre déduits.

## Comment les chiffres sont produits

1. Les décisions sont prises sur des séances **terminées** (aucun regard vers le futur).
2. Les ordres sont exécutés à **l'ouverture suivante** (bitcoin : prix en direct au moment de la décision).
3. Chaque ordre paie **0,10 % de frais** et **0,05 % de glissement de prix** (0,10 % en Europe).
4. Les **dividendes** réellement versés sont encaissés sur les parts détenues la veille du détachement.
5. Si un prix manque, **rien n'est exécuté** ce jour-là.
6. Chaque séance est valorisée à **sa propre clôture**, reconstruite à partir du registre des ordres :
   une exécution planifiée qui saute est rattrapée le lendemain avec les vrais prix.
7. Tout est enregistré à chaque exécution et versionné dans ce dépôt :
   - `data/trades.csv` et `data/italia_trades.csv` : chaque ordre, avec la date et l'origine du prix ;
   - `data/equity.csv` et `data/italia_equity.csv` : le capital de chaque stratégie, séance par séance ;
   - `data/journal.jsonl` : chaque décision, expliquée ;
   - `data/state.json` : les portefeuilles en cours ;
   - `data/backtest.json` : ce que les mêmes règles auraient donné depuis 2019.

Ce sont des résultats de simulation, pas des conseils d'investissement.

## Réglages GitHub (une seule fois)

1. **Settings → Pages → Source : GitHub Actions** (pour publier le dashboard).
2. **Settings → Secrets and variables → Actions → New repository secret**, un par valeur :
   `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID`, `GROQ_API_KEY`, `GEMINI_API_KEY`, `OPENROUTER_API_KEY`.
   Sans eux, le championnat tourne quand même ; seuls le rapport Telegram et les gérants IA attendent.
3. **Actions → Sorel Capital → Run workflow** pour lancer une exécution à la main.
4. Facultatif : un raccourci iPhone qui lance l'exécution chaque soir, au cas où GitHub saute un
   horaire (`docs/raccourci-iphone.md`).

## En local

```bash
pip install -r requirements.txt
python -m pytest tests -q          # tests sans réseau
python -m sorel run --no-telegram  # une exécution
python -m sorel backtest           # rejoue les règles depuis 2019
```

Le dashboard est une page autonome (`site/index.html`) reconstruite à chaque exécution.
