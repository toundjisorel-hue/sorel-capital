"""Attaque : le passé affiché commence fin 2005. Que devenait chaque portefeuille dans l'éclatement de la bulle Internet (2000-2002) ?
En dollars, sans impôt ni frais (donc plutôt optimiste). Or : contrat à terme depuis août 2000, supposé stable avant."""
from outils import *

import yfinance as yf
from sorel.signals import trend_states

F = CACHE.with_name("sorel_labo_2000.pkl")
if F.exists():
    X = pickle.loads(F.read_bytes())
else:
    X = {}
    for t in ("^GSPC", "^NDX", "^IRX", "GC=F"):
        s = yf.Ticker(t).history(period="max", auto_adjust=False)["Close"].dropna()
        s.index = pd.to_datetime([x.date() for x in s.index]); X[t] = s[~s.index.duplicated(keep="last")]
    F.write_bytes(pickle.dumps(X))
cal = X["^GSPC"]["1990":].index
f = lambda t: X[t].reindex(X[t].index.union(cal)).ffill().reindex(cal)
r = f("^IRX") / 100 / 252
R = {"sp500": f("^GSPC").pct_change().fillna(0) + .015 / 252, "nasdaq": f("^NDX").pct_change().fillna(0) + .001 / 252, "or": f("GC=F").pct_change().fillna(0), "cash": r}
for a in ("sp500", "nasdaq"):
    R[a + "x2"] = 2 * R[a] - r - .011 / 252
ST = {a: (trend_states(X[t], 200, .03).reindex(cal).ffill().shift(EXEC).fillna(0) == 1).astype(float) for a, t in (("sp500", "^GSPC"), ("nasdaq", "^NDX"))}


def series(parts):
    out, used = 0, 0
    for p in parts:
        if "hold" in p:
            out, used = out + p["w"] * R[p["hold"]], used + p["w"]
        elif p["trend"] in ST:                                        # bitcoin : n'existait pas, l'argent attend
            s = ST[p["trend"]]; out, used = out + p["w"] * (s * R[p["on"]] + (1 - s) * r), used + p["w"]
    return out + (1 - used) * r


print("éclatement de la bulle : du sommet de mars 2000 à fin 2002, en dollars, sans frais ni impôt")
for i in ("sorel", "turbo", "moteur", "sp500"):
    x = series(config.strategy(i)["parts"]); c = (1 + x["2000-03-24":"2002-12-31"]).cumprod()
    lost = series(config.strategy(i)["parts"])["2000-03-24":]; cc = (1 + lost).cumprod(); back = cc[cc >= 1]; back = back[back.index > c.idxmin()]
    print(f"  {config.strategy(i)['name']:16s} pire chute {100 * drawdown(np.r_[1, c.to_numpy()]):6.1f} %, fin 2002 {100 * (c.iloc[-1] - 1):+6.1f} %, argent récupéré en {back.index[0].date() if len(back) else 'jamais'}")
s = ST["nasdaq"]["2000-01-01":"2002-12-31"]; ch = s[s.diff().abs() > 0]; print("  entrées et sorties du filtre Nasdaq :", ", ".join(f"{d.date()} {'entre' if v else 'sort'}" for d, v in ch.items()))
x = 1 + R["nasdaqx2"]; t = [d.date() for d in ch.index]; print("  le Nasdaq ×2 pendant ses périodes « bonnes » 2000-2002 : %+.0f %%" % (100 * ((1 + s * R["nasdaqx2"]["2000-01-01":"2002-12-31"]).prod() - 1)))
print("chutes par grande crise (pire baisse à l'intérieur de la période) :")
for nm, a, z in (("1990", "1990-07-01", "1991-02-28"), ("1998", "1998-07-01", "1998-12-31"), ("2000-2002", "2000-03-24", "2002-12-31"), ("2007-2009", "2007-10-01", "2009-06-30"), ("2020", "2020-02-01", "2020-06-30"), ("2022", "2022-01-01", "2022-12-31")):
    print(f"  {nm:10s}", ", ".join(f"{i} {100 * drawdown(np.r_[1, (1 + series(config.strategy(i)['parts'])[a:z]).cumprod().to_numpy()]):.0f} %" for i in ("sorel", "turbo", "moteur", "sp500")))
