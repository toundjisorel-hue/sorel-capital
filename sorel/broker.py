"""Courtier fictif : exécute les ordres à des prix de marché réels, avec frais et glissement de prix."""
from __future__ import annotations

from dataclasses import dataclass, asdict

from . import config


@dataclass
class Fill:
    date: str           # jour de l'exécution
    strategy: str
    symbol: str
    side: str           # ACHAT, VENTE, DIVIDENDE (ou BOLLO pour la version Italie)
    qty: float
    price: float        # prix d'exécution (glissement compris)
    market_price: float # prix de marché de référence (ouverture ou prix en direct)
    notional: float
    fee: float
    realized: float     # gain/perte réalisé sur une vente (avant frais)
    reason: str
    source: str         # d'où vient le prix (ex. « ouverture du 14/12/2026, Yahoo Finance »)
    tax: float = 0.0    # impôt retenu (version Italie)
    carry: float = 0.0  # variation des pertes reportables (version Italie) : + perte ajoutée, − perte utilisée

    def row(self) -> dict:
        d = asdict(self)
        for k in ("qty",):
            d[k] = round(d[k], 8)
        for k in ("price", "market_price"):
            d[k] = round(d[k], 6)
        for k in ("notional", "fee", "realized", "tax", "carry"):
            d[k] = round(d[k], 4)
        return d


class Book:
    """Le portefeuille fictif d'une stratégie : liquidités, positions, résultats."""

    def __init__(self, sid: str, state: dict | None = None, capital: float | None = None,
                 fee_rate: float | None = None, slippage: float | None = None, min_order: float | None = None):
        s = state or {}
        self.sid = sid
        self.capital = float(capital if capital is not None else config.CAPITAL)
        self.cash = float(s.get("cash", self.capital))
        self.positions: dict[str, dict] = {k: dict(v) for k, v in s.get("positions", {}).items()}
        self.realized = float(s.get("realized", 0.0))
        self.fees = float(s.get("fees", 0.0))
        self.dividends = float(s.get("dividends", 0.0))
        self.wins = int(s.get("wins", 0))
        self.losses = int(s.get("losses", 0))
        self.fee_rate = config.FEE_RATE if fee_rate is None else fee_rate
        self.slippage = config.SLIPPAGE if slippage is None else slippage
        self.min_order = config.MIN_ORDER_USD if min_order is None else min_order
        # quantités détenues dans le temps : sert à verser chaque dividende sur les parts détenues la veille du détachement
        log = s.get("qty_log")
        if log is None:
            log = {sym: [[p.get("opened", "1970-01-01"), p["qty"]]] for sym, p in self.positions.items()}
        self.qty_log: dict[str, list] = {k: [list(e) for e in v] for k, v in log.items()}

    # ------------------------------------------------------------------ valorisation
    def market_value(self, prices: dict[str, float]) -> float:
        total = 0.0
        for sym, p in self.positions.items():
            px = prices.get(sym)
            total += p["qty"] * (px if px else p["avg_cost"])   # sans prix : valeur d'achat, jamais un prix inventé
        return total

    def equity(self, prices: dict[str, float]) -> float:
        return self.cash + self.market_value(prices)

    def unrealized(self, prices: dict[str, float]) -> float:
        return sum(p["qty"] * ((prices.get(s) or p["avg_cost"]) - p["avg_cost"]) for s, p in self.positions.items())

    def weights(self, prices: dict[str, float]) -> dict[str, float]:
        eq = self.equity(prices)
        if eq <= 0:
            return {}
        return {s: p["qty"] * (prices.get(s) or p["avg_cost"]) / eq for s, p in self.positions.items()}

    def qty_before(self, sym: str, day: str) -> float:
        """Parts détenues à la clôture de la veille de `day` (dividende : veille de la date de détachement)."""
        qty = 0.0
        for d, q in self.qty_log.get(sym, []):
            if d < day:
                qty = q
        return qty

    def _log_qty(self, sym: str, date: str):
        q = self.positions.get(sym, {}).get("qty", 0.0)
        entries = self.qty_log.setdefault(sym, [])
        if entries and entries[-1][0] == date:
            entries[-1][1] = q
        else:
            entries.append([date, q])

    # ------------------------------------------------------------------ exécution
    def rebalance(self, targets: dict[str, float], prices: dict[str, float], date: str,
                  reason: str, sources: dict[str, str]) -> list[Fill]:
        """Amène le portefeuille vers les poids cibles. Les lignes sans prix réel ne sont pas touchées."""
        tradable = {s for s in set(targets) | set(self.positions) if prices.get(s)}
        eq = self.equity(prices)
        current = self.weights(prices)
        fills: list[Fill] = []

        # 1) ventes d'abord (libère les liquidités)
        for sym in sorted(tradable):
            pos = self.positions.get(sym)
            if not pos:
                continue
            tw, cw = targets.get(sym, 0.0), current.get(sym, 0.0)
            if tw > 0 and abs(cw - tw) < config.REBALANCE_BAND:
                continue
            px = prices[sym]
            exec_px = px * (1 - self.slippage)
            if tw <= 0:
                qty = pos["qty"]
            else:
                qty = min(pos["qty"], (cw - tw) * eq / px) if cw > tw else 0.0
            notional = qty * exec_px
            if qty <= 0 or (notional < self.min_order and tw > 0):
                continue
            fee = notional * self.fee_rate
            gain = (exec_px - pos["avg_cost"]) * qty
            self.cash += notional - fee
            self.fees += fee
            self.realized += gain
            if gain - fee >= 0:
                self.wins += 1
            else:
                self.losses += 1
            pos["qty"] -= qty
            if pos["qty"] <= 1e-9 or tw <= 0:
                del self.positions[sym]
            self._log_qty(sym, date)
            fills.append(Fill(date, self.sid, sym, "VENTE", qty, exec_px, px, notional, fee, gain, reason,
                              sources.get(sym, "")))

        # 2) achats, réduits proportionnellement si les liquidités manquent
        eq = self.equity(prices)
        current = self.weights(prices)
        wants = {}
        for sym in sorted(tradable):
            tw, cw = targets.get(sym, 0.0), current.get(sym, 0.0)
            if tw <= cw or (cw > 0 and abs(cw - tw) < config.REBALANCE_BAND):
                continue
            amount = (tw - cw) * eq
            if amount >= self.min_order:
                wants[sym] = amount
        budget = max(0.0, self.cash) / (1 + self.fee_rate)
        need = sum(wants.values())
        scale = min(1.0, budget / need) if need > 0 else 0.0
        for sym, amount in wants.items():
            notional = amount * scale
            if notional < self.min_order:
                continue
            px = prices[sym]
            exec_px = px * (1 + self.slippage)
            qty = notional / exec_px
            fee = notional * self.fee_rate
            self.cash -= notional + fee
            self.fees += fee
            pos = self.positions.get(sym)
            if pos:
                total = pos["qty"] + qty
                pos["avg_cost"] = (pos["qty"] * pos["avg_cost"] + qty * exec_px) / total
                pos["qty"] = total
            else:
                self.positions[sym] = {"qty": qty, "avg_cost": exec_px, "opened": date}
            self._log_qty(sym, date)
            fills.append(Fill(date, self.sid, sym, "ACHAT", qty, exec_px, px, notional, fee, 0.0, reason,
                              sources.get(sym, "")))
        self.cash = round(self.cash, 10)
        return fills

    def credit_dividend(self, sym: str, per_share: float, date: str, qty: float | None = None, tax: float = 0.0,
                        reason: str = "Dividende versé par l'ETF", source: str | None = None) -> Fill | None:
        """Verse un dividende : `qty` = parts détenues la veille du détachement (par défaut, la position actuelle)."""
        if qty is None:
            pos = self.positions.get(sym)
            qty = pos["qty"] if pos else 0.0
        if qty <= 0 or per_share <= 0:
            return None
        amount = qty * per_share
        self.cash += amount - tax
        self.dividends += amount - tax
        return Fill(date, self.sid, sym, "DIVIDENDE", qty, per_share, per_share, amount, 0.0, 0.0, reason,
                    source or f"dividende du {date} (Yahoo Finance)", tax=tax)

    def to_dict(self) -> dict:
        return {"cash": self.cash, "positions": self.positions, "realized": self.realized, "fees": self.fees,
                "dividends": self.dividends, "wins": self.wins, "losses": self.losses, "qty_log": self.qty_log}
