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
ROME = ZoneInfo("Europe/Rome")
US_CLOSE_SETTLED = (16, 20)   # heure de New York après laquelle la clôture du jour est considérée définitive
EU_HISTORY_START = "2026-09-01"


def market_of(symbol: str) -> str:
    if symbol in config.ASSETS:
        return config.ASSETS[symbol]["market"]
    if symbol == config.FX:
        return "fx"
    if config.eu_meta(symbol):
        return "eu"
    return "us"


@dataclass
class Market:
    """Historique quotidien par actif + l'instant de l'exécution."""
    bars: dict[str, pd.DataFrame]       # colonnes : Open, High, Low, Close, Dividends, (Volume), sma200, r252…
    now: datetime                       # instant de l'exécution (UTC)
    source: str = "Yahoo Finance"

    def completed(self, symbol: str) -> pd.DataFrame:
        """Barres terminées : bitcoin sans la journée UTC en cours ; ETF américains après la clôture de New York ;
        cotations européennes après l'enchère de clôture de Milan et Xetra."""
        df = self.bars.get(symbol)
        if df is None or df.empty:
            return pd.DataFrame()
        kind = market_of(symbol)
        if kind in ("crypto", "fx"):
            return df[df.index < pd.Timestamp(self.now.date())]
        if kind == "eu":
            local = self.now.astimezone(ROME)
            today = pd.Timestamp(local.date())
            settled = (local.hour, local.minute) >= config.ITALY["settled"]
            return df[df.index <= today] if settled else df[df.index < today]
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

    def close_asof(self, symbol: str, day) -> float | None:
        """Clôture définitive du jour `day` (ou de la dernière séance avant), jamais une barre en cours."""
        df = self.completed(symbol)
        if df.empty:
            return None
        df = df[df.index <= pd.Timestamp(day)]
        if df.empty:
            return None
        px = float(df["Close"].iloc[-1])
        return px if _valid(px) else None

    def sessions(self, symbol: str, start: str) -> list[str]:
        """Séances terminées depuis `start` (calendrier de valorisation)."""
        df = self.completed(symbol)
        return [d.strftime("%Y-%m-%d") for d in df.index if d >= pd.Timestamp(start)]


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
    for n in (5, 21, 63, 126, 252):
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
    cols = ["Open", "High", "Low", "Close", "Dividends"]
    if "Volume" in df:
        df["Volume"] = pd.to_numeric(df["Volume"], errors="coerce")
        cols.append("Volume")
    return df[cols].astype(float)


def fill_last_close(df: pd.DataFrame, meta: dict, tz: ZoneInfo = ROME) -> pd.DataFrame:
    """Yahoo laisse souvent vide la clôture du dernier jour des cotations européennes alors que le dernier prix
    (celui de l'enchère de clôture) figure dans les métadonnées : on le reprend, s'il date bien de ce jour-là."""
    if df.empty or pd.notna(df["Close"].iloc[-1]):
        return df
    price, when = (meta or {}).get("regularMarketPrice"), (meta or {}).get("regularMarketTime")
    if not _valid(price) or when is None:
        return df
    ts = pd.Timestamp(when, unit="s", tz="UTC") if isinstance(when, (int, float)) else pd.Timestamp(when)
    if ts.tzinfo is None:
        ts = ts.tz_localize("UTC")
    last = pd.Timestamp(df.index[-1])
    last_day = (last.tz_convert(tz) if last.tzinfo else last).date()
    if ts.tz_convert(tz).date() != last_day:
        return df
    df = df.copy()
    i = df.index[-1]
    price = float(price)
    df.loc[i, "Close"] = price
    for col, fn in (("High", max), ("Low", min)):
        cur = df.loc[i, col]
        df.loc[i, col] = fn(float(cur), price) if pd.notna(cur) else price
    if pd.isna(df.loc[i, "Open"]):
        df.loc[i, "Open"] = price
    if "Adj Close" in df:
        df.loc[i, "Adj Close"] = price
    return df


def _download(yf, symbols: list[str], start: str, retries: int, fix_eu: bool) -> tuple[dict, object]:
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
                    df = df.dropna(how="all")
                    if fix_eu and len(df) and pd.isna(df["Close"].iloc[-1]):
                        try:
                            tk = yf.Ticker(s)
                            tk.history(period="5d", auto_adjust=False)
                            df = fill_last_close(df, tk.history_metadata or {})
                        except Exception as e:  # sans métadonnées, la dernière barre est simplement ignorée
                            last_err = e
                    df = clean(df)
                    if len(df) > 20:
                        bars[s] = add_features(df)
                except Exception as e:  # un actif manquant n'empêche pas les autres
                    last_err = e
        except Exception as e:
            last_err = e
        if len(bars) < len(symbols):
            time.sleep(5 * (attempt + 1))
    return bars, last_err


def fetch(symbols: list[str] | None = None, start: str | None = None, retries: int = 3,
          europe: bool = True) -> Market:
    """Télécharge l'historique quotidien (prix réels non ajustés des dividendes + dividendes versés)."""
    import yfinance as yf  # import tardif : les tests n'en ont pas besoin

    symbols = symbols or list(config.ASSETS)
    start = start or config.HISTORY_START
    bars, err = _download(yf, symbols + [config.FX], start, retries, fix_eu=False)
    if europe:
        eu = [m["ticker"] for m in config.EU.values()]
        eu_bars, err2 = _download(yf, eu, max(start, EU_HISTORY_START), retries, fix_eu=True)
        bars.update(eu_bars)
        err = err or err2
        symbols = symbols + eu
    absent = [s for s in symbols if s not in bars]
    if absent:
        log.warning("Données absentes pour %s (%s)", absent, type(err).__name__ if err else "vide")
    return Market(bars=bars, now=datetime.now(timezone.utc))
