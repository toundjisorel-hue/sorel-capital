"""Version achetable en Italie : les mêmes décisions, exécutées sur les équivalents européens (UCITS, ETC, ETP),
en euros, à l'ouverture de Milan ou de Xetra qui suit la décision, avec la fiscalité italienne en « regime
amministrato » : impôt retenu à chaque vente, pertes reportables, impôt de timbre de 0,2 % par an."""
from __future__ import annotations

import logging
from datetime import date, datetime, timedelta

import pandas as pd

from . import config, store, valuation
from .broker import Book, Fill
from .data import ROME, Market

log = logging.getLogger("sorel.italia")


class ItalyResult:
    def __init__(self):
        self.fills: list[Fill] = []
        self.alerts: list[str] = []


def _fr(day: str) -> str:
    y, m, d = day.split("-")
    return f"{d}/{m}/{y}"


def _book(sid: str, b: dict) -> Book:
    return Book(sid, b.get("book"), capital=config.capital_of(sid), fee_rate=config.ITALY["fee_rate"],
                slippage=config.ITALY["slippage"], min_order=config.ITALY["min_order"])


def new_book_state(sid: str) -> dict:
    return {"book": _book(sid, {}).to_dict(), "pending": None, "div_seen": [],
            "tax": {"carry": [], "paid": 0.0}, "bollo_until": valuation.it_start(sid)}


def eligible_day(created_iso: str, start: str) -> str:
    """Première séance européenne possible : le jour même si la décision précède l'ouverture de 9 h (Rome)."""
    t = datetime.fromisoformat(created_iso).astimezone(ROME)
    d = t.date()
    if (t.hour, t.minute) >= (config.ITALY["open_hour"], 0):
        d += timedelta(days=1)
    return max(d.isoformat(), start)


def map_targets(targets: dict[str, float]) -> tuple[dict[str, float], list[str]]:
    out, missing = {}, []
    for sym, w in targets.items():
        t = config.eu_ticker(sym)
        if t is None:
            missing.append(sym)
            continue
        out[t] = round(out.get(t, 0.0) + w, 4)
    return out, missing


# ---------------------------------------------------------------- fiscalité
def _valid_carry(tax: dict, year: int) -> list:
    keep = [c for c in tax.get("carry", []) if c[0] >= year - config.ITALY["carry_years"] and c[1] > 1e-9]
    tax["carry"] = keep
    return keep


def tax_on_sale(tax: dict, cls: str, gain: float, year: int) -> tuple[float, float]:
    """Impôt retenu sur une vente et variation des pertes reportables (+ ajoutée, − utilisée)."""
    rate, gov = config.ITALY["tax_rate"], config.ITALY["gov_rate"]
    carry = _valid_carry(tax, year)
    if gain < 0:
        loss = -gain * (gov / rate if cls == "etf_gov" else 1.0)   # titres d'État : base réduite à 48,08 %
        carry.append([year, round(loss, 6)])
        return 0.0, loss
    if cls in ("etc", "etp"):                 # « redditi diversi » : compensables avec les pertes passées
        used = 0.0
        for c in carry:                       # les plus anciennes d'abord
            take = min(c[1], gain - used)
            c[1] -= take
            used += take
            if used >= gain - 1e-12:
                break
        _valid_carry(tax, year)
        t = (gain - used) * rate
        tax["paid"] = tax.get("paid", 0.0) + t
        return t, -used
    t = gain * (gov if cls == "etf_gov" else rate)   # ETF : « redditi di capitale », aucune compensation possible
    tax["paid"] = tax.get("paid", 0.0) + t
    return t, 0.0


def _fx_asof(market: Market, day: str) -> float | None:
    df = market.bars.get(config.FX)
    if df is None or df.empty:
        return None
    df = df[df.index <= pd.Timestamp(day)]
    return float(df["Close"].iloc[-1]) if len(df) else None


# ---------------------------------------------------------------- démarrage
def bootstrap(state: dict, now: datetime) -> dict:
    """Crée la version Italie. Les stratégies déjà investies reprennent leur première décision, exécutée à
    l'ouverture européenne du même jour avec les vrais prix (reconstitution, jamais de prix inventé)."""
    it = {"version": 1, "created": now.isoformat(timespec="seconds"), "books": {}}
    trades = store.read_trades()
    for cfg in config.STRATEGIES:
        sid = cfg["id"]
        b = new_book_state(sid)
        mine = [t for t in trades if t["strategy"] == sid and t["side"] in ("ACHAT", "VENTE")]
        if mine:
            first = min(t["date"] for t in mine)
            group = [t for t in mine if t["date"] == first]
            fees = sum(float(t["fee"]) for t in group)
            base = config.capital_of(sid) - fees
            w = {}
            for t in group:
                if t["side"] == "ACHAT":
                    w[t["symbol"]] = w.get(t["symbol"], 0.0) + float(t["notional"]) / base
            targets, _ = map_targets({s: min(1.0, round(v, 4)) for s, v in w.items()})
            b["pending"] = {"targets": targets, "created": f"{first}T00:00:00+00:00", "eligible": first,
                            "reason": f"Reprise de la décision exécutée le {_fr(first)} à Wall Street "
                                      f"(version Italie reconstituée avec les vrais prix européens)."}
        it["books"][sid] = b
    state["italia"] = it
    return it


# ---------------------------------------------------------------- exécution d'une journée
def run(state: dict, market: Market, decisions: list[dict], now: datetime | None = None) -> ItalyResult:
    now = now or market.now
    res = ItalyResult()
    it = state.get("italia") or bootstrap(state, now)
    by_sid = {d["sid"]: d for d in decisions}
    for cfg in config.STRATEGIES:
        sid = cfg["id"]
        start = valuation.it_start(sid)
        b = it["books"].setdefault(sid, new_book_state(sid))
        book = _book(sid, b)
        tax = b.setdefault("tax", {"carry": [], "paid": 0.0})

        # 1) ordre en attente : ouverture européenne de la première séance possible (avec des échanges ce jour-là)
        pend = b.get("pending")
        if pend:
            fill_prices, sources, dates, waiting = {}, {}, [], []
            for t in set(pend["targets"]) | set(book.positions):
                df = market.completed(t)
                if not df.empty:
                    df = df[df.index >= pd.Timestamp(pend["eligible"])]
                    if "Volume" in df:
                        df = df[df["Volume"].fillna(1) > 0]
                if df.empty:
                    waiting.append(t)
                    continue
                day = df.index[0]
                ds = day.strftime("%Y-%m-%d")
                fill_prices[t] = float(df["Open"].iloc[0])
                venue = config.eu_meta(t).get("venue", "")
                sources[t] = f"ouverture du {_fr(ds)} à {venue} (Yahoo Finance)"
                dates.append(ds)
            if waiting:
                age = (now.date() - datetime.fromisoformat(pend["created"]).date()).days
                if age >= 5:
                    res.alerts.append(f"Version Italie, {cfg['name']} : ordre en attente depuis {age} jours "
                                      f"(prix absents pour {', '.join(sorted(waiting))}).")
            else:
                year = int(max(dates)[:4])

                def hook(fill, year=year):
                    cls = config.eu_meta(fill.symbol).get("tax", "etf")
                    return tax_on_sale(tax, cls, fill.realized - fill.fee, year)

                fills = rebalance_taxed(book, pend["targets"], fill_prices, max(dates), pend["reason"], sources, hook)
                res.fills.extend(fills)
                b["pending"] = None

        # 2) dividendes des parts distribuantes (montant déclaré en dollars, converti au cours du jour)
        horizon = max(pd.Timestamp(start), pd.Timestamp(now.date()) - timedelta(days=60))
        seen = {k for k in b.get("div_seen", []) if k.rsplit(":", 1)[-1] >= (horizon - timedelta(days=30)).strftime("%Y-%m-%d")}
        for t in sorted(set(book.positions) | set(book.qty_log)):
            meta = config.eu_meta(t)
            df = market.bars.get(t)
            if df is None or "Dividends" not in df:
                continue
            for day, row in df[(df["Dividends"] > 0) & (df.index >= horizon)].iterrows():
                ds = day.strftime("%Y-%m-%d")
                key = f"{t}:{ds}"
                if key in seen:
                    continue
                qty = book.qty_before(t, ds)
                if qty <= 0:
                    seen.add(key)
                    continue
                per = float(row["Dividends"])
                if meta.get("dividend_ccy") == "USD":
                    fx = _fx_asof(market, ds)
                    if not fx:
                        continue          # sans le cours euro-dollar, on attend la prochaine exécution
                    per /= fx
                rate = config.ITALY["gov_rate"] if meta.get("tax") == "etf_gov" else config.ITALY["tax_rate"]
                gross = qty * per
                f = book.credit_dividend(t, per, ds, qty=qty, tax=gross * rate,
                                         reason=f"Dividende distribué, impôt de {rate * 100:.1f} % retenu".replace(".0 %", " %").replace(".", ","),
                                         source=f"dividende du {_fr(ds)} (Yahoo Finance), converti en euros")
                tax["paid"] = tax.get("paid", 0.0) + gross * rate
                seen.add(key)
                if f:
                    res.fills.append(f)
        b["div_seen"] = sorted(seen)

        # 3) décision du jour reprise de la stratégie américaine
        dec = by_sid.get(sid)
        if dec is not None:
            targets, missing = map_targets(dec["targets"])
            if missing:
                res.alerts.append(f"Version Italie, {cfg['name']} : pas d'équivalent européen pour {', '.join(missing)}.")
            if not targets and not book.positions:
                b["pending"] = None
            else:
                b["pending"] = {"targets": targets, "reason": dec["reason"], "created": dec["created"],
                                "eligible": eligible_day(dec["created"], start)}

        b["book"] = book.to_dict()

    # 4) impôt de timbre : prélevé à la fin de chaque trimestre écoulé
    settle_bollo(it, market, res, now)
    it["last_run"] = now.isoformat(timespec="seconds")
    return res


def rebalance_taxed(book: Book, targets, prices, day, reason, sources, hook) -> list[Fill]:
    """Rééquilibrage où l'impôt de chaque vente est retenu avant les achats (regime amministrato) :
    d'abord les ventes seules, puis les achats avec les liquidités nettes d'impôt."""
    current = book.weights(prices)
    sell_only = {t: min(targets.get(t, 0.0), current.get(t, 0.0)) for t in set(targets) | set(book.positions)}
    fills: list[Fill] = []
    for phase in (sell_only, targets):
        for f in book.rebalance(phase, prices, day, reason, sources):
            if f.side == "VENTE":
                f.tax, f.carry = hook(f)
                book.cash -= f.tax
            fills.append(f)
    return fills


def _quarter_ends(after: str, before: str) -> list[str]:
    out = []
    d = date.fromisoformat(after)
    end = date.fromisoformat(before)
    y = d.year
    while True:
        for m, dd in ((3, 31), (6, 30), (9, 30), (12, 31)):
            q = date(y, m, dd)
            if d < q < end:
                out.append(q.isoformat())
        y += 1
        if date(y, 1, 1) >= end:
            break
    return out


def settle_bollo(it: dict, market: Market, res: ItalyResult, now: datetime):
    today = now.astimezone(ROME).date().isoformat()
    ledger = store.read_it_trades() + [f.row() for f in res.fills]
    fn = valuation.it_price_fn(market)
    for cfg in config.STRATEGIES:
        sid = cfg["id"]
        b = it["books"][sid]
        start = valuation.it_start(sid)
        for q in _quarter_ends(b.get("bollo_until", start), today):
            sessions = [s for s in market.sessions(config.EU_CALENDAR, start) if s <= q]
            if not sessions:
                continue
            dates = [valuation._day_before(start)] + sessions + ([q] if sessions[-1] < q else [])
            rows = valuation.replay([r for r in ledger if r["strategy"] == sid], config.capital_of(sid), dates, fn,
                                    sid, italy=True)
            amount = round(rows[-1]["bollo_due"], 4) if rows else 0.0
            b["bollo_until"] = q
            if amount <= 0:
                continue
            book = _book(sid, b)
            book.cash -= amount
            b["book"] = book.to_dict()
            f = Fill(q, sid, "BOLLO", "BOLLO", 0.0, 0.0, 0.0, amount, 0.0, 0.0,
                     f"Impôt de timbre de 0,2 % par an sur le compte-titres, trimestre clos le {_fr(q)}",
                     "calcul Sorel Capital sur la valeur quotidienne du portefeuille")
            res.fills.append(f)
            ledger.append(f.row())
