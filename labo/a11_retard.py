"""Attaque : et si l'ordre part en retard ? Krach d'un seul jour (1987), oubli de quelques jours, ou suivi le week-end seulement."""
from outils import *

b = bench()


def late(dec, d):
    return [(i + d, w) for i, w in dec if i + d < len(b.cal) - 1]


print("Depuis fin 2005, en euros, frais et impôts italiens déduits (gain net par an / pire chute)")
rows = {}
for sid in ("sorel", "turbo", "moteur", "rotation", "bitcoin"):
    dec, start = decisions(b, sid), backtest.BTC_START if sid == "bitcoin" else backtest.START
    cases = {"normal": dec} | {f"{d} j de retard": late(dec, d) for d in (1, 2, 5, 10)} | {"week-end seul": backtest.weekend(b, dec)}
    r = {k: backtest.summary(b.run(v, start)) for k, v in cases.items()}
    rows[sid] = {k: f"{x['net_cagr']:.1f} / {x['max_dd']:.0f}" for k, x in r.items()}
print(pd.DataFrame(rows).T.to_string())

g, bill = (history()[t]["Close"] for t in ("^GSPC", "^IRX"))
g = g["1960":]; bill = bill.reindex(g.index).ffill().bfill() / 100
one = g.pct_change().fillna(0) + .032 / 252
two = 2 * one - bill / 252 - .011 / 252
from sorel.signals import trend_states                                                             # noqa: E402

state = (trend_states(g, 200, .03) == 1).astype(float)
print("\nMoteur S&P ×2 sur 1962-2004 (dollars, sans impôt), selon le moment où l'ordre passe")
for nm, d in (("au prix du signal (trop beau)", 1), ("à la clôture du lendemain", 2), ("3 jours après", 4), ("une semaine après", 6)):
    on = state.shift(d).fillna(0)
    x = (on * two + (1 - on) * bill / 252 - on.diff().abs().fillna(0) * .0011)["1962":"2004"]
    c = (1 + x).cumprod()
    k = c["1987-10-13":"1987-10-23"]
    print(f"  {nm:32s} {100 * (c.iloc[-1] ** (252 / len(x)) - 1):5.1f} %/an | pire chute {100 * drawdown(np.r_[1, c.to_numpy()]):6.1f} % | semaine du krach 1987 : {100 * (k.min() / k.iloc[0] - 1):6.1f} %"
          f" | encore investi le 19/10/1987 : {'oui' if on['1987-10-19'] else 'non'}")
i = g.index.get_loc(pd.Timestamp("1987-10-19"))
m = g.rolling(200).mean()
print("  écart à la moyenne 200 jours :", ", ".join(f"{g.index[j].strftime('%d/%m')} {100 * (g.iloc[j] / m.iloc[j] - 1):+.1f} %" for j in range(i - 4, i + 1)), f"| S&P le 19/10 : {100 * g.pct_change().iloc[i]:.1f} %")

print("\nLes pires séances du S&P 500 depuis 1960 pendant que le moteur était investi (ordre à la clôture du lendemain)")
on = state.shift(2).fillna(0)
w = g.pct_change()[on == 1].nsmallest(8)
print("  " + ", ".join(f"{d.strftime('%d/%m/%Y')} {100 * v:.1f} %" for d, v in w.items()))
print("\nPerte en une séance si le 19 octobre 1987 revenait (tout investi) :", ", ".join(
    f"{config.strategy(i)['name']} {backtest.one_day_crash(history(), config.strategy(i)['parts']):.1f} %" for i in ("sorel", "turbo", "moteur", "bitcoin", "sp500")))

print("\nBulle de 2000, telle que publiée (ordre à la clôture du lendemain)")
for sid in ("sorel", "turbo", "moteur"):
    print(f"  {sid:8s} {backtest.bubble(history(), config.strategy(sid)['parts'])}")
