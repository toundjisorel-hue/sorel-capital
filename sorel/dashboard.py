"""Construit les données du dashboard (aucun calcul de résultat côté navigateur) et la page autonome site/index.html."""
from __future__ import annotations

import json
import logging
import math
import os
from datetime import date
from pathlib import Path

import numpy as np

from . import config, luck, signals, store, verdict
from .broker import Book
from .data import ROME, Market
from .engine import closes, next_open, orders_from
from .valuation import day_before

logger = logging.getLogger("sorel")


def _r(x, n=2):
    if x is None or (isinstance(x, float) and (math.isnan(x) or math.isinf(x))):
        return None
    return round(float(x), n)


def _dd(values: list[float], capital: float) -> tuple[float, float]:
    v = np.array([capital] + values, dtype=float)
    d = v / np.maximum.accumulate(v) - 1
    return round(float(d.min()) * 100, 2), round(float(d[-1]) * 100, 2)


def _season(market: Market) -> dict:
    s, e = date.fromisoformat(config.SEASON["start"]), date.fromisoformat(config.SEASON["end"])
    today = market.now.astimezone(ROME).date()
    total = (e - s).days + 1
    day = max(0, min(total, (today - s).days + 1))
    return {**config.SEASON, "day": day, "days_total": total, "progress_pct": round(day / total * 100, 1),
            "status": "à venir" if today < s else "terminée" if today > e else "en cours",
            "sessions": len(market.sessions(config.SEASON["start"]))}


def _assets(market: Market, day: str, history: dict) -> list[dict]:
    cash12 = signals.cash_12m(market)
    start = next(iter(market.sessions(config.SEASON["start"])), None)
    out = []
    for a, m in config.ASSETS.items():
        if a == "cash":
            continue
        df = market.completed(m["ticker"])
        bar, price = market.last_bar(m["signal"]), market.close_price(a, day)
        year = None if df.empty else df.iloc[-1].get("r252")
        item = {"id": a, "short": m["short"], "long": m["long"], "group": m["group"], "product": m["product"], "isin": m["isin"],
                "tax": m["tax"], "tax_label": config.TAX_LABEL[m["tax"]], "price": _r(price, 4), "fee": config.FEE,
                "slip_pct": round(config.slip(a) * 100, 2), "date": None if df.empty else df.index[-1].strftime("%Y-%m-%d"),
                "year_eur_pct": _r(float(year) * 100, 1) if signals.ok(year) else None,
                "history": history.get("assets", {}).get(a), **verdict.asset_lights(bar, cash12)}
        opened = market.open_price(a, start) if start else None
        if opened and price:                       # 1 000 € placés le premier matin de la saison
            buy = opened[0] * (1 + config.slip(a))
            qty = (1000 - config.FEE) / buy
            gross = qty * price
            gain = qty * price * (1 - config.slip(a)) - config.FEE - (1000 - config.FEE)
            item["season_pct"] = _r((price / opened[0] - 1) * 100)
            item["season_1000"] = _r(gross if gain <= 0 else gross - gain * config.TAX[m["tax"]])
        if not df.empty:
            s = df["Close"].iloc[-126:]
            item["spark"] = [_r(x, 3) for x in s.iloc[::3].tolist()]
        out.append(item)
    order = {"Fort": 0, "Correct": 1, "Fragile": 2, "Faible": 3, "—": 4}
    return sorted(out, key=lambda x: (order[x["label"]], -(x["lights"][1]["value"] or -999)))


def _attacks() -> list[dict]:
    """Carnet des attaques : les failles cherchées exprès, les plus récentes et les plus graves d'abord. Un carnet illisible n'arrête jamais le robot."""
    try:
        items = json.loads(config.ATTACKS.read_text(encoding="utf-8"))
        return sorted(items, key=lambda a: (a["date"], {"haute": 2, "moyenne": 1}.get(a["level"], 0), a["id"]), reverse=True)
    except (OSError, ValueError, KeyError, TypeError):
        return []


def _luck(cfg: dict, s: dict, market: Market, trades: list[dict], day: str) -> dict | None:
    """Test de chance des gérants IA. Un calcul en panne n'arrête jamais le robot : la case reste vide."""
    if cfg["kind"] != "ai":
        return None
    try:
        return luck.test(market, trades, {p["d"]: p["v"] for p in s["series"]}, cfg["id"], config.AI[cfg["profile"]]["universe"], day)
    except Exception as e:
        logger.warning("Test de chance impossible pour %s (%s)", cfg["id"], type(e).__name__)
        return None


def build(state: dict, market: Market, errors: list[str] | None = None) -> dict:
    now, season = market.now, _season(market)
    sessions = market.sessions(config.SEASON["start"])
    day = sessions[-1] if sessions else (market.last_date(config.CALENDAR) or config.SEASON["start"])
    prices = closes(market, day)
    eq, trades = store.read_equity(), store.read_trades()
    journal = store.read_jsonl(store.JOURNAL, last=4000)
    history = store.load_json(store.HISTORY, {}) or {}
    over = season["status"] == "terminée"

    strategies = []
    for cfg in config.STRATEGIES:
        sid = cfg["id"]
        st = state["strategies"].get(sid, {})
        book = Book(sid, st.get("book"))
        rows = eq[eq["strategy"] == sid].sort_values("date").to_dict("records") if not eq.empty else []
        last = rows[-1] if rows else {}
        cap = config.CAPITAL
        equity, net = float(last.get("equity", cap)), float(last.get("net", cap))
        positions = []
        for a, p in book.positions.items():
            if a == "cash":
                continue
            m, px = config.ASSETS[a], prices.get(a)
            value = p["qty"] * (px or p["avg"])
            positions.append({"asset": a, "short": m["short"], "product": m["product"], "isin": m["isin"], "qty": _r(p["qty"], 6),
                              "avg": _r(p["avg"], 4), "price": _r(px, 4), "value": _r(value), "weight_pct": _r(value / equity * 100, 1),
                              "pnl": _r((px - p["avg"]) * p["qty"]) if px else None, "pnl_pct": _r((px / p["avg"] - 1) * 100) if px else None,
                              "opened": p.get("opened")})
        positions.sort(key=lambda x: -(x["value"] or 0))
        waiting = max(0.0, float(last.get("waiting", cap)))      # quelques centimes de timbre peuvent dépasser le solde
        dd, cur = _dd([float(r["equity"]) for r in rows if str(r["date"]) >= config.SEASON["start"]], cap)
        targets = st.get("targets")
        pend = st.get("pending")
        item = {
            "id": sid, "name": cfg["name"], "mono": cfg["mono"], "color": cfg["color"], "kind": cfg["kind"], "risk": cfg["risk"],
            "pitch": cfg["pitch"], "flagship": bool(cfg.get("flagship")), "benchmark": bool(cfg.get("benchmark")), "capital": cap,
            "equity": _r(equity), "net": _r(net), "pnl": _r(equity - cap), "pnl_pct": _r((equity / cap - 1) * 100), "net_pct": _r((net / cap - 1) * 100),
            "waiting": _r(waiting), "invested_pct": _r((equity - waiting) / equity * 100 if equity else 0, 1),
            **{k: _r(float(last.get(k, 0) or 0)) for k in ("fees", "taxes", "latent_tax", "dividends", "interest", "realized", "unrealized", "carry", "carry_btc")},
            "bollo": _r(float(last.get("bollo", 0) or 0) + float(last.get("bollo_due", 0) or 0)), "orders": int(last.get("orders", 0) or 0),
            "max_dd_pct": dd, "cur_dd_pct": cur, "positions": positions,
            "series": [{"d": str(r["date"]), "v": _r(r["equity"]), "n": _r(r["net"])} for r in rows],
            "model": None if targets is None else [{"asset": a, "w": w} for a, w in targets.items()] +
                     ([{"asset": "cash", "w": _r(1 - sum(targets.values()), 4)}] if sum(targets.values()) < 0.995 else []),
            "pending": {"eligible": next_open(pend["eligible"]), "orders": orders_from(pend, book, prices)} if pend else None,
            "last_decision": next((j for j in reversed(journal) if j["strategy"] == sid and j["kind"] == "decision"), None),
            "watch": [p["trend"] for p in cfg.get("parts", []) if "trend" in p], "history": history.get("strategies", {}).get(sid),
            "ai": st.get("ai_last"),
        }
        strategies.append(item)

    bench = next(s for s in strategies if s["benchmark"])
    for cfg, s in zip(config.STRATEGIES, strategies):
        s["luck"] = _luck(cfg, s, market, trades, day)
        s["vs_bench"] = _r(s["pnl_pct"] - bench["pnl_pct"])
        s["verdict"] = verdict.strategy_verdict(cfg, s, bench["pnl_pct"], history, len(sessions), over)
    ranked = sorted((s for s in strategies if not s["benchmark"]), key=lambda s: -s["net_pct"])     # à égalité : ordre des réglages
    for i, s in enumerate(ranked, 1):
        s["rank"] = i

    names = {c["id"]: c["name"] for c in config.STRATEGIES}
    log = [{"date": t["date"], "strategy": t["strategy"], "strategy_name": names.get(t["strategy"], t["strategy"]), "asset": t["asset"],
            "short": config.ASSETS.get(t["asset"], {}).get("short", "Timbre"), "product": t["product"], "isin": t["isin"], "side": t["side"],
            "qty": _r(float(t["qty"]), 6), "price": _r(float(t["price"]), 4), "amount": _r(float(t["amount"])), "fee": _r(float(t["fee"])),
            "tax": _r(float(t["tax"])), "result": _r(float(t["realized"])) if t["side"] == "VENTE" else None, "source": t["source"]}
           for t in reversed(trades) if t["asset"] != "cash"][:400]
    trends = {}
    for k in config.TRENDS:
        t = signals.trend(market, k)
        if t:
            trends[k] = {"short": config.ASSETS[k]["short"], "on": t["on"], "gap_pct": _r(t["gap"] * 100, 1), "distance_pct": _r(t["distance"] * 100, 1),
                         "since": t["since"], "date": t["date"], "band_pct": t["band"] * 100}
    runs = store.read_jsonl(store.RUNS, last=60)
    products = {a: market.last_date(m["ticker"]) for a, m in config.ASSETS.items()}
    return {
        "generated_at": now.isoformat(timespec="seconds"), "version": "4.0", "as_of": day, "season": season, "flagship": config.FLAGSHIP,
        "strategies": strategies, "assets": _assets(market, day, history), "trends": trends, "trades": log, "attacks": _attacks(),
        "journal": [{**j, "strategy_name": names.get(j["strategy"], j["strategy"])} for j in reversed(journal)][:200],
        "labels": {a: {"short": m["short"], "product": m["product"], "isin": m["isin"], "slip_pct": round(config.slip(a) * 100, 2),
                       "fee": config.fee(a)} for a, m in config.ASSETS.items()},
        "past": {"from": history.get("from"), "to": history.get("to"), "retired": [
            {**r, **{k: history.get("retired", {}).get(r["name"], {}).get(k) for k in ("net_cagr", "max_dd", "orders_per_year")}} for r in config.RETIRED]},
        "health": {"last_run": state.get("last_run"), "runs_total": state.get("runs", 0), "ok": not errors, "errors": errors or [],
                   "source": market.source, "products": products, "missing": [config.ASSETS[a]["short"] for a, d in products.items() if d is None],
                   "repaired": sorted({d for v in market.repaired.values() for d in v if d >= day_before(config.SEASON["start"])}),
                   "runs": list(reversed(runs))[:20], "schedule": "Chaque nuit, en général entre 1 h et 5 h, puis un rattrapage vers midi",
                   "telegram": state.get("telegram")},
        "settings": {"capital": config.CAPITAL, "fee": config.FEE, "slip_etf": config.SLIPPAGE["etf"] * 100, "slip_btc": config.SLIPPAGE["btc"] * 100,
                     "band_pct": config.REBALANCE_BAND * 100, "tax_etf": config.TAX["etf"] * 100, "tax_btc": config.TAX["btc"] * 100,
                     "repo_url": os.environ.get("SOREL_REPO_URL", ""), "dashboard_url": os.environ.get("SOREL_DASHBOARD_URL", "")},
    }


def write(payload: dict):
    out = Path(os.environ.get("SOREL_SITE_DATA", config.SITE_DATA))
    out.mkdir(parents=True, exist_ok=True)
    data = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
    (out / "dashboard.json").write_text(data, encoding="utf-8")
    build_page(out.parent, data)


def build_page(site: Path, data: str) -> bool:
    """Assemble une page unique : styles, script et données intégrés. Elle s'affiche entière même quand le réseau du
    téléphone perd des fichiers en route ; seule la bibliothèque de graphiques reste à part, avec un tableau de secours."""
    tpl = site / "index.template.html"
    if not tpl.exists():
        return False
    css = (site / "styles.css").read_text(encoding="utf-8")
    js = (site / "app.js").read_text(encoding="utf-8").replace("</script", "<\\/script")
    safe = data.replace("<", "\\u003c")          # aucun « < » dans le bloc de données : impossible d'en sortir
    page = (tpl.read_text(encoding="utf-8")
            .replace("<!--SOREL:CSS-->", "<style>\n" + css + "\n</style>", 1)
            .replace("<!--SOREL:APP-->", "<script>\n" + js + "\n</script>", 1)
            .replace("<!--SOREL:DATA-->", safe, 1))
    tmp = site / "index.html.tmp"
    tmp.write_text(page, encoding="utf-8")
    os.replace(tmp, site / "index.html")
    return True
