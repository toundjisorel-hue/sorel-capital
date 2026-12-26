"""Fiscalité italienne en « regime amministrato » : l'intermédiaire retient l'impôt à chaque vente.

- ETF : gains taxés à 26 % sans aucune compensation ; une perte est reportable 4 ans, mais jamais contre un gain d'ETF.
- ETC (or) : gains à 26 %, compensables avec les pertes reportées.
- ETF d'obligations d'État : 12,5 % ; leurs pertes comptent pour 48,08 % de leur montant.
- Bitcoin en direct : 33 %, pertes compensables seulement avec des gains en cryptos.
- Intérêts du compte : 26 %."""
from __future__ import annotations

from . import config


def new_tax_state() -> dict:
    return {"carry": [], "carry_btc": [], "paid": 0.0}


def _alive(pool: list, year: int) -> list:
    return [c for c in pool if c[0] >= year - config.TAX["carry_years"] and c[1] > 1e-9]


def _use(pool: list, gain: float) -> float:
    """Consomme les pertes les plus anciennes d'abord ; renvoie le montant compensé."""
    used = 0.0
    for c in pool:
        take = min(c[1], gain - used)
        c[1] -= take
        used += take
        if used >= gain - 1e-12:
            break
    return used


def on_sale(state: dict, cls: str, gain: float, year: int) -> tuple[float, float, float]:
    """Impôt retenu sur une vente, et variation des pertes reportables (titres, cryptos) : + ajoutée, − utilisée."""
    T = config.TAX
    state["carry"], state["carry_btc"] = _alive(state.get("carry", []), year), _alive(state.get("carry_btc", []), year)
    if gain < 0:
        if cls == "cash":
            return 0.0, 0.0, 0.0
        if cls == "btc":
            state["carry_btc"].append([year, -gain])
            return 0.0, 0.0, -gain
        loss = -gain * (T["gov"] / T["etf"] if cls == "gov" else 1.0)
        state["carry"].append([year, loss])
        return 0.0, loss, 0.0
    d = db = 0.0
    base = gain
    if cls == "etc":
        d = -_use(state["carry"], gain)
        base = gain + d
    elif cls == "btc":
        db = -_use(state["carry_btc"], gain)
        base = gain + db
    t = max(0.0, base) * T[cls]
    state["paid"] = state.get("paid", 0.0) + t
    state["carry"], state["carry_btc"] = _alive(state["carry"], year), _alive(state["carry_btc"], year)
    return t, d, db


def latent(lots: list[tuple[str, float]], carry: float, carry_btc: float) -> float:
    """Impôt dû si tout était vendu maintenant. `lots` : (classe fiscale, plus-value latente)."""
    T = config.TAX
    pool, bpool, total, etc = max(0.0, carry), max(0.0, carry_btc), 0.0, []
    for cls, gain in lots:
        if gain < 0:
            if cls == "btc":
                bpool += -gain
            elif cls != "cash":
                pool += -gain * (T["gov"] / T["etf"] if cls == "gov" else 1.0)
        elif cls == "etc":
            etc.append(gain)
        elif cls != "btc":
            total += gain * T[cls]
    for gain in etc:
        use = min(gain, pool)
        pool -= use
        total += (gain - use) * T["etc"]
    gains = sum(g for c, g in lots if c == "btc" and g > 0)
    total += max(0.0, gains - bpool) * T["btc"]
    return total
