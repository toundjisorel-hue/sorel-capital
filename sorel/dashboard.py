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


def _holding(name: str, comps: list[dict], capital: float, start: str) -> dict:
    hold_eq = sum(s["equity"] or 0 for s in comps)
    dates = sorted({p["d"] for s in comps for p in s["series"]})
    by = {s["id"]: {p["d"]: p["v"] for p in s["series"]} for s in comps}
    series, last_vals = [], {s["id"]: s["capital"] for s in comps}
    for d in dates:
        for s in comps:
            if d in by[s["id"]]:
                last_vals[s["id"]] = by[s["id"]][d]
        series.append({"d": d, "v": _r(sum(last_vals.values()))})
    return {
        "name": name, "capital": capital, "equity": _r(hold_eq), "pnl": _r(hold_eq - capital),
        "pnl_pct": _r((hold_eq / capital - 1) * 100) if capital else None,
        "realized_net": _r(sum(s["realized_net"] or 0 for s in comps)),
        "unrealized": _r(sum(s["unrealized"] or 0 for s in comps)), "fees": _r(sum(s["fees"] or 0 for s in comps)),
        "positions": sum(len(s["positions"]) for s in comps), "orders": sum(s["orders"] for s in comps),
        "exposure_pct": _r(sum(s["invested"] or 0 for s in comps) / hold_eq * 100 if hold_eq else 0, 1),
        "series": series,
        **series_metrics([p["v"] for p in series if p["d"] >= start], capital),
    }


def _rebased(series: list[dict], start: str) -> tuple[list[dict], float | None]:
    """Série de référence ramenée au début d'une division (dernière valeur connue avant le départ)."""
    before = [p for p in series if p["d"] < start]
    base = before[-1]["v"] if before else (series[0]["v"] if series else None)
    if not base:
        return [], None
    return [{"d": p["d"], "v": p["v"]} for p in series if p["d"] >= (before[-1]["d"] if before else start)], base


def build(state: dict, market: Market, errors: list[str] | None = None) -> dict:
    now = market.now
    prices = latest_prices(market)
    eq = store.read_equity()
    trades = store.read_trades()
    journal = store.dedupe_journal(store.read_jsonl(store.JOURNAL, last=300))
    runs = store.read_jsonl(store.RUNS, last=90)
    bt_path = Path(os.environ.get("SOREL_DATA_DIR", config.DATA_DIR)) / "backtest.json"
    backtest = json.loads(bt_path.read_text(encoding="utf-8")) if bt_path.exists() else {}

    strategies = []
    for cfg in config.STRATEGIES:
        sid = cfg["id"]
        capital = config.capital_of(sid)
        start = config.start_of(sid)
        st = state["strategies"].get(sid, {})
        book = Book(sid, st.get("book"), capital=capital)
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
            "division": cfg.get("division", "saison1"), "start": start,
            "benchmark": bool(cfg.get("benchmark")), "capital": capital,
            "equity": _r(equity), "pnl": _r(equity - capital),
            "pnl_pct": _r((equity / capital - 1) * 100),
            "cash": _r(book.cash), "invested": _r(invested), "exposure_pct": _r(invested / equity * 100 if equity else 0, 1),
            "realized": _r(book.realized), "unrealized": _r(unreal), "fees": _r(book.fees),
            "dividends": _r(book.dividends), "realized_net": _r(book.realized + book.dividends - book.fees),
            "orders": len(my_trades), "closed": closed,
            "win_rate_pct": _r(book.wins / closed * 100, 0) if closed else None,
            "positions": positions, "series": series,
            "pending": st.get("pending"),
            "last_decision": last_dec,
            "backtest": backtest.get("strategies", {}).get(sid),
            **series_metrics([s["v"] for s in series if s["d"] >= start], capital),
        }
        strategies.append(item)

    bench = next(s for s in strategies if s["benchmark"])
    divisions = []
    for did, dv in config.DIVISIONS.items():
        comps = [s for s in strategies if s["division"] == did and not s["benchmark"]]
        if not comps:
            continue
        for i, s in enumerate(sorted(comps, key=lambda x: -(x["pnl_pct"] or 0)), 1):
            s["rank"] = i
        ref_series, base = _rebased(bench["series"], dv["start"])
        last_bench = bench["equity"]
        bench_pct = _r((last_bench / base - 1) * 100) if base and last_bench else None
        for s in comps:
            s["vs_benchmark_pct"] = _r((s["pnl_pct"] or 0) - (bench_pct or 0))
        cap = sum(s["capital"] for s in comps)
        div = {"id": did, "name": dv["name"], "short": dv["short"], "start": dv["start"], "end": dv["end"],
               "pitch": dv["pitch"], "capital": cap, "ids": [s["id"] for s in comps],
               "benchmark": {"pnl_pct": bench_pct, "series": ref_series, "base": base},
               "holding": _holding("Sorel Capital — " + dv["short"], comps, cap, dv["start"]),
               "status": "à venir" if now.date().isoformat() < dv["start"] else (
                   "terminée" if now.date().isoformat() > dv["end"] else "en cours")}
        if did == config.GUARD["division"]:
            g = state.get("guards", {}).get(did, {})
            div["guard"] = {"enabled": bool(config.GUARD.get("enabled", True)), "note": config.GUARD.get("note"),
                            "active": bool(g.get("active")), "dd_pct": _r((g.get("dd") or 0) * 100),
                            "peak": _r(g.get("peak")), "since": g.get("since"),
                            "trigger_pct": config.GUARD["trigger"] * 100, "release_pct": config.GUARD["release"] * 100}
        divisions.append(div)
    bench["vs_benchmark_pct"] = 0.0
    holding = next(d["holding"] for d in divisions if d["id"] == "saison1")

    names = {c["id"]: c["name"] for c in config.STRATEGIES}
    recent_trades = []
    for t in reversed(trades[-400:]):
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
    eu_dates = {m["ticker"]: (market.bars[m["ticker"]].index[-1].strftime("%Y-%m-%d") if m["ticker"] in market.bars else None)
                for m in config.EU.values()}
    return {
        "generated_at": now.isoformat(timespec="seconds"),
        "version": "3.0",
        "backtest_period": (f"{backtest['period']['start'][:4]}-{backtest['period']['end'][:4]}"
                            if backtest.get("period") else None),
        "season": _season(now),
        "holding": holding,
        "divisions": divisions,
        "strategies": strategies,
        "italia": italy_block(state, market, strategies),
        "market": _market_tiles(market),
        "trades": recent_trades,
        "journal": jr[:200],
        "health": {
            "last_run": state.get("last_run"), "runs_total": state.get("runs", 0),
            "ok": not errors, "errors": errors or [],
            "data_source": market.source, "data_dates": data_dates,
            "missing": [s for s, d in data_dates.items() if d is None],
            "eu_dates": eu_dates,
            "recent_runs": last_runs[:30],
            "schedule": "Chaque soir entre 22 h 35 et 0 h 50 (heure de Rome), rattrapage à 6 h 40",
            "telegram": state.get("telegram"),
        },
        "settings": {"capital": config.CAPITAL, "fee_pct": config.FEE_RATE * 100, "slippage_pct": config.SLIPPAGE * 100,
                     "repo_url": os.environ.get("SOREL_REPO_URL", ""), "dashboard_url": os.environ.get("SOREL_DASHBOARD_URL", "")},
    }


TAX_LABEL = {"etf": "ETF : gains taxés à 26 %, pertes non compensables avec des gains d'ETF",
             "etf_gov": "ETF d'obligations d'État : 12,5 %",
             "etc": "ETC : 26 %, gains compensables avec les pertes",
             "etp": "ETP : 26 %, gains compensables avec les pertes"}


def italy_block(state: dict, market: Market, strategies: list[dict]) -> dict:
    """Version achetable en Italie : valeur en euros, impôts et timbre compris."""
    it = state.get("italia") or {}
    eq = store.read_it_equity()
    trades = store.read_it_trades()
    us = {s["id"]: s for s in strategies}
    names = {c["id"]: c["name"] for c in config.STRATEGIES}
    out_strats = []
    for cfg in config.STRATEGIES:
        sid = cfg["id"]
        b = (it.get("books") or {}).get(sid)
        if not b:
            continue
        capital = config.capital_of(sid)
        rows = eq[eq["strategy"] == sid].sort_values("date") if not eq.empty else pd.DataFrame()
        series = [{"d": r["date"], "v": _r(r["equity"]), "n": _r(r["net"])} for _, r in rows.iterrows()] if len(rows) else []
        last = rows.iloc[-1].to_dict() if len(rows) else {}
        book = Book(sid, b.get("book"), capital=capital)
        positions = []
        for t, p in book.positions.items():
            px = market.live_price(t)[0]
            value = p["qty"] * (px or p["avg_cost"])
            meta = config.eu_meta(t)
            positions.append({"symbol": t, "us": meta.get("us"), "name": meta.get("name", t), "venue": meta.get("venue"),
                              "tax": meta.get("tax"), "qty": _r(p["qty"], 6), "avg_cost": _r(p["avg_cost"], 4),
                              "price": _r(px, 4), "value": _r(value),
                              "pnl": _r((px - p["avg_cost"]) * p["qty"]) if px else None,
                              "pnl_pct": _r((px / p["avg_cost"] - 1) * 100) if px else None, "opened": p.get("opened")})
        positions.sort(key=lambda x: -(x["value"] or 0))
        equity = last.get("equity", capital)
        net = last.get("net", capital)
        out_strats.append({
            "id": sid, "name": cfg["name"], "division": cfg.get("division", "saison1"), "color": cfg["color"],
            "benchmark": bool(cfg.get("benchmark")), "capital": capital, "date": last.get("date"),
            "equity": _r(equity), "pnl_pct": _r((equity / capital - 1) * 100),
            "net": _r(net), "net_pct": _r((net / capital - 1) * 100),
            "us_pnl_pct": us.get(sid, {}).get("pnl_pct"),
            "taxes": _r(last.get("taxes", 0.0)), "carry": _r(last.get("carry", 0.0)),
            "bollo": _r(last.get("bollo", 0.0)), "bollo_due": _r(last.get("bollo_due", 0.0)),
            "latent_tax": _r(last.get("latent_tax", 0.0)), "positions": positions, "series": series,
            "pending": b.get("pending"),
        })
    holdings = {}
    for did, dv in config.DIVISIONS.items():
        comps = [s for s in out_strats if s["division"] == did and not s["benchmark"]]
        if not comps:
            continue
        cap = sum(s["capital"] for s in comps)
        eqv = sum(s["equity"] or 0 for s in comps)
        netv = sum(s["net"] or 0 for s in comps)
        dates = sorted({p["d"] for s in comps for p in s["series"]})
        by = {s["id"]: {p["d"]: p for p in s["series"]} for s in comps}
        lastv = {s["id"]: {"v": s["capital"], "n": s["capital"]} for s in comps}
        series = []
        for d in dates:
            for s in comps:
                if d in by[s["id"]]:
                    lastv[s["id"]] = by[s["id"]][d]
            series.append({"d": d, "v": _r(sum(x["v"] for x in lastv.values())), "n": _r(sum(x["n"] for x in lastv.values()))})
        holdings[did] = {"name": dv["short"], "start": max(config.ITALY["start"], dv["start"]), "capital": cap,
                         "equity": _r(eqv), "pnl_pct": _r((eqv / cap - 1) * 100), "net": _r(netv),
                         "net_pct": _r((netv / cap - 1) * 100),
                         "taxes": _r(sum(s["taxes"] or 0 for s in comps)), "carry": _r(sum(s["carry"] or 0 for s in comps)),
                         "bollo_due": _r(sum((s["bollo_due"] or 0) + (s["bollo"] or 0) for s in comps)),
                         "series": series}
    recent = []
    for t in reversed(trades[-300:]):
        recent.append({"date": t["date"], "strategy": t["strategy"], "strategy_name": names.get(t["strategy"], t["strategy"]),
                       "symbol": t["symbol"], "side": t["side"], "qty": _r(float(t["qty"] or 0), 6),
                       "price": _r(float(t["price"] or 0), 4), "notional": _r(float(t["notional"] or 0)),
                       "fee": _r(float(t["fee"] or 0)), "tax": _r(float(t.get("tax") or 0)),
                       "result": _r(float(t["realized"]) - float(t["fee"])) if t["side"] == "VENTE" else None,
                       "reason": t["reason"], "source": t["source"]})
    fx = market.live_price(config.FX)[0]
    return {
        "enabled": bool(it), "start": config.ITALY["start"], "created": it.get("created"),
        "strategies": out_strats, "holdings": holdings, "trades": recent, "eurusd": _r(fx, 4),
        "instruments": [{"us": us_sym, "us_name": config.ASSETS.get(us_sym, {}).get("short", us_sym), "ticker": m["ticker"],
                         "name": m["name"], "venue": m["venue"], "tax": m["tax"], "tax_label": TAX_LABEL[m["tax"]]}
                        for us_sym, m in config.EU.items()],
        "assumptions": {"fee_pct": config.ITALY["fee_rate"] * 100, "slippage_pct": config.ITALY["slippage"] * 100,
                        "tax_pct": config.ITALY["tax_rate"] * 100, "gov_pct": config.ITALY["gov_rate"] * 100,
                        "crypto_direct_pct": config.ITALY["crypto_direct_rate"] * 100,
                        "bollo_pct": config.ITALY["bollo"] * 100},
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
