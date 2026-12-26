"""Attaque : deux mois de saison suffisent-ils pour désigner la meilleure stratégie ?"""
from outils import *

b = bench()


def study(ids, start, title):
    C = curves(b, ids, start)
    long_run = {i: backtest.summary(b.run(decisions(b, i), start))["net_cagr"] for i in ids}
    order = sorted(ids, key=lambda i: -long_run[i])
    R = (C.shift(-42) / C - 1).dropna()
    win = R.idxmax(axis=1).value_counts(normalize=True)
    print(f"\n### {title} : {len(R)} fenêtres de 42 séances ({R.index[0].date()} → {R.index[-1].date()})")
    print("rang sur la durée (gain net par an) :", ", ".join(f"{i} {long_run[i]}" for i in order))
    print("gagnante de la fenêtre :", ", ".join(f"{i} {100 * win.get(i, 0):.0f} %" for i in order))
    print(f"la meilleure sur la durée gagne la fenêtre : {100 * win.get(order[0], 0):.0f} % (hasard pur : {100 / len(ids):.0f} %) ; "
          f"la moins bonne la gagne : {100 * win.get(order[-1], 0):.0f} %")
    rk = R.rank(axis=1, ascending=False)
    ref = pd.Series({i: order.index(i) + 1 for i in ids})
    rho = rk.apply(lambda r: r.corr(ref, method="spearman"), axis=1)
    print(f"accord moyen entre le classement de deux mois et celui de la durée : {rho.mean():+.2f} (1 = identique, 0 = aucun lien)")
    if "sp500" in ids:
        for i in ids:
            if i != "sp500":
                print(f"  {i:9s} devant le S&P 500 gardé après :", ", ".join(
                    f"{n} {100 * ((C[i].shift(-h) / C[i]) > (C['sp500'].shift(-h) / C['sp500']))[:-h].mean():.0f} %" for n, h in
                    (("2 mois", 42), ("6 mois", 126), ("1 an", 252), ("3 ans", 756), ("5 ans", 1260), ("10 ans", 2520)) if h < len(C) - 250))


study(["sorel", "turbo", "moteur", "rotation", "sp500"], "2005-12-01", "Depuis fin 2005, sans bitcoin")
study(["sorel", "turbo", "moteur", "bitcoin", "rotation", "sp500"], "2018-01-02", "Depuis 2018, avec bitcoin")
