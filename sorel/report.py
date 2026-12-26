"""Rapport Telegram du soir : d'abord ce qui change, ensuite le classement (envoi seul, aucun secret dans les logs)."""
from __future__ import annotations

import html
import logging
import os

import requests

log = logging.getLogger("sorel.report")
last_status = ""       # résultat du dernier envoi, affiché dans la page « Santé »


def _m(x, d=0) -> str:
    return "—" if x is None else f"{x:,.{d}f}".replace(",", " ").replace(".", ",")


def _p(x, d=2) -> str:
    return "—" if x is None else f"{'+' if x > 0 else '−' if x < 0 else ''}{_m(abs(x), d)} %"


def _day(iso: str) -> str:
    return f"{iso[8:10]}/{iso[5:7]}"


def orders_text(d: dict, x: dict) -> list[str]:
    """Ordres prêts : en détail avec l'ISIN pour le portefeuille principal, en une ligne pour les autres."""
    orders = (x["pending"] or {}).get("orders", [])
    if not orders:
        return []
    verb = {"ACHAT": "Achat", "VENTE": "Vente"}
    if x["flagship"]:
        return [f"<b>{html.escape(x['name'])}</b>"] + [
            f"• {verb[o['side']]} {html.escape(d['labels'][o['asset']]['short'])} : {_m(o['amount'])} € "
            f"({d['labels'][o['asset']]['isin'] or 'section Crypto'})" for o in orders]
    line = ", ".join(f"{verb[o['side']].lower()} {html.escape(d['labels'][o['asset']]['short'])} {_m(o['amount'])} €" for o in orders)
    return [f"{html.escape(x['name'])} : {line}"]


def compose(d: dict) -> str:
    s = d["season"]
    head = f"départ le {_day(s['start'])} à 9 h" if s["status"] == "à venir" else f"jour {s['day']}/{s['days_total']}"
    flag = next(x for x in d["strategies"] if x["flagship"])
    bench = next(x for x in d["strategies"] if x["benchmark"])
    lines = [f"<b>Sorel Capital — {s['name']}, {head}</b>"]
    if s["status"] != "à venir":
        lines += [f"<b>{flag['name']}</b> : {_m(flag['equity'])} € ({_p(flag['pnl_pct'])}), net d'impôts {_p(flag['net_pct'])}",
                  f"S&amp;P 500 gardé : {_p(bench['pnl_pct'])}"]
    todo = [(x, orders_text(d, x)) for x in d["strategies"] if x["pending"] and not x["benchmark"]]
    todo = [(x, o) for x, o in todo if o]
    if todo:
        when = _day(max(x["pending"]["eligible"] for x, _ in todo))
        lines += ["", f"<b>Ordres simulés prêts, exécutés à partir du {when} à 9 h</b>"]
        for _, o in todo:
            lines += o
    else:
        lines += ["", "Aucun ordre ce soir : on garde tout."]
        t = d["trends"].get("sp500")
        if t:
            verb = "sort s'il baisse" if t["on"] else "s'allume s'il monte"
            lines.append(f"À surveiller : le S&amp;P ×2 {verb} encore de {_m(abs(t['distance_pct']), 1)} %.")
    if s["status"] != "à venir":
        lines += ["", "<b>Classement (net d'impôts)</b>"]
        for x in sorted((x for x in d["strategies"] if not x["benchmark"]), key=lambda x: x["rank"]):
            lines.append(f"{x['rank']}. {html.escape(x['name'])} : {_p(x['net_pct'])}")
    if not d["health"]["ok"]:
        lines += ["", "⚠️ " + html.escape("; ".join(d["health"]["errors"])[:300])]
    if d["settings"].get("dashboard_url"):
        lines += ["", f'<a href="{d["settings"]["dashboard_url"]}">Ouvrir le dashboard</a>']
    return "\n".join(lines)


def send(text: str) -> bool:
    global last_status
    token, chat = os.environ.get("TELEGRAM_BOT_TOKEN"), os.environ.get("TELEGRAM_CHAT_ID")
    if not token or not chat:
        log.info("Telegram non configuré : rapport non envoyé")
        last_status = "non configuré"
        return False
    try:
        r = requests.post(f"https://api.telegram.org/bot{token}/sendMessage", timeout=20,
                          json={"chat_id": chat, "text": text[:4000], "parse_mode": "HTML", "disable_web_page_preview": True})
    except requests.RequestException as e:
        log.warning("Envoi Telegram impossible (%s)", type(e).__name__)
        last_status = f"échec réseau ({type(e).__name__})"
        return False
    if r.status_code != 200:
        log.warning("Telegram a refusé le message (HTTP %s)", r.status_code)
        last_status = f"refusé par Telegram (HTTP {r.status_code})"
        return False
    last_status = "envoyé"
    return True
