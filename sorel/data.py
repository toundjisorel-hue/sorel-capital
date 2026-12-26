"""Données de marché réelles (Yahoo Finance). Jamais de prix inventé : une donnée absente = pas d'ordre.

Chaque cotation européenne journalière est recoupée avec les données horaires : Yahoo laisse parfois des trous de
plusieurs jours, ou affiche une journée fausse (volume nul, prix périmé). Dans ces cas, la journée est reconstituée à
partir des vrais échanges heure par heure."""
from __future__ import annotations

import logging
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

import pandas as pd

from . import config

log = logging.getLogger("sorel.data")
NY = ZoneInfo("America/New_York")
ROME = ZoneInfo("Europe/Rome")
US_CLOSE_SETTLED = (16, 20)   # heure de New York après laquelle la clôture du jour est définitive
MAX_GAP = 0.015               # au-delà de 1,5 % d'écart entre les deux sources, on croit les échanges heure par heure
CRYPTO = ("BTC-USD", "BTC-EUR")


def _kind(ticker: str) -> str:
    if ticker in CRYPTO:
        return "crypto"
    if ticker == config.FX:
        return "fx"
    return "eu" if ticker.endswith((".DE", ".MI", ".PA")) else "us"


def _valid(x) -> bool:
    try:
        return x is not None and float(x) > 0 and float(x) == float(x)
    except (TypeError, ValueError):
        return False


@dataclass
class Market:
    """Historique quotidien par ticker, prix horaires du bitcoin et instant de l'exécution."""
    bars: dict[str, pd.DataFrame]
    now: datetime
    hourly_btc: pd.Series | None = None          # prix d'ouverture de chaque heure, index à l'heure de Rome
    repaired: dict[str, list[str]] = field(default_factory=dict)
    source: str = "Yahoo Finance"

    def completed(self, ticker: str) -> pd.DataFrame:
        """Séances terminées seulement : jamais une journée en cours."""
        df = self.bars.get(ticker)
        if df is None or df.empty:
            return pd.DataFrame()
        kind = _kind(ticker)
        if kind in ("crypto", "fx"):
            return df[df.index < pd.Timestamp(self.now.astimezone(timezone.utc).date())]
        if kind == "eu":
            local, settled_at = self.now.astimezone(ROME), config.SETTLED
        else:
            local, settled_at = self.now.astimezone(NY), US_CLOSE_SETTLED
        today = pd.Timestamp(local.date())
        settled = (local.hour, local.minute) >= settled_at
        return df[df.index <= today] if settled else df[df.index < today]

    def last_date(self, ticker: str) -> str | None:
        df = self.completed(ticker)
        return None if df.empty else df.index[-1].strftime("%Y-%m-%d")

    def last_bar(self, ticker: str):
        df = self.completed(ticker)
        return None if df.empty else df.iloc[-1]

    def sessions(self, start: str) -> list[str]:
        """Séances de Xetra terminées depuis `start`, jusqu'au dernier jour de la saison : après, tout est figé."""
        df = self.completed(config.CALENDAR)
        return [d.strftime("%Y-%m-%d") for d in df.index if pd.Timestamp(start) <= d <= pd.Timestamp(config.SEASON["end"])]

    # ------------------------------------------------------------------ prix des produits, en euros
    def open_price(self, asset: str, day: str) -> tuple[float, str] | None:
        """Prix d'ouverture (9 h, heure de Rome) du produit le jour `day`, avec sa source ; None s'il n'a pas coté."""
        ticker, d = config.ASSETS[asset]["ticker"], pd.Timestamp(day)
        y, m, dd = day.split("-")
        fr = f"{dd}/{m}/{y}"
        if _kind(ticker) == "crypto":
            if self.hourly_btc is not None:
                at = pd.Timestamp(year=int(y), month=int(m), day=int(dd), hour=config.OPEN_HOUR, tz=ROME)
                s = self.hourly_btc
                near = s[(s.index >= at) & (s.index < at + pd.Timedelta(hours=2))]
                if len(near) and _valid(near.iloc[0]):
                    return float(near.iloc[0]), f"prix du bitcoin le {fr} à {near.index[0].strftime('%H h')} (Yahoo Finance)"
            df = self.bars.get(ticker)
            if df is not None and d in df.index and _valid(df.loc[d, "Open"]):
                return float(df.loc[d, "Open"]), f"prix du bitcoin le {fr} à 0 h UTC (Yahoo Finance)"
            return None
        df = self.completed(ticker)
        if df.empty or d not in df.index:
            return None
        row = df.loc[d]
        if not _valid(row["Open"]) or not (row.get("Volume", 1) > 0):
            return None
        note = ", recoupé heure par heure" if day in self.repaired.get(ticker, []) else ""
        return float(row["Open"]), f"ouverture de Xetra le {fr} (Yahoo Finance{note})"

    def close_price(self, asset: str, day: str) -> float | None:
        """Clôture du jour `day`, ou de la dernière séance avant. Bitcoin : clôture du jour UTC, ou prix en direct."""
        ticker, d = config.ASSETS[asset]["ticker"], pd.Timestamp(day)
        df = self.bars.get(ticker) if _kind(ticker) == "crypto" else self.completed(ticker)
        if df is None or df.empty:
            return None
        df = df[df.index <= d]
        if df.empty:
            return None
        px = df["Close"].iloc[-1]
        return float(px) if _valid(px) else None

    def fx_asof(self, day: str) -> float | None:
        df = self.bars.get(config.FX)
        if df is None or df.empty:
            return None
        df = df[df.index <= pd.Timestamp(day)]
        return float(df["Close"].iloc[-1]) if len(df) else None


# ---------------------------------------------------------------- nettoyage et recoupement
def clean(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    idx = pd.to_datetime(df.index)
    if getattr(idx, "tz", None) is not None:
        idx = idx.tz_localize(None)
    df.index = idx.normalize()
    df = df[~df.index.duplicated(keep="last")].sort_index()
    for col in ("Open", "High", "Low", "Close"):
        df = df[pd.to_numeric(df[col], errors="coerce") > 0]
    for col in ("Dividends", "Volume", "Stock Splits"):
        df[col] = pd.to_numeric(df[col], errors="coerce").fillna(0.0) if col in df else 0.0
    df = unsplit(df.astype({c: float for c in ("Open", "High", "Low", "Close")}))
    return df[["Open", "High", "Low", "Close", "Dividends", "Volume"]].astype(float)


def unsplit(df: pd.DataFrame) -> pd.DataFrame:
    """Division de titre : Yahoo ne corrige pas toujours les prix d'avant (Nasdaq ×2 divisé par 200 le 09/07/2026).
    Si le prix a vraiment chuté d'autant ce jour-là, l'historique précédent est ramené à la nouvelle échelle."""
    for day in df.index[df["Stock Splits"] > 0]:
        ratio, i = float(df.loc[day, "Stock Splits"]), df.index.get_loc(day)
        if i == 0 or ratio == 1:
            continue
        if abs(df["Close"].iloc[i - 1] / df["Close"].iloc[i] / ratio - 1) < 0.35:
            cols = [df.columns.get_loc(c) for c in ("Open", "High", "Low", "Close", "Dividends")]
            df.iloc[:i, cols] = df.iloc[:i, cols] / ratio
    return df


def add_features(df: pd.DataFrame) -> pd.DataFrame:
    """Moyenne 200 jours sur le prix ; rendements sur le rendement total (dividendes réinvestis)."""
    df = df.copy()
    df["sma200"] = df["Close"].rolling(200, min_periods=200).mean()
    growth = (df["Close"] + df["Dividends"]) / df["Close"].shift(1)
    df["tr"] = growth.fillna(1.0).cumprod()
    for n in (5, 21, 63, 126, 252):
        df[f"r{n}"] = df["tr"] / df["tr"].shift(n) - 1
    df["vol21"] = df["Close"].pct_change().rolling(21).std() * (252 ** 0.5)
    return df


def daily_from_hourly(hourly: pd.DataFrame) -> pd.DataFrame:
    """Journées reconstituées à partir des échanges heure par heure (index : jour)."""
    h = hourly.dropna(subset=["Open", "Close"])
    if h.empty:
        return pd.DataFrame(columns=["Open", "High", "Low", "Close", "Volume"])
    idx = h.index.tz_convert(ROME) if h.index.tz is not None else h.index
    day = pd.to_datetime(idx.date)
    g = h.groupby(day)
    return pd.DataFrame({"Open": g["Open"].first(), "High": g["High"].max(), "Low": g["Low"].min(),
                         "Close": g["Close"].last(), "Volume": g["Volume"].sum()})


def repair(daily: pd.DataFrame, hourly: pd.DataFrame) -> tuple[pd.DataFrame, list[str]]:
    """Recoupe les journées avec les échanges horaires. Une journée absente, sans volume ou dont la clôture s'écarte
    de plus de 1,5 % des vrais échanges est remplacée. Renvoie (journées corrigées, dates corrigées)."""
    ref = daily_from_hourly(hourly)
    ref = ref[ref["Volume"] > 0]
    if ref.empty:
        return daily, []
    out, fixed = daily.copy(), []
    for day, r in ref.iterrows():
        if day in out.index:
            cur = out.loc[day]
            same = cur["Volume"] > 0 and abs(cur["Close"] / r["Close"] - 1) <= MAX_GAP and abs(cur["Open"] / r["Open"] - 1) <= MAX_GAP
            if same:
                continue
        div = float(out.loc[day, "Dividends"]) if day in out.index else 0.0
        out.loc[day, ["Open", "High", "Low", "Close", "Volume", "Dividends"]] = [r["Open"], r["High"], r["Low"], r["Close"], r["Volume"], div]
        fixed.append(day.strftime("%Y-%m-%d"))
    return out.sort_index(), fixed


def drop_stale(daily: pd.DataFrame) -> pd.DataFrame:
    """Dernier filet quand les données horaires manquent : une journée sans aucun échange n'est pas une séance."""
    return daily[daily["Volume"] > 0]


# ---------------------------------------------------------------- téléchargement
def _batch(yf, tickers: list[str], retries: int, **kw) -> tuple[dict[str, pd.DataFrame], Exception | None]:
    out, err = {}, None
    for attempt in range(retries):
        todo = [t for t in tickers if t not in out]
        if not todo:
            break
        try:
            raw = yf.download(todo, auto_adjust=False, progress=False, group_by="ticker", threads=True, **kw)
            for t in todo:
                try:
                    df = raw[t].dropna(how="all")
                    if len(df):
                        out[t] = df
                except KeyError as e:
                    err = e
        except Exception as e:
            err = e
        if len(out) < len(tickers):
            time.sleep(4 * (attempt + 1))
    return out, err


def reuse(daily: pd.DataFrame, saved: dict[str, list]) -> tuple[pd.DataFrame, list[str]]:
    """Remet les journées déjà reconstituées lors d'une exécution passée : Yahoo n'offre que 60 jours de prix horaires."""
    out, back = daily.copy(), []
    for day, row in (saved or {}).items():
        d = pd.Timestamp(day)
        if d not in out.index or not out.loc[d, "Volume"] > 0:
            out.loc[d, ["Open", "High", "Low", "Close", "Volume", "Dividends"]] = [*row, 0.0]
            back.append(day)
    return out.sort_index(), back


def repaired_rows(market: "Market", since: str) -> dict[str, dict[str, list]]:
    """Journées reconstituées à conserver dans le dépôt, depuis `since`. Jamais la journée en cours : elle est incomplète."""
    out: dict[str, dict[str, list]] = {}
    for t, days in market.repaired.items():
        df = market.completed(t)
        for day in days:
            if day >= since and pd.Timestamp(day) in df.index:
                r = df.loc[pd.Timestamp(day)]
                out.setdefault(t, {})[day] = [round(float(r[k]), 6) for k in ("Open", "High", "Low", "Close", "Volume")]
    return out


def fetch(retries: int = 3, saved: dict | None = None) -> Market:
    """Télécharge les thermomètres (ETF américains, bitcoin en dollars) et les produits achetables en euros."""
    import yfinance as yf  # import tardif : les tests n'en ont pas besoin

    now = datetime.now(timezone.utc)
    bars: dict[str, pd.DataFrame] = {}
    signals, err = _batch(yf, config.signal_tickers() + [config.FX, "BTC-EUR"], retries, start=config.SIGNAL_START, actions=True)
    for t, df in signals.items():
        c = clean(df)
        if len(c) > 20:
            bars[t] = add_features(c)
    products = config.product_tickers()
    daily, err2 = _batch(yf, products, retries, start=config.EU_START, actions=True)
    hourly, _ = _batch(yf, products + ["BTC-EUR"], retries, period="60d", interval="60m")
    repaired: dict[str, list[str]] = {}
    for t in products:
        if t not in daily:
            continue
        d = clean(daily[t])
        fixed: list[str] = []
        if t in hourly:
            d, fixed = repair(d, hourly[t])
        d, back = reuse(d, (saved or {}).get(t, {}))
        if fixed or back:
            repaired[t] = sorted(set(fixed) | set(back))
        d = drop_stale(d)
        if len(d) > 20:
            bars[t] = add_features(d)
    btc = None
    if "BTC-EUR" in hourly:
        h = hourly["BTC-EUR"]["Open"].dropna()
        btc = h.copy()
        btc.index = btc.index.tz_convert(ROME) if btc.index.tz is not None else btc.index.tz_localize("UTC").tz_convert(ROME)
    wanted = config.signal_tickers() + products + [config.FX, "BTC-EUR"]
    absent = [t for t in wanted if t not in bars]
    if absent:
        log.warning("Données absentes : %s (%s)", absent, type(err or err2).__name__ if (err or err2) else "vide")
    recent = sorted({d for v in repaired.values() for d in v if d >= config.SEASON["start"]})
    if recent:
        log.info("Journées européennes recoupées heure par heure : %s", ", ".join(recent))
    return Market(bars=bars, now=now, hourly_btc=btc, repaired=repaired)
