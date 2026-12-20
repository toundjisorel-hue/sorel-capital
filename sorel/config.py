"""Réglages du championnat. Tout ce qui change le comportement des stratégies est ici."""
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
SITE_DATA = ROOT / "site" / "data"

SEASON = {
    "name": "Saison 1",
    "start": "2026-12-14",   # aucun ordre n'est exécuté avant cette date
    "end": "2027-02-14",
}

# Deux divisions jouent en parallèle sur le marché réel, chacune avec son classement.
DIVISIONS = {
    "saison1": {"name": "Saison 1", "short": "Saison 1", "start": "2026-12-14", "end": "2027-02-14",
                "pitch": "Quatre stratégies prudentes, 5 000 $ fictifs chacune."},
    "offensive": {"name": "Division offensive", "short": "Offensive", "start": "2026-12-21", "end": "2027-02-14",
                  "pitch": "Levier ×2 quand la tendance est bonne, les 3 actifs les plus forts du moment, "
                           "bitcoin filtré et un gérant IA offensif : 25 000 $ fictifs."},
}

CAPITAL = 5_000.0        # capital fictif de départ par défaut ($)
FEE_RATE = 0.001         # frais : 0,10 % du montant de chaque ordre
SLIPPAGE = 0.0005        # prix d'exécution 0,05 % moins favorable que le prix affiché
MIN_ORDER_USD = 25.0     # pas de micro-ordres
REBALANCE_BAND = 0.03    # une ligne n'est retouchée que si son poids s'écarte de plus de 3 points

HISTORY_START = "2023-06-01"   # assez d'historique pour la moyenne 200 jours et le rendement 12 mois

ASSETS = {
    "SPY": {"name": "Actions US (S&P 500)", "short": "Actions US", "market": "us"},
    "EFA": {"name": "Actions pays développés hors US", "short": "Actions monde", "market": "us"},
    "EEM": {"name": "Actions pays émergents", "short": "Émergents", "market": "us"},
    "IEF": {"name": "Obligations d'État US 7-10 ans", "short": "Oblig. 7-10 ans", "market": "us"},
    "TLT": {"name": "Obligations d'État US 20 ans et plus", "short": "Oblig. 20 ans+", "market": "us"},
    "GLD": {"name": "Or", "short": "Or", "market": "us"},
    "DBC": {"name": "Matières premières", "short": "Matières premières", "market": "us"},
    "VNQ": {"name": "Immobilier coté US", "short": "Immobilier", "market": "us"},
    "SHY": {"name": "Trésor US 1-3 ans (quasi-liquidités)", "short": "Quasi-cash", "market": "us"},
    "BTC-USD": {"name": "Bitcoin", "short": "Bitcoin", "market": "crypto"},
    # Division offensive
    "SSO": {"name": "S&P 500 avec levier ×2 (quotidien)", "short": "S&P ×2", "market": "us"},
    "QQQ": {"name": "Nasdaq-100", "short": "Nasdaq-100", "market": "us"},
    "IWM": {"name": "Petites capitalisations US (Russell 2000)", "short": "Small caps US", "market": "us"},
    "XLK": {"name": "Secteur US : technologie", "short": "Tech US", "market": "us"},
    "XLE": {"name": "Secteur US : énergie", "short": "Énergie US", "market": "us"},
    "XLF": {"name": "Secteur US : finance", "short": "Finance US", "market": "us"},
    "XLV": {"name": "Secteur US : santé", "short": "Santé US", "market": "us"},
    "XLI": {"name": "Secteur US : industrie", "short": "Industrie US", "market": "us"},
    "XLY": {"name": "Secteur US : consommation non essentielle", "short": "Conso. US", "market": "us"},
    "XLP": {"name": "Secteur US : consommation de base", "short": "Conso. base US", "market": "us"},
    "XLU": {"name": "Secteur US : services publics", "short": "Services publics US", "market": "us"},
    "XLB": {"name": "Secteur US : matériaux", "short": "Matériaux US", "market": "us"},
}

TREND_ASSETS = ["SPY", "EFA", "EEM", "IEF", "TLT", "GLD", "DBC", "VNQ"]
AI_UNIVERSE = ["SPY", "EFA", "EEM", "IEF", "TLT", "GLD", "DBC", "VNQ", "SHY", "BTC-USD"]
ROTATION_UNIVERSE = ["QQQ", "XLK", "XLE", "XLF", "XLV", "XLI", "XLY", "XLP", "XLU", "XLB", "IWM", "EEM", "EFA",
                     "GLD", "TLT"]
AI_OFF_UNIVERSE = ["SPY", "QQQ", "SSO", "IWM", "XLK", "XLE", "XLF", "XLV", "XLI", "XLY", "XLP", "XLU", "XLB",
                   "EFA", "EEM", "GLD", "TLT", "IEF", "SHY", "BTC-USD"]

# Les compétiteurs. La référence n'entre pas dans les classements.
STRATEGIES = [
    {"id": "tendance", "name": "Tendance 8 actifs", "kind": "trend8", "color": "#338ced", "division": "saison1",
     "capital": 5_000.0,
     "pitch": "8 classes d'actifs, chacune gardée seulement si son prix est au-dessus de sa moyenne 200 jours."},
    {"id": "momentum", "name": "Double momentum", "kind": "gem", "color": "#c56be0", "division": "saison1",
     "capital": 5_000.0,
     "pitch": "Chaque mois : actions US ou monde si elles battent le cash sur 12 mois, sinon obligations."},
    {"id": "bitcoin", "name": "Bitcoin filtré", "kind": "btc_trend", "color": "#e76624", "division": "saison1",
     "capital": 5_000.0,
     "pitch": "100 % bitcoin quand il est au-dessus de sa moyenne 200 jours, sinon 100 % cash."},
    {"id": "ia", "name": "Gérant IA", "kind": "ai", "profile": "prudent", "color": "#00a888", "division": "saison1",
     "capital": 5_000.0,
     "pitch": "Un LLM lit le marché et l'actualité chaque semaine et compose son portefeuille (max 30 % par ligne)."},
    {"id": "sp500", "name": "S&P 500 (référence)", "kind": "buy_hold", "color": "#9c9c9c", "benchmark": True,
     "division": "saison1", "capital": 5_000.0,
     "pitch": "Achat-conservation de l'indice américain : la barre à battre."},
    # ---------------------------------------------------------------- Division offensive
    {"id": "turbo", "name": "S&P ×2 + tendance", "kind": "lev_trend", "color": "#ff5c8a", "division": "offensive",
     "capital": 8_000.0,
     "pitch": "S&P 500 avec levier ×2 tant qu'il est au-dessus de sa moyenne 200 jours ; dessous, quasi-cash."},
    {"id": "rotation", "name": "Rotation croissance", "kind": "rotation", "color": "#ffb020", "division": "offensive",
     "capital": 6_000.0,
     "pitch": "Chaque mois, les 3 actifs les plus forts sur 3, 6 et 12 mois parmi 15 (Nasdaq, secteurs US, "
              "small caps, monde, or, obligations longues)."},
    {"id": "btc_off", "name": "Bitcoin offensif", "kind": "btc_trend", "color": "#f7b500", "division": "offensive",
     "capital": 6_000.0,
     "pitch": "Mêmes règles que Bitcoin filtré, avec 6 000 $ : bitcoin au-dessus de sa moyenne 200 jours, sinon cash."},
    {"id": "ia_off", "name": "Gérant IA offensif", "kind": "ai", "profile": "offensive", "color": "#7c5cff",
     "division": "offensive", "capital": 5_000.0,
     "pitch": "Un LLM chasse la croissance chaque semaine : jusqu'à 40 % par ligne, levier possible via le S&P ×2."},
]
BENCHMARK = "sp500"

TREND_BAND = 0.01     # tendance : entrée au-dessus de MM200 +1 %, sortie sous MM200 -1 %
BTC_BAND = 0.02       # bitcoin : bande de ±2 % autour de la MM200
AI_MAX_WEIGHT = 0.30  # gérant IA : 30 % maximum par ligne
AI_OFF_MAX_WEIGHT = 0.40

# Garde-fou de la division offensive : exposition divisée par deux si le holding perd plus de 25 %
# depuis son plus haut, retour à la normale quand la perte repasse sous 20 %.
# Testé le 19/12/2026 avec ce moteur (2019-2026, S&P ×2 + rotation + bitcoin) : il coûtait 6 points par an
# (15,5 % au lieu de 21,5 %) pour une pire baisse à peine réduite (−32,9 % au lieu de −36,6 %), car il coupe
# l'exposition au moment des rebonds. Désactivé : les filtres de tendance protègent déjà.
GUARD = {"division": "offensive", "enabled": False, "trigger": -0.25, "release": -0.20, "factor": 0.5,
         "note": "Garde-fou testé puis désactivé : de 2019 à 2026, diviser l'exposition par deux après une perte de "
                 "25 % aurait coûté 6 points par an (15,5 % au lieu de 21,5 %) pour une pire baisse à peine réduite "
                 "(−33 % au lieu de −37 %), car il coupe l'exposition au moment des rebonds. Les filtres de tendance "
                 "protègent déjà ; la vraie protection, c'est la part du capital qu'on accepte d'y mettre."}

# ---------------------------------------------------------------- Version achetable en Italie
# Mêmes décisions, exécutées sur les équivalents européens (UCITS, ETC, ETP), en euros, avec la fiscalité italienne.
ITALY = {
    "start": "2026-12-14",
    "fee_rate": 0.001,       # à remplacer par les frais réels de l'intermédiaire de Lexus
    "slippage": 0.001,       # écart achat-vente plus large qu'à Wall Street
    "min_order": 25.0,
    "open_hour": 9,          # ouverture de Milan et de Xetra (heure de Rome)
    "settled": (17, 40),     # clôture définitive (enchère de clôture à 17 h 30)
    "tax_rate": 0.26,        # plus-values et dividendes
    "gov_rate": 0.125,       # part investie en titres d'État (liste blanche)
    "crypto_direct_rate": 0.33,  # bitcoin détenu en direct (pour comparaison ; ici on passe par un ETP)
    "bollo": 0.002,          # impôt de timbre annuel sur la valeur du compte-titres
    "carry_years": 4,        # les pertes reportables expirent fin de la 4e année suivante
}

# Classes fiscales : etf = gains en « redditi di capitale » (aucune compensation), pertes reportables ;
# etf_gov = idem au taux réduit de 12,5 % ; etc / etp = « redditi diversi », gains compensables avec les pertes.
EU = {
    "SPY": {"ticker": "CSSPX.MI", "name": "iShares Core S&P 500 UCITS ETF (Acc)", "venue": "Milan", "tax": "etf"},
    "SSO": {"ticker": "XS2L.MI", "name": "Xtrackers S&P 500 2x Leveraged Daily Swap UCITS ETF 1C", "venue": "Milan",
            "tax": "etf"},
    "QQQ": {"ticker": "CSNDX.MI", "name": "iShares Nasdaq 100 UCITS ETF (Acc)", "venue": "Milan", "tax": "etf"},
    "XLK": {"ticker": "SXLK.MI", "name": "SPDR S&P U.S. Technology Select Sector UCITS ETF", "venue": "Milan",
            "tax": "etf"},
    "XLE": {"ticker": "SXLE.MI", "name": "SPDR S&P U.S. Energy Select Sector UCITS ETF", "venue": "Milan", "tax": "etf"},
    "XLF": {"ticker": "SXLF.MI", "name": "SPDR S&P U.S. Financials Select Sector UCITS ETF", "venue": "Milan",
            "tax": "etf"},
    "XLV": {"ticker": "SXLV.MI", "name": "SPDR S&P U.S. Health Care Select Sector UCITS ETF", "venue": "Milan",
            "tax": "etf"},
    "XLI": {"ticker": "SXLI.MI", "name": "SPDR S&P U.S. Industrials Select Sector UCITS ETF", "venue": "Milan",
            "tax": "etf"},
    "XLY": {"ticker": "SXLY.MI", "name": "SPDR S&P U.S. Consumer Discretionary Select Sector UCITS ETF",
            "venue": "Milan", "tax": "etf"},
    "XLP": {"ticker": "SXLP.MI", "name": "SPDR S&P U.S. Consumer Staples Select Sector UCITS ETF", "venue": "Milan",
            "tax": "etf"},
    "XLU": {"ticker": "SXLU.MI", "name": "SPDR S&P U.S. Utilities Select Sector UCITS ETF", "venue": "Milan",
            "tax": "etf"},
    "XLB": {"ticker": "SXLB.MI", "name": "SPDR S&P U.S. Materials Select Sector UCITS ETF", "venue": "Milan",
            "tax": "etf"},
    "IWM": {"ticker": "R2US.MI", "name": "SPDR Russell 2000 US Small Cap UCITS ETF", "venue": "Milan", "tax": "etf"},
    "EFA": {"ticker": "EXUS.MI", "name": "Xtrackers MSCI World ex USA UCITS ETF 1C", "venue": "Milan", "tax": "etf"},
    "EEM": {"ticker": "EIMI.MI", "name": "iShares Core MSCI EM IMI UCITS ETF (Acc)", "venue": "Milan", "tax": "etf"},
    "IEF": {"ticker": "IBTM.MI", "name": "iShares $ Treasury Bond 7-10yr UCITS ETF (Dist)", "venue": "Milan",
            "tax": "etf_gov", "dividend_ccy": "USD"},
    "TLT": {"ticker": "IS04.DE", "name": "iShares $ Treasury Bond 20+yr UCITS ETF (Dist)", "venue": "Xetra",
            "tax": "etf_gov", "dividend_ccy": "USD"},
    "SHY": {"ticker": "XEON.MI", "name": "Xtrackers II EUR Overnight Rate Swap UCITS ETF 1C (quasi-cash en euros)",
            "venue": "Milan", "tax": "etf"},
    "GLD": {"ticker": "SGLD.MI", "name": "Invesco Physical Gold ETC", "venue": "Milan", "tax": "etc"},
    "DBC": {"ticker": "CMOD.MI", "name": "Invesco Bloomberg Commodity UCITS ETF", "venue": "Milan", "tax": "etf"},
    "VNQ": {"ticker": "IUSP.MI", "name": "iShares US Property Yield UCITS ETF (Dist)", "venue": "Milan", "tax": "etf",
            "dividend_ccy": "USD"},
    "BTC-USD": {"ticker": "IB1T.DE", "name": "iShares Bitcoin ETP", "venue": "Xetra", "tax": "etp"},
}
EU_CALENDAR = "CSSPX.MI"   # séances de Milan servant de calendrier de valorisation
FX = "EURUSD=X"


def strategy(sid: str) -> dict:
    return next(s for s in STRATEGIES if s["id"] == sid)


def capital_of(sid: str) -> float:
    return float(strategy(sid).get("capital", CAPITAL))


def start_of(sid: str) -> str:
    return DIVISIONS[strategy(sid).get("division", "saison1")]["start"]


def division_ids(div: str, benchmark: bool = False) -> list[str]:
    return [s["id"] for s in STRATEGIES if s.get("division") == div and (benchmark or not s.get("benchmark"))]


def eu_ticker(symbol: str) -> str | None:
    m = EU.get(symbol)
    return m["ticker"] if m else None


def eu_meta(ticker: str) -> dict:
    return next(({**m, "us": us} for us, m in EU.items() if m["ticker"] == ticker), {})
