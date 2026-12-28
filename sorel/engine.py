"""Le moteur d'une exécution : ordres en attente, dividendes, décisions, impôt de timbre."""
from __future__ import annotations

import logging
from datetime import date, datetime, timedelta

import pandas as pd

from . import config, valuation
from .broker import Book, Fill
from .data import ROME, Market
from .strategies import RULES, DataMissing, Decision, fr, share, short

log = logging.getLogger("sorel.engine")
LOOKBACK = 60      # un dividende publié en retard par Yahoo est rattrapé pendant 60 jours


def new_state(now: datetime) -> dict:
    return {"version": 4, "season": dict(config.SEASON), "created": now.isoformat(timespec="seconds"), "runs": 0,
            "strategies": {s["id"]: new_strategy(s["id"]) for s in config.STRATEGIES}}


def new_strategy(sid: str) -> dict:
    return {"book": Book(sid).to_dict(), "targets": None, "pending": None, "div_seen": [],
            "bollo_until": valuation.day_before(config.SEASON["start"])}


class DayResult:
    def __init__(self):
        self.fills: list[Fill] = []
        self.journal: list[dict] = []

    def note(self, now: datetime, sid: str, kind: str, text: str):
        self.journal.append({"ts": now.isoformat(timespec="seconds"), "date": now.astimezone(ROME).strftime("%Y-%m-%d"),
                             "strategy": sid, "kind": kind, "text": text})


def eligible_day(created: datetime) -> str:
    """Premier matin possible : le jour même si la décision précède l'ouverture de 9 h (heure de Rome), sinon le lendemain."""
    t = created.astimezone(ROME)
    d = t.date() if t.hour < config.OPEN_HOUR else t.date() + timedelta(days=1)
    return max(d.isoformat(), config.SEASON["start"])


def _easter(year: int) -> date:
    a, b, c = year % 19, year // 100, year % 100
    h = (19 * a + b - b // 4 - (b - (b + 8) // 25 + 1) // 3 + 15) % 30
    k = (32 + 2 * (b % 4) + 2 * (c // 4) - h - c % 4) % 7
    m = (a + 11 * h + 22 * k) // 451
    return date(year, (h + k - 7 * m + 114) // 31, (h + k - 7 * m + 114) % 31 + 1)


def next_open(day: str) -> str:
    """Prochain jour d'ouverture de Xetra à partir de `day`, pour l'affichage. L'exécution, elle, suit les séances réelles."""
    d = date.fromisoformat(day)
    while True:
        e = _easter(d.year)
        closed = {(1, 1), (5, 1), (12, 24), (12, 25), (12, 26), (12, 31)}
        if d.weekday() < 5 and (d.month, d.day) not in closed and d not in (e - timedelta(days=2), e + timedelta(days=1)):
            return d.isoformat()
        d += timedelta(days=1)


def _settle(sid: str, st: dict, book: Book, market: Market, now: datetime, res: DayResult):
    """Exécute l'ordre en attente à la première ouverture de Xetra où tous les produits concernés ont coté."""
    pend = st.get("pending")
    if not pend:
        return
    need = set(pend["targets"]) | set(book.positions) | {"cash"}
    chosen, absent = None, set()
    for day in market.sessions(pend["eligible"]):
        opens = {a: market.open_price(a, day) for a in need}
        absent = {a for a, o in opens.items() if o is None}
        if not absent:
            chosen = (day, opens)
            break
    if chosen is None:
        age = (now.date() - datetime.fromisoformat(pend["created"]).date()).days
        if absent and age >= 5:
            res.note(now, sid, "alerte", f"Ordre en attente depuis {age} jours : prix absents pour "
                                         f"{', '.join(sorted(short(a) for a in absent))}.")
        return
    day, opens = chosen
    fills = book.rebalance(pend["targets"], {a: o[0] for a, o in opens.items()}, day, pend["reason"],
                           {a: o[1] for a, o in opens.items()})
    st["pending"] = None
    res.fills += fills
    orders = [f for f in fills if f.asset != "cash"]
    res.note(now, sid, "execution", describe(orders, day) if orders else
             "Aucun ordre à passer : l'argent attend sur le compte rémunéré." if not book.weights({a: o[0] for a, o in opens.items()}).keys() - {"cash"}
             else "Aucun ordre à passer : le portefeuille était déjà aligné.")


def _dividends(sid: str, st: dict, book: Book, market: Market, now: datetime, res: DayResult):
    horizon = max(config.SEASON["start"], (now.date() - timedelta(days=LOOKBACK)).isoformat())
    seen = set(st.get("div_seen", []))
    for a in sorted(set(book.positions) | set(book.qty_log)):
        if a in ("cash", "bitcoin"):
            continue
        df = market.bars.get(config.ASSETS[a]["ticker"])
        if df is None:
            continue
        for ts, row in df[(df["Dividends"] > 0) & (df.index >= pd.Timestamp(horizon)) & (df.index <= pd.Timestamp(config.SEASON["end"]))].iterrows():
            day = ts.strftime("%Y-%m-%d")
            key = f"{a}:{day}"
            if key in seen:
                continue
            qty, per = book.qty_before(a, day), float(row["Dividends"])
            if qty > 0 and config.ASSETS[a].get("dividend_ccy") == "USD":
                fx = market.fx_asof(day)
                if not fx:
                    continue                      # sans le cours euro-dollar, on attend la prochaine exécution
                per /= fx
            seen.add(key)
            f = book.dividend(a, per, qty, day, f"dividende du {_fr(day)} (Yahoo Finance), converti en euros")
            if f:
                res.fills.append(f)
                res.note(now, sid, "dividende", f"{short(a)} verse {fr(f.amount, 2)} €, dont {fr(f.tax, 2)} € d'impôt retenu.")
    st["div_seen"] = sorted(k for k in seen if k.rsplit(":", 1)[-1] >= horizon)


def closes(market: Market, day: str) -> dict[str, float]:
    return {a: p for a in config.ASSETS if (p := market.close_price(a, day))}


def run_day(state: dict, market: Market, decide_ai=None, ledger: list[dict] | None = None) -> DayResult:
    """Fait avancer la saison d'une exécution. `decide_ai` fournit la décision des gérants IA."""
    now, res = market.now, DayResult()
    done = market.sessions(config.SEASON["start"])
    over = now.astimezone(ROME).date().isoformat() > config.SEASON["end"]
    prices = closes(market, done[-1] if done else now.astimezone(ROME).date().isoformat())
    for cfg in config.STRATEGIES:
        sid = cfg["id"]
        st = state["strategies"].setdefault(sid, new_strategy(sid))
        book = Book(sid, st["book"])
        _settle(sid, st, book, market, now, res)
        _dividends(sid, st, book, market, now, res)
        st["book"] = book.to_dict()
        if over:                       # saison terminée : les portefeuilles restent en l'état, plus aucune décision
            st["pending"] = None
            continue
        try:
            if cfg["kind"] == "ai":
                dec = decide_ai(cfg, st, market, book.weights(prices), book.value(prices)) if decide_ai else None
            else:
                dec = RULES[cfg["kind"]](cfg, st, market)
        except DataMissing as e:
            res.note(now, sid, "alerte", f"Pas de décision ce soir : {e}. Portefeuille inchangé.")
            continue
        except Exception as e:         # une stratégie en panne ne bloque pas les autres
            if type(e).__name__ == "AIUnavailable":
                res.note(now, sid, "alerte", f"Gérant IA indisponible : {e}. Portefeuille inchangé, nouvel essai à la "
                                             "prochaine exécution.")
            else:
                log.exception("Décision impossible pour %s", sid)
                res.note(now, sid, "alerte", f"Décision impossible ({type(e).__name__}) : portefeuille inchangé.")
            continue
        if dec is None:
            continue
        res.note(now, sid, "decision", dec.reason)
        st["targets"] = dict(dec.targets)
        st["last_decision"] = market.last_date(config.ASSETS["sp500"]["signal"]) or now.strftime("%Y-%m-%d")
        if dec.execute:
            st["pending"] = {"targets": dict(dec.targets), "reason": dec.reason, "created": now.isoformat(timespec="seconds"),
                             "eligible": eligible_day(now)}
    _stamp_duty(state, market, res, now, ledger or [])
    state["season"] = dict(config.SEASON)
    state["version"], state["runs"] = 4, state.get("runs", 0) + 1
    state["last_run"] = now.isoformat(timespec="seconds")
    return res


def _quarter_ends(after: str, before: str) -> list[str]:
    a, b = date.fromisoformat(after), date.fromisoformat(before)
    ends = [date(y, m, d) for y in range(a.year, b.year + 1) for m, d in ((3, 31), (6, 30), (9, 30), (12, 31))]
    return [q.isoformat() for q in ends if a < q < b]


def _stamp_duty(state: dict, market: Market, res: DayResult, now: datetime, ledger: list[dict]):
    """Impôt de timbre : 0,2 % par an de la valeur des titres, prélevé à la fin de chaque trimestre écoulé."""
    start, end = config.SEASON["start"], date.fromisoformat(config.SEASON["end"])
    today = min(now.astimezone(ROME).date(), end + timedelta(days=1)).isoformat()
    rows = ledger + [f.row() for f in res.fills]
    for sid, st in state["strategies"].items():
        for q in _quarter_ends(st.get("bollo_until", start), today):
            done = [s for s in market.sessions(start) if s <= q]
            if not done:
                continue
            dates = [valuation.day_before(start)] + done + ([q] if done[-1] < q else [])
            due = valuation.replay([r for r in rows if r["strategy"] == sid], config.CAPITAL, dates, market.close_price, sid)[-1]["bollo_due"]
            st["bollo_until"] = q
            if due < 0.005:
                continue
            due = round(due, 2)
            book = Book(sid, st["book"])
            book.cash -= due
            st["book"] = book.to_dict()
            day = done[-1] if q >= config.SEASON["end"] else q        # après la dernière séance, plus aucune valeur ne le porterait
            f = Fill(day, sid, "timbre", "TIMBRE", 0.0, 0.0, 0.0, due, 0.0, 0.0, 0.0, 0.0, 0.0,
                     f"Impôt de timbre (0,2 % par an), trimestre clos le {_fr(q)}", "calculé sur la valeur quotidienne du portefeuille")
            res.fills.append(f)
            rows.append(f.row())


def _fr(day: str) -> str:
    y, m, d = day.split("-")
    return f"{d}/{m}/{y}"


def describe(fills: list[Fill], day: str) -> str:
    parts = []
    for f in fills:
        verb = "Achat" if f.side == "ACHAT" else "Vente"
        s = f"{verb} {short(f.asset)} : {fr(f.amount, 0)} € à {fr(f.price, 2)} €"
        if f.side == "VENTE":
            s += f" ({'gain' if f.realized >= 0 else 'perte'} de {fr(abs(f.realized), 2)} €"
            s += f", impôt {fr(f.tax, 2)} €)" if f.tax else ")"
        parts.append(s)
    return f"Le {_fr(day)} à 9 h. " + " · ".join(parts)


def orders_from(pending: dict, book: Book, prices: dict[str, float]) -> list[dict]:
    """Aperçu des ordres d'une décision en attente, aux dernières clôtures connues."""
    trial = Book(book.sid, book.to_dict())
    have = {a: p for a, p in prices.items()}
    if any(a not in have for a in set(pending["targets"]) | set(trial.positions) | {"cash"}):
        return []
    fills = trial.rebalance(pending["targets"], have, pending["eligible"], "", {a: "" for a in have})
    return [{"asset": f.asset, "side": f.side, "amount": round(f.amount, 2)} for f in fills if f.asset != "cash"]


__all__ = ["Decision", "share", "run_day", "new_state", "eligible_day", "next_open", "orders_from", "describe", "closes"]
