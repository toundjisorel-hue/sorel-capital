"""Réglages de la saison. Tout ce qui change le comportement des stratégies est ici.

Règle de base : on ne teste que ce qu'on peut acheter depuis l'Italie. Chaque produit figure au catalogue italien de
Trade Republic (liste officielle consultée le 26/12/2026), est coté en euros sur Xetra (bitcoin : en direct dans
l'application) et porte son ISIN. Les ETF américains ne servent que de thermomètre pour lire la tendance."""
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data" / "2027"          # la première saison, en dollars, reste archivée telle quelle dans data/
SITE_DATA = ROOT / "site" / "data"
ATTACKS = ROOT / "docs" / "attaques.json"  # carnet des attaques : les failles cherchées exprès

SEASON = {
    "id": "2027",
    "name": "Saison 2027",
    "start": "2026-12-28",   # premiers ordres à l'ouverture de Xetra (9 h, heure de Rome)
    "end": "2027-12-31",            # prolongée de deux mois à un an le 28/12/2026, avant le premier ordre
}

CAPITAL = 5_000.0            # capital fictif de départ de chaque stratégie (€)

# ---------------------------------------------------------------- Trade Republic (Italie)
FEE = 1.0                    # € par ordre, mode « Best Price »
MIN_ORDER = 25.0             # pas de micro-ordres
SLIPPAGE = {"etf": 0.0011,   # écart de prix estimé : 1,09 € pour 1 000 € échangés
            "btc": 0.008,    # bitcoin en direct : écart nettement plus large (0,5 à 1 % selon les sources)
            "cash": 0.0}
REBALANCE_BAND = 0.05        # une ligne n'est retouchée que si son poids s'écarte de plus de 5 points
OPEN_HOUR = 9                # ouverture de Xetra
SILENCE_H = 36               # au-delà, l'absence de passage du robot est signalée (écart normal : 17 h au plus)
SETTLED = (17, 40)           # clôture définitive (enchère de 17 h 30)

# ---------------------------------------------------------------- Impôts italiens, « regime amministrato »
TAX = {
    "etf": 0.26,             # gains d'ETF : aucune compensation avec les pertes passées
    "gov": 0.125,            # ETF d'obligations d'État (liste blanche)
    "etc": 0.26,             # ETC (or) : gains compensables avec les pertes reportées
    "btc": 0.33,             # bitcoin détenu en direct : 33 %, pertes compensables seulement entre cryptos
    "cash": 0.26,            # intérêts du compte
    "bollo": 0.002,          # impôt de timbre annuel sur la valeur des titres
    "carry_years": 4,        # les pertes reportables expirent à la fin de la 4e année suivante
}
TAX_LABEL = {
    "etf": "26 % sur chaque gain vendu ; une perte ne compense jamais un gain d'ETF",
    "gov": "12,5 % (obligations d'État)",
    "etc": "26 %, gains compensables avec les pertes des 4 années précédentes",
    "btc": "33 % en direct, pertes compensables seulement entre cryptos",
    "cash": "26 % sur les intérêts",
}


def _a(short, long, group, product, ticker, isin, tax, signal, **extra):
    return {"short": short, "long": long, "group": group, "product": product, "ticker": ticker, "isin": isin,
            "tax": tax, "signal": signal, **extra}


ASSETS = {
    "sp500": _a("S&P 500", "Les 500 plus grandes entreprises américaines", "Actions",
                "iShares Core S&P 500 (Acc)", "SXR8.DE", "IE00B5BMR087", "etf", "SPY"),
    "sp500x2": _a("S&P 500 ×2", "S&P 500 avec levier ×2 quotidien", "Levier",
                  "Xtrackers S&P 500 2x Leveraged Daily Swap (Acc)", "DBPG.DE", "LU0411078552", "etf", "SPY"),
    "nasdaq": _a("Nasdaq-100", "Les 100 plus grandes valeurs du Nasdaq", "Actions",
                 "iShares Nasdaq 100 (Acc)", "SXRV.DE", "IE00B53SZB19", "etf", "QQQ"),
    "nasdaqx2": _a("Nasdaq ×2", "Nasdaq-100 avec levier ×2 quotidien", "Levier",
                   "Amundi Nasdaq-100 Daily (2x) Leveraged (Acc)", "L8I7.DE", "FR0010342592", "etf", "QQQ"),
    "monde": _a("Monde hors US", "Actions des pays développés hors États-Unis", "Actions",
                "Xtrackers MSCI World ex USA (Acc)", "EXUS.DE", "IE0006WW1TQ4", "etf", "EFA"),
    "emergents": _a("Émergents", "Actions des pays émergents", "Actions",
                    "iShares Core MSCI EM IMI (Acc)", "IS3N.DE", "IE00BKM4GZ66", "etf", "EEM"),
    "smallcaps": _a("Petites valeurs US", "Petites entreprises américaines (Russell 2000)", "Actions",
                    "SPDR Russell 2000 US Small Cap (Acc)", "ZPRR.DE", "IE00BJ38QD84", "etf", "IWM"),
    "tech": _a("Technologie US", "Secteur technologie du S&P 500", "Secteurs",
               "iShares S&P 500 Information Technology (Acc)", "QDVE.DE", "IE00B3WJKG14", "etf", "XLK"),
    "energie": _a("Énergie US", "Secteur énergie du S&P 500", "Secteurs",
                  "iShares S&P 500 Energy (Acc)", "QDVF.DE", "IE00B42NKQ00", "etf", "XLE"),
    "finance": _a("Finance US", "Secteur finance du S&P 500", "Secteurs",
                  "iShares S&P 500 Financials (Acc)", "QDVH.DE", "IE00B4JNQZ49", "etf", "XLF"),
    "sante": _a("Santé US", "Secteur santé du S&P 500", "Secteurs",
                "iShares S&P 500 Health Care (Acc)", "QDVG.DE", "IE00B43HR379", "etf", "XLV"),
    "industrie": _a("Industrie US", "Secteur industrie du S&P 500", "Secteurs",
                    "iShares S&P 500 Industrials (Acc)", "2B7C.DE", "IE00B4LN9N13", "etf", "XLI"),
    "conso": _a("Conso. loisirs US", "Consommation non essentielle du S&P 500", "Secteurs",
                "iShares S&P 500 Consumer Discretionary (Acc)", "QDVK.DE", "IE00B4MCHD36", "etf", "XLY"),
    "consobase": _a("Conso. de base US", "Consommation de base du S&P 500", "Secteurs",
                    "iShares S&P 500 Consumer Staples (Acc)", "2B7D.DE", "IE00B40B8R38", "etf", "XLP"),
    "services": _a("Services publics US", "Électricité, gaz, eau du S&P 500", "Secteurs",
                   "iShares S&P 500 Utilities (Acc)", "2B7A.DE", "IE00B4KBBD01", "etf", "XLU"),
    "materiaux": _a("Matériaux US", "Secteur matériaux du S&P 500", "Secteurs",
                    "iShares S&P 500 Materials (Acc)", "2B7B.DE", "IE00B4MKCJ84", "etf", "XLB"),
    "or": _a("Or", "Or physique, conservé en coffre", "Matières premières",
             "iShares Physical Gold ETC", "PPFB.DE", "IE00B4ND3602", "etc", "GLD"),
    "matieres": _a("Matières premières", "Panier énergie, métaux, agriculture", "Matières premières",
                   "iShares Diversified Commodity Swap (Acc)", "SXRS.DE", "IE00BDFL4P12", "etf", "DBC"),
    "oblig10": _a("Oblig. US 7-10 ans", "Obligations d'État américaines 7-10 ans", "Obligations",
                  "iShares $ Treasury Bond 7-10yr (Dist)", "IUSM.DE", "IE00B1FZS798", "gov", "IEF", dividend_ccy="USD"),
    "oblig20": _a("Oblig. US 20 ans+", "Obligations d'État américaines 20 ans et plus", "Obligations",
                  "iShares $ Treasury Bond 20+yr (Dist)", "IS04.DE", "IE00BSKRJZ44", "gov", "TLT", dividend_ccy="USD"),
    "immobilier": _a("Immobilier US", "Immobilier coté américain", "Immobilier",
                     "iShares US Property Yield (Dist)", "IQQ7.DE", "IE00B1FZSF77", "etf", "VNQ", dividend_ccy="USD"),
    "bitcoin": _a("Bitcoin", "Bitcoin acheté en direct dans l'application", "Crypto",
                  "Bitcoin (section Crypto de Trade Republic)", "BTC-EUR", None, "btc", "BTC-USD"),
    "cash": _a("Compte rémunéré", "Argent en attente sur le compte, aucun ordre à passer", "Liquidités",
               "Liquidités du compte, rémunérées au taux de la BCE", "XEON.DE", "LU0290358497", "cash", "SHY"),
}
FX = "EURUSD=X"
CALENDAR = "SXR8.DE"         # séances de Xetra servant de calendrier
SIGNAL_START = "2023-06-01"  # assez d'historique pour la moyenne 200 jours et le rendement 12 mois
EU_START = "2025-06-01"

# Tendance : entrée au-dessus de la moyenne 200 jours + marge, sortie en dessous de la moyenne − marge.
# Marge de 3 % (5 % pour le bitcoin) : 2 à 4 changements par an seulement, donc peu d'impôts et peu de frais.
TRENDS = {
    "sp500": {"signal": "SPY", "n": 200, "band": 0.03},
    "bitcoin": {"signal": "BTC-USD", "n": 200, "band": 0.05},
}

ROTATION = {"universe": ["nasdaq", "tech", "energie", "finance", "sante", "industrie", "conso", "consobase", "services",
                         "materiaux", "smallcaps", "emergents", "monde", "or", "oblig20"],
            "top": 3, "keep": 6}

AI = {
    "prudent": {"universe": ["sp500", "monde", "emergents", "oblig10", "oblig20", "or", "matieres", "immobilier", "bitcoin"],
                "max_weight": 0.30},
    "offensif": {"universe": ["sp500", "nasdaq", "sp500x2", "smallcaps", "tech", "energie", "finance", "sante", "industrie",
                              "conso", "consobase", "services", "materiaux", "monde", "emergents", "or", "oblig20", "bitcoin"],
                 "max_weight": 0.40},
}

# Les compétiteurs. La référence n'entre pas dans le classement.
STRATEGIES = [
    {"id": "sorel", "name": "Sorel 2027", "mono": "S", "kind": "mix", "color": "#3dd6c6", "risk": "équilibré", "flagship": True,
     "parts": [{"w": 0.30, "hold": "sp500"}, {"w": 0.40, "trend": "sp500", "on": "sp500x2"}, {"w": 0.30, "hold": "or"}],
     "pitch": "30 % S&P 500, 30 % or, et 40 % de S&P 500 ×2 seulement quand la tendance est bonne. "
              "Sinon, ces 40 % attendent sur le compte rémunéré."},
    {"id": "turbo", "name": "Sorel Turbo", "mono": "T", "kind": "mix", "color": "#ff5c8a", "risk": "offensif",
     "rev": 2,               # 26/12/2026 : le Nasdaq ×2, qui perdait 54 % dans la bulle de 2000, remplacé par le S&P 500 ×2
     "parts": [{"w": 0.20, "hold": "nasdaq"}, {"w": 0.40, "trend": "sp500", "on": "sp500x2"}, {"w": 0.30, "hold": "or"},
               {"w": 0.10, "trend": "bitcoin", "on": "bitcoin"}],
     "pitch": "La version musclée : 20 % Nasdaq, 30 % or, 40 % de S&P 500 ×2 et 10 % de bitcoin, ces deux derniers "
              "seulement quand leur tendance est bonne."},
    {"id": "moteur", "name": "S&P ×2 filtré", "mono": "×2", "kind": "mix", "color": "#7c5cff", "risk": "très offensif",
     "parts": [{"w": 1.0, "trend": "sp500", "on": "sp500x2"}],
     "pitch": "Tout sur le S&P 500 ×2 quand la tendance est bonne, tout sur le compte rémunéré quand elle casse."},
    {"id": "bitcoin", "name": "Bitcoin filtré", "mono": "₿", "kind": "mix", "color": "#f7931a", "risk": "extrême",
     "parts": [{"w": 1.0, "trend": "bitcoin", "on": "bitcoin"}],
     "pitch": "Tout sur le bitcoin quand sa tendance est bonne, tout sur le compte rémunéré quand elle casse."},
    {"id": "rotation", "name": "Les 3 plus forts", "mono": "3", "kind": "rotation", "color": "#ffb020", "risk": "offensif",
     "pitch": "Chaque mois, les 3 actifs les plus forts parmi 15 (secteurs, Nasdaq, monde, or, obligations). "
              "On garde un gagnant tant qu'il reste dans les 6 premiers."},
    {"id": "ia", "name": "Gérant IA prudent", "mono": "IA", "kind": "ai", "profile": "prudent", "color": "#00a888", "risk": "équilibré",
     "pitch": "Une IA lit le marché et l'actualité chaque vendredi et compose son portefeuille (30 % maximum par ligne)."},
    {"id": "ia_off", "name": "Gérant IA offensif", "mono": "IA+", "kind": "ai", "profile": "offensif", "color": "#c56be0", "risk": "offensif",
     "pitch": "La même IA en mode croissance : jusqu'à 40 % par ligne, levier possible avec le S&P 500 ×2."},
    {"id": "sp500", "name": "S&P 500 gardé", "mono": "SP", "kind": "mix", "color": "#9c9c9c", "risk": "offensif", "benchmark": True,
     "parts": [{"w": 1.0, "hold": "sp500"}],
     "pitch": "On achète le S&P 500 le premier jour et on n'y touche plus : la barre à battre."},
]
BENCHMARK = "sp500"
FLAGSHIP = "sorel"

# Stratégies de la première saison retirées après l'examen en euros, frais et impôts italiens compris (2005-2026).
RETIRED = [
    {"name": "Tendance 8 actifs", "why": "54 ordres par an : les frais et l'impôt mangent la moitié du gain."},
    {"name": "Double momentum", "why": "Chaque changement déclenche 26 % d'impôt sur le gain, et le moteur est trop lent en crise."},
]


def strategy(sid: str) -> dict:
    return next(s for s in STRATEGIES if s["id"] == sid)


def slip(asset: str) -> float:
    t = ASSETS[asset]["tax"]
    return SLIPPAGE["btc" if t == "btc" else "cash" if t == "cash" else "etf"]


def fee(asset: str) -> float:
    return 0.0 if asset == "cash" else FEE


def signal_tickers() -> list[str]:
    return sorted({a["signal"] for a in ASSETS.values()})


def product_tickers() -> list[str]:
    return [a["ticker"] for a in ASSETS.values() if a["ticker"] != "BTC-EUR"]
