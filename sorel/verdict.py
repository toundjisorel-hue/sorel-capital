"""Verdicts, selon des règles fixées avant le départ de la saison (26/12/2026) et identiques pour tout le monde.

Stratégies : le passé (gagner autant que le S&P 500 gardé, net d'impôts, ET baisser moins fort) croisé avec le direct
(rester dans sa zone normale, sans dépasser la moitié de sa pire baisse historique).
Actifs : trois feux simples (tendance, force sur 12 mois, élan sur 3 mois)."""
from __future__ import annotations

from . import config
from .signals import ok
from .strategies import fr


def pct(x: float, d: int = 1) -> str:
    return f"{'+' if x > 0 else '−' if x < 0 else ''}{fr(abs(x), d)} %"


def grade(h: dict | None, ref: dict | None) -> str | None:
    """Passé : solide (gagne autant et baisse moins), mitigé (l'un des deux), faible (aucun)."""
    if not h or not ref:
        return None
    wins = (h["net_cagr"] >= ref["net_cagr"]) + (h["max_dd"] > ref["max_dd"])
    return ("faible", "mitigé", "solide")[wins]


def zone(h: dict | None, sessions: int) -> tuple[float, float] | None:
    """Fourchette normale (8 fois sur 10) après `sessions` séances, d'après le passé de la stratégie."""
    H = (h or {}).get("horizon")
    if not H or sessions < 1:
        return None
    pts = sorted((int(k), v["p10"], v["p90"]) for k, v in H.items())
    if sessions <= pts[0][0]:
        return pts[0][1], pts[0][2]
    for (a, l1, h1), (b, l2, h2) in zip(pts, pts[1:]):
        if a <= sessions <= b:
            t = (sessions - a) / (b - a)
            return l1 + t * (l2 - l1), h1 + t * (h2 - h1)
    return pts[-1][1], pts[-1][2]


def strategy_verdict(cfg: dict, live: dict, bench_pct: float, history: dict, sessions: int, over: bool) -> dict:
    """`live` : pnl_pct et max_dd_pct de la saison. Renvoie étiquette, ton et contrôles expliqués."""
    S = history.get("strategies", {})
    h = S.get(cfg["id"])
    ref = history.get("benchmark_since_btc") if h and h["from"] > "2010" else S.get(config.BENCHMARK)
    if cfg.get("benchmark"):
        return {"label": "Référence", "tone": "", "final": False, "checks": []}
    g, z = grade(h, ref), zone(h, sessions)
    pnl, dd = live.get("pnl_pct") or 0.0, live.get("max_dd_pct") or 0.0
    checks = []
    if h:
        checks.append({"title": "Son passé", "ok": g == "solide", "mid": g == "mitigé",
                       "text": f"Depuis {h['from'][:4]}, net de frais et d'impôts : {pct(h['net_cagr'])} par an, pire baisse {pct(h['max_dd'])}. "
                               f"S&P 500 gardé : {pct(ref['net_cagr'])} par an, pire baisse {pct(ref['max_dd'])}."})
    else:
        checks.append({"title": "Son passé", "ok": None, "mid": False,
                       "text": "Aucun historique honnête possible : une IA connaît déjà la suite de l'histoire. Seul le direct compte."})
    below = above = False
    if z:
        below, above = pnl < z[0], pnl > z[1]
        checks.append({"title": "Sa zone normale", "ok": not below, "mid": False,
                       "text": f"Après {sessions} séance{'s' if sessions > 1 else ''}, elle finit 8 fois sur 10 entre {pct(z[0])} et {pct(z[1])}. "
                               f"Aujourd'hui : {pct(pnl, 2)}."})
    beats = pnl >= bench_pct
    if sessions:
        checks.append({"title": "Face au S&P 500 gardé", "ok": beats, "mid": False,
                       "text": f"{pct(pnl, 2)} contre {pct(bench_pct, 2)} depuis le départ, avant l'impôt de sortie."})
    limit = abs(h["max_dd"]) / 2 if h else 15.0
    dd_ok = abs(dd) <= limit
    if sessions:
        checks.append({"title": "Sa pire baisse en direct", "ok": dd_ok, "mid": False,
                       "text": f"{pct(dd, 1) if dd else '0 %'} pour l'instant ; au-delà de −{fr(limit, 0)} %, elle est écartée ou prolongée."})
    if below or not dd_ok:
        label = "À prolonger" if g == "solide" else "À écarter"
    elif g == "solide":
        label = "Vaut le coup"
    elif g == "mitigé":
        label = "À petite dose" if beats else "À écarter"
    elif g is None:
        label = "À prolonger" if beats else "À écarter"
    else:
        label = "À écarter"
    tone = {"Vaut le coup": "up", "À petite dose": "blue", "À prolonger": "warn", "À écarter": "down"}[label]
    past = {"solide": ("Passé solide", "up"), "mitigé": ("Passé mitigé", "warn"), "faible": ("Passé faible", "down"), None: ("Sans passé", "")}[g]
    out = {"grade": g, "past": past[0], "past_tone": past[1], "zone": [round(z[0], 2), round(z[1], 2)] if z else None, "above": above,
           "checks": checks, "final": over}
    if over:
        return {**out, "label": label, "tone": tone}
    if sessions >= 21:
        return {**out, "label": f"{label} ?", "tone": tone, "provisional": label}
    return {**out, "label": past[0], "tone": past[1]}


def asset_lights(bar, cash12: float | None) -> dict:
    """Trois feux lus sur l'indice lui-même, en dollars comme les thermomètres des stratégies (sinon une hausse du dollar
    ferait paraître fort un actif qui stagne) : au-dessus de sa moyenne 200 jours, mieux que le cash sur 12 mois, en hausse
    sur 3 mois."""
    get = (lambda k: float(bar[k]) if bar is not None and ok(bar.get(k)) else None)
    price, sma, r12, r3 = get("Close"), get("sma200"), get("r252"), get("r63")
    lights = [
        {"title": "Tendance", "ok": None if sma is None else price > sma, "value": None if sma is None else round((price / sma - 1) * 100, 1)},
        {"title": "12 mois", "ok": None if r12 is None else r12 > (cash12 or 0.0), "value": None if r12 is None else round(r12 * 100, 1)},
        {"title": "3 mois", "ok": None if r3 is None else r3 > 0, "value": None if r3 is None else round(r3 * 100, 1)},
    ]
    known = [x["ok"] for x in lights if x["ok"] is not None]
    n = sum(known)
    label, tone = ("—", "") if len(known) < 3 else (("Faible", "down"), ("Fragile", "warn"), ("Correct", "blue"), ("Fort", "up"))[n]
    return {"lights": lights, "score": n, "label": label, "tone": tone}
