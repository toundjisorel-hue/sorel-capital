"""Réparation : remplacer dans Sorel Turbo la pièce qui casse en 2000 (Nasdaq ×2) par le moteur qui a tenu partout (S&P 500 ×2 filtré).
Chaque version est jugée sur le passé en euros net d'impôts, sur 5 ans face au S&P gardé, et sur la bulle de 2000."""
import runpy

from outils import *

import contextlib, io
with contextlib.redirect_stdout(io.StringIO()):
    m = runpy.run_path(str(Path(__file__).with_name("a09_bulle_2000.py")))
series = m["series"]
b = bench()
H = lambda a, w: {"hold": a, "w": w}
T = lambda t, a, w: {"trend": t, "on": a, "w": w}
V = {"S&P 500 gardé": [H("sp500", 1)], "Sorel 2027": config.strategy("sorel")["parts"], "Turbo actuel": config.strategy("turbo")["parts"],
     "A 20 Nasdaq 40 S&Px2 30 or 10 btc": [H("nasdaq", .2), T("sp500", "sp500x2", .4), H("or", .3), T("bitcoin", "bitcoin", .1)],
     "B 20 Nasdaq 50 S&Px2 20 or 10 btc": [H("nasdaq", .2), T("sp500", "sp500x2", .5), H("or", .2), T("bitcoin", "bitcoin", .1)],
     "C 10 Nasdaq 60 S&Px2 20 or 10 btc": [H("nasdaq", .1), T("sp500", "sp500x2", .6), H("or", .2), T("bitcoin", "bitcoin", .1)],
     "D 60 S&Px2 30 or 10 btc": [T("sp500", "sp500x2", .6), H("or", .3), T("bitcoin", "bitcoin", .1)],
     "E 70 S&Px2 30 or": [T("sp500", "sp500x2", .7), H("or", .3)],
     "F 20 S&P 60 S&Px2 20 or": [H("sp500", .2), T("sp500", "sp500x2", .6), H("or", .2)],
     "G 60 S&Px2 40 or": [T("sp500", "sp500x2", .6), H("or", .4)],
     "S&P ×2 filtré seul": config.strategy("moteur")["parts"]}
i0 = int(b.cal.searchsorted(pd.Timestamp("2005-12-01")))
starts = [s for s in range(i0, len(b.cal) - 1261, 21)]
day = lambda i: b.cal[i].strftime("%Y-%m-%d")
five = {}
for nm, p in V.items():
    d = b.mix(p); five[nm] = np.array([b.run(d, day(s), day(s + 1260))["net_end"] for s in starts]) / config.CAPITAL
rows = []
for nm, p in V.items():
    d = b.mix(p); s, s1, s2 = (backtest.summary(b.run(d, a, z)) for a, z in (("2005-12-01", None), ("2005-12-01", "2015-12-31"), ("2016-01-01", None)))
    x = series(p); dd = lambda a, z: 100 * drawdown(np.r_[1, (1 + x[a:z]).cumprod().to_numpy()])
    y = (cal90 := (x.index[-1] - x.index[200]).days / 365.25); long = 100 * ((1 + x[x.index[200]:]).prod() ** (1 / y) - 1)
    v = five[nm]
    rows.append([nm, s["net_cagr"], s["max_dd"], s1["net_cagr"], s2["net_cagr"], s["orders_per_year"], 100 * (v > five["S&P 500 gardé"]).mean(), 100 * (v.min() ** .2 - 1), dd("2000-03-24", "2002-12-31"), dd("2007-10-01", "2009-06-30"), dd("2022-01-01", "2022-12-31"), long, dd("1990-10-01", None)])
print(pd.DataFrame(rows, columns=["version", "net/an", "chute", "05-15", "16-26", "ordres", "5 ans devant S&P", "pire 5 ans", "bulle 2000", "2008", "2022", "1990-2026 $", "chute 90-26"]).set_index("version").round(1).to_string())
