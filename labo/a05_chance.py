"""Attaque : les gains tiennent-ils sans les coups de chance ? Meilleurs trades retirés, or sans éclat, Nasdaq et bitcoin remplacés."""
from outils import *

b = bench()
START = "2005-12-01"


def res(parts, start=START, end=None):
    s = backtest.summary(b.run(b.mix(parts), start, end))
    return s["net_cagr"], s["max_dd"]


print("1) Les meilleurs trades des stratégies tout ou rien (brut, en euros)")
for key, asset, start in (("sp500", "sp500x2", START), ("nasdaq", "nasdaqx2", START), ("bitcoin", "bitcoin", "2018-01-02")):
    st = b.states(key); i0 = int(b.cal.searchsorted(pd.Timestamp(start))); px = b.px[asset]; T = []; a = None
    for i in range(i0, len(b.cal)):
        on = st[i] == 1
        if on and a is None: a = min(i + 1, len(b.cal) - 1)
        if a is not None and (not on or i == len(b.cal) - 1):
            z = min(i + 1, len(b.cal) - 1); T.append((b.cal[a].date(), b.cal[z].date(), px[z] / px[a] - 1)); a = None
    T.sort(key=lambda t: -t[2]); y = (b.cal[-1] - pd.Timestamp(start)).days / 365.25
    tot = np.prod([1 + t[2] for t in T]); f = lambda k: 100 * ((tot / np.prod([1 + t[2] for t in T[:k]])) ** (1 / y) - 1)
    print(f"  {asset:9s} {len(T)} trades, {sum(t[2] > 0 for t in T)} gagnants ; {f(0):.1f} %/an, sans le meilleur {f(1):.1f}, sans les deux meilleurs {f(2):.1f} | meilleur : {T[0][0]} → {T[0][1]} {100 * T[0][2]:+.0f} %")
print("2) Sorel 2027 si l'or avait été ordinaire")
S = config.strategy("sorel")["parts"]; T_ = config.strategy("turbo")["parts"]; keep = b.px["or"].copy(); n = np.arange(len(keep)) / 252
g = (keep[-1] / keep[b.cal.searchsorted(pd.Timestamp(START))]) ** (1 / ((b.cal[-1] - pd.Timestamp(START)).days / 365.25)) - 1
ref = res(config.strategy("sp500")["parts"])
print(f"  l'or a fait {100 * g:.1f} %/an en euros ; S&P gardé {ref[0]} %, chute {ref[1]}")
for target in (g, .05, .02, 0.0):
    b.px["or"] = keep * np.exp((np.log(1 + target) - np.log(1 + g)) * n)
    r, t = res(S), res(T_); print(f"  or à {100 * target:4.1f} %/an → Sorel 2027 {r[0]} %/an (chute {r[1]}), Sorel Turbo {t[0]} %/an (chute {t[1]})")
b.px["or"] = keep
print("3) D'où vient l'avance de Sorel Turbo ?")
V = {"Turbo tel quel": T_, "sans bitcoin (attente)": [p for p in T_ if p.get("on") != "bitcoin"],
     "S&P à la place du Nasdaq": [dict(p, hold="sp500") if p.get("hold") == "nasdaq" else dict(p, trend="sp500", on="sp500x2") if p.get("on") == "nasdaqx2" else p for p in T_],
     "S&P à la place du Nasdaq, sans bitcoin": [dict(p, hold="sp500") if p.get("hold") == "nasdaq" else dict(p, trend="sp500", on="sp500x2") if p.get("on") == "nasdaqx2" else p for p in T_ if p.get("on") != "bitcoin"]}
for nm, p in V.items():
    r, r1, r2 = res(p), res(p, START, "2015-12-31"), res(p, "2016-01-01"); print(f"  {nm:40s} {r[0]:5.1f} %/an, chute {r[1]:6.1f} | 2005-2015 {r1[0]:5.1f} | 2016-2026 {r2[0]:5.1f}")
print("4) À chute égale : un S&P gardé, dilué avec du cash, ferait combien ?")
mixs = [(w, *res([{"hold": "sp500", "w": w / 100}])) for w in range(20, 101, 5)]
for i in ("sorel", "turbo", "moteur", "rotation"):
    s = backtest.summary(b.run(decisions(b, i), START)); w, c, d = min(mixs, key=lambda m: abs(m[2] - s["max_dd"]))
    print(f"  {i:9s} {s['net_cagr']} %/an pour une chute de {s['max_dd']} | S&P {w} % + cash {100 - w} % : {c} %/an pour {d}")
