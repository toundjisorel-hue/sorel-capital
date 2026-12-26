"""Attaque : le mélange a-t-il été choisi parce qu'il allait bien au passé ? On le choisit sur une moitié, on le juge sur l'autre."""
import itertools

from outils import *

b = bench()
HALF = (("2005-12-01", "2015-12-31"), ("2016-01-01", None))


def grid():
    """Mélanges raisonnables : S&P gardé, moteur ×2 filtré (S&P ou Nasdaq), or, obligations, attente ; trois marges et trois moyennes."""
    out = {}
    for hold, lev, gold, bond in itertools.product((0, .2, .3, .4, .6), (0, .2, .4, .6), (0, .1, .2, .3, .4), (0, .2)):
        if hold + lev + gold + bond > 1.0001 or hold + lev < .3:
            continue
        for trend, n, band in itertools.product(("sp500", "nasdaq"), (150, 200, 250), (.01, .03, .05)) if lev else [("sp500", 200, .03)]:
            out[(hold, lev, gold, bond, trend if lev else "-", n if lev else 0, band if lev else 0)] = (hold, lev, gold, bond, trend, n, band)
    return out


def dec(cfg):
    hold, lev, gold, bond, trend, n, band = cfg
    old = dict(config.TRENDS[trend])
    config.TRENDS[trend].update(n=n, band=band)
    parts = [{"hold": a, "w": w} for a, w in (("sp500", hold), ("or", gold), ("oblig10", bond)) if w] + ([{"trend": trend, "on": trend + "x2", "w": lev}] if lev else [])
    try:
        return b.mix(parts)
    finally:
        config.TRENDS[trend].update(old)


G = grid()
rows, curves_ = {}, {}
for k, cfg in G.items():
    d = dec(cfg)
    row = []
    for a, z in HALF:
        r = b.run(d, a, z)
        c = r["curve"]
        y = (c.index[-1] - c.index[0]).days / 365.25
        row += [((r["net_end"] / config.CAPITAL) ** (1 / y) - 1) * 100, drawdown(np.r_[config.CAPITAL, c.to_numpy()]) * 100]
    rows[k] = row
    curves_[k] = b.run(d, "2005-12-01")["curve"]
T = pd.DataFrame(rows, index=["g1", "d1", "g2", "d2"]).T
T["calmar1"], T["calmar2"] = T.g1 / -T.d1, T.g2 / -T.d2
me, sp = (.3, .4, .3, 0, "sp500", 200, .03), None
ref = [backtest.summary(b.run(decisions(b, "sp500"), a, z)) for a, z in HALF]
print(f"{len(T)} mélanges essayés. S&P 500 gardé : {ref[0]['net_cagr']} % puis {ref[1]['net_cagr']} % par an ; pires chutes {ref[0]['max_dd']} et {ref[1]['max_dd']}")
print(f"Sorel 2027 : {T.loc[me].g1:.1f} % puis {T.loc[me].g2:.1f} % ; chutes {T.loc[me].d1:.1f} et {T.loc[me].d2:.1f} ; "
      f"rang gain {int(T.g1.rank(ascending=False)[me])} puis {int(T.g2.rank(ascending=False)[me])}, rang gain/chute {int(T.calmar1.rank(ascending=False)[me])} puis {int(T.calmar2.rank(ascending=False)[me])}")
for name, crit in (("gain le plus fort", lambda t, i: t[f"g{i}"]), ("gain le plus fort avec chute < 30 %", lambda t, i: t[f"g{i}"].where(t[f"d{i}"] > -30)), ("meilleur gain/chute", lambda t, i: t[f"calmar{i}"])):
    for i, j in ((1, 2), (2, 1)):
        k = crit(T, i).idxmax()
        print(f"  choisi sur la moitié {i} ({name}) : {k} → {T.loc[k][f'g{i}']:.1f} % là, {T.loc[k][f'g{j}']:.1f} % ailleurs (S&P gardé {ref[j - 1]['net_cagr']} %), "
              f"chute ailleurs {T.loc[k][f'd{j}']:.1f}, rang ailleurs {int(T[f'g{j}'].rank(ascending=False)[k])}/{len(T)}")
print(f"lien entre les deux moitiés : gain {T.g1.corr(T.g2, method='spearman'):+.2f}, gain/chute {T.calmar1.corr(T.calmar2, method='spearman'):+.2f}")
# surapprentissage (méthode CSCV) : 16 blocs, toutes les moitiés possibles ; à quelle fréquence le meilleur d'un côté est-il sous la médiane de l'autre ?
X = np.column_stack([np.diff(np.log(c.to_numpy())) for c in curves_.values()])
B = np.array_split(np.arange(len(X)), 16)
S = np.array([X[i].sum(0) for i in B]); V = np.array([(X[i] ** 2).sum(0) for i in B]); L = np.array([len(i) for i in B])
bad = {"gain": [], "gain/risque": []}
for c in itertools.combinations(range(16), 8):
    a = np.zeros(16, bool); a[list(c)] = True
    m = [(S[z].sum(0) / L[z].sum()) for z in (a, ~a)]
    v = [np.sqrt(V[z].sum(0) / L[z].sum() - mm ** 2) for z, mm in zip((a, ~a), m)]
    for nm, x, y in (("gain", m[0], m[1]), ("gain/risque", m[0] / v[0], m[1] / v[1])):
        bad[nm].append((y < y[np.argmax(x)]).mean())
for nm, q in bad.items():
    q = np.array(q); print(f"surapprentissage ({nm}) : le meilleur d'un côté finit sous la médiane de l'autre {100 * (q < .5).mean():.0f} % du temps ; rang médian ailleurs : top {100 * (1 - np.median(q)):.0f} %")
better = T[(T.g1 > T.loc[me].g1) & (T.g2 > T.loc[me].g2) & (T.d1 >= T.loc[me].d1) & (T.d2 >= T.loc[me].d2)]
print("mélanges meilleurs que Sorel 2027 partout (gain et chute, deux moitiés) :", len(better)); print(better.round(1).sort_values("g2", ascending=False).head(8).to_string())
for nm, m in (("tous les mélanges", T), ("avec or ≥ 20 %", T[[k[2] >= .2 for k in T.index]]), ("sans or", T[[k[2] == 0 for k in T.index]])):
    print(f"{nm:18s} ({len(m)}) : battent le S&P gardé en gain, moitié 1 {100 * (m.g1 > ref[0]['net_cagr']).mean():.0f} %, moitié 2 {100 * (m.g2 > ref[1]['net_cagr']).mean():.0f} % ; médiane {m.g1.median():.1f} % puis {m.g2.median():.1f} %")
