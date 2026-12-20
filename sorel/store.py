"""Persistance lisible et vérifiable : JSON + CSV versionnés dans Git à chaque exécution."""
from __future__ import annotations

import csv
import json
import os
import tempfile
from pathlib import Path

import pandas as pd

from . import config

STATE = "state.json"
TRADES = "trades.csv"
EQUITY = "equity.csv"
JOURNAL = "journal.jsonl"
RUNS = "runs.jsonl"
IT_TRADES = "italia_trades.csv"      # version achetable en Italie (euros)
IT_EQUITY = "italia_equity.csv"
TRADE_FIELDS = ["run", "date", "strategy", "symbol", "side", "qty", "price", "market_price", "notional",
                "fee", "realized", "reason", "source"]
IT_TRADE_FIELDS = ["run", "date", "strategy", "symbol", "side", "qty", "price", "market_price", "notional",
                   "fee", "realized", "tax", "carry", "reason", "source"]


def _dir() -> Path:
    d = Path(os.environ.get("SOREL_DATA_DIR", config.DATA_DIR))
    d.mkdir(parents=True, exist_ok=True)
    return d


def _atomic_write(path: Path, text: str):
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=path.name, suffix=".tmp")
    with os.fdopen(fd, "w", encoding="utf-8", newline="") as f:
        f.write(text)
    os.replace(tmp, path)


def load_state() -> dict | None:
    p = _dir() / STATE
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None


def save_state(state: dict):
    _atomic_write(_dir() / STATE, json.dumps(state, ensure_ascii=False, indent=1, sort_keys=True))


def _append_csv(name: str, fields: list[str], fills, run_ts: str):
    if not fills:
        return
    p = _dir() / name
    new = not p.exists()
    with p.open("a", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        if new:
            w.writeheader()
        for fl in fills:
            row = fl.row()
            row["run"] = run_ts
            w.writerow({k: row.get(k, "") for k in fields})


def _read_csv(name: str) -> list[dict]:
    p = _dir() / name
    if not p.exists():
        return []
    with p.open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def append_trades(fills, run_ts: str):
    _append_csv(TRADES, TRADE_FIELDS, fills, run_ts)


def read_trades() -> list[dict]:
    return _read_csv(TRADES)


def append_it_trades(fills, run_ts: str):
    _append_csv(IT_TRADES, IT_TRADE_FIELDS, fills, run_ts)


def read_it_trades() -> list[dict]:
    return _read_csv(IT_TRADES)


def upsert_equity(rows: list[dict]):
    p = _dir() / EQUITY
    df = pd.read_csv(p) if p.exists() else pd.DataFrame()
    new = pd.DataFrame(rows)
    if not df.empty:
        keys = set(zip(new["date"], new["strategy"]))
        df = df[[(d, s) not in keys for d, s in zip(df["date"], df["strategy"])]]
    out = pd.concat([df, new], ignore_index=True).sort_values(["date", "strategy"])
    _atomic_write(p, out.to_csv(index=False))


def read_equity() -> pd.DataFrame:
    p = _dir() / EQUITY
    return pd.read_csv(p) if p.exists() else pd.DataFrame()


def write_equity(df: pd.DataFrame, name: str = EQUITY):
    """Réécrit le registre de valorisation (reconstruit séance par séance à partir du registre des ordres)."""
    if df is None or df.empty:
        return
    _atomic_write(_dir() / name, df.to_csv(index=False))


def read_it_equity() -> pd.DataFrame:
    p = _dir() / IT_EQUITY
    return pd.read_csv(p) if p.exists() else pd.DataFrame()


def append_jsonl(name: str, entries: list[dict]):
    if not entries:
        return
    with (_dir() / name).open("a", encoding="utf-8") as f:
        for e in entries:
            f.write(json.dumps(e, ensure_ascii=False) + "\n")


def read_jsonl(name: str, last: int | None = None) -> list[dict]:
    p = _dir() / name
    if not p.exists():
        return []
    lines = p.read_text(encoding="utf-8").splitlines()
    if last:
        lines = lines[-last:]
    out = []
    for line in lines:
        try:
            out.append(json.loads(line))
        except json.JSONDecodeError:
            continue
    return out


def _journal_key(j: dict) -> tuple:
    return (j.get("date"), j.get("strategy"), j.get("kind"), j.get("text"))


def dedupe_journal(entries: list[dict]) -> list[dict]:
    """Retire les notes répétées à l'identique le même jour (garde la première)."""
    seen, out = set(), []
    for j in entries:
        key = _journal_key(j)
        if key not in seen:
            seen.add(key)
            out.append(j)
    return out


def unseen_journal(entries: list[dict]) -> list[dict]:
    """Notes absentes du journal : une 2e exécution le même jour ne répète pas les mêmes décisions."""
    known = {_journal_key(j) for j in read_jsonl(JOURNAL, last=500)}
    return [j for j in dedupe_journal(entries) if _journal_key(j) not in known]
