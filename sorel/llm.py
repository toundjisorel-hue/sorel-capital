"""Cascade LLM gratuite : Groq → Gemini → OpenRouter. Les clés viennent des secrets GitHub."""
from __future__ import annotations

import json
import logging
import os
import re

import requests

log = logging.getLogger("sorel.llm")
TIMEOUT = 60

GROQ_MODEL = os.environ.get("GROQ_MODEL", "qwen/qwen3.8-27b")
GEMINI_MODEL = os.environ.get("GEMINI_MODEL", "gemini-2.5-flash")
OPENROUTER_MODEL = os.environ.get("OPENROUTER_MODEL", "meta-llama/llama-3.3-70b-instruct")


def _openai_style(url: str, key: str, model: str, system: str, prompt: str, extra_headers=None) -> str | None:
    headers = {"Authorization": f"Bearer {key}", "Content-Type": "application/json", **(extra_headers or {})}
    r = requests.post(url, headers=headers, timeout=TIMEOUT, json={
        "model": model, "temperature": 0.2, "max_tokens": 2500,
        "messages": [{"role": "system", "content": system}, {"role": "user", "content": prompt}]})
    if r.status_code != 200:
        log.warning("%s HTTP %s", model, r.status_code)
        return None
    choice = r.json()["choices"][0]
    return None if choice.get("finish_reason") == "length" else choice["message"]["content"]


def _groq(system, prompt):
    key = os.environ.get("GROQ_API_KEY")
    return _openai_style("https://api.groq.com/openai/v1/chat/completions", key, GROQ_MODEL, system, prompt) if key else None


def _gemini(system, prompt):
    key = os.environ.get("GEMINI_API_KEY")
    if not key:
        return None
    r = requests.post(f"https://generativelanguage.googleapis.com/v1beta/models/{GEMINI_MODEL}:generateContent",
                      headers={"Content-Type": "application/json", "x-goog-api-key": key}, timeout=TIMEOUT,
                      json={"contents": [{"parts": [{"text": f"{system}\n\n{prompt}"}]}],
                            "generationConfig": {"temperature": 0.2, "maxOutputTokens": 2500,
                                                 "responseMimeType": "application/json"}})
    if r.status_code != 200:
        log.warning("Gemini HTTP %s", r.status_code)
        return None
    cand = r.json()["candidates"][0]
    return None if cand.get("finishReason") == "MAX_TOKENS" else cand["content"]["parts"][0]["text"]


def _openrouter(system, prompt):
    key = os.environ.get("OPENROUTER_API_KEY")
    return _openai_style("https://openrouter.ai/api/v1/chat/completions", key, OPENROUTER_MODEL, system, prompt,
                         {"HTTP-Referer": "https://github.com/sorel-capital", "X-Title": "Sorel Capital"}) if key else None


def ask_json(system: str, prompt: str) -> tuple[dict | None, str | None]:
    """Renvoie (réponse JSON, nom du modèle) ou (None, None) si aucun modèle n'a répondu proprement."""
    for name, fn in (("Groq " + GROQ_MODEL, _groq), ("Gemini " + GEMINI_MODEL, _gemini),
                     ("OpenRouter " + OPENROUTER_MODEL, _openrouter)):
        try:
            raw = fn(system, prompt + "\n\nRéponds uniquement avec un objet JSON valide.")
        except requests.RequestException as e:
            log.warning("%s indisponible (%s)", name, type(e).__name__)
            continue
        if not raw:
            continue
        raw = re.sub(r"<think>.*?</think>", "", raw, flags=re.DOTALL)
        m = re.search(r"\{.*\}", raw, flags=re.DOTALL)
        if not m:
            continue
        try:
            return json.loads(m.group(0)), name
        except json.JSONDecodeError:
            log.warning("%s : JSON invalide", name)
    return None, None
