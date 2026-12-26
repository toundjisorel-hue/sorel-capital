"""Attaque : à durée égale, impôt de sortie payé, chaque stratégie bat-elle vraiment le S&P 500 simplement gardé ?"""
from outils import *

b = bench()
ids = [i for i in rules() if i not in ("bitcoin",)]
D = {i: decisions(b, i) for i in ids}
i0 = int(b.cal.searchsorted(pd.Timestamp("2005-12-01")))
starts = [d for d in range(i0, len(b.cal), 21)]
print("départs tous les mois depuis décembre 2005, chaque période rejouée seule, tout vendu et impôt payé à la fin")
for years in (1, 3, 5, 10):
    h = 252 * years
    S = [s for s in starts if s + h < len(b.cal)]
    N = {i: np.array([b.run(D[i], b.cal[s].strftime("%Y-%m-%d"), b.cal[s + h].strftime("%Y-%m-%d"))["net_end"] for s in S]) / config.CAPITAL for i in ids}
    ann = {i: (np.maximum(v, 1e-9) ** (1 / years) - 1) * 100 for i, v in N.items()}
    print(f"\n{years} an(s), {len(S)} départs")
    for i in ids:
        a = ann[i]
        vs = "" if i == "sp500" else f" | devant le S&P gardé {100 * (N[i] > N['sp500']).mean():3.0f} % du temps, écart médian {np.median(a - ann['sp500']):+.1f} pt/an"
        print(f"  {i:9s} médiane {np.median(a):5.1f} %/an, 1 cas sur 10 pire que {np.percentile(a, 10):5.1f}, pire {a.min():6.1f} ; perd de l'argent {100 * (N[i] < 1).mean():3.0f} %{vs}")
