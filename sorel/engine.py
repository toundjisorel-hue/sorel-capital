"""Le moteur d'une journée de championnat : dividendes, ordres en attente, décisions, valorisation."""
from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone

import pandas as pd

from . import config
from .broker import Book, Fill
from .data import NY, Market
from .strategies import RULES, Decision

log = logging.getLogger("sorel.engine")


def new_state(now: datetime) -> dict:
    return {
        "version": 2,
        "season": dict(config.SEASON),
        "created": now.isoformat(timespec="seconds"),
        "runs": 0,
        "strategies": {s["id"]: {"book": Book(s["id"]).to_dict(), "pending": None} for s in config.STRATEGIES},
    }


def _d(ts) -> str:
    return pd.Timestamp(ts).strftime("%Y-%m-%d")


def _fr(day: str) -> str:
    y, m, d = day.split("-")
    return f"{d}/{m}/{y}"


def latest_prices(market: Market) -> dict[str, float]:
    out = {}
    for sym in config.ASSETS:
        px, _ = market.live_price(sym)
        if px:
            out[sym] = px
    return out


class DayResult:
    def __init__(self):
        self.fills: list[Fill] = []
        self.journal: list[dict] = []
        self.equity_rows: list[dict] = []

    def note(self, now: datetime, sid: str, kind: str, text: str):
        self.journal.append({"ts": now.isoformat(timespec="seconds"), "date": now.strftime("%Y-%m-%d"),
                             "strategy": sid, "kind": kind, "text": text})


def valuation_date(now: datetime) -> str:
    """Jour de bourse que décrit une valorisation : la séance new-yorkaise du jour une fois ouverte, sinon la veille.

    Une exécution retardée en pleine nuit reste ainsi rattachée à la séance qu'elle évalue.
    """
    ny = now.astimezone(NY)
    if (ny.hour, ny.minute) < (9, 30):
        ny -= timedelta(days=1)
    return ny.strftime("%Y-%m-%d")


def _session_opened(now: datetime) -> str | None:
    """Date (New York) de la séance du jour si Wall Street a déjà ouvert (9 h 30, jour de semaine).

    Un ordre décidé après l'ouverture ne peut pas être exécuté au prix d'ouverture de cette même séance.
    """
    ny = now.astimezone(NY)
    if ny.weekday() < 5 and (ny.hour, ny.minute) >= (9, 30):
        return ny.strftime("%Y-%m-%d")
    return None


def run_day(state: dict, market: Market, decide_ai=None) -> DayResult:
    """Fait avancer le championnat d'une exécution. `decide_ai` fournit la décision du gérant IA."""
    now = market.now
    today = now.strftime("%Y-%m-%d")
    opened = _session_opened(now)
    vdate = valuation_date(now)
    start = config.SEASON["start"]
    started = today >= start
    res = DayResult()
    prices = latest_prices(market)

    for cfg in config.STRATEGIES:
        sid = cfg["id"]
        st = state["strategies"].setdefault(sid, {"book": Book(sid).to_dict(), "pending": None})
        book = Book(sid, st["book"])

        # 1) dividendes détachés depuis le dernier passage (positions détenues avant la date de détachement)
        last_div = st.get("last_div_check", start)
        for sym, pos in list(book.positions.items()):
            df = market.bars.get(sym)
            if df is None or "Dividends" not in df:
                continue
            divs = df[(df["Dividends"] > 0) & (df.index > pd.Timestamp(last_div))
                      & (df.index > pd.Timestamp(pos.get("opened", start)))]
            for day, row in divs.iterrows():
                f = book.credit_dividend(sym, float(row["Dividends"]), _d(day))
                if f:
                    res.fills.append(f)
                    res.note(now, sid, "dividende",
                             f"Dividende {sym} : {money(float(row['Dividends']), 4)} $ par part, {money(f.notional)} $ encaissés.")
        st["last_div_check"] = today

        # 2) ordre en attente : exécuté à l'ouverture de la première séance qui suit la décision
        pend = st.get("pending")
        if pend and started:
            fill_prices, sources, dates, waiting = {}, {}, [], []
            needed = set(pend["targets"]) | set(book.positions)
            for sym in needed:
                after = pd.Timestamp(max(pend["after"].get(sym, pend["created_bar"]),
                                         (pd.Timestamp(start) - timedelta(days=1)).strftime("%Y-%m-%d")))
                df = market.bars.get(sym)
                nxt = None if df is None else df[df.index > after]
                if nxt is None or nxt.empty:
                    waiting.append(sym)
                    continue
                day, row = nxt.index[0], nxt.iloc[0]
                fill_prices[sym] = float(row["Open"])
                sources[sym] = f"ouverture du {_fr(_d(day))} (Yahoo Finance)"
                dates.append(_d(day))
            if waiting:
                age = (now.date() - datetime.fromisoformat(pend["created"]).date()).days
                if age >= 5:
                    res.note(now, sid, "alerte", f"Ordre en attente depuis {age} jours, prix absents pour "
                                                 f"{', '.join(sorted(waiting))}.")
            else:
                fills = book.rebalance(pend["targets"], fill_prices, max(dates), pend["reason"], sources)
                res.fills.extend(fills)
                st["pending"] = None
                if fills:
                    res.note(now, sid, "execution", _describe(fills))
                else:
                    res.note(now, sid, "execution", "Aucun ordre nécessaire : le portefeuille était déjà aligné.")

        # 3) décision du jour (le portefeuille à jour est visible par la règle)
        st["book"] = book.to_dict()
        rule = RULES.get(cfg["kind"])
        decision: Decision | None = None
        try:
            if cfg["kind"] == "ai":
                decision = decide_ai(st, market, book.weights(prices)) if decide_ai else None
            elif rule:
                decision = rule(st, market, book.weights(prices))
        except Exception as e:  # une stratégie en panne ne bloque pas les autres
            if type(e).__name__ == "AIUnavailable":
                log.warning("Gérant IA indisponible : %s", e)
                res.note(now, sid, "alerte", f"Gérant IA indisponible : {e}. Portefeuille inchangé, "
                                             "nouvel essai à la prochaine exécution.")
            else:
                log.exception("Décision impossible pour %s", sid)
                res.note(now, sid, "alerte", f"Décision impossible ({type(e).__name__}) : portefeuille inchangé.")
        if decision is not None:
            res.note(now, sid, "decision", decision.reason)
            if not decision.targets and not book.positions:
                st["pending"] = None          # déjà 100 % liquidités : rien à exécuter
            elif decision.execution == "live" and started:
                live = {s: prices[s] for s in set(decision.targets) | set(book.positions) if s in prices}
                src = {s: f"prix en direct le {_fr(today)} à {now.strftime('%H:%M')} UTC (Yahoo Finance)" for s in live}
                fills = book.rebalance(decision.targets, live, today, decision.reason, src)
                res.fills.extend(fills)
                if fills:
                    res.note(now, sid, "execution", _describe(fills))
            else:
                after = {}
                for sym in set(decision.targets) | set(book.positions):
                    if config.ASSETS.get(sym, {}).get("market") == "crypto":
                        after[sym] = today           # crypto : ouverture de la prochaine journée UTC
                    else:
                        d = market.last_date(sym)
                        after[sym] = _d(d) if d is not None else today
                        if opened and opened > after[sym]:
                            after[sym] = opened      # décidé après l'ouverture : exécution à la séance suivante
                st["pending"] = {"targets": decision.targets, "reason": decision.reason, "after": after,
                                 "created": now.isoformat(timespec="seconds"),
                                 "created_bar": max(after.values()) if after else today}

        # 4) valorisation au prix du marché
        eq = book.equity(prices)
        res.equity_rows.append({
            "date": vdate, "strategy": sid, "equity": round(eq, 4), "cash": round(book.cash, 4),
            "invested": round(book.market_value(prices), 4), "realized": round(book.realized, 4),
            "unrealized": round(book.unrealized(prices), 4), "fees": round(book.fees, 4),
            "dividends": round(book.dividends, 4),
        })
        st["book"] = book.to_dict()

    state["runs"] = state.get("runs", 0) + 1
    state["last_run"] = now.isoformat(timespec="seconds")
    return res


def money(x: float, dec: int = 2) -> str:
    s = f"{x:,.{dec}f}"
    return s.replace(",", "\u202f").replace(".", ",")


def _describe(fills: list[Fill]) -> str:
    parts = []
    for f in fills:
        if f.side == "DIVIDENDE":
            continue
        verb = "Achat" if f.side == "ACHAT" else "Vente"
        extra = ""
        if f.side == "VENTE":
            net = f.realized - f.fee
            extra = f", résultat {'+' if net >= 0 else '−'}{money(abs(net))} $"
        qty = f"{f.qty:.6f}".rstrip("0").rstrip(".").replace(".", ",")
        parts.append(f"{verb} {qty} {f.symbol} à {money(f.price)} $ ({money(f.notional, 0)} $){extra}")
    return " · ".join(parts) if parts else "Aucun ordre."
