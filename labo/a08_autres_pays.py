"""Attaque : et si les États-Unis devenaient le Japon ? La même règle (moyenne 200 jours, marge 3 %, levier ×2) sur d'autres Bourses.
Indices en monnaie locale, dividendes 2 %/an (Japon 1 %), financement au taux américain à 3 mois + 0,5 %, frais du produit 0,6 %, sans impôt."""
from outils import *

import yfinance as yf
from sorel.signals import trend_states

F = CACHE.with_name("sorel_labo_pays.pkl")
NAMES = {"^N225": ("Japon (Nikkei)", .01), "^GDAXI": ("Allemagne (DAX, dividendes inclus)", 0.0), "^FTSE": ("Royaume-Uni (FTSE 100)", .035), "^HSI": ("Hong Kong", .03),
         "^FCHI": ("France (CAC 40)", .03), "FTSEMIB.MI": ("Italie (FTSE MIB)", .035), "^NDX": ("Nasdaq-100", .005), "^GSPTSE": ("Canada", .028), "^AXJO": ("Australie", .04)}
if F.exists():
    X = pickle.loads(F.read_bytes())
else:
    X = {}
    for t in list(NAMES) + ["^IRX"]:
        s = yf.Ticker(t).history(period="max", auto_adjust=False)["Close"].dropna()
        s.index = pd.to_datetime([x.date() for x in s.index]); X[t] = s[~s.index.duplicated(keep="last")]
    F.write_bytes(pickle.dumps(X))
rows = []
for t, (nm, dv) in NAMES.items():
    g = X[t]; r = (X["^IRX"].reindex(X["^IRX"].index.union(g.index)).ffill().reindex(g.index) / 100).fillna(.05)
    one = g.pct_change().fillna(0) + dv / 252
    two = 2 * one - r / 252 - .011 / 252
    st = (trend_states(g, 200, .03).shift(EXEC).fillna(0) == 1).astype(float)
    x = st * two + (1 - st) * r / 252 - st.diff().abs().fillna(0) * .0011
    m = .3 * one + .4 * x + .3 * r / 252
    a = g.index[200]; y = (g.index[-1] - a).days / 365.25
    q = lambda s: (100 * ((1 + s[a:]).prod() ** (1 / y) - 1), 100 * drawdown(np.r_[1, (1 + s[a:]).cumprod().to_numpy()]))
    h, e, mm = q(one), q(x), q(m)
    rows.append([nm, f"{a.year}-{g.index[-1].year}", h[0], h[1], e[0], e[1], mm[0], mm[1]])
T = pd.DataFrame(rows, columns=["marché", "période", "gardé %/an", "chute", "moteur ×2 filtré", "chute ", "mélange", "chute  "]).set_index("marché")
print(T.round(1).to_string())
g = X["^N225"]
print("\nJapon à partir du sommet de fin 1989, avec un taux de 0,5 %/an comme au Japon (prudent pour l'argent en attente) :")
for z in ("2009-12-31", "2026-12-24"):
    one = g.pct_change().fillna(0) + .01 / 252; r = .005 / 252
    st = (trend_states(g, 200, .03).shift(EXEC).fillna(0) == 1).astype(float); two = 2 * one - r - .011 / 252
    x = st * two + (1 - st) * r - st.diff().abs().fillna(0) * .0011; m = .3 * one + .4 * x + .3 * r
    print(f"  jusqu'à {z[:4]} : gardé ×{(1 + one['1989-12-29':z]).prod():.2f}, moteur ×{(1 + x['1989-12-29':z]).prod():.2f}, mélange ×{(1 + m['1989-12-29':z]).prod():.2f}")
