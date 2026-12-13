"""Données de marché réelles (Yahoo Finance). Jamais de prix inventé : une donnée absente = pas d'ordre."""
from __future__ import annotations

import logging
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

import pandas as pd

from . import config

log = logging.getLogger("sorel.data")
NY = ZoneInfo("America/New_York")
US_CLOSE_SETTLED = (16, 20)   # heure de New York après laquelle la clôture du jour est considérée définitive


@dataclass
class Market:
    """Historique quotidien par actif + l'instant de l'exécution."""
    bars: dict[str, pd.DataFrame]       # colonnes : Open, High, Low, Close, Dividends, sma200, r252
    now: datetime                       # instant de l'exécution (UTC)
    source: str = "Yahoo Finance"

    def completed(self, symbol: str) -> pd.DataFrame:
        """Barres terminées : pour le bitcoin, on exclut la journée UTC en cours ; pour les ETF US,
        la séance du jour n'est retenue qu'après la clôture de New York."""
        df = self.bars.get(symbol)
        if df is None or df.empty:
            return pd.DataFrame()
        if config.ASSETS[symbol]["market"] == "crypto":
            cutoff = pd.Timestamp(self.now.date())
            return df[df.index < cutoff]
        now_ny = self.now.astimezone(NY)
        today = pd.Timestamp(now_ny.date())
        settled = (now_ny.hour, now_ny.minute) >= US_CLOSE_SETTLED
        return df[df.index <= today] if settled else df[df.index < today]

    def last_bar(self, symbol: str):
        df = self.completed(symbol)
        return None if df.empty else df.iloc[-1]

    def last_date(self, symbol: str):
        df = self.completed(symbol)
        return None if df.empty else df.index[-1]

    def live_price(self, symbol: str) -> tuple[float, str] | tuple[None, None]:
        """Dernier prix connu (barre en cours comprise) — sert à valoriser et à exécuter le bitcoin."""
        df = self.bars.get(symbol)
        if df is None or df.empty:
            return None, None
        px = float(df["Close"].iloc[-1])
        if not _valid(px):
            return None, None
        return px, df.index[-1].strftime("%Y-%m-%d")

    def first_bar_after(self, symbol: str, day: pd.Timestamp):
        """Première séance terminée après `day` (pour exécuter un ordre à l'ouverture suivante)."""
        df = self.completed(symbol)
        nxt = df[df.index > day]
        return None if nxt.empty else (nxt.index[0], nxt.iloc[0])


def _valid(x) -> bool:
    try:
        return x is not None and float(x) > 0 and float(x) == float(x)
    except (TypeError, ValueError):
        return False


def add_features(df: pd.DataFrame) -> pd.DataFrame:
    """Moyenne 200 jours sur le prix ; rendements sur le rendement total (dividendes réinvestis),
    sinon un ETF obligataire qui verse 4 % par an paraîtrait perdant à tort."""
    df = df.copy()
    df["sma200"] = df["Close"].rolling(200, min_periods=200).mean()
    growth = (df["Close"] + df["Dividends"]) / df["Close"].shift(1)
    df["tr"] = growth.fillna(1.0).cumprod()
    for n in (5, 21, 63, 252):
        df[f"r{n}"] = df["tr"] / df["tr"].shift(n) - 1
    df["vol21"] = df["Close"].pct_change().rolling(21).std() * (252 ** 0.5)
    return df


def clean(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    idx = pd.to_datetime(df.index)
    if getattr(idx, "tz", None) is not None:
        idx = idx.tz_localize(None)
    df.index = idx.normalize()
    df = df[~df.index.duplicated(keep="last")].sort_index()
    for col in ("Open", "High", "Low", "Close"):
        df = df[pd.to_numeric(df[col], errors="coerce") > 0]
    if "Dividends" not in df:
        df["Dividends"] = 0.0
    df["Dividends"] = pd.to_numeric(df["Dividends"], errors="coerce").fillna(0.0)
    return df[["Open", "High", "Low", "Close", "Dividends"]].astype(float)


def fetch(symbols: list[str] | None = None, start: str | None = None, retries: int = 3) -> Market:
    """Télécharge l'historique quotidien (prix réels non ajustés des dividendes + dividendes versés)."""
    import yfinance as yf  # import tardif : les tests n'en ont pas besoin

    symbols = symbols or list(config.ASSETS)
    start = start or config.HISTORY_START
    bars: dict[str, pd.DataFrame] = {}
    last_err = None
    for attempt in range(retries):
        missing = [s for s in symbols if s not in bars]
        if not missing:
            break
        try:
            raw = yf.download(missing, start=start, auto_adjust=False, actions=True, progress=False,
                              group_by="ticker", threads=True)
            for s in missing:
                try:
                    df = raw[s] if len(missing) > 1 else raw
                    if isinstance(df.columns, pd.MultiIndex):
                        df = df.droplevel(0, axis=1)
                    df = clean(df.dropna(how="all"))
                    if len(df) > 50:
                        bars[s] = add_features(df)
                except Exception as e:  # un actif manquant n'empêche pas les autres
                    last_err = e
        except Exception as e:
            last_err = e
        if len(bars) < len(symbols):
            time.sleep(5 * (attempt + 1))
    absent = [s for s in symbols if s not in bars]
    if absent:
        log.warning("Données absentes pour %s (%s)", absent, type(last_err).__name__ if last_err else "vide")
    return Market(bars=bars, now=datetime.now(timezone.utc))
