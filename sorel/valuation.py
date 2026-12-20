"""Valorisation séance par séance à partir du registre des ordres.

Chaque séance est valorisée à sa clôture réelle : si une exécution planifiée a sauté (cela arrive avec GitHub),
la séance manquée est rattrapée à la suivante avec les vrais prix de clôture, jamais avec des prix d'une autre séance.
"""
from __future__ import annotations

from datetime import date, timedelta

import pandas as pd

from . import config
from .data import Market

US_FIELDS = ["date", "strategy", "equity", "cash", "invested", "realized", "unrealized", "fees", "dividends"]
IT_FIELDS = US_FIELDS + ["taxes", "carry", "bollo", "bollo_due", "latent_tax", "net"]


def _f(x) -> float:
    try:
        return float(x)
    except (TypeError, ValueError):
        return 0.0


def _day_before(day: str) -> str:
    return (date.fromisoformat(day) - timedelta(days=1)).isoformat()


def latent_tax(lots: list[tuple[str, float]], carry: float) -> float:
    """Impôt dû si tout était vendu maintenant. `lots` : (classe fiscale, plus-value latente en euros)."""
    rate, gov = config.ITALY["tax_rate"], config.ITALY["gov_rate"]
    pool, tax, diversi = max(0.0, carry), 0.0, []
    for cls, gain in lots:
        if gain < 0:
            pool += -gain * (gov / rate if cls == "etf_gov" else 1.0)
        elif cls in ("etc", "etp"):
            diversi.append(gain)
        elif cls == "etf_gov":
            tax += gain * gov
        else:
            tax += gain * rate
    for g in diversi:
        use = min(g, pool)
        pool -= use
        tax += (g - use) * rate
    return tax


def replay(fills: list[dict], capital: float, dates: list[str], price_fn, sid: str, italy: bool = False) -> list[dict]:
    """Rejoue le registre d'une stratégie et la valorise à la clôture de chaque date de `dates`."""
    fills = sorted(fills, key=lambda f: f["date"])           # tri stable : l'ordre du registre est conservé
    cash, pos = capital, {}
    realized = fees = divs = taxes = carry = bollo = bollo_due = 0.0
    prev_day, prev_invested = None, 0.0
    rows, i = [], 0
    for d in dates:
        if italy and prev_day is not None:
            bollo_due += prev_invested * config.ITALY["bollo"] * (date.fromisoformat(d) - date.fromisoformat(prev_day)).days / 365
        while i < len(fills) and fills[i]["date"] <= d:
            f = fills[i]
            i += 1
            side, sym = f["side"], f["symbol"]
            qty, px, notional, fee = _f(f["qty"]), _f(f["price"]), _f(f["notional"]), _f(f["fee"])
            tax, cy = _f(f.get("tax")), _f(f.get("carry"))
            if side == "ACHAT":
                cash -= notional + fee
                fees += fee
                p = pos.get(sym)
                if p:
                    total = p["qty"] + qty
                    p["avg"] = (p["qty"] * p["avg"] + qty * px) / total
                    p["qty"] = total
                else:
                    pos[sym] = {"qty": qty, "avg": px}
            elif side == "VENTE":
                cash += notional - fee - tax
                fees += fee
                realized += _f(f["realized"])
                taxes += tax
                carry += cy
                p = pos.get(sym)
                if p:
                    p["qty"] -= qty
                    if p["qty"] <= 1e-7:
                        del pos[sym]
            elif side == "DIVIDENDE":
                cash += notional - tax
                divs += notional - tax
                taxes += tax
            elif side == "BOLLO":
                cash -= notional
                bollo += notional
                bollo_due = max(0.0, bollo_due - notional)
        invested = unreal = 0.0
        missing = False
        lots = []
        for sym, p in pos.items():
            px = price_fn(sym, d)
            if px is None:
                px, missing = p["avg"], True
            invested += p["qty"] * px
            unreal += p["qty"] * (px - p["avg"])
            if italy:
                lots.append((config.eu_meta(sym).get("tax", "etf"), p["qty"] * (px - p["avg"])))
        row = {"date": d, "strategy": sid, "equity": round(cash + invested, 4), "cash": round(cash, 4),
               "invested": round(invested, 4), "realized": round(realized, 4), "unrealized": round(unreal, 4),
               "fees": round(fees, 4), "dividends": round(divs, 4)}
        if italy:
            lt = latent_tax(lots, carry)
            row.update({"taxes": round(taxes, 4), "carry": round(carry, 4), "bollo": round(bollo, 4),
                        "bollo_due": round(bollo_due, 4), "latent_tax": round(lt, 4),
                        "net": round(cash + invested - lt - bollo_due, 4)})
        if missing:
            row["_missing"] = True
        rows.append(row)
        prev_day, prev_invested = d, invested
    return rows


def _merge(rows: list[dict], existing: pd.DataFrame, fields: list[str]) -> pd.DataFrame:
    """Les nouvelles lignes remplacent les anciennes ; une ligne valorisée sans prix garde l'ancienne valeur."""
    old = {}
    if existing is not None and not existing.empty:
        for r in existing.to_dict("records"):
            old[(str(r["date"]), r["strategy"])] = r
    out = dict(old)
    for r in rows:
        key = (r["date"], r["strategy"])
        if r.get("_missing") and key in old:
            continue
        out[key] = {k: r.get(k) for k in fields}
    df = pd.DataFrame(list(out.values()), columns=fields)
    return df.sort_values(["date", "strategy"]).reset_index(drop=True) if len(df) else df


def us_price_fn(market: Market):
    today = market.now.strftime("%Y-%m-%d")

    def fn(sym: str, d: str):
        if config.ASSETS.get(sym, {}).get("market") == "crypto":
            if d >= today:
                return market.live_price(sym)[0]
            df = market.bars.get(sym)
            if df is None or df.empty:
                return None
            df = df[df.index <= pd.Timestamp(d)]
            return float(df["Close"].iloc[-1]) if len(df) else None
        return market.close_asof(sym, d)
    return fn


def build_us(market: Market, trades: list[dict], existing: pd.DataFrame) -> pd.DataFrame:
    """Registre de valorisation de toutes les stratégies américaines : une ligne par séance de Wall Street."""
    fn = us_price_fn(market)
    rows = []
    for cfg in config.STRATEGIES:
        sid = cfg["id"]
        start = config.start_of(sid)
        sessions = market.sessions("SPY", start)
        dates = [_day_before(start)] + sessions
        mine = [t for t in trades if t["strategy"] == sid]
        rows += replay(mine, config.capital_of(sid), dates, fn, sid)
    return _merge(rows, existing, US_FIELDS)


def it_price_fn(market: Market):
    def fn(ticker: str, d: str):
        return market.close_asof(ticker, d)
    return fn


def it_start(sid: str) -> str:
    return max(config.ITALY["start"], config.start_of(sid))


def build_it(market: Market, trades: list[dict], existing: pd.DataFrame) -> pd.DataFrame:
    """Registre de la version Italie : une ligne par séance de Milan, en euros, impôts compris."""
    fn = it_price_fn(market)
    rows = []
    for cfg in config.STRATEGIES:
        sid = cfg["id"]
        start = it_start(sid)
        sessions = market.sessions(config.EU_CALENDAR, start)
        if not sessions:
            continue
        dates = [_day_before(start)] + sessions
        mine = [t for t in trades if t["strategy"] == sid]
        rows += replay(mine, config.capital_of(sid), dates, fn, sid, italy=True)
    return _merge(rows, existing, IT_FIELDS)
