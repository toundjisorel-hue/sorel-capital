"""Attaque : huit stratégies, ou huit fois la même ? Liens entre elles et dépendance au S&P 500."""
from outils import *

b = bench()
C = curves(b, rules(), "2018-01-02"); W = C.resample("W-FRI").last().pct_change().dropna()
print("liens entre stratégies, variations par semaine depuis 2018 (1 = identiques)"); print(W.corr().round(2).to_string())
print("\nquand le S&P 500 perd plus de 2 %% sur la semaine (%d semaines), variation moyenne :" % (W.sp500 < -.02).sum()); print((W[W.sp500 < -.02].mean() * 100).round(1).to_string())
print("\npart des variations expliquée par le S&P 500 :"); print((W.corrwith(W.sp500) ** 2 * 100).round(0).to_string())
