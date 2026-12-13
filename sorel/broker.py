"""Courtier fictif : exécute les ordres à des prix de marché réels, avec frais et glissement de prix."""
from __future__ import annotations

from dataclasses import dataclass, asdict

from . import config


@dataclass
class Fill:
    date: str           # jour de l'exécution
    strategy: str
    symbol: str
    side: str           # ACHAT, VENTE ou DIVIDENDE
    qty: float
    price: float        # prix d'exécution (glissement compris)
    market_price: float # prix de marché de référence (ouverture ou prix en direct)
    notional: float
    fee: float
    realized: float     # gain/perte réalisé sur une vente (avant frais)
    reason: str
    source: str         # d'où vient le prix (ex. « ouverture du 14/12/2026, Yahoo Finance »)

    def row(self) -> dict:
        d = asdict(self)
        for k in ("qty",):
            d[k] = round(d[k], 8)
        for k in ("price", "market_price"):
            d[k] = round(d[k], 6)
        for k in ("notional", "fee", "realized"):
            d[k] = round(d[k], 4)
        return d


class Book:
    """Le portefeuille fictif d'une stratégie : liquidités, positions, résultats."""

    def __init__(self, sid: str, state: dict | None = None):
        s = state or {}
        self.sid = sid
        self.cash = float(s.get("cash", config.CAPITAL))
        self.positions: dict[str, dict] = {k: dict(v) for k, v in s.get("positions", {}).items()}
        self.realized = float(s.get("realized", 0.0))
        self.fees = float(s.get("fees", 0.0))
        self.dividends = float(s.get("dividends", 0.0))
        self.wins = int(s.get("wins", 0))
        self.losses = int(s.get("losses", 0))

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
            exec_px = px * (1 - config.SLIPPAGE)
            if tw <= 0:
                qty = pos["qty"]
            else:
                qty = min(pos["qty"], (cw - tw) * eq / px) if cw > tw else 0.0
            notional = qty * exec_px
            if qty <= 0 or (notional < config.MIN_ORDER_USD and tw > 0):
                continue
            fee = notional * config.FEE_RATE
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
            if amount >= config.MIN_ORDER_USD:
                wants[sym] = amount
        budget = self.cash / (1 + config.FEE_RATE)
        need = sum(wants.values())
        scale = min(1.0, budget / need) if need > 0 else 0.0
        for sym, amount in wants.items():
            notional = amount * scale
            if notional < config.MIN_ORDER_USD:
                continue
            px = prices[sym]
            exec_px = px * (1 + config.SLIPPAGE)
            qty = notional / exec_px
            fee = notional * config.FEE_RATE
            self.cash -= notional + fee
            self.fees += fee
            pos = self.positions.get(sym)
            if pos:
                total = pos["qty"] + qty
                pos["avg_cost"] = (pos["qty"] * pos["avg_cost"] + qty * exec_px) / total
                pos["qty"] = total
            else:
                self.positions[sym] = {"qty": qty, "avg_cost": exec_px, "opened": date}
            fills.append(Fill(date, self.sid, sym, "ACHAT", qty, exec_px, px, notional, fee, 0.0, reason,
                              sources.get(sym, "")))
        self.cash = round(self.cash, 10)
        return fills

    def credit_dividend(self, sym: str, per_share: float, date: str) -> Fill | None:
        pos = self.positions.get(sym)
        if not pos or per_share <= 0:
            return None
        amount = pos["qty"] * per_share
        self.cash += amount
        self.dividends += amount
        return Fill(date, self.sid, sym, "DIVIDENDE", pos["qty"], per_share, per_share, amount, 0.0, 0.0,
                    "Dividende versé par l'ETF", f"dividende du {date} (Yahoo Finance)")

    def to_dict(self) -> dict:
        return {"cash": self.cash, "positions": self.positions, "realized": self.realized, "fees": self.fees,
                "dividends": self.dividends, "wins": self.wins, "losses": self.losses}
