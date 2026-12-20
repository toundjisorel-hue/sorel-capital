"""Règles de décision des compétiteurs. Chaque règle ne voit que des séances terminées (aucun regard vers le futur)."""
from __future__ import annotations

import math
from dataclasses import dataclass, field

from . import config
from .data import Market


@dataclass
class Decision:
    targets: dict[str, float]          # poids cibles, somme <= 1 (le reste reste en liquidités)
    reason: str                        # explication lisible, affichée dans le journal
    execution: str = "next_open"       # next_open : ouverture suivante ; live : prix en direct maintenant
    details: dict = field(default_factory=dict)


def _fmt(x: float) -> str:
    return f"{x:,.2f}".replace(",", " ").replace(".", ",")


def _pct(x: float) -> str:
    return f"{x * 100:+.1f} %".replace(".", ",")


def _ok(v) -> bool:
    return v is not None and not (isinstance(v, float) and math.isnan(v))


def _new_bar(state: dict, market: Market, symbol: str) -> str | None:
    """Renvoie la date de la dernière séance terminée si elle n'a pas encore été évaluée."""
    d = market.last_date(symbol)
    if d is None:
        return None
    ds = d.strftime("%Y-%m-%d")
    return None if state.get("last_eval_bar") == ds else ds


# ---------------------------------------------------------------- Tendance 8 actifs
def trend8(state: dict, market: Market, book_weights: dict) -> Decision | None:
    bar_date = _new_bar(state, market, "SPY")
    if bar_date is None:
        return None
    sig = state.setdefault("signal_state", {})
    first = not state.get("last_decision")
    changes, missing = [], []
    for sym in config.TREND_ASSETS:
        bar = market.last_bar(sym)
        if bar is None or not _ok(bar.get("sma200")):
            missing.append(sym)
            continue
        close, sma = float(bar["Close"]), float(bar["sma200"])
        prev = sig.get(sym)
        if prev is None:
            now_in = close > sma
        elif prev:
            now_in = close >= sma * (1 - config.TREND_BAND)
        else:
            now_in = close > sma * (1 + config.TREND_BAND)
        if prev is not None and now_in != prev:
            word = "repasse au-dessus de" if now_in else "passe sous"
            act = "achat" if now_in else "vente"
            changes.append(f"{config.ASSETS[sym]['short']} ({sym}) {word} sa moyenne 200 jours "
                           f"({_fmt(close)} contre {_fmt(sma)}) → {act}")
        sig[sym] = now_in
    state["last_eval_bar"] = bar_date
    month = bar_date[:7]
    new_month = state.get("last_month") not in (None, month)
    if not (first or changes or new_month):
        return None
    state["last_month"] = month
    held = [s for s in config.TREND_ASSETS if sig.get(s)]
    w = 1 / len(config.TREND_ASSETS)
    targets = {s: w for s in held}
    rest = round(1 - w * len(held), 10)
    if rest > 0:
        targets["SHY"] = rest
    if first and not held:
        reason = ("Démarrage : aucun des 8 actifs n'est au-dessus de sa moyenne 200 jours. "
                  "100 % en quasi-cash (SHY) en attendant le retour d'une tendance haussière.")
    elif first:
        names = ", ".join(config.ASSETS[s]["short"] for s in held)
        reason = (f"Démarrage : {len(held)} actif{'s' if len(held) > 1 else ''} sur 8 au-dessus de leur moyenne "
                  f"200 jours ({names}), 12,5 % chacun ; le reste ({rest * 100:.1f} %) va en quasi-cash (SHY)."
                  ).replace(".0 %", " %").replace(".5 %", ",5 %")
    elif changes:
        reason = " ; ".join(changes) + "."
    else:
        reason = (f"Nouveau mois : remise des lignes à 12,5 % chacune ({len(held)} actif{'s' if len(held) > 1 else ''} "
                  f"en tendance haussière)." if held else "Nouveau mois : toujours aucun actif en tendance haussière, 100 % en quasi-cash (SHY).")
    if missing:
        reason += f" Données absentes, ligne inchangée : {', '.join(missing)}."
    state["last_decision"] = bar_date
    return Decision(targets, reason, details={"held": held})


# ---------------------------------------------------------------- Double momentum
def gem(state: dict, market: Market, book_weights: dict) -> Decision | None:
    bar_date = _new_bar(state, market, "SPY")
    if bar_date is None:
        return None
    state["last_eval_bar"] = bar_date
    month = bar_date[:7]
    if state.get("last_month") == month and state.get("last_decision"):
        return None
    vals = {}
    for sym in ("SPY", "EFA", "SHY"):
        bar = market.last_bar(sym)
        if bar is None or not _ok(bar.get("r252")):
            return None   # sans le rendement 12 mois réel, on ne décide rien
        vals[sym] = float(bar["r252"])
    state["last_month"] = month
    if vals["SPY"] > vals["SHY"]:
        pick = "SPY" if vals["SPY"] >= vals["EFA"] else "EFA"
        why = (f"Actions US {_pct(vals['SPY'])} sur 12 mois, actions monde {_pct(vals['EFA'])}, "
               f"quasi-cash {_pct(vals['SHY'])} : les actions battent le cash")
    else:
        pick = "IEF"
        why = (f"Actions US {_pct(vals['SPY'])} sur 12 mois contre {_pct(vals['SHY'])} pour le quasi-cash : "
               f"repli défensif")
    previous = state.get("holding")
    state["holding"] = pick
    state["last_decision"] = bar_date
    if previous == pick:
        reason = f"Contrôle mensuel : {why} → on garde {config.ASSETS[pick]['short']} ({pick})."
    else:
        reason = f"{why} → 100 % {config.ASSETS[pick]['short']} ({pick})."
    return Decision({pick: 1.0}, reason, details={"r12": vals, "pick": pick})


# ---------------------------------------------------------------- Bitcoin filtré
def btc_trend(state: dict, market: Market, book_weights: dict) -> Decision | None:
    bar_date = _new_bar(state, market, "BTC-USD")
    if bar_date is None:
        return None
    bar = market.last_bar("BTC-USD")
    state["last_eval_bar"] = bar_date
    if bar is None or not _ok(bar.get("sma200")):
        return None
    close, sma = float(bar["Close"]), float(bar["sma200"])
    prev = state.get("in_trend")
    if prev is None:
        now_in = close > sma
    elif prev:
        now_in = close >= sma * (1 - config.BTC_BAND)
    else:
        now_in = close > sma * (1 + config.BTC_BAND)
    state["in_trend"] = now_in
    if prev is not None and prev == now_in:
        return None
    state["last_decision"] = bar_date
    gap = close / sma - 1
    if now_in:
        reason = (f"Bitcoin à {_fmt(close)} $, {_pct(gap)} au-dessus de sa moyenne 200 jours ({_fmt(sma)} $) "
                  f"→ 100 % bitcoin.")
        return Decision({"BTC-USD": 1.0}, reason, execution="live")
    reason = (f"Bitcoin à {_fmt(close)} $, {_pct(gap)} par rapport à sa moyenne 200 jours ({_fmt(sma)} $) "
              f"→ 100 % liquidités, on attend le retour de la tendance.")
    return Decision({}, reason, execution="live")


# ---------------------------------------------------------------- Référence S&P 500
def buy_hold(state: dict, market: Market, book_weights: dict) -> Decision | None:
    if state.get("last_decision"):
        return None
    d = market.last_date("SPY")
    if d is None:
        return None
    state["last_decision"] = state["last_eval_bar"] = d.strftime("%Y-%m-%d")
    return Decision({"SPY": 1.0}, "Achat unique du S&P 500, gardé toute la saison : la référence à battre.")


# ---------------------------------------------------------------- S&P ×2 + tendance (division offensive)
def lev_trend(state: dict, market: Market, book_weights: dict) -> Decision | None:
    """Levier ×2 sur le S&P 500 (SSO) tant que le S&P 500 est au-dessus de sa moyenne 200 jours ; sinon quasi-cash."""
    bar_date = _new_bar(state, market, "SPY")
    if bar_date is None:
        return None
    bar = market.last_bar("SPY")
    if bar is None or not _ok(bar.get("sma200")):
        return None
    state["last_eval_bar"] = bar_date
    close, sma = float(bar["Close"]), float(bar["sma200"])
    prev = state.get("in_trend")
    if prev is None:
        now_in = close > sma
    elif prev:
        now_in = close >= sma * (1 - config.TREND_BAND)
    else:
        now_in = close > sma * (1 + config.TREND_BAND)
    state["in_trend"] = now_in
    first = not state.get("last_decision")
    if not first and prev == now_in:
        return None
    state["last_decision"] = bar_date
    gap = close / sma - 1
    if now_in:
        reason = (f"S&P 500 à {_fmt(close)} $, {_pct(gap)} par rapport à sa moyenne 200 jours ({_fmt(sma)} $) : "
                  f"tendance haussière → 100 % S&P ×2 (SSO).")
        return Decision({"SSO": 1.0}, reason, details={"gap": gap})
    reason = (f"S&P 500 à {_fmt(close)} $, {_pct(gap)} par rapport à sa moyenne 200 jours ({_fmt(sma)} $) : "
              f"pas de levier sans tendance → 100 % quasi-cash (SHY), en attendant qu'il repasse au-dessus.")
    return Decision({"SHY": 1.0}, reason, details={"gap": gap})


# ---------------------------------------------------------------- Rotation croissance (division offensive)
def rotation(state: dict, market: Market, book_weights: dict) -> Decision | None:
    """Chaque mois, les 3 actifs au meilleur score (moyenne des rendements 3, 6 et 12 mois, dividendes compris).
    Un tiers passe en quasi-cash si son rendement 12 mois ne bat pas celui du Trésor US 1-3 ans."""
    bar_date = _new_bar(state, market, "SPY")
    if bar_date is None:
        return None
    state["last_eval_bar"] = bar_date
    month = bar_date[:7]
    if state.get("last_month") == month and state.get("last_decision"):
        return None
    shy = market.last_bar("SHY")
    if shy is None or not _ok(shy.get("r252")):
        return None
    rf = float(shy["r252"])
    scores, r12 = {}, {}
    for sym in config.ROTATION_UNIVERSE:
        bar = market.last_bar(sym)
        if bar is None or not all(_ok(bar.get(k)) for k in ("r63", "r126", "r252")):
            continue
        scores[sym] = (float(bar["r63"]) + float(bar["r126"]) + float(bar["r252"])) / 3
        r12[sym] = float(bar["r252"])
    if len(scores) < 3:
        return None   # pas assez de données réelles : aucune décision
    top = sorted(scores, key=lambda s: -scores[s])[:3]
    targets: dict[str, float] = {}
    kept, parked = [], []
    for sym in top:
        if r12[sym] > rf:
            targets[sym] = targets.get(sym, 0.0) + 1 / 3
            kept.append(sym)
        else:
            targets["SHY"] = targets.get("SHY", 0.0) + 1 / 3
            parked.append(sym)
    targets = {s: round(w, 4) for s, w in targets.items()}
    state["last_month"] = month
    state["last_decision"] = bar_date
    previous = state.get("picks")
    state["picks"] = top
    podium = ", ".join(f"{config.ASSETS[s]['short']} ({s}) {_pct(scores[s])}" for s in top)
    reason = f"Les 3 plus forts sur 3, 6 et 12 mois : {podium}."
    if kept:
        reason += f" Un tiers chacun pour {', '.join(kept)}."
    if parked:
        reason += (f" {', '.join(parked)} ne bat pas le quasi-cash sur 12 mois ({_pct(rf)}) : "
                   f"{'ce tiers va' if len(parked) == 1 else 'ces tiers vont'} en quasi-cash (SHY).")
    if previous == top:
        reason = "Contrôle mensuel, podium inchangé. " + reason
    return Decision(targets, reason, details={"scores": scores, "picks": top, "rf12": rf})


RULES = {"trend8": trend8, "gem": gem, "btc_trend": btc_trend, "buy_hold": buy_hold, "lev_trend": lev_trend,
         "rotation": rotation}
