"""Gérant IA : un LLM compose un portefeuille chaque semaine à partir du marché réel et de l'actualité.
Sa réponse est vérifiée puis exécutée comme celle des autres stratégies (mêmes prix, mêmes frais)."""
from __future__ import annotations

import logging
import math
from datetime import datetime, timedelta, timezone

import pandas as pd
import requests

from . import config, llm
from .data import Market
from .strategies import Decision

log = logging.getLogger("sorel.ai")

FEEDS = [
    ("https://www.theguardian.com/business/rss", "The Guardian"),
    ("https://feeds.bbci.co.uk/news/business/rss.xml", "BBC"),
    ("https://feeds.bloomberg.com/markets/news.rss", "Bloomberg"),
    ("https://www.cnbc.com/id/100003114/device/rss/rss.html", "CNBC"),
    ("https://www.ecb.europa.eu/rss/press.html", "BCE"),
    ("https://www.federalreserve.gov/feeds/press_all.xml", "Réserve fédérale"),
]


class AIUnavailable(RuntimeError):
    pass


_NEWS_CACHE: dict = {}


def headlines(limit: int = 30, per_source: int = 6) -> list[dict]:
    """Titres des 7 derniers jours ; lus une seule fois par exécution même si deux gérants IA décident."""
    cached = _NEWS_CACHE.get("items")
    if cached is not None and (datetime.now(timezone.utc) - _NEWS_CACHE["ts"]).total_seconds() < 900:
        return cached
    items = _headlines(limit, per_source)
    _NEWS_CACHE.update({"items": items, "ts": datetime.now(timezone.utc)})
    return items


def _headlines(limit: int, per_source: int) -> list[dict]:
    import feedparser
    cutoff = datetime.now(timezone.utc) - timedelta(days=7)
    out = []
    for url, name in FEEDS:
        try:
            r = requests.get(url, timeout=15, headers={"User-Agent": "Mozilla/5.0 (SorelCapital research bot)"})
            if r.status_code != 200:
                continue
            feed = feedparser.parse(r.content)
        except requests.RequestException:
            continue
        kept = 0
        for e in feed.entries:
            t = e.get("published_parsed") or e.get("updated_parsed")
            when = datetime(*t[:6], tzinfo=timezone.utc) if t else None
            if when and when < cutoff:
                continue
            title = " ".join(str(e.get("title", "")).split())
            if not title:
                continue
            out.append({"title": title[:200], "source": name, "date": when.strftime("%d/%m") if when else "?"})
            kept += 1
            if kept >= per_source:
                break
    return out[:limit]


def _pct(x) -> str:
    return "n/d" if x is None or (isinstance(x, float) and math.isnan(x)) else f"{x * 100:+.1f}%"


def market_table(market: Market, universe: list[str] | None = None) -> str:
    lines = ["symbole | actif | prix | 1 sem. | 1 mois | 3 mois | 12 mois (div. inclus) | écart à la MM200 | volatilité 1 mois"]
    for sym in universe or config.AI_UNIVERSE:
        bar = market.last_bar(sym)
        if bar is None:
            continue
        sma = bar.get("sma200")
        gap = bar["Close"] / sma - 1 if pd.notna(sma) else None
        lines.append(f"{sym} | {config.ASSETS[sym]['name']} | {bar['Close']:.2f} | {_pct(bar.get('r5'))} | "
                     f"{_pct(bar.get('r21'))} | {_pct(bar.get('r63'))} | {_pct(bar.get('r252'))} | {_pct(gap)} | "
                     f"{_pct(bar.get('vol21'))}")
    return "\n".join(lines)


def should_decide(state: dict, bar_date: str) -> bool:
    last = state.get("last_decision")
    if not last:
        return True  # aucune décision encore : on réessaie à chaque exécution
    if state.get("last_eval_bar") == bar_date:
        return False
    d = datetime.fromisoformat(bar_date)
    return d.weekday() == 4 or (d - datetime.fromisoformat(last)).days >= 7


SYSTEM = (
    "Tu es le gérant IA de Sorel Capital. Tu es en compétition, sur une saison de 2 mois, contre des stratégies "
    "systématiques (tendance, double momentum, bitcoin filtré) et contre le S&P 500. C'est une simulation avec de "
    "l'argent fictif, mais les prix, les frais et les résultats sont réels : ton portefeuille sera exécuté à "
    "l'ouverture du prochain jour de bourse. Tu raisonnes comme un gérant prudent et discipliné : tendance, "
    "momentum, risque, actualité. Tu n'inventes aucune donnée : tu n'utilises que ce qu'on te donne. Chaque "
    "changement coûte 0,15 % de frais et glissement, donc tu ne changes un poids que si c'est justifié. "
    "Tu écris en français."
)

SYSTEM_OFF = (
    "Tu es le gérant IA offensif de Sorel Capital. Ta division joue la croissance : tu affrontes, sur le marché réel, "
    "un S&P 500 avec levier ×2 filtré par la tendance, une rotation mensuelle vers les 3 actifs les plus forts, un "
    "bitcoin filtré et le S&P 500. C'est une simulation avec de l'argent fictif, mais les prix, les frais et les "
    "résultats sont réels : ton portefeuille sera exécuté à l'ouverture du prochain jour de bourse. Ton objectif : "
    "battre nettement le S&P 500 sur la saison. Tu acceptes la volatilité, tu concentres le portefeuille sur les "
    "meilleures opportunités (secteurs forts, Nasdaq, bitcoin, levier via SSO quand la tendance est solide), mais tu "
    "évites la ruine : jamais tout sur un actif en chute libre, et tu sais te mettre à l'abri quand le marché casse. "
    "Tu n'inventes aucune donnée. Chaque changement coûte 0,15 % de frais et glissement. Tu écris en français."
)

PROFILES = {
    "prudent": {"universe": config.AI_UNIVERSE, "max_weight": config.AI_MAX_WEIGHT, "system": SYSTEM,
                "leverage": "pas de levier"},
    "offensive": {"universe": config.AI_OFF_UNIVERSE, "max_weight": config.AI_OFF_MAX_WEIGHT, "system": SYSTEM_OFF,
                  "leverage": "levier uniquement via SSO (S&P 500 ×2)"},
}


def build_prompt(market: Market, weights: dict, equity: float, news: list[dict], profile: str = "prudent") -> str:
    prof = PROFILES[profile]
    port = ", ".join(f"{s} {w * 100:.0f}%" for s, w in sorted(weights.items(), key=lambda x: -x[1])) or "100% liquidités"
    news_txt = "\n".join(f"- [{n['date']} · {n['source']}] {n['title']}" for n in news) or "- (aucune actualité récupérée)"
    return (
        f"Date des dernières clôtures : {market.last_date('SPY').strftime('%d/%m/%Y') if market.last_date('SPY') is not None else 'n/d'}.\n"
        f"Ton capital actuel : {equity:,.0f} $. Ton portefeuille actuel : {port}.\n\n"
        f"MARCHÉ (données réelles Yahoo Finance) :\n{market_table(market, prof['universe'])}\n\n"
        f"ACTUALITÉ DES 7 DERNIERS JOURS :\n{news_txt}\n\n"
        f"RÈGLES : uniquement des achats (pas de vente à découvert ; {prof['leverage']}) ; uniquement les symboles du "
        f"tableau ; chaque poids entre 0 et {prof['max_weight']:.2f} ; somme des poids ≤ 1 ; le reste est en "
        "liquidités (rendement nul).\n"
        'Réponds avec ce JSON : {"weights": {"SYMBOLE": poids}, "conviction": 0-100, '
        '"summary": "3 phrases maximum qui expliquent ta stratégie de la semaine", '
        '"per_asset": {"SYMBOLE": "raison courte"}, "main_risk": "le risque principal en une phrase"}'
    )


def validate(raw: dict, profile: str = "prudent") -> dict[str, float]:
    prof = PROFILES[profile]
    w = raw.get("weights") if isinstance(raw, dict) else None
    if not isinstance(w, dict):
        raise AIUnavailable("réponse sans poids")
    clean = {}
    for sym, val in w.items():
        sym = str(sym).upper().strip()
        if sym == "BTC":
            sym = "BTC-USD"
        if sym not in prof["universe"]:
            continue
        try:
            v = float(val)
        except (TypeError, ValueError):
            continue
        if v > 1.5:            # le modèle a répondu en pourcentage
            v /= 100
        v = max(0.0, min(prof["max_weight"], v))
        if v >= 0.02:
            clean[sym] = v
    total = sum(clean.values())
    if total > 1:
        clean = {s: v / total for s, v in clean.items()}
    return {s: round(v, 4) for s, v in clean.items()}


def decide(state: dict, market: Market, weights: dict, profile: str = "prudent", capital: float | None = None) -> Decision | None:
    last = market.last_date("SPY")
    if last is None:
        return None
    bar_date = last.strftime("%Y-%m-%d")
    if not should_decide(state, bar_date):
        return None
    book = state.get("book", {})
    equity = float(book.get("cash", capital or config.CAPITAL)) + sum(
        p["qty"] * (market.live_price(s)[0] or p["avg_cost"]) for s, p in book.get("positions", {}).items())
    news = headlines()
    raw, model = llm.ask_json(PROFILES[profile]["system"], build_prompt(market, weights, equity, news, profile))
    if raw is None:
        raise AIUnavailable("aucun modèle n'a répondu (clés absentes, quota ou panne)")
    targets = validate(raw, profile)
    conviction = raw.get("conviction")
    summary = str(raw.get("summary", "")).strip()[:600] or "Pas d'explication fournie."
    invested = sum(targets.values())
    alloc = ", ".join(f"{s} {v * 100:.0f} %" for s, v in sorted(targets.items(), key=lambda x: -x[1])) or "aucune ligne"
    reason = (f"{summary} Portefeuille visé : {alloc} ; liquidités {max(0, 1 - invested) * 100:.0f} %."
              f" (Conviction {conviction}/100, modèle {model}, {len(news)} titres lus.)")
    state["last_eval_bar"] = bar_date  # marqué seulement quand un modèle a vraiment répondu
    state["last_decision"] = bar_date
    state["ai_last"] = {"date": bar_date, "model": model, "conviction": conviction, "summary": summary,
                        "per_asset": raw.get("per_asset", {}), "main_risk": raw.get("main_risk"),
                        "targets": targets, "news_count": len(news)}
    return Decision(targets, reason, details=state["ai_last"])
