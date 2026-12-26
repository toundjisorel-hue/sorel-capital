"""Cascade de modèles gratuits : Groq (deux modèles, chacun son quota) → Gemini → OpenRouter.
Les clés viennent des secrets GitHub et n'apparaissent jamais dans les journaux."""
from __future__ import annotations

import json
import logging
import os
import re
import time

import requests

log = logging.getLogger("sorel.llm")
TIMEOUT = 90
MAX_WAIT = 65          # secondes : au-delà, ce n'est plus le quota par minute mais celui du jour, on change de modèle
_sleep = time.sleep


def _models(env: str, default: str) -> list[str]:
    return [m.strip() for m in (os.environ.get(env) or default).split(",") if m.strip()]


GROQ_MODELS = _models("GROQ_MODEL", "qwen/qwen3.8-27b,openai/gpt-oss-120b")
GEMINI_MODELS = _models("GEMINI_MODEL", "gemini-3.8-flash,gemini-3.5-flash-lite")
OPENROUTER_MODELS = _models("OPENROUTER_MODEL", "openrouter/free")


def _wait_of(r) -> float | None:
    """Délai demandé par le service (en-tête « retry-after », en secondes)."""
    try:
        s = float(r.headers.get("retry-after", ""))
    except (TypeError, ValueError):
        return None
    return s if 0 <= s <= MAX_WAIT else None


def _code(r) -> str:
    """Motif court d'un refus, sans le message complet : les journaux de GitHub sont publics."""
    try:
        e = r.json().get("error") or {}
        c = str(e.get("code") or e.get("status") or e.get("type") or "")
    except (ValueError, AttributeError):
        return ""
    return re.sub(r"[^A-Za-z0-9_ -]", "", c)[:40]


def _post(name: str, url: str, headers: dict, body: dict) -> dict | None:
    """Une question. Quota par minute atteint (deux gérants décident à la suite) : on patiente puis on réessaie une fois."""
    for attempt in (1, 2):
        r = requests.post(url, headers={"Content-Type": "application/json", **headers}, timeout=TIMEOUT, json=body)
        if r.status_code == 200:
            return r.json()
        wait = _wait_of(r) if r.status_code == 429 and attempt == 1 else None
        if wait is None:
            log.warning("%s : refus HTTP %s %s", name, r.status_code, _code(r))
            return None
        log.info("%s : quota par minute atteint, nouvel essai dans %.0f s", name, wait + 1)
        _sleep(wait + 1)
    return None


def _openai_style(name: str, url: str, key: str, model: str, system: str, prompt: str, extra: dict | None = None) -> str | None:
    d = _post(name, url, {"Authorization": f"Bearer {key}", **(extra or {})}, {
        "model": model, "temperature": 0.2, "max_tokens": 2500,
        "messages": [{"role": "system", "content": system}, {"role": "user", "content": prompt}]})
    if d is None:
        return None
    choice = d["choices"][0]
    return None if choice.get("finish_reason") == "length" else choice["message"]["content"]


def _groq(name, model, system, prompt):
    key = os.environ.get("GROQ_API_KEY")
    return _openai_style(name, "https://api.groq.com/openai/v1/chat/completions", key, model, system, prompt) if key else None


def _gemini(name, model, system, prompt):
    key = os.environ.get("GEMINI_API_KEY")
    if not key:
        return None
    d = _post(name, f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent", {"x-goog-api-key": key},
              {"contents": [{"parts": [{"text": f"{system}\n\n{prompt}"}]}],
               "generationConfig": {"temperature": 0.2, "maxOutputTokens": 8000, "responseMimeType": "application/json"}})
    if d is None:
        return None
    cand = d["candidates"][0]
    if cand.get("finishReason") == "MAX_TOKENS":
        return None
    return "".join(p.get("text", "") for p in cand["content"]["parts"] if not p.get("thought"))


def _openrouter(name, model, system, prompt):
    key = os.environ.get("OPENROUTER_API_KEY")
    return _openai_style(name, "https://openrouter.ai/api/v1/chat/completions", key, model, system, prompt,
                         {"HTTP-Referer": "https://github.com/sorel-capital", "X-Title": "Sorel Capital"}) if key else None


def chain() -> list[tuple[str, str, object]]:
    return ([("Groq", m, _groq) for m in GROQ_MODELS] + [("Gemini", m, _gemini) for m in GEMINI_MODELS]
            + [("OpenRouter", m, _openrouter) for m in OPENROUTER_MODELS])


def _parse(raw: str) -> dict | None:
    """Objet JSON contenu dans la réponse, une fois le raisonnement éventuel retiré."""
    raw = re.sub(r"<think>.*?</think>", "", raw, flags=re.DOTALL)
    m = re.search(r"\{.*\}", raw, flags=re.DOTALL)
    if not m:
        return None
    try:
        d = json.loads(m.group(0))
    except json.JSONDecodeError:
        return None
    return d if isinstance(d, dict) else None


def ask_json(system: str, prompt: str, check=None) -> tuple[dict | None, str | None]:
    """Renvoie (réponse JSON, nom du modèle) ou (None, None) si aucun modèle n'a répondu proprement.
    `check` : contrôle de la réponse ; si elle ne le passe pas, on interroge le modèle suivant."""
    for service, model, fn in chain():
        name = f"{service} {model}"
        try:
            raw = fn(name, model, system, prompt + "\n\nRéponds uniquement avec un objet JSON valide.")
        except requests.RequestException as e:
            log.warning("%s indisponible (%s)", name, type(e).__name__)
            continue
        except (KeyError, IndexError, TypeError, AttributeError, ValueError) as e:
            log.warning("%s : réponse illisible (%s)", name, type(e).__name__)
            continue
        if not raw:
            continue
        d = _parse(raw)
        if d is None or (check and not check(d)):
            log.warning("%s : réponse inutilisable, modèle suivant", name)
            continue
        return d, name
    return None, None
