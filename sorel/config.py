"""Réglages de la Saison 1. Tout ce qui change le comportement du championnat est ici."""
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
SITE_DATA = ROOT / "site" / "data"

SEASON = {
    "name": "Saison 1",
    "start": "2026-12-14",   # aucun ordre n'est exécuté avant cette date
    "end": "2027-02-14",
}

CAPITAL = 5_000.0        # capital fictif de départ de chaque stratégie ($)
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
}

TREND_ASSETS = ["SPY", "EFA", "EEM", "IEF", "TLT", "GLD", "DBC", "VNQ"]
AI_UNIVERSE = ["SPY", "EFA", "EEM", "IEF", "TLT", "GLD", "DBC", "VNQ", "SHY", "BTC-USD"]

# Les compétiteurs. La référence n'entre pas dans le classement.
STRATEGIES = [
    {"id": "tendance", "name": "Tendance 8 actifs", "kind": "trend8", "color": "#338ced",
     "pitch": "8 classes d'actifs, chacune gardée seulement si son prix est au-dessus de sa moyenne 200 jours."},
    {"id": "momentum", "name": "Double momentum", "kind": "gem", "color": "#c56be0",
     "pitch": "Chaque mois : actions US ou monde si elles battent le cash sur 12 mois, sinon obligations."},
    {"id": "bitcoin", "name": "Bitcoin filtré", "kind": "btc_trend", "color": "#e76624",
     "pitch": "100 % bitcoin quand il est au-dessus de sa moyenne 200 jours, sinon 100 % cash."},
    {"id": "ia", "name": "Gérant IA", "kind": "ai", "color": "#00a888",
     "pitch": "Un LLM lit le marché et l'actualité chaque semaine et compose son portefeuille (max 30 % par ligne)."},
    {"id": "sp500", "name": "S&P 500 (référence)", "kind": "buy_hold", "color": "#9c9c9c", "benchmark": True,
     "pitch": "Achat-conservation de l'indice américain : la barre à battre."},
]

TREND_BAND = 0.01     # tendance : entrée au-dessus de MM200 +1 %, sortie sous MM200 -1 %
BTC_BAND = 0.02       # bitcoin : bande de ±2 % autour de la MM200
AI_MAX_WEIGHT = 0.30  # gérant IA : 30 % maximum par ligne
