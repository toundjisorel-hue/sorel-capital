"""Attaque : le moteur « S&P 500 ×2 quand la tendance est bonne » marche-t-il sur 1962-2004, période jamais utilisée pour le régler ?
Indice S&P 500 en dollars, dividendes approchés par décennie, financement au taux à 3 mois + 0,5 %, frais du produit 0,6 %, sans impôt."""
from outils import *

import yfinance as yf

F = CACHE.with_name("sorel_labo_long.pkl")
if F.exists():
    g, r = pickle.loads(F.read_bytes())
else:
    g, r = (yf.Ticker(t).history(period="max", auto_adjust=False)["Close"] for t in ("^GSPC", "^IRX"))
    for s in (g, r):
        s.index = pd.to_datetime([x.date() for x in s.index])
    F.write_bytes(pickle.dumps((g, r)))
r = r.reindex(g.index).ffill() / 100
DIV = {1960: .032, 1970: .040, 1980: .041, 1990: .023, 2000: .018, 2010: .020, 2020: .015}       # rendement moyen du dividende, par décennie
div = pd.Series([DIV.get(d.year // 10 * 10, .035) for d in g.index], index=g.index) / 252
one = g.pct_change().fillna(0) + div
two = 2 * one - r / 252 - (.005 + .006) / 252
from sorel.signals import trend_states                                                            # noqa: E402


def play(n, band, a, z):
    st = trend_states(g, n, band).shift(1).fillna(0)                                               # décidé le soir, appliqué le lendemain
    st = (st == 1).astype(float)
    x = (st * two + (1 - st) * r / 252 - st.diff().abs().fillna(0) * .0011)[a:z]
    m = .3 * one[a:z] + .4 * x + .3 * r[a:z] / 252                                                 # le mélange, l'or remplacé par des bons du Trésor
    return x, m, st[a:z]


def line(nm, x):
    c = (1 + x).cumprod(); y = len(x) / 252
    print(f"  {nm:34s} {100 * (c.iloc[-1] ** (1 / y) - 1):5.1f} %/an | pire chute {100 * drawdown(np.r_[1, c.to_numpy()]):6.1f} % | ×{c.iloc[-1]:.1f}")
    return c


for a, z in (("1962-01-02", "2004-12-31"), ("1962-01-02", "1982-08-31"), ("1982-09-01", "1999-12-31"), ("2000-01-03", "2004-12-31"), ("2005-01-03", "2026-12-24")):
    print(f"\n{a[:4]} → {z[:4]}")
    c1 = line("S&P 500 gardé", one[a:z]); x, m, st = play(200, .03, a, z)
    line("S&P 500 ×2 gardé sans filtre", two[a:z]); cx = line("S&P ×2 filtré (règle de la saison)", x); cm = line("mélange 30 S&P / 40 moteur / 30 bons", m)
    print(f"  dans le marché {100 * st.mean():.0f} % du temps, {int(st.diff().abs().sum())} changements")
    if len(c1) > 2600:
        for nm, c in (("moteur", cx), ("mélange", cm)):
            print(f"  {nm} devant le S&P gardé :", ", ".join(f"{k} ans {100 * ((c.shift(-h) / c) > (c1.shift(-h) / c1))[:-h].mean():.0f} %" for k, h in ((1, 252), (3, 756), (5, 1260), (10, 2520))))
print("\nsensibilité 1962-2004, gain par an du moteur seul :")
print(pd.DataFrame({f"marge {int(q * 100)} %": {n: round(100 * ((1 + play(n, q, "1962-01-02", "2004-12-31")[0]).prod() ** (252 / len(one["1962-01-02":"2004-12-31"])) - 1), 1) for n in (100, 150, 200, 250, 300)} for q in (0, .01, .03, .05)}).to_string())
