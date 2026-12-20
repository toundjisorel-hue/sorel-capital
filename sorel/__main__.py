"""Point d'entrée : python -m sorel run | backtest | dashboard"""
from __future__ import annotations

import argparse
import json
import logging
import os
import sys
import time
from datetime import datetime, timedelta, timezone

import pandas as pd

from . import config, dashboard, data, italia, report, store, valuation
from .engine import new_state, run_day, valuation_date

SECRET_ENV = ("TELEGRAM_BOT_TOKEN", "GROQ_API_KEY", "GEMINI_API_KEY", "OPENROUTER_API_KEY")


class Redact(logging.Filter):
    def filter(self, record):
        msg = record.getMessage()
        for k in SECRET_ENV:
            v = os.environ.get(k)
            if v and len(v) > 6 and v in msg:
                msg = msg.replace(v, "***")
        record.msg, record.args = msg, ()
        return True


def setup_logging():
    h = logging.StreamHandler(sys.stdout)
    h.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s : %(message)s"))
    h.addFilter(Redact())
    logging.basicConfig(level=logging.INFO, handlers=[h], force=True)
    for noisy in ("yfinance", "urllib3", "httpx", "peewee", "curl_cffi"):
        logging.getLogger(noisy).setLevel(logging.ERROR)


def _ai_decider():
    try:
        from .ai_manager import decide
        return decide
    except Exception as e:  # le gérant IA est optionnel : son absence ne bloque pas le championnat
        logging.getLogger("sorel").warning("Gérant IA indisponible (%s)", type(e).__name__)
        return None


def cmd_run(args) -> int:
    log = logging.getLogger("sorel")
    t0 = time.time()
    market = data.fetch()
    errors = []
    missing = [s for s in config.ASSETS if s not in market.bars]
    if missing:
        errors.append(f"Données Yahoo absentes pour {', '.join(missing)} : ces actifs ne sont pas tradés aujourd'hui.")
    if len(missing) == len(config.ASSETS):
        store.append_jsonl(store.RUNS, [{"ts": market.now.isoformat(timespec="seconds"), "ok": False,
                                         "error": "Aucune donnée de marché", "duration_s": round(time.time() - t0, 1)}])
        log.error("Aucune donnée de marché : rien n'est exécuté aujourd'hui.")
        return 1
    state = store.load_state() or new_state(market.now)
    res = run_day(state, market, decide_ai=_ai_decider())
    ts = market.now.isoformat(timespec="seconds")
    store.append_trades(res.fills, ts)
    try:
        it_res = italia.run(state, market, res.decisions)
        store.append_it_trades(it_res.fills, ts)
        errors += it_res.alerts
    except Exception as e:  # la version Italie ne doit jamais bloquer le championnat
        log.exception("Version Italie en panne")
        errors.append(f"Version Italie non mise à jour ({type(e).__name__}).")
    store.save_state(state)
    # registres de valorisation : chaque séance à sa clôture réelle, séances manquées rattrapées
    for label, build, read, name in (("championnat", valuation.build_us, (store.read_trades, store.read_equity), store.EQUITY),
                                     ("version Italie", valuation.build_it, (store.read_it_trades, store.read_it_equity),
                                      store.IT_EQUITY)):
        try:
            store.write_equity(build(market, read[0](), read[1]()), name)
        except Exception as e:  # une valorisation en panne garde le registre précédent, l'exécution continue
            log.exception("Valorisation impossible (%s)", label)
            errors.append(f"Valorisation {label} non mise à jour ({type(e).__name__}).")
    store.append_jsonl(store.JOURNAL, store.unseen_journal(res.journal))
    alerts = [j["text"] for j in res.journal if j["kind"] == "alerte"]
    errors += alerts
    store.append_jsonl(store.RUNS, [{"ts": ts, "ok": not errors, "orders": sum(f.side != "DIVIDENDE" for f in res.fills),
                                     "duration_s": round(time.time() - t0, 1), "errors": errors}])
    payload = dashboard.build(state, market, errors)
    for j in res.journal:
        log.info("[%s] %s : %s", j["kind"], j["strategy"], j["text"])
    vdate = valuation_date(market.now)
    if args.no_telegram:
        state["telegram"] = {"ts": ts, "status": "désactivé pour cette exécution"}
    elif res.fills or state.get("last_report") != vdate:
        # plusieurs exécutions par soir sont possibles (horaires de secours) : un seul rapport par jour de bourse
        if report.send(report.compose(payload)):
            state["last_report"] = vdate
        state["telegram"] = {"ts": ts, "status": report.last_status}
    # sinon, le rapport de cette séance est déjà parti : on garde le statut de cet envoi
    store.save_state(state)
    payload["health"]["telegram"] = state.get("telegram")
    dashboard.write(payload)
    log.info("Exécution terminée en %.1f s : %d ordre(s), capital %.2f $", time.time() - t0,
             sum(f.side != "DIVIDENDE" for f in res.fills), payload["holding"]["equity"])
    return 0


def cmd_dashboard(args) -> int:
    market = data.fetch()
    state = store.load_state() or new_state(market.now)
    dashboard.write(dashboard.build(state, market))
    return 0


def cmd_backtest(args) -> int:
    """Rejoue les règles systématiques sur l'historique, avec le même moteur et les mêmes frais."""
    import numpy as np
    from .data import Market
    from .engine import run_day as step

    log = logging.getLogger("sorel.backtest")
    full = data.fetch(start=args.history, europe=False)
    saved = dict(config.SEASON)
    saved_div = {k: dict(v) for k, v in config.DIVISIONS.items()}
    config.SEASON["start"] = args.start
    for d in config.DIVISIONS.values():
        d["start"] = args.start
    state = new_state(datetime.now(timezone.utc))
    days = pd.date_range(args.start, args.end or datetime.now(timezone.utc).date().isoformat(), freq="D")
    rows, orders = [], {}
    for day in days:
        now = datetime(day.year, day.month, day.day, 21, 35, tzinfo=timezone.utc)
        bars = {s: df[df.index <= day] for s, df in full.bars.items()}
        res = step(state, Market(bars=bars, now=now), decide_ai=None)
        rows += res.equity_rows
        for f in res.fills:
            if f.side != "DIVIDENDE":
                orders[f.strategy] = orders.get(f.strategy, 0) + 1
    config.SEASON.update(saved)
    for k, v in saved_div.items():
        config.DIVISIONS[k].update(v)
    eq = pd.DataFrame(rows)
    out = {"period": {"start": args.start, "end": str(days[-1].date())},
           "generated": datetime.now(timezone.utc).isoformat(timespec="seconds"),
           "method": "Même moteur que la saison : décision à la clôture, exécution à l'ouverture suivante, "
                     f"frais {config.FEE_RATE * 100:.2f} %, glissement {config.SLIPPAGE * 100:.2f} %, dividendes inclus.",
           "strategies": {}}
    for sid, g in eq.groupby("strategy"):
        if config.strategy(sid)["kind"] == "ai":
            continue
        capital = config.capital_of(sid)
        v = g.set_index(pd.to_datetime(g["date"]))["equity"].astype(float)
        v = v[v.index >= pd.Timestamp(args.start)]
        years = (v.index[-1] - v.index[0]).days / 365.25
        rets = v.pct_change().dropna()
        cagr = (v.iloc[-1] / capital) ** (1 / years) - 1
        dd = (v / v.cummax() - 1).min()
        yearly = v.resample("YE").last().pct_change()
        yearly.iloc[0] = v.resample("YE").last().iloc[0] / capital - 1
        two_m = (v.shift(-61) / v - 1).dropna()
        out["strategies"][sid] = {
            "cagr_pct": round(cagr * 100, 1), "max_dd_pct": round(dd * 100, 1),
            "vol_pct": round(rets.std() * np.sqrt(365) * 100, 1),
            "sharpe": round(rets.mean() / rets.std() * np.sqrt(365), 2) if rets.std() > 0 else None,
            "x": round(v.iloc[-1] / capital, 2), "orders_per_year": round(orders.get(sid, 0) / years, 1),
            "worst_year_pct": round(yearly.min() * 100, 1), "best_year_pct": round(yearly.max() * 100, 1),
            "two_months": {"p10_pct": round(two_m.quantile(0.10) * 100, 1), "median_pct": round(two_m.median() * 100, 1),
                           "p90_pct": round(two_m.quantile(0.90) * 100, 1),
                           "positive_share_pct": round((two_m > 0).mean() * 100, 0)},
        }
        log.info("%s : %s", sid, out["strategies"][sid])
    p = store._dir() / "backtest.json"
    p.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    log.info("Backtest écrit dans %s", p)
    return 0


def main(argv=None) -> int:
    setup_logging()
    ap = argparse.ArgumentParser(prog="sorel")
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run", help="exécution quotidienne")
    r.add_argument("--no-telegram", action="store_true")
    sub.add_parser("dashboard", help="reconstruit dashboard.json")
    b = sub.add_parser("backtest", help="rejoue les stratégies sur l'historique")
    b.add_argument("--start", default="2019-01-02")
    b.add_argument("--end", default=None)
    b.add_argument("--history", default="2017-06-01")
    args = ap.parse_args(argv)
    return {"run": cmd_run, "dashboard": cmd_dashboard, "backtest": cmd_backtest}[args.cmd](args)


if __name__ == "__main__":
    sys.exit(main())
