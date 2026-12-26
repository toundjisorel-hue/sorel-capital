"""Point d'entrée : python -m sorel run | dashboard | historique"""
from __future__ import annotations

import argparse
import logging
import os
import sys
import time
from datetime import datetime

from . import config, dashboard, data, report, store, valuation
from .engine import new_state, run_day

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
        logging.getLogger(noisy).setLevel(logging.CRITICAL)


def _ai():
    try:
        from .ai_manager import decide
        return decide
    except Exception as e:      # le gérant IA est optionnel : son absence ne bloque pas la saison
        logging.getLogger("sorel").warning("Gérant IA indisponible (%s)", type(e).__name__)
        return None


def _market():
    return data.fetch(saved=store.load_json(store.REPAIRS, {}))


def _silence(state: dict, now: datetime) -> str | None:
    """Trou depuis le dernier passage. Signalé pendant 24 h, le temps qu'un message de jour parte : en réel, un silence retarde les ordres."""
    last = state.get("last_run")
    gap = (now - datetime.fromisoformat(last)).total_seconds() / 3600 if last else 0
    if gap > config.SILENCE_H:
        state["silence"] = {"since": last, "back": now.isoformat(timespec="seconds")}
    s = state.get("silence")
    if not s or (now - datetime.fromisoformat(s["back"])).total_seconds() >= 24 * 3600:
        return None
    a, z = (datetime.fromisoformat(s[k]).astimezone(data.ROME) for k in ("since", "back"))
    return (f"Le robot n'a pas tourné du {a:%d/%m} à {a.hour} h au {z:%d/%m} à {z.hour} h. Les comptes sont rattrapés aux vrais prix, "
            "mais une décision a pu partir en retard.")


def cmd_run(args) -> int:
    log, t0 = logging.getLogger("sorel"), time.time()
    market = _market()
    ts = market.now.isoformat(timespec="seconds")
    missing = [m["short"] for m in config.ASSETS.values() if m["ticker"] not in market.bars or m["signal"] not in market.bars]
    if config.CALENDAR not in market.bars or "SPY" not in market.bars:
        store.append_jsonl(store.RUNS, [{"ts": ts, "ok": False, "error": "Aucune donnée de marché", "duration_s": round(time.time() - t0, 1)}])
        log.error("Pas assez de données de marché : rien n'est exécuté.")
        return 1
    errors = [f"Cours Yahoo absents pour {', '.join(missing)} : ces produits ne sont pas échangés ce soir."] if missing else []
    state = store.load_json(store.STATE) or new_state(market.now)
    silent = _silence(state, market.now)
    if silent:
        errors.append(silent)
    res = run_day(state, market, decide_ai=_ai(), ledger=store.read_trades())
    store.append_trades(res.fills, ts)
    store.save_json(store.STATE, state)
    kept = store.load_json(store.REPAIRS, {}) or {}
    for t, days in data.repaired_rows(market, config.SEASON["start"]).items():
        kept.setdefault(t, {}).update(days)
    if kept:
        store.save_json(store.REPAIRS, kept)
    try:
        store.write_equity(valuation.build(market, store.read_trades(), store.read_equity()))
    except Exception as e:      # une valorisation en panne garde le registre précédent
        log.exception("Valorisation impossible")
        errors.append(f"Valorisation non mise à jour ({type(e).__name__}).")
    store.append_jsonl(store.JOURNAL, store.unseen(res.journal))
    errors += [j["text"] for j in res.journal if j["kind"] == "alerte"]
    orders = sum(f.asset != "cash" and f.side in ("ACHAT", "VENTE") for f in res.fills)
    store.append_jsonl(store.RUNS, [{"ts": ts, "ok": not errors, "orders": orders, "duration_s": round(time.time() - t0, 1), "errors": errors}])
    payload = dashboard.build(state, market, errors)
    for j in res.journal:
        log.info("[%s] %s : %s", j["kind"], j["strategy"], j["text"])
    # plusieurs exécutions par nuit sont prévues (horaires de secours) : « deliver » n'écrit que s'il y a du nouveau
    if args.no_telegram:
        state["telegram"] = {"ts": ts, "status": "désactivé pour cette exécution"}
    else:
        report.deliver(state, payload, res.journal, orders, market.now)
    store.save_json(store.STATE, state)
    payload["health"]["telegram"] = state.get("telegram")
    dashboard.write(payload)
    log.info("Exécution terminée en %.1f s : %d ordre(s)", time.time() - t0, orders)
    return 0


def cmd_dashboard(args) -> int:
    market = _market()
    dashboard.write(dashboard.build(store.load_json(store.STATE) or new_state(market.now), market))
    return 0


def cmd_history(args) -> int:
    from . import backtest
    backtest.main()
    return 0


def main(argv=None) -> int:
    setup_logging()
    ap = argparse.ArgumentParser(prog="sorel")
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run", help="exécution du soir")
    r.add_argument("--no-telegram", action="store_true")
    sub.add_parser("dashboard", help="reconstruit dashboard.json")
    sub.add_parser("historique", help="rejoue les règles depuis 2005 (banc d'essai)")
    args = ap.parse_args(argv)
    return {"run": cmd_run, "dashboard": cmd_dashboard, "historique": cmd_history}[args.cmd](args)


if __name__ == "__main__":
    sys.exit(main())
