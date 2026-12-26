"""Valorisation séance par séance, reconstruite à partir du registre des ordres et des vraies clôtures.

Si une exécution planifiée a sauté (cela arrive avec GitHub), les séances manquées sont rattrapées avec leurs propres
prix. Une ligne déjà enregistrée n'est jamais effacée."""
from __future__ import annotations

from datetime import date, timedelta

import pandas as pd

from . import config, italia
from .data import Market

FIELDS = ["date", "strategy", "equity", "net", "invested", "waiting", "realized", "unrealized", "interest", "dividends",
          "fees", "taxes", "latent_tax", "carry", "carry_btc", "bollo", "bollo_due", "orders"]


def _f(x) -> float:
    try:
        return float(x)
    except (TypeError, ValueError):
        return 0.0


def day_before(day: str) -> str:
    return (date.fromisoformat(day) - timedelta(days=1)).isoformat()


def replay(fills: list[dict], capital: float, dates: list[str], price_fn, sid: str) -> list[dict]:
    """Rejoue le registre d'une stratégie et la valorise à la clôture de chaque date de `dates`."""
    fills = sorted(fills, key=lambda f: f["date"])            # tri stable : l'ordre du registre est conservé
    cash, pos = capital, {}
    T = dict.fromkeys(("realized", "fees", "divs", "taxes", "carry", "carry_btc", "bollo", "bollo_due", "interest"), 0.0)
    orders, i, prev, prev_titles, rows = 0, 0, None, 0.0, []
    for d in dates:
        if prev is not None:
            T["bollo_due"] += prev_titles * config.TAX["bollo"] * (date.fromisoformat(d) - date.fromisoformat(prev)).days / 365
        while i < len(fills) and fills[i]["date"] <= d:
            f = fills[i]
            i += 1
            side, a, qty, px = f["side"], f["asset"], _f(f["qty"]), _f(f["price"])
            amount, fee, t = _f(f["amount"]), _f(f["fee"]), _f(f["tax"])
            T["taxes"] += t
            if side == "ACHAT":
                cash -= amount + fee
                p = pos.get(a)
                if p:
                    total = p["qty"] + qty
                    p["avg"], p["qty"] = (p["qty"] * p["avg"] + amount) / total, total
                else:
                    pos[a] = {"qty": qty, "avg": px}
            elif side == "VENTE":
                cash += amount - fee - t
                T["interest" if a == "cash" else "realized"] += _f(f["realized"])
                T["carry"] += _f(f["carry"])
                T["carry_btc"] += _f(f["carry_btc"])
                p = pos.get(a)
                if p:
                    p["qty"] -= qty
                    if p["qty"] <= 1e-6:
                        del pos[a]
            elif side == "DIVIDENDE":
                cash += amount - t
                T["divs"] += amount - t
            elif side == "TIMBRE":
                cash -= amount
                T["bollo"] += amount
                T["bollo_due"] = max(0.0, T["bollo_due"] - amount)
            if side in ("ACHAT", "VENTE"):
                T["fees"] += fee
                orders += a != "cash"
        value = titles = waiting = unreal = accrued = 0.0
        missing, lots = False, []
        for a, p in pos.items():
            px = price_fn(a, d)
            if px is None:
                px, missing = p["avg"], True
            v, g = p["qty"] * px, p["qty"] * (px - p["avg"])
            lots.append((config.ASSETS[a]["tax"], g))
            value += v
            if a == "cash":
                waiting += v
                accrued += g
            else:
                titles += v
                unreal += g
        latent = italia.latent(lots, T["carry"], T["carry_btc"])
        equity = cash + value
        row = {"date": d, "strategy": sid, "equity": equity, "net": equity - latent - T["bollo_due"], "invested": titles,
               "waiting": cash + waiting, "realized": T["realized"], "unrealized": unreal, "interest": T["interest"] + accrued,
               "dividends": T["divs"], "fees": T["fees"], "taxes": T["taxes"], "latent_tax": latent, "carry": T["carry"],
               "carry_btc": T["carry_btc"], "bollo": T["bollo"], "bollo_due": T["bollo_due"], "orders": orders}
        row = {k: round(v, 4) if isinstance(v, float) else v for k, v in row.items()}
        if missing:
            row["_missing"] = True
        rows.append(row)
        prev, prev_titles = d, titles
    return rows


def merge(rows: list[dict], existing: pd.DataFrame) -> pd.DataFrame:
    """Les nouvelles lignes remplacent les anciennes ; une séance valorisée sans prix garde son ancienne valeur ;
    une séance absente du nouveau calcul reste telle qu'elle a été enregistrée."""
    out = {}
    if existing is not None and not existing.empty:
        for r in existing.to_dict("records"):
            out[(str(r["date"]), r["strategy"])] = r
    for r in rows:
        key = (r["date"], r["strategy"])
        if r.get("_missing") and key in out:
            continue
        out[key] = {k: r.get(k) for k in FIELDS}
    df = pd.DataFrame(list(out.values()), columns=FIELDS)
    return df.sort_values(["date", "strategy"]).reset_index(drop=True) if len(df) else df


def build(market: Market, trades: list[dict], existing: pd.DataFrame) -> pd.DataFrame:
    """Une ligne par séance de Xetra et par stratégie, précédée du capital de départ la veille de la saison."""
    start = config.SEASON["start"]
    dates = [day_before(start)] + market.sessions(start)
    rows = []
    for cfg in config.STRATEGIES:
        sid = cfg["id"]
        rows += replay([t for t in trades if t["strategy"] == sid], config.CAPITAL, dates, market.close_price, sid)
    return merge(rows, existing)
