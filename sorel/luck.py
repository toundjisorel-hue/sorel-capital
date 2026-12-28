"""Test de chance des gérants IA : choisissent-ils mieux que le hasard ?

Mille gérants imaginaires font exactement comme le gérant IA (mêmes dates, mêmes poids, même part en attente), mais leurs actifs sont tirés
au sort dans la même liste, une fois pour toutes. Seul le choix des actifs change : si l'IA ne bat pas la grande majorité d'entre eux, son
résultat s'explique par la chance. Calcul avant frais et impôts, identiques pour tous. Règle fixée avant le départ (28/12/2026)."""
from __future__ import annotations

import numpy as np

from . import config

DRAWS, SEED = 1000, 2027


def test(market, trades: list[dict], equity: dict[str, float], sid: str, universe: list[str], as_of: str) -> dict | None:
    """`trades` : registre ; `equity` : valeur du portefeuille par jour. Renvoie la part des tirages battus, ou None s'il n'a rien acheté."""
    mine = [t for t in trades if t["strategy"] == sid and t["asset"] in universe and t["side"] in ("ACHAT", "VENTE")]
    days = sorted({t["date"] for t in mine if t["date"] <= as_of})
    if not days:
        return None
    col, qty = {a: i for i, a in enumerate(universe)}, np.zeros(len(universe))
    opens = {d: _prices(market, universe, d, True) for d in days}
    last = _prices(market, universe, as_of, False)
    rng = np.random.default_rng(SEED)
    draws = np.argsort(rng.random((DRAWS, len(universe))), axis=1)          # une permutation des actifs par gérant imaginaire
    own, others = 1.0, np.ones(DRAWS)
    for k, day in enumerate(days):
        for t in mine:
            if t["date"] == day:
                qty[col[t["asset"]]] += float(t["qty"]) * (1 if t["side"] == "ACHAT" else -1)
        p0, p1 = opens[day], opens[days[k + 1]] if k + 1 < len(days) else last
        w = qty * p0 / equity.get(day, config.CAPITAL)
        gain = np.where((p0 > 0) & (p1 > 0), p1 / np.where(p0 > 0, p0, 1) - 1, 0.0)
        own *= 1 + float(w @ gain)
        others *= 1 + (w * gain[draws]).sum(axis=1)
    tie = np.abs(others - own) < 1e-9                                        # même choix que l'IA : compté pour moitié
    return {"draws": DRAWS, "beaten": round(float(((others < own) & ~tie).mean() + tie.mean() / 2) * 100), "own": round((own - 1) * 100, 2),
            "median": round(float(np.median(others) - 1) * 100, 2), "best5": round(float(np.quantile(others, .95) - 1) * 100, 2)}


def _prices(market, universe: list[str], day: str, at_open: bool) -> np.ndarray:
    out = []
    for a in universe:
        p = market.open_price(a, day) if at_open else None
        out.append(p[0] if p else (market.close_price(a, day) or 0.0))
    return np.array(out, dtype=float)
