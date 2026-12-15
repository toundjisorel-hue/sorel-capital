"""Construit les données du dashboard (aucun calcul côté navigateur) et la page autonome site/index.html."""
from __future__ import annotations

import json
import math
import os
from datetime import date, datetime
from pathlib import Path

import numpy as np
import pandas as pd

from . import config, store
from .broker import Book
from .data import Market
from .engine import latest_prices


def _r(x, n=2):
    if x is None or (isinstance(x, float) and (math.isnan(x) or math.isinf(x))):
        return None
    return round(float(x), n)


def series_metrics(values: list[float], capital: float) -> dict:
    v = np.array([capital] + [float(x) for x in values], dtype=float)
    peak = np.maximum.accumulate(v)
    dd = (v / peak - 1).min() * 100
    rets = np.diff(v) / v[:-1]
    out = {"max_dd_pct": _r(dd), "cur_dd_pct": _r((v[-1] / peak[-1] - 1) * 100),
           "vol_pct": None, "sharpe": None, "best_day_pct": None, "worst_day_pct": None}
    if len(rets) >= 10 and rets.std(ddof=1) > 0:
        out["vol_pct"] = _r(rets.std(ddof=1) * math.sqrt(365) * 100, 1)
    if len(rets) >= 20 and rets.std(ddof=1) > 0:
        out["sharpe"] = _r(rets.mean() / rets.std(ddof=1) * math.sqrt(365), 2)
    if len(rets):
        out["best_day_pct"] = _r(rets.max() * 100)
        out["worst_day_pct"] = _r(rets.min() * 100)
    return out


def _season(now: datetime) -> dict:
    s = date.fromisoformat(config.SEASON["start"])
    e = date.fromisoformat(config.SEASON["end"])
    today = now.date()
    total = (e - s).days
    day = max(0, min(total, (today - s).days + 1)) if today >= s else 0
    return {**config.SEASON, "day": day, "days_total": total, "progress_pct": _r(day / total * 100, 1),
            "status": "à venir" if today < s else ("terminée" if today > e else "en cours")}


def _market_tiles(market: Market) -> list[dict]:
    tiles = []
    for sym, meta in config.ASSETS.items():
        df = market.bars.get(sym)
        if df is None or df.empty:
            tiles.append({"symbol": sym, "name": meta["name"], "short": meta["short"], "price": None})
            continue
        comp = market.completed(sym)
        last = df.iloc[-1]
        ref = comp.iloc[-1] if len(comp) else last
        px = float(last["Close"])
        base = float(df["Close"].iloc[-2]) if len(df) >= 2 else None
        spark = df["Close"].iloc[-120:]
        step = max(1, len(spark) // 60)
        tiles.append({
            "symbol": sym, "name": meta["name"], "short": meta["short"], "market": meta["market"],
            "price": _r(px, 4), "date": df.index[-1].strftime("%Y-%m-%d"),
            "chg_1d_pct": _r((px / base - 1) * 100) if base else None,
            "chg_1m_pct": _r(ref.get("r21") * 100) if pd.notna(ref.get("r21")) else None,
            "chg_12m_pct": _r(ref.get("r252") * 100) if pd.notna(ref.get("r252")) else None,
            "sma200": _r(ref.get("sma200"), 4) if pd.notna(ref.get("sma200")) else None,
            "above_sma200": bool(px > float(ref["sma200"])) if pd.notna(ref.get("sma200")) else None,
            "spark": [_r(x, 4) for x in spark.iloc[::step].tolist()],
        })
    return tiles


def build(state: dict, market: Market, errors: list[str] | None = None) -> dict:
    now = market.now
    prices = latest_prices(market)
    eq = store.read_equity()
    trades = store.read_trades()
    journal = store.dedupe_journal(store.read_jsonl(store.JOURNAL, last=200))
    runs = store.read_jsonl(store.RUNS, last=90)
    bt_path = Path(os.environ.get("SOREL_DATA_DIR", config.DATA_DIR)) / "backtest.json"
    backtest = json.loads(bt_path.read_text(encoding="utf-8")) if bt_path.exists() else {}

    strategies = []
    for cfg in config.STRATEGIES:
        sid = cfg["id"]
        st = state["strategies"].get(sid, {})
        book = Book(sid, st.get("book"))
        rows = eq[eq["strategy"] == sid].sort_values("date") if not eq.empty else pd.DataFrame()
        series = [{"d": r["date"], "v": _r(r["equity"])} for _, r in rows.iterrows()] if len(rows) else []
        equity = book.equity(prices)
        invested = book.market_value(prices)
        unreal = book.unrealized(prices)
        my_trades = [t for t in trades if t["strategy"] == sid and t["side"] in ("ACHAT", "VENTE")]
        positions = []
        for sym, p in book.positions.items():
            px = prices.get(sym)
            value = p["qty"] * (px or p["avg_cost"])
            positions.append({
                "symbol": sym, "name": config.ASSETS.get(sym, {}).get("short", sym), "qty": _r(p["qty"], 6),
                "avg_cost": _r(p["avg_cost"], 4), "price": _r(px, 4), "value": _r(value),
                "weight_pct": _r(value / equity * 100 if equity else 0, 1),
                "pnl": _r((px - p["avg_cost"]) * p["qty"]) if px else None,
                "pnl_pct": _r((px / p["avg_cost"] - 1) * 100) if px else None, "opened": p.get("opened"),
            })
        positions.sort(key=lambda x: -(x["value"] or 0))
        last_dec = next((j for j in reversed(journal) if j["strategy"] == sid and j["kind"] == "decision"), None)
        closed = book.wins + book.losses
        item = {
            "id": sid, "name": cfg["name"], "color": cfg["color"], "pitch": cfg["pitch"], "kind": cfg["kind"],
            "benchmark": bool(cfg.get("benchmark")), "capital": config.CAPITAL,
            "equity": _r(equity), "pnl": _r(equity - config.CAPITAL),
            "pnl_pct": _r((equity / config.CAPITAL - 1) * 100),
            "cash": _r(book.cash), "invested": _r(invested), "exposure_pct": _r(invested / equity * 100 if equity else 0, 1),
            "realized": _r(book.realized), "unrealized": _r(unreal), "fees": _r(book.fees),
            "dividends": _r(book.dividends), "realized_net": _r(book.realized + book.dividends - book.fees),
            "orders": len(my_trades), "closed": closed,
            "win_rate_pct": _r(book.wins / closed * 100, 0) if closed else None,
            "positions": positions, "series": series,
            "pending": st.get("pending"),
            "last_decision": last_dec,
            "backtest": backtest.get("strategies", {}).get(sid),
            **series_metrics([s["v"] for s in series if s["d"] >= config.SEASON["start"]], config.CAPITAL),
        }
        strategies.append(item)

    bench = next(s for s in strategies if s["benchmark"])
    comps = [s for s in strategies if not s["benchmark"]]
    for i, s in enumerate(sorted(comps, key=lambda x: -(x["pnl_pct"] or 0)), 1):
        s["rank"] = i
    for s in strategies:
        s["vs_benchmark_pct"] = _r((s["pnl_pct"] or 0) - (bench["pnl_pct"] or 0))

    cap = config.CAPITAL * len(comps)
    hold_eq = sum(s["equity"] or 0 for s in comps)
    dates = sorted({p["d"] for s in comps for p in s["series"]})
    by = {s["id"]: {p["d"]: p["v"] for p in s["series"]} for s in comps}
    hold_series, last_vals = [], {s["id"]: config.CAPITAL for s in comps}
    for d in dates:
        for s in comps:
            if d in by[s["id"]]:
                last_vals[s["id"]] = by[s["id"]][d]
        hold_series.append({"d": d, "v": _r(sum(last_vals.values()))})
    holding = {
        "name": "Sorel Capital", "capital": cap, "equity": _r(hold_eq), "pnl": _r(hold_eq - cap),
        "pnl_pct": _r((hold_eq / cap - 1) * 100), "realized_net": _r(sum(s["realized_net"] or 0 for s in comps)),
        "unrealized": _r(sum(s["unrealized"] or 0 for s in comps)), "fees": _r(sum(s["fees"] or 0 for s in comps)),
        "positions": sum(len(s["positions"]) for s in comps), "orders": sum(s["orders"] for s in comps),
        "exposure_pct": _r(sum(s["invested"] or 0 for s in comps) / hold_eq * 100 if hold_eq else 0, 1),
        "series": hold_series,
        **series_metrics([p["v"] for p in hold_series if p["d"] >= config.SEASON["start"]], cap),
    }

    names = {c["id"]: c["name"] for c in config.STRATEGIES}
    recent_trades = []
    for t in reversed(trades[-300:]):
        recent_trades.append({
            "date": t["date"], "strategy": t["strategy"], "strategy_name": names.get(t["strategy"], t["strategy"]),
            "symbol": t["symbol"], "side": t["side"], "qty": _r(float(t["qty"]), 6), "price": _r(float(t["price"]), 4),
            "notional": _r(float(t["notional"])), "fee": _r(float(t["fee"])),
            "result": _r(float(t["realized"]) - float(t["fee"])) if t["side"] == "VENTE" else None,
            "reason": t["reason"], "source": t["source"],
        })
    jr = [{**j, "strategy_name": names.get(j["strategy"], j["strategy"])} for j in reversed(journal)]
    last_runs = list(reversed(runs))
    data_dates = {s: (market.bars[s].index[-1].strftime("%Y-%m-%d") if s in market.bars else None) for s in config.ASSETS}
    return {
        "generated_at": now.isoformat(timespec="seconds"),
        "version": "2.0",
        "season": _season(now),
        "holding": holding,
        "strategies": strategies,
        "market": _market_tiles(market),
        "trades": recent_trades,
        "journal": jr[:150],
        "health": {
            "last_run": state.get("last_run"), "runs_total": state.get("runs", 0),
            "ok": not errors, "errors": errors or [],
            "data_source": market.source, "data_dates": data_dates,
            "missing": [s for s, d in data_dates.items() if d is None],
            "recent_runs": last_runs[:30],
            "schedule": "Chaque soir entre 22 h 35 et 0 h 50 (heure de Rome), rattrapage à 6 h 40",
            "telegram": state.get("telegram"),
        },
        "settings": {"capital": config.CAPITAL, "fee_pct": config.FEE_RATE * 100, "slippage_pct": config.SLIPPAGE * 100,
                     "repo_url": os.environ.get("SOREL_REPO_URL", ""), "dashboard_url": os.environ.get("SOREL_DASHBOARD_URL", "")},
    }


def write(payload: dict):
    out = Path(os.environ.get("SOREL_SITE_DATA", config.SITE_DATA))
    out.mkdir(parents=True, exist_ok=True)
    data = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
    (out / "dashboard.json").write_text(data, encoding="utf-8")
    build_page(out.parent, data)


def build_page(site: Path, data: str) -> bool:
    """Assemble une page unique : styles, script et données intégrés.

    Elle s'affiche entière même quand le réseau du téléphone perd des fichiers en route ;
    seule la bibliothèque de graphiques reste à part, avec un tableau de secours.
    """
    tpl = site / "index.template.html"
    if not tpl.exists():
        return False
    css = (site / "styles.css").read_text(encoding="utf-8")
    js = (site / "app.js").read_text(encoding="utf-8").replace("</script", "<\\/script")
    safe = data.replace("<", "\\u003c")   # aucun « < » dans le bloc de données : impossible d'en sortir
    page = (tpl.read_text(encoding="utf-8")
            .replace("<!--SOREL:CSS-->", "<style>\n" + css + "\n</style>", 1)
            .replace("<!--SOREL:APP-->", "<script>\n" + js + "\n</script>", 1)
            .replace("<!--SOREL:DATA-->", safe, 1))
    tmp = site / "index.html.tmp"
    tmp.write_text(page, encoding="utf-8")
    os.replace(tmp, site / "index.html")
    return True
