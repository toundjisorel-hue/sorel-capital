"""Rapport Telegram quotidien (envoi seul, aucun secret écrit dans les logs)."""
from __future__ import annotations

import logging
import os

import requests

log = logging.getLogger("sorel.report")


def _m(x, dec=0):
    if x is None:
        return "—"
    return f"{x:,.{dec}f}".replace(",", " ").replace(".", ",")


def _p(x):
    if x is None:
        return "—"
    return f"{x:+.2f} %".replace(".", ",")


def _fr(day: str) -> str:
    y, m, dd = day[:10].split("-")
    return f"{dd}/{m}"


def compose(d: dict) -> str:
    s, h = d["season"], d["holding"]
    medals = {1: "🥇", 2: "🥈", 3: "🥉"}
    comps = sorted([x for x in d["strategies"] if x.get("division", "saison1") == "saison1" and not x["benchmark"]],
                   key=lambda x: x.get("rank", 9))
    bench = next(x for x in d["strategies"] if x["benchmark"])
    lines = [f"<b>Sorel Capital — {s['name']}, jour {s['day']}/{s['days_total']}</b>",
             f"Capital : <b>{_m(h['equity'])} $</b> ({_p(h['pnl_pct'])}) · réalisé net {_m(h['realized_net'], 2)} $",
             ""]
    for x in comps:
        lines.append(f"{medals.get(x['rank'], str(x['rank']) + '.')} {x['name']} : {_p(x['pnl_pct'])}"
                     f" · {x['exposure_pct']:.0f} % investi")
    lines.append(f"Référence S&P 500 : {_p(bench['pnl_pct'])}")

    off = next((x for x in d.get("divisions", []) if x["id"] == "offensive"), None)
    if off:
        hh = off["holding"]
        guard = " · ⚠️ garde-fou actif" if (off.get("guard") or {}).get("active") else ""
        when = f"départ le {_fr(off['start'])}" if off["status"] == "à venir" else f"depuis le {_fr(off['start'])}"
        lines += ["", f"<b>Division offensive</b> ({when}) : {_m(hh['equity'])} $ ({_p(hh['pnl_pct'])}){guard}"]
        ocomps = sorted([x for x in d["strategies"] if x.get("division") == "offensive"], key=lambda x: x.get("rank", 9))
        for x in ocomps:
            lines.append(f"{medals.get(x['rank'], str(x['rank']) + '.')} {x['name']} : {_p(x['pnl_pct'])}"
                         f" · {x['exposure_pct']:.0f} % investi")
        if off["status"] != "à venir":
            lines.append(f"S&P 500 sur la même période : {_p(off['benchmark']['pnl_pct'])}")

    it = (d.get("italia") or {}).get("holdings", {})
    if it.get("saison1"):
        hs = it["saison1"]
        lines += ["", f"<b>Version Italie</b> (achetable depuis l'Italie, en euros) : {_m(hs['equity'])} € "
                      f"({_p(hs['pnl_pct'])}) · après impôts si tout était vendu : {_p(hs['net_pct'])}"]

    today = d["generated_at"][:10]
    todays = [t for t in d["trades"] if t["date"] == today and t["side"] in ("ACHAT", "VENTE")]
    if todays:
        lines += ["", "<b>Ordres du jour</b>"]
        for t in todays[:10]:
            res = f" ({_m(t['result'], 2)} $)" if t["result"] is not None else ""
            lines.append(f"• {t['strategy_name']} : {t['side'].lower()} {t['symbol']} à {_m(t['price'], 2)} $"
                         f" — {_m(t['notional'])} ${res}")
    if not d["health"]["ok"]:
        lines += ["", "⚠️ " + "; ".join(d["health"]["errors"])[:300]]
    url = d["settings"].get("dashboard_url")
    if url:
        lines += ["", f'<a href="{url}">Ouvrir le dashboard</a>']
    return "\n".join(lines)


last_status = ""  # résultat du dernier envoi, affiché dans la page « Santé du système »


def send(text: str) -> bool:
    global last_status
    token, chat = os.environ.get("TELEGRAM_BOT_TOKEN"), os.environ.get("TELEGRAM_CHAT_ID")
    if not token or not chat:
        log.info("Telegram non configuré : rapport non envoyé")
        last_status = "non configuré"
        return False
    try:
        r = requests.post(f"https://api.telegram.org/bot{token}/sendMessage",
                          json={"chat_id": chat, "text": text[:4000], "parse_mode": "HTML",
                                "disable_web_page_preview": True}, timeout=20)
        if r.status_code != 200:
            log.warning("Telegram a refusé le message (HTTP %s)", r.status_code)
            last_status = f"refusé par Telegram (HTTP {r.status_code})"
            return False
        last_status = "envoyé"
        return True
    except requests.RequestException as e:
        log.warning("Envoi Telegram impossible (%s)", type(e).__name__)
        last_status = f"échec réseau ({type(e).__name__})"
        return False
