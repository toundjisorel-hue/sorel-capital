"""Labo de Sorel Capital : outils communs pour attaquer les stratégies sur de vraies données.
Même moteur que la saison (règles, frais, impôts). Aucune donnée du robot n'est lue ni modifiée ici."""
from __future__ import annotations

import os
import pickle
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from sorel import backtest, config  # noqa: E402

config.TRENDS.setdefault("nasdaq", {"signal": "QQQ", "n": 200, "band": 0.03})     # thermomètre de recherche, plus utilisé par la saison

EXEC = 2      # décidé à la clôture du jour J, exécuté à la clôture de J+1 : le rendement compte à partir de J+2 (même règle que le banc d'essai)
CACHE = Path(os.environ.get("SOREL_LABO_CACHE", "/tmp/sorel_labo_prix.pkl"))


def history() -> dict[str, pd.DataFrame]:
    """Historique Yahoo complet, gardé en local (à effacer pour le rafraîchir)."""
    if CACHE.exists():
        return pickle.loads(CACHE.read_bytes())
    h = backtest.download()
    CACHE.write_bytes(pickle.dumps(h))
    return h


def bench() -> backtest.Bench:
    return backtest.Bench(history())


def decisions(b: backtest.Bench, sid: str) -> list[tuple[int, dict]]:
    s = config.strategy(sid)
    return b.rotation() if s["kind"] == "rotation" else b.mix(s["parts"])


def rules() -> list[str]:
    """Stratégies à règles, sans les gérants IA (leur passé ne peut pas être rejoué honnêtement)."""
    return [s["id"] for s in config.STRATEGIES if s["kind"] != "ai"]


def curves(b: backtest.Bench, ids: list[str], start: str) -> pd.DataFrame:
    return pd.DataFrame({i: b.run(decisions(b, i), start)["curve"] for i in ids})


def cagr(first: float, last: float, days: int) -> float:
    return (last / first) ** (252 / days) - 1


def drawdown(v: np.ndarray) -> float:
    return float((v / np.maximum.accumulate(v) - 1).min())
