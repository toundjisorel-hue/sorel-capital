"""Messages Telegram (envoi seul, aucun secret dans les journaux).

En semaine : un message seulement quand un ordre est décidé ou passé. Le week-end : le bilan. À la fin : les verdicts.
Une panne qui dure est signalée une fois par jour. La nuit, les messages arrivent sans son."""
from __future__ import annotations

import html
import logging
import os
from datetime import date, datetime, timedelta

import requests

from .data import ROME

log = logging.getLogger("sorel.report")
last_status = ""       # résultat du dernier envoi, affiché dans la page « Santé »
DAYTIME = (8, 22)      # heures de Rome où un message peut sonner


def _m(x, d=0) -> str:
    return "—" if x is None else f"{x:,.{d}f}".replace(",", " ").replace(".", ",")


def _p(x, d=2) -> str:
    if x is None:
        return "—"
    r = round(x, d)
    return f"{'+' if r > 0 else '−' if r < 0 else ''}{_m(abs(r), d)} %"


def _day(iso: str) -> str:
    return f"{iso[8:10]}/{iso[5:7]}"


def _weekday(iso: str) -> str:
    names = ("lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche")
    return f"{names[date.fromisoformat(iso).weekday()]} {_day(iso)}"


def _flag(d: dict) -> dict:
    return next(x for x in d["strategies"] if x["flagship"])


def _bench(d: dict) -> dict:
    return next(x for x in d["strategies"] if x["benchmark"])


def _ranked(d: dict) -> list[dict]:
    return sorted((x for x in d["strategies"] if not x["benchmark"]), key=lambda x: x["rank"])


def _short(d: dict, asset: str) -> str:
    return html.escape(d["labels"][asset]["short"])


# ---------------------------------------------------------------- morceaux communs
def orders_text(d: dict, x: dict) -> list[str]:
    """Ordres prêts : en détail avec l'ISIN pour le portefeuille principal, en une ligne pour les autres."""
    orders = (x["pending"] or {}).get("orders", [])
    if not orders:
        return []
    verb = {"ACHAT": "Achat", "VENTE": "Vente"}
    if x["flagship"]:
        return [f"<b>{html.escape(x['name'])}</b>"] + [
            f"• {verb[o['side']]} {_short(d, o['asset'])} : {_m(o['amount'])} € "
            f"({d['labels'][o['asset']]['isin'] or 'section Crypto'})" for o in orders]
    line = ", ".join(f"{verb[o['side']].lower()} {_short(d, o['asset'])} {_m(o['amount'])} €" for o in orders)
    return [f"{html.escape(x['name'])} : {line}"]


def _ready(d: dict) -> list[str]:
    todo = [(x, orders_text(d, x)) for x in d["strategies"] if x["pending"] and not x["benchmark"]]
    todo = [(x, o) for x, o in todo if o]
    if not todo:
        return []
    when = _weekday(max(x["pending"]["eligible"] for x, _ in todo))
    return ["", f"<b>Ordres simulés prêts pour {when} à 9 h</b>"] + [line for _, o in todo for line in o]


def _passed(d: dict, journal) -> list[str]:
    """Ordres passés depuis la dernière exécution : ceux du portefeuille principal en détail, les autres cités."""
    done = {j["strategy"]: j["text"] for j in journal if j["kind"] == "execution" and j["text"].startswith("Le ")}
    done.pop(_bench(d)["id"], None)
    if not done:
        return []
    names, flag = {x["id"]: html.escape(x["name"]) for x in d["strategies"]}, _flag(d)["id"]
    out = ["", "<b>Ordres passés</b>"]
    if flag in done:
        out.append(f"{names[flag]} : {html.escape(done[flag])}")
    others = [names[k] for k in done if k != flag]
    if others:
        out.append(("Aussi : " if flag in done else "") + ", ".join(others) + ".")
    return out


def _watch(d: dict) -> list[str]:
    t = d["trends"].get("sp500")
    if not t:
        return []
    verb = "sort s'il baisse" if t["on"] else "s'allume s'il monte"
    return [f"À surveiller : le S&amp;P ×2 {verb} encore de {_m(abs(t['distance_pct']), 1)} %."]


def _value(d: dict) -> list[str]:
    f, b = _flag(d), _bench(d)
    return [f"<b>{html.escape(f['name'])}</b> : {_m(f['equity'])} € ({_p(f['pnl_pct'])}), net d'impôts {_p(f['net_pct'])}",
            f"S&amp;P 500 gardé : {_p(b['pnl_pct'])}"]


def _assets(d: dict) -> list[str]:
    """Les trois meilleurs et les trois moins bons actifs depuis le premier matin de la saison (sans les versions à levier)."""
    A = sorted((a for a in d["assets"] if a.get("season_pct") is not None and not a["id"].endswith("x2")), key=lambda a: -a["season_pct"])
    if len(A) < 6:
        return []

    def cite(some):
        return ", ".join(f"{html.escape(a['short'])} {_p(a['season_pct'], 1)}" for a in some)
    return ["", "<b>Actifs depuis le départ</b>", f"En tête : {cite(A[:3])}", f"En queue : {cite(A[:-4:-1])}"]


def _errors(d: dict, limit: int) -> str:
    """Remarques du robot, sans répétition."""
    return html.escape(" ".join(dict.fromkeys(d["health"]["errors"]))[:limit])


def _foot(d: dict) -> list[str]:
    out = [] if d["health"]["ok"] else ["", "⚠️ " + _errors(d, 300)]
    url = d["settings"].get("dashboard_url")
    return out + (["", f'<a href="{html.escape(url)}">Ouvrir le dashboard</a>'] if url else [])


# ---------------------------------------------------------------- les messages
def compose(d: dict, journal=()) -> str:
    """Message d'un soir où quelque chose bouge."""
    s = d["season"]
    soon = s["status"] == "à venir"
    head = f"départ le {_day(s['start'])} à 9 h" if soon else f"jour {s['day']}/{s['days_total']}"
    lines = [f"<b>Sorel Capital — {s['name']}, {head}</b>"]
    if not soon:
        lines += _value(d)
    passed, ready = _passed(d, journal), _ready(d)
    lines += passed + ready
    if not passed and not ready:
        lines += ["", "Aucun ordre ce soir : on garde tout."] + _watch(d)
    if not soon:
        lines += ["", "<b>Classement (net d'impôts)</b>"] + [f"{x['rank']}. {html.escape(x['name'])} : {_p(x['net_pct'])}" for x in _ranked(d)]
    return "\n".join(lines + _foot(d))


def week_start(as_of: str) -> str:
    return (date.fromisoformat(as_of) - timedelta(days=7)).isoformat()


def week_pct(x: dict, as_of: str) -> float | None:
    """Variation sur une semaine, ou depuis le départ si la saison est plus jeune."""
    s = x["series"]
    if not s:
        return None
    before = [p for p in s if p["d"] <= week_start(as_of)]
    ref = (before[-1] if before else s[0])["v"]
    return (s[-1]["v"] / ref - 1) * 100 if ref else None


def compose_week(d: dict) -> str:
    """Bilan du week-end : où on en est, ce qui a marché, ce qui est prêt pour lundi."""
    s, f, b, day = d["season"], _flag(d), _bench(d), d["as_of"]
    lines = ["<b>Sorel Capital — bilan de la semaine</b>", f"Jour {s['day']} sur {s['days_total']}, clôture du {_day(day)}", ""] + _value(d)
    lines += [f"Cette semaine : {_p(week_pct(f, day))}, contre {_p(week_pct(b, day))} pour le S&amp;P 500 gardé", "",
              "<b>Classement net d'impôts</b> (cette semaine)"]
    lines += [f"{x['rank']}. {html.escape(x['name'])} : {_p(x['net_pct'])} ({_p(week_pct(x, day), 1)})" for x in _ranked(d)]
    lines += _assets(d)
    n = sum(t["date"] > week_start(day) and t["side"] in ("ACHAT", "VENTE") and t["strategy"] != b["id"] for t in d["trades"])
    ready = _ready(d)
    hits = [a for a in d.get("attacks", []) if a["date"] > week_start(day)]
    if hits:
        fixed = sum(a["status"] == "réparée" for a in hits)
        lines += ["", f"Attaques contre le projet : {len(hits)}, dont {fixed} faille{'s' if fixed > 1 else ''} réparée{'s' if fixed > 1 else ''}."]
    lines += ["", f"Ordres passés cette semaine : {n}." if n else "Aucun ordre cette semaine."] + ready
    if not ready:
        lines += ["Rien à changer : on garde tout."] + _watch(d)
    return "\n".join(lines + _foot(d))


def compose_final(d: dict) -> str:
    """Fin de saison : le verdict de chaque stratégie."""
    lines = [f"<b>Sorel Capital — fin de la {d['season']['name']} : les verdicts</b>"] + _value(d) + [""]
    lines += [f"{x['rank']}. {html.escape(x['name'])} : {_p(x['net_pct'])} net. <b>{html.escape(x['verdict']['label'])}</b>" for x in _ranked(d)] + _assets(d)
    lines += ["", "Règles fixées avant le départ : le passé et la saison en direct comptent tous les deux. Deux mois seuls ne prouvent pas tout."]
    return "\n".join(lines + _foot(d))


def compose_alert(d: dict) -> str:
    return "\n".join(["<b>Sorel Capital — à surveiller</b>", _errors(d, 600),
                      "", "Les portefeuilles restent en l'état et le robot réessaie à chaque exécution."])


# ---------------------------------------------------------------- quand écrire
def daytime(now: datetime) -> bool:
    return DAYTIME[0] <= now.astimezone(ROME).hour < DAYTIME[1]


def plan(state: dict, d: dict, journal, orders: int, now: datetime) -> list[tuple[str, str, str]]:
    """Messages à envoyer maintenant : (case à mémoriser, valeur, texte)."""
    s, t, day = d["season"], now.astimezone(ROME), daytime(now)
    if s["status"] == "terminée":
        return [] if state.get("final_sent") == s["id"] else [("final_sent", s["id"], compose_final(d))]
    decided = {j["strategy"] for j in journal if j["kind"] == "decision"}
    moves = any(x["id"] in decided and (x["pending"] or {}).get("orders") for x in d["strategies"] if not x["benchmark"])
    week, today = "{}-S{:02d}".format(*t.isocalendar()[:2]), t.date().isoformat()
    state["unsent"] = bool(orders or moves or state.get("unsent"))
    if t.weekday() >= 5 and s["sessions"] and state.get("last_week") != week:      # le bilan de midi dira tout, en un seul message
        return [("last_week", week, compose_week(d))] if day else []
    out = [("unsent", "", compose(d, journal))] if state["unsent"] else []
    if day and not d["health"]["ok"] and state.get("last_alert") != today:
        out.append(("last_alert", today, compose_alert(d)))
    return out


def deliver(state: dict, d: dict, journal, orders: int, now: datetime):
    """Envoie ce qui doit l'être. Un message refusé est renvoyé à la prochaine exécution."""
    for key, value, text in plan(state, d, journal, orders, now):
        ok = send(text, quiet=not daytime(now))
        if ok and key in ("unsent", "last_week"):
            state["unsent"] = False
        if ok and key != "unsent":
            state[key] = value
        state["telegram"] = {"ts": now.isoformat(timespec="seconds"), "status": last_status}


def send(text: str, quiet: bool = False) -> bool:
    global last_status
    token, chat = os.environ.get("TELEGRAM_BOT_TOKEN"), os.environ.get("TELEGRAM_CHAT_ID")
    if not token or not chat:
        log.info("Telegram non configuré : message non envoyé")
        last_status = "non configuré"
        return False
    try:
        r = requests.post(f"https://api.telegram.org/bot{token}/sendMessage", timeout=20,
                          json={"chat_id": chat, "text": text[:4000], "parse_mode": "HTML", "disable_web_page_preview": True,
                                "disable_notification": quiet})
    except requests.RequestException as e:
        log.warning("Envoi Telegram impossible (%s)", type(e).__name__)
        last_status = f"échec réseau ({type(e).__name__})"
        return False
    if r.status_code != 200:
        log.warning("Telegram a refusé le message (HTTP %s)", r.status_code)
        last_status = f"refusé par Telegram (HTTP {r.status_code})"
        return False
    last_status = "envoyé sans son" if quiet else "envoyé"
    return True
