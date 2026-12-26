"""Attaque : et si notre unique source de prix se trompait ? L'euro-dollar contre la Banque centrale européenne, puis la chasse aux
journées impossibles dans tous les prix de Yahoo."""
import io
import zipfile

import requests

from outils import *
from sorel import data

raw = requests.get("https://www.ecb.europa.eu/stats/eurofxref/eurofxref-hist.zip", timeout=60).content
bce = pd.read_csv(io.BytesIO(zipfile.ZipFile(io.BytesIO(raw)).read("eurofxref-hist.csv")), index_col="Date", parse_dates=True)["USD"].astype(float).sort_index()
h = history()
for name, series in (("brut", h[config.FX]["Close"]), ("réparé", backtest.unspike(h[config.FX]["Close"]))):
    x = pd.concat({"bce": bce, "yahoo": series}, axis=1, sort=True).dropna()["2004":]
    gap = x.yahoo / x.bce - 1
    worst = gap.reindex(gap.abs().sort_values(ascending=False).index)[:5]
    print(f"Euro-dollar {name} : {len(x)} jours comparés, écart moyen {100 * gap.mean():+.3f} %, écart médian {100 * gap.abs().median():.2f} %, jours à plus de 4 % : {(gap.abs() > .04).sum()}"
          f" | plus gros écarts : " + ", ".join(f"{d.date()} {100 * v:+.1f} %" for d, v in worst.items()))


def impossible(df, twin, limit):
    """Ouverture et clôture sautent ensemble de plus de `limit`, le jumeau américain ne bouge pas de la moitié, et le prix revient aussitôt."""
    move = twin["Close"].reindex(twin.index.union(df.index)).ffill().pct_change(fill_method=None).abs()
    near = pd.concat([move.shift(1), move, move.shift(-1)], axis=1).max(axis=1).reindex(df.index).fillna(0.0).to_numpy()
    o, c = df["Open"].to_numpy(float), df["Close"].to_numpy(float)
    bad, last = [], c[0]
    for i in range(1, len(df) - 1):
        a, b = o[i] / last - 1, c[i] / last - 1
        jump = min(abs(a), abs(b)) if a * b > 0 else 0.0
        if jump > limit and near[i] < jump / 2 and any(abs(z / last - 1) < jump / 2 for z in c[i + 1:i + 4]):
            bad.append(df.index[i])
        else:
            last = c[i]
    return bad


print("\nJournées impossibles dans les prix quotidiens de Yahoo (produits de Xetra contre leur jumeau américain)")
checked = false = traded = 0
for a in config.ASSETS.values():
    t = a["ticker"]
    if not t.endswith(".DE") or t not in h or a["signal"] not in h:
        continue
    d = data.clean(h[t].assign(**{c: h[t].get(c, 0.0) for c in ("Dividends", "Volume", "Stock Splits")}))
    bad = impossible(d, h[a["signal"]], .06 * (2 if a["group"] == "Levier" else 1))
    checked, false, traded = checked + len(d), false + len(bad), traded + sum(d.loc[x, "Volume"] > 0 for x in bad)
    if bad:
        print(f"  {t:9s} " + ", ".join(f"{x.date()} (échanges : {int(d.loc[x, 'Volume'])})" for x in bad[:6]) + (" …" if len(bad) > 6 else ""))
print(f"{checked} journées vérifiées, {false} impossibles, dont {traded} avec de vrais échanges : le robot jette déjà toute journée sans échange.")
