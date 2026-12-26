"""Verdicts, selon des règles fixées avant le départ de la saison (26/12/2026) et identiques pour tout le monde.

Stratégies : le passé décide, avec deux questions. Rapporte-t-elle plus que le S&P 500 gardé (devant plus d'une fois sur deux sur
des périodes de 5 ans, impôts payés) ? Protège-t-elle (pire chute connue, bulle de 2000 comprise, réduite d'au moins un tiers, sans
sacrifier plus d'un point de gain par an) ? Le direct ne sert qu'à vérifier qu'elle se comporte normalement : sur deux mois, un
duel contre le S&P 500 relève presque du hasard, il ne change donc jamais un verdict.
Actifs : trois feux simples (tendance, force sur 12 mois, élan sur 3 mois)."""
from __future__ import annotations

from . import config
from .signals import ok
from .strategies import fr

# rôle tiré du passé : (étiquette pendant la saison, ton, verdict final, ton)
ROLES = {"double": ("Gagne et protège", "up", "Vaut le coup", "up"), "bouclier": ("Protège", "blue", "Bon bouclier", "blue"),
         "moteur": ("Gagne plus", "warn", "À petite dose", "warn"), "faible": ("Passé faible", "down", "À écarter", "down"),
         "court": ("Passé trop court", "", "À prolonger", "warn"), None: ("Sans passé", "", "À prolonger", "warn")}


def pct(x: float, d: int = 1) -> str:
    return f"{'+' if x > 0 else '−' if x < 0 else ''}{fr(abs(x), d)} %"


def worst(h: dict) -> float:
    """Pire chute connue, bulle Internet de 2000 comprise quand elle est mesurable."""
    return min(h["max_dd"], (h.get("bubble") or {}).get("max_dd", 0.0))


def role(h: dict | None, ref: dict | None) -> tuple[str | None, bool | None, bool | None]:
    """(rôle, rapporte plus ?, protège ?) d'après le passé rejoué."""
    if not h or not ref:
        return None, None, None
    five = h.get("five")
    gains = five["ahead"] > 50 if five and five["ahead"] is not None else None
    guards = worst(h) >= worst(ref) * 2 / 3 and h["net_cagr"] >= ref["net_cagr"] - 1
    if gains is None:
        return "court", None, guards
    return ("double" if guards else "moteur") if gains else ("bouclier" if guards else "faible"), gains, guards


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
    (kind, gains, guards), z = role(h, ref), zone(h, sessions)
    pnl, dd = live.get("pnl_pct") or 0.0, live.get("max_dd_pct") or 0.0
    checks = []
    if h:
        f, bu, bt = h.get("five"), h.get("bubble"), h.get("best_trade")
        checks.append({"title": "Rapporte-t-elle plus ?", "ok": gains, "mid": False,
                       "text": f"Sur {f['n']} périodes de 5 ans rejouées depuis {h['from'][:4]}, impôts payés, elle finit devant le S&P 500 gardé "
                               f"{f['ahead']} fois sur 100." if gains is not None else
                               f"Trop tôt pour le dire : son passé ne commence qu'en {h['from'][:4]}. Gain net {pct(h['net_cagr'])} par an, contre "
                               f"{pct(ref['net_cagr'])} pour le S&P 500 gardé."})
        checks.append({"title": "Protège-t-elle ?", "ok": guards, "mid": False,
                       "text": f"Pire chute connue : {pct(worst(h))}, contre {pct(worst(ref))} pour le S&P 500 gardé. Gain net : {pct(h['net_cagr'])} par an, "
                               f"contre {pct(ref['net_cagr'])}." + (f" Dans la bulle de 2000 : {pct(bu['max_dd'])}." if bu else "") +
                               (f" Un krach en un seul jour, comme en 1987, lui coûterait {fr(abs(h['one_day']), 1)} %." if h.get("one_day") else "")})
        if bt:
            checks.append({"title": "Sans son meilleur coup", "ok": bt["without"] >= bt["with"] / 2, "mid": False,
                           "text": f"{bt['trades']} trades en tout. Sans le meilleur, elle passe de {pct(bt['with'])} à {pct(bt['without'])} par an, avant frais et impôts."})
    else:
        checks.append({"title": "Son passé", "ok": None, "mid": False,
                       "text": "Aucun historique honnête possible : une IA connaît déjà la suite de l'histoire. Deux mois ne suffiront pas à la juger."})
    below = above = False
    if z:
        below, above = pnl < z[0], pnl > z[1]
        checks.append({"title": "Sa zone normale", "ok": not below, "mid": False,
                       "text": f"Après {sessions} séance{'s' if sessions > 1 else ''}, elle finit 8 fois sur 10 entre {pct(z[0])} et {pct(z[1])}. "
                               f"Aujourd'hui : {pct(pnl, 2)}."})
    limit = abs(h["max_dd"]) / 2 if h else 15.0
    dd_ok = abs(dd) <= limit
    if sessions:
        checks.append({"title": "Sa pire baisse en direct", "ok": dd_ok, "mid": False,
                       "text": f"{pct(dd, 1) if dd else '0 %'} pour l'instant ; au-delà de −{fr(limit, 0)} %, son verdict est repoussé."})
        checks.append({"title": "Face au S&P 500 gardé", "ok": None, "mid": False, "info": True,
                       "text": f"{pct(pnl, 2)} contre {pct(bench_pct, 2)} depuis le départ. Pour information : sur deux mois, c'est presque du hasard, "
                               "cela ne change pas le verdict."})
    chip, chip_tone, label, tone = ROLES[kind]
    if (below or not dd_ok) and kind != "faible":
        label, tone = ("À écarter", "down") if kind is None and not dd_ok else ("À prolonger", "warn")
    out = {"role": kind, "past": chip, "past_tone": chip_tone, "zone": [round(z[0], 2), round(z[1], 2)] if z else None, "above": above,
           "checks": checks, "final": over}
    if over:
        return {**out, "label": label, "tone": tone}
    if sessions >= 21:
        return {**out, "label": f"{label} ?", "tone": tone, "provisional": label}
    return {**out, "label": chip, "tone": chip_tone}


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
