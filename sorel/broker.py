"""Courtier fictif aux conditions de Trade Republic en Italie : 1 € par ordre, écart de prix, impôt retenu à la vente.
Les prix, eux, sont ceux du marché réel."""
from __future__ import annotations

from dataclasses import asdict, dataclass

from . import config, italia


@dataclass
class Fill:
    date: str            # jour de l'exécution
    strategy: str
    asset: str
    side: str            # ACHAT, VENTE, DIVIDENDE, TIMBRE
    qty: float
    price: float         # prix d'exécution, écart de prix compris
    market_price: float  # prix de marché de référence (ouverture de Xetra)
    amount: float        # montant échangé
    fee: float
    realized: float      # gain ou perte d'une vente, frais déduits, avant impôt
    tax: float
    carry: float         # variation des pertes reportables sur titres
    carry_btc: float     # variation des pertes reportables sur cryptos
    reason: str
    source: str          # d'où vient le prix

    def row(self) -> dict:
        d = asdict(self)
        meta = config.ASSETS.get(self.asset, {})
        d.update({"product": meta.get("product", ""), "isin": meta.get("isin") or ""})
        d["qty"] = round(self.qty, 8)
        for k in ("price", "market_price"):
            d[k] = round(d[k], 6)
        for k in ("amount", "fee", "realized", "tax", "carry", "carry_btc"):
            d[k] = round(d[k], 6)
        return d


class Book:
    """Le portefeuille fictif d'une stratégie. L'argent en attente est placé sur le compte rémunéré (« cash »)."""

    def __init__(self, sid: str, state: dict | None = None, capital: float | None = None):
        s = state or {}
        self.sid = sid
        self.capital = float(config.CAPITAL if capital is None else capital)
        self.cash = float(s.get("cash", self.capital))
        self.positions: dict[str, dict] = {k: dict(v) for k, v in s.get("positions", {}).items()}
        self.tax: dict = {**italia.new_tax_state(), **{k: ([list(e) for e in v] if isinstance(v, list) else v)
                                                    for k, v in s.get("tax", {}).items()}}
        self.fees = float(s.get("fees", 0.0))
        self.wins, self.losses = int(s.get("wins", 0)), int(s.get("losses", 0))
        # quantités détenues dans le temps : un dividende est versé sur les parts détenues la veille du détachement
        self.qty_log: dict[str, list] = {k: [list(e) for e in v] for k, v in s.get("qty_log", {}).items()}

    def to_dict(self) -> dict:
        return {"cash": self.cash, "positions": self.positions, "tax": self.tax, "fees": self.fees, "wins": self.wins,
                "losses": self.losses, "qty_log": self.qty_log}

    def value(self, prices: dict[str, float]) -> float:
        return self.cash + sum(p["qty"] * (prices.get(a) or p["avg"]) for a, p in self.positions.items())

    def weights(self, prices: dict[str, float]) -> dict[str, float]:
        eq = self.value(prices)
        return {a: p["qty"] * (prices.get(a) or p["avg"]) / eq for a, p in self.positions.items()} if eq > 0 else {}

    def qty_before(self, asset: str, day: str) -> float:
        q = 0.0
        for d, v in self.qty_log.get(asset, []):
            if d < day:
                q = v
        return q

    def _log(self, asset: str, day: str):
        q = self.positions.get(asset, {}).get("qty", 0.0)
        entries = self.qty_log.setdefault(asset, [])
        if entries and entries[-1][0] == day:
            entries[-1][1] = q
        else:
            entries.append([day, q])

    # ------------------------------------------------------------------ ordres
    def _sell(self, asset: str, qty: float, px: float, day: str, reason: str, source: str) -> Fill:
        pos, fee = self.positions[asset], config.fee(asset)
        exec_px = px * (1 - config.slip(asset))
        amount = qty * exec_px
        gain = (exec_px - pos["avg"]) * qty - fee
        t, c, cb = italia.on_sale(self.tax, config.ASSETS[asset]["tax"], gain, int(day[:4]))
        self.cash += amount - fee - t
        self.fees += fee
        if asset != "cash":
            self.wins += gain >= 0
            self.losses += gain < 0
        pos["qty"] -= qty
        if pos["qty"] <= 1e-9:
            del self.positions[asset]
        self._log(asset, day)
        return Fill(day, self.sid, asset, "VENTE", qty, exec_px, px, amount, fee, gain, t, c, cb, reason, source)

    def _buy(self, asset: str, amount: float, px: float, day: str, reason: str, source: str) -> Fill:
        fee, exec_px = config.fee(asset), px * (1 + config.slip(asset))
        qty = amount / exec_px
        self.cash -= amount + fee
        self.fees += fee
        pos = self.positions.get(asset)
        if pos:
            total = pos["qty"] + qty
            pos["avg"] = (pos["qty"] * pos["avg"] + amount) / total
            pos["qty"] = total
        else:
            self.positions[asset] = {"qty": qty, "avg": exec_px, "opened": day}
        self._log(asset, day)
        return Fill(day, self.sid, asset, "ACHAT", qty, exec_px, px, amount, fee, 0.0, 0.0, 0.0, 0.0, reason, source)

    def rebalance(self, targets: dict[str, float], prices: dict[str, float], day: str, reason: str,
                  sources: dict[str, str]) -> list[Fill]:
        """Amène le portefeuille vers les poids cibles (le reste va sur le compte rémunéré).
        Ventes d'abord, impôt retenu, puis achats avec l'argent disponible."""
        band, fills = config.REBALANCE_BAND, []
        want = {a: w for a, w in targets.items() if a != "cash" and w > 0}
        eq, cur = self.value(prices), self.weights(prices)
        for a in sorted(self.positions):
            if a == "cash":
                continue
            tw, cw = want.get(a, 0.0), cur[a]
            if tw > 0 and cw - tw < band:
                continue
            qty = self.positions[a]["qty"] if tw <= 0 else (cw - tw) * eq / prices[a]
            if tw > 0 and qty * prices[a] < config.MIN_ORDER:
                continue
            fills.append(self._sell(a, qty, prices[a], day, reason, sources[a]))
        eq, cur = self.value(prices), self.weights(prices)
        buys = {a: (w - cur.get(a, 0.0)) * eq for a, w in want.items()
                if w > cur.get(a, 0.0) and not (cur.get(a, 0.0) > 0 and w - cur.get(a, 0.0) < band)}
        buys = {a: x for a, x in buys.items() if x >= config.MIN_ORDER}
        need = sum(buys.values()) + sum(config.fee(a) for a in buys)
        if need > self.cash and "cash" in self.positions:          # on reprend l'argent en attente sur le compte
            pos, px = self.positions["cash"], prices["cash"]
            missing = min(need - self.cash, pos["qty"] * px)
            # l'impôt sur les intérêts est retenu au passage : on reprend un peu plus pour couvrir l'achat
            part = max(0.0, 1 - pos["avg"] / px) * config.TAX["cash"]
            qty = min(pos["qty"], missing / (px * (1 - part)))
            if pos["qty"] - qty < 1e-6 or (pos["qty"] - qty) * px < 1:
                qty = pos["qty"]
            fills.append(self._sell("cash", qty, px, day, reason, sources["cash"]))
        budget = max(0.0, self.cash - sum(config.fee(a) for a in buys))
        scale = min(1.0, budget / sum(buys.values())) if buys else 0.0
        for a in sorted(buys):
            x = buys[a] * scale
            if x >= config.MIN_ORDER:
                fills.append(self._buy(a, x, prices[a], day, reason, sources[a]))
        if self.cash > 1 and prices.get("cash"):                   # tout ce qui dort va sur le compte rémunéré
            fills.append(self._buy("cash", self.cash, prices["cash"], day, reason, sources["cash"]))
        self.cash = round(self.cash, 10)
        return fills

    def dividend(self, asset: str, per_share: float, qty: float, day: str, source: str) -> Fill | None:
        if qty <= 0 or per_share <= 0:
            return None
        amount = qty * per_share
        rate = config.TAX["gov" if config.ASSETS[asset]["tax"] == "gov" else "etf"]
        t = amount * rate
        self.tax["paid"] += t
        self.cash += amount - t
        pct = f"{rate * 100:.1f}".rstrip("0").rstrip(".").replace(".", ",")
        return Fill(day, self.sid, asset, "DIVIDENDE", qty, per_share, per_share, amount, 0.0, 0.0, t, 0.0, 0.0,
                    f"Dividende versé par l'ETF, impôt de {pct} % retenu", source)
