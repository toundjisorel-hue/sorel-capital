"""Règles de décision. Chaque règle ne voit que des séances terminées (aucun regard vers le futur)."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date

from . import config, signals
from .data import Market


class DataMissing(RuntimeError):
    pass


@dataclass
class Decision:
    targets: dict[str, float]     # poids visés, hors argent en attente ; le reste va sur le compte rémunéré
    reason: str                   # explication lisible, affichée dans le journal et sur Telegram
    execute: bool = True          # False : simple contrôle, rien à changer
    details: dict = field(default_factory=dict)


def fr(x: float, d: int = 0) -> str:
    return f"{x:,.{d}f}".replace(",", " ").replace(".", ",")


def pct(x: float, d: int = 1) -> str:
    return f"{'+' if x > 0 else '−' if x < 0 else ''}{fr(abs(x) * 100, d)} %"


def share(w: float) -> str:
    s = f"{w * 100:.1f}".rstrip("0").rstrip(".").replace(".", ",")
    return f"{s} %"


def short(asset: str) -> str:
    return config.ASSETS[asset]["short"]


def _quarter(day: str) -> str:
    return f"{day[:4]}-T{(int(day[5:7]) - 1) // 3 + 1}"


def _days(a: str, b: str) -> int:
    return (date.fromisoformat(b) - date.fromisoformat(a)).days


def _gap(x: float) -> str:
    return f"{fr(abs(x) * 100, 1)} % {'au-dessus' if x >= 0 else 'en dessous'} de sa moyenne 200 jours"


def _why(t: dict, on_asset: str, w: float) -> str:
    """Explique où en est la tendance qui commande `w` du portefeuille."""
    name = short(t["key"])
    if t["on"]:
        return (f"Tendance bonne sur {name} ({_gap(t['gap'])}) : {share(w)} sur {short(on_asset)}. "
                f"Sortie s'il baisse encore de {fr(abs(t['distance']) * 100, 1)} %.")
    return (f"Tendance pas encore bonne sur {name} ({_gap(t['gap'])}, il faut {share(t['band'])} au-dessus) : {share(w)} en "
            f"attente sur le compte rémunéré. Entrée sur {short(on_asset)} s'il monte encore de {fr(abs(t['distance']) * 100, 1)} %.")


def _flip(t: dict, on_asset: str, w: float) -> str:
    name = short(t["key"])
    if t["on"]:
        return (f"La tendance est redevenue bonne sur {name} ({_gap(t['gap'])}) : {share(w)} du portefeuille passent du "
                f"compte rémunéré à {short(on_asset)}.")
    return (f"La tendance est cassée sur {name} ({_gap(t['gap'])}) : on vend {short(on_asset)} et ces {share(w)} vont à "
            f"l'abri sur le compte rémunéré.")


def mix(cfg: dict, st: dict, market: Market) -> Decision | None:
    """Portefeuille à poids fixes : des lignes gardées, et des lignes tenues seulement quand leur tendance est bonne."""
    bar = market.last_date(config.ASSETS["sp500"]["signal"])
    if bar is None:
        raise DataMissing("cours du S&P 500 absent")
    targets: dict[str, float] = {}
    lights: dict[str, dict] = {}
    for p in cfg["parts"]:
        if "hold" in p:
            targets[p["hold"]] = round(targets.get(p["hold"], 0.0) + p["w"], 4)
            continue
        t = signals.trend(market, p["trend"])
        if t is None:
            raise DataMissing(f"tendance {short(p['trend'])} incalculable")
        lights[p["trend"]] = t
        if t["on"]:
            targets[p["on"]] = round(targets.get(p["on"], 0.0) + p["w"], 4)
    before, first = st.get("lights") or {}, st.get("targets") is None
    renewed = not first and cfg.get("rev", 1) != st.get("rev", 1)          # règle corrigée avant le départ : on redécide une fois
    st["rev"] = cfg.get("rev", 1)
    now_lights = {k: t["on"] for k, t in lights.items()}
    quarter = _quarter(bar)
    due = not first and st.get("quarter") not in (None, quarter) and _days(st.get("last_decision", bar), bar) >= 30
    changed = not first and targets != st["targets"]
    st["quarter"], st["lights"] = quarter, now_lights
    moving = [p for p in cfg["parts"] if "trend" in p]
    if first or renewed:
        kept = ", ".join(f"{share(p['w'])} {short(p['hold'])}" for p in cfg["parts"] if "hold" in p)
        start = "Règle corrigée avant le départ" if renewed else "Départ"
        text = [f"{start} : {kept}, gardés." if kept else f"{start}."] + [_why(lights[p["trend"]], p["on"], p["w"]) for p in moving]
        if cfg.get("benchmark"):
            text = ["Achat unique du S&P 500, gardé toute la saison : la barre à battre."]
        return Decision(targets, " ".join(text), details={"lights": lights})
    if changed:
        text = [_flip(lights[p["trend"]], p["on"], p["w"]) for p in moving if before.get(p["trend"]) != now_lights[p["trend"]]]
        return Decision(targets, " ".join(text) or "Poids visés modifiés.", details={"lights": lights})
    if due and not cfg.get("benchmark"):
        return Decision(targets, "Contrôle du trimestre : chaque ligne revient à son poids si elle a dérivé de plus de "
                                 f"{share(config.REBALANCE_BAND)}.", details={"lights": lights})
    return None


def rotation(cfg: dict, st: dict, market: Market) -> Decision | None:
    """Chaque mois : les 3 actifs les plus forts. Un gagnant est gardé tant qu'il reste dans les 6 premiers, et une
    place reste sur le compte rémunéré si l'actif ne bat pas le cash sur 12 mois."""
    bar = market.last_date(config.ASSETS["sp500"]["signal"])
    if bar is None:
        raise DataMissing("cours du S&P 500 absent")
    if st.get("month") == bar[:7] and st.get("targets") is not None:
        return None
    R = config.ROTATION
    s, rf = signals.strength(market, R["universe"]), signals.cash_12m(market)
    if len(s) < R["keep"] or rf is None:
        raise DataMissing("classement des actifs incalculable")
    ranked = sorted(s, key=lambda a: -s[a]["score"])
    old = list(st.get("held") or [])
    held = [a for a in old if a in ranked[:R["keep"]]]
    held += [a for a in ranked if a not in held][:R["top"] - len(held)]
    w = round(1 / R["top"], 4)
    targets = {a: w for a in held if s[a]["r12"] > rf}
    parked = [a for a in held if a not in targets]
    first, changed = st.get("targets") is None, st.get("targets") != targets
    st["month"], st["held"] = bar[:7], held
    podium = ", ".join(f"{short(a)} ({pct(s[a]['score'], 0)})" for a in ranked[:R["top"]])
    text = [f"Les plus forts sur 3, 6 et 12 mois : {podium}."]
    if first:
        text.append(f"Un tiers sur chacun : {', '.join(short(a) for a in targets)}." if targets else "")
    elif changed:
        out, inn = [a for a in st["targets"] if a not in targets], [a for a in targets if a not in st["targets"]]
        if out:
            text.append(f"On vend {', '.join(short(a) for a in out)}.")
        if inn:
            text.append(f"On achète {', '.join(short(a) for a in inn)}.")
    else:
        text.append(f"On garde {', '.join(short(a) for a in targets) or 'le compte rémunéré'} : toujours dans les {R['keep']} premiers.")
    if parked:
        text.append(f"{', '.join(short(a) for a in parked)} ne bat pas le compte rémunéré sur 12 mois : cette part attend.")
    return Decision(targets, " ".join(t for t in text if t), execute=first or changed,
                    details={"ranking": [{"asset": a, **s[a]} for a in ranked], "held": held})


RULES = {"mix": mix, "rotation": rotation}
