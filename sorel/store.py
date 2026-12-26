"""Persistance lisible et vérifiable : JSON et CSV versionnés dans Git à chaque exécution."""
from __future__ import annotations

import csv
import json
import os
import tempfile
from pathlib import Path

import pandas as pd

from . import config

STATE, TRADES, EQUITY = "state.json", "ordres.csv", "valeur.csv"
JOURNAL, RUNS, HISTORY, REPAIRS = "journal.jsonl", "runs.jsonl", "historique.json", "cours_recoupes.json"
TRADE_FIELDS = ["run", "date", "strategy", "asset", "side", "product", "isin", "qty", "price", "market_price", "amount", "fee",
                "realized", "tax", "carry", "carry_btc", "reason", "source"]


def folder() -> Path:
    d = Path(os.environ.get("SOREL_DATA_DIR", config.DATA_DIR))
    d.mkdir(parents=True, exist_ok=True)
    return d


def _atomic(path: Path, text: str):
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=path.name, suffix=".tmp")
    with os.fdopen(fd, "w", encoding="utf-8", newline="") as f:
        f.write(text)
    os.replace(tmp, path)


def load_json(name: str, default=None):
    p = folder() / name
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else default


def save_json(name: str, data):
    _atomic(folder() / name, json.dumps(data, ensure_ascii=False, indent=1, sort_keys=True))


def append_trades(fills, run_ts: str):
    if not fills:
        return
    p = folder() / TRADES
    new = not p.exists()
    with p.open("a", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=TRADE_FIELDS)
        if new:
            w.writeheader()
        for fl in fills:
            w.writerow({k: {**fl.row(), "run": run_ts}.get(k, "") for k in TRADE_FIELDS})


def read_trades() -> list[dict]:
    p = folder() / TRADES
    if not p.exists():
        return []
    with p.open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def read_equity() -> pd.DataFrame:
    p = folder() / EQUITY
    return pd.read_csv(p) if p.exists() else pd.DataFrame()


def write_equity(df: pd.DataFrame):
    if df is not None and not df.empty:
        _atomic(folder() / EQUITY, df.to_csv(index=False))


def append_jsonl(name: str, entries: list[dict]):
    if entries:
        with (folder() / name).open("a", encoding="utf-8") as f:
            f.writelines(json.dumps(e, ensure_ascii=False) + "\n" for e in entries)


def read_jsonl(name: str, last: int | None = None) -> list[dict]:
    p = folder() / name
    if not p.exists():
        return []
    lines = p.read_text(encoding="utf-8").splitlines()
    out = []
    for line in lines[-last:] if last else lines:
        try:
            out.append(json.loads(line))
        except json.JSONDecodeError:
            continue
    return out


def unseen(entries: list[dict]) -> list[dict]:
    """Notes absentes du journal : une 2e exécution le même jour ne répète rien."""
    def key(j):
        return j.get("date"), j.get("strategy"), j.get("kind"), j.get("text")
    known, out = {key(j) for j in read_jsonl(JOURNAL, last=500)}, []
    for j in entries:
        if key(j) not in known:
            known.add(key(j))
            out.append(j)
    return out
