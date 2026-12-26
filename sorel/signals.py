"""Thermomètres : tendance (moyenne 200 jours avec marge) et force relative. Calculés sur des séances terminées.
Les mêmes fonctions servent au direct et au banc d'essai historique : pas de double vérité."""
from __future__ import annotations

import math

import numpy as np
import pandas as pd

from . import config
from .data import Market


def ok(v) -> bool:
    return v is not None and not (isinstance(v, float) and math.isnan(v)) and pd.notna(v)


def trend_states(close: pd.Series, n: int, band: float) -> pd.Series:
    """1 = tendance bonne, 0 = tendance cassée, -1 = historique insuffisant.
    On entre au-dessus de la moyenne + marge, on sort en dessous de la moyenne − marge ; entre les deux, rien ne change."""
    c = close.to_numpy(float)
    m = close.rolling(n, min_periods=n).mean().to_numpy(float)
    out, cur = np.full(len(c), -1), -1
    for i in range(len(c)):
        if np.isnan(m[i]) or np.isnan(c[i]):
            continue
        if cur == -1:
            cur = int(c[i] > m[i])
        elif cur == 1 and c[i] < m[i] * (1 - band):
            cur = 0
        elif cur == 0 and c[i] > m[i] * (1 + band):
            cur = 1
        out[i] = cur
    return pd.Series(out, index=close.index)


def trend(market: Market, key: str) -> dict | None:
    """État de la tendance de `key` (sp500, nasdaq, bitcoin) à la dernière clôture, et prix qui la ferait basculer."""
    cfg = config.TRENDS[key]
    df = market.completed(cfg["signal"])
    if df.empty:
        return None
    st = trend_states(df["Close"], cfg["n"], cfg["band"])
    if st.iloc[-1] < 0:
        return None
    price = float(df["Close"].iloc[-1])
    sma = float(df["Close"].rolling(cfg["n"]).mean().iloc[-1])
    changes = st.index[(st != st.shift(1)) & (st >= 0)]
    on = bool(st.iloc[-1])
    trigger = sma * (1 - cfg["band"]) if on else sma * (1 + cfg["band"])
    return {"key": key, "on": on, "price": price, "sma": sma, "gap": price / sma - 1, "trigger": trigger,
            "distance": trigger / price - 1, "since": changes[-1].strftime("%Y-%m-%d") if len(changes) else None,
            "date": df.index[-1].strftime("%Y-%m-%d"), "band": cfg["band"], "n": cfg["n"]}


def strength(market: Market, universe: list[str]) -> dict[str, dict]:
    """Force de chaque actif : moyenne de ses rendements à 3, 6 et 12 mois (dividendes compris)."""
    out = {}
    for a in universe:
        bar = market.last_bar(config.ASSETS[a]["signal"])
        if bar is None or not all(ok(bar.get(k)) for k in ("r63", "r126", "r252")):
            continue
        out[a] = {"score": float(bar["r63"] + bar["r126"] + bar["r252"]) / 3, "r12": float(bar["r252"])}
    return out


def cash_12m(market: Market) -> float | None:
    bar = market.last_bar(config.ASSETS["cash"]["signal"])
    return float(bar["r252"]) if bar is not None and ok(bar.get("r252")) else None
