"""Banc d'essai historique : les règles de la saison rejouées depuis 2005 en euros, frais Trade Republic et impôts
italiens compris. À lancer à la main (`python -m sorel historique`) ; le résultat est lu par le dashboard.

- Thermomètres : les ETF américains, comme en direct. Décision à la clôture, exécution à la clôture du lendemain (prudent).
- Prix : ETF américains convertis en euros, corrigés des frottements des produits européens (retenue sur les dividendes,
  frais de gestion). Contrôle : S&P 500 ×2 simulé 24,1 % par an contre 23,7 % pour le vrai produit coté à Xetra (2010-2026).
- Bitcoin : compté seulement depuis 2018, pour ne pas gonfler les chiffres avec son envolée des débuts (×50 de 2015 à
  2017) ; avant, sa poche reste sur le compte rémunéré."""
from __future__ import annotations

import logging
from datetime import datetime, timezone

import numpy as np
import pandas as pd

from . import config, store
from .signals import trend_states

log = logging.getLogger("sorel.backtest")
START, BTC_START = "2005-12-01", "2018-01-02"
BUBBLE = ("2000-03-24", "2002-12-31")                          # éclatement de la bulle Internet, du sommet à fin 2002
LONG = {"sp500": "^GSPC", "nasdaq": "^NDX", "or": "GC=F"}      # séries plus anciennes que les ETF, pour cette période seulement
# frottement annuel du produit européen par rapport à l'ETF américain
DRAG = {"sp500": .0025, "nasdaq": .0025, "smallcaps": .003, "monde": .001, "emergents": 0, "oblig10": 0, "oblig20": 0, "or": -.0025,
        "matieres": -.004, "immobilier": .005, "tech": .003, "energie": .006, "finance": .004, "sante": .003, "industrie": .003,
        "conso": .003, "consobase": .005, "services": .006, "materiaux": .004}
BLACK_MONDAY = "1987-10-19"                                    # la pire séance de l'histoire du S&P 500
HORIZONS = (1, 5, 10, 21, 42, 63, 126, 189, 252)


def unspike(s: pd.Series, limit: float = .04) -> pd.Series:
    """Un taux de change ne saute pas de 16 % pour revenir le lendemain : cinq jours faux chez Yahoo en 2008, vérifiés auprès de la BCE."""
    return s.where((s / s.rolling(5, center=True, min_periods=3).median() - 1).abs() <= limit)


class Bench:
    def __init__(self, hist: dict[str, pd.DataFrame]):
        self.h = hist
        self.cal = hist["SPY"].index[hist["SPY"].index >= "2003-12-01"]
        cal, yrs = self.cal, np.arange(len(hist["SPY"].index[hist["SPY"].index >= "2003-12-01"])) / 252
        self.fx = self._fill(unspike(hist[config.FX]["Close"]).dropna())
        bill = self._fill(hist["^IRX"]["Close"]) / 100
        px = {}
        for a, d in DRAG.items():
            px[a] = hist[config.ASSETS[a]["signal"]]["Adj Close"].reindex(cal) / self.fx * np.exp(-d * yrs)
        for a, t in (("sp500x2", "SPY"), ("nasdaqx2", "QQQ")):
            r = hist[t]["Adj Close"].reindex(cal).pct_change().fillna(0)
            px[a] = (1 + 2 * r - bill / 252 - (.005 + .006 + 2 * .0025) / 252).cumprod() / self.fx
        x = self._fill(hist["XEON.DE"]["Adj Close"]).pct_change()
        x[cal < "2008-01-05"] = .025 / 252                     # avant l'ETF monétaire : 2,5 % par an, ordre de grandeur de la BCE
        px["cash"] = (1 + x.fillna(0)).cumprod()
        px["bitcoin"] = self._fill(hist["BTC-EUR"]["Close"])
        self.px = {a: s.to_numpy(float) for a, s in px.items()}
        s = pd.Series(range(len(cal)), index=cal)
        self.month_ends = set(int(v) for v in s.groupby([cal.year, cal.month]).max().to_numpy()[:-1])

    def _fill(self, s: pd.Series) -> pd.Series:
        return s.reindex(s.index.union(self.cal)).ffill().reindex(self.cal)

    # ------------------------------------------------------------------ règles
    def states(self, key: str) -> np.ndarray:
        c = config.TRENDS[key]
        close = self.h[c["signal"]]["Close"]
        st = trend_states(close, c["n"], c["band"]).reindex(self.cal).ffill().fillna(-1).to_numpy(int)
        return np.where(self.cal < BTC_START, 0, st) if key == "bitcoin" else st

    def mix(self, parts: list[dict]) -> list[tuple[int, dict]]:
        st = {p["trend"]: self.states(p["trend"]) for p in parts if "trend" in p}
        out, last = [], None
        for i in range(len(self.cal)):
            w: dict[str, float] = {}
            for p in parts:
                a = p["hold"] if "hold" in p else p["on"] if st[p["trend"]][i] == 1 else None
                if a:
                    w[a] = round(w.get(a, 0) + p["w"], 4)
            if last is None or w != last or (i in self.month_ends and self.cal[i].month % 3 == 0):
                out.append((i, w))
            last = w
        return out

    def rotation(self) -> list[tuple[int, dict]]:
        R = config.ROTATION
        tr = lambda t, n: (self.h[t]["Adj Close"] / self.h[t]["Adj Close"].shift(n) - 1).reindex(self.cal).to_numpy()
        S = {a: (tr(config.ASSETS[a]["signal"], 63) + tr(config.ASSETS[a]["signal"], 126) + tr(config.ASSETS[a]["signal"], 252)) / 3 for a in R["universe"]}
        Y = {a: tr(config.ASSETS[a]["signal"], 252) for a in R["universe"]}
        rf = tr("SHY", 252)
        out, held, last = [], [], None
        for i in range(len(self.cal)):
            if not (i in self.month_ends or last is None) or np.isnan(rf[i]):
                continue
            sc = {a: S[a][i] for a in S if not np.isnan(S[a][i])}
            if len(sc) < R["keep"]:
                continue
            rk = sorted(sc, key=lambda a: -sc[a])
            held = [a for a in held if a in rk[:R["keep"]]]
            held += [a for a in rk if a not in held][:R["top"] - len(held)]
            w = {a: round(1 / R["top"], 4) for a in held if Y[a][i] > rf[i]}
            if w != last:
                out.append((i, w))
            last = w
        return out

    def trend8(self) -> list[tuple[int, dict]]:
        """Ancienne stratégie « Tendance 8 actifs » (saison 1)."""
        names = ["sp500", "monde", "emergents", "oblig10", "oblig20", "or", "matieres", "immobilier"]
        st = {a: trend_states(self.h[config.ASSETS[a]["signal"]]["Close"], 200, .01).reindex(self.cal).fillna(-1).to_numpy(int) for a in names}
        out, last = [], None
        for i in range(len(self.cal)):
            w = {a: .125 for a in names if st[a][i] == 1}
            if w != last or i in self.month_ends:
                out.append((i, w))
            last = w
        return out

    def momentum(self) -> list[tuple[int, dict]]:
        """Ancienne stratégie « Double momentum » (saison 1)."""
        tr = lambda t: (self.h[t]["Adj Close"] / self.h[t]["Adj Close"].shift(252) - 1).reindex(self.cal).to_numpy()
        s, e, c = tr("SPY"), tr("EFA"), tr("SHY")
        out, last = [], None
        for i in range(len(self.cal)):
            if (i in self.month_ends or last is None) and not np.isnan(s[i] + e[i] + c[i]):
                w = {("sp500" if s[i] >= e[i] else "monde") if s[i] > c[i] else "oblig10": 1.0}
                if w != last:
                    out.append((i, w))
                last = w
        return out

    # ------------------------------------------------------------------ exécution : le même courtier fictif que la saison
    def run(self, decisions: list[tuple[int, dict]], start: str, end: str | None = None) -> dict:
        from .broker import Book
        i0 = int(self.cal.searchsorted(pd.Timestamp(start)))
        i1 = len(self.cal) if end is None else int(self.cal.searchsorted(pd.Timestamp(end), "right"))
        before = [d for d in decisions if d[0] < i0]
        events = ([(i0 - 1, before[-1][1])] if before else []) + [d for d in decisions if i0 <= d[0] < i1 - 1]
        book, curve, pos, orders, duty = Book("bench"), np.empty(i1 - i0), i0, 0, 0.0

        def value_until(a: int, b: int):
            nonlocal duty
            if b <= a:
                return
            titles = sum(p["qty"] * self.px[k][a:b] for k, p in book.positions.items() if k != "cash")
            rest = book.cash + (book.positions["cash"]["qty"] * self.px["cash"][a:b] if "cash" in book.positions else 0.0)
            titles = np.zeros(b - a) if np.isscalar(titles) else titles
            stamp = np.cumsum(titles) * config.TAX["bollo"] / 252
            curve[a - i0:b - i0] = titles + rest - stamp
            book.cash -= stamp[-1]
            duty += stamp[-1]
        for i, w in events:
            x = i + 1
            value_until(pos, x)
            pos = max(pos, x)
            need = set(w) | set(book.positions) | {"cash"}
            prices = {a: float(self.px[a][x]) for a in need}
            w = {a: v for a, v in w.items() if prices[a] == prices[a]}
            if book.cash < 0 and "cash" not in book.positions:
                pass                                            # le timbre a légèrement entamé le solde : absorbé à la prochaine vente
            fills = book.rebalance(w, {a: p for a, p in prices.items() if p == p}, self.cal[x].strftime("%Y-%m-%d"), "", {a: "" for a in need})
            orders += sum(f.asset != "cash" for f in fills)
        value_until(pos, i1)
        from . import italia
        last = i1 - 1
        lots = [(config.ASSETS[a]["tax"], p["qty"] * (self.px[a][last] - p["avg"])) for a, p in book.positions.items()]
        latent = italia.latent(lots, sum(c[1] for c in book.tax["carry"]), sum(c[1] for c in book.tax["carry_btc"]))
        return {"curve": pd.Series(curve, index=self.cal[i0:i1]), "net_end": curve[-1] - latent, "orders": orders}


def five_years(b: Bench, dec: list, start: str = START) -> np.ndarray:
    """Argent récupéré après 5 ans, tout vendu et impôt payé, pour un départ toutes les 21 séances."""
    i0, day = int(b.cal.searchsorted(pd.Timestamp(start))), lambda i: b.cal[i].strftime("%Y-%m-%d")
    return np.array([b.run(dec, day(i), day(i + 1260))["net_end"] for i in range(i0, len(b.cal) - 1261, 21)]) / config.CAPITAL


def savings(b: Bench, dec: list, i0: int, monthly: float = 100.0, h: int = 1260) -> tuple[float, float]:
    """Plan d'épargne : le même montant au départ puis chaque fin de mois, réparti selon les poids du moment (la part en attente reste sur
    le compte rémunéré). Achats du plan sans frais d'ordre, comme chez Trade Republic, écart de prix compté ; un changement de règle coûte
    1 € par ordre. Renvoie (argent net si tout est vendu, argent versé), timbre et impôts payés."""
    from . import italia
    from .broker import Book
    book, paid, w = Book("plan", capital=monthly), monthly, [d for d in dec if d[0] < i0][-1][1]
    changes, day = {i + 1: x for i, x in dec if i0 <= i < i0 + h}, lambda k: b.cal[k].strftime("%Y-%m-%d")

    def invest(k: int, money: float):
        for a, share in {**w, "cash": 1 - sum(w.values())}.items():
            if share * money > 0.01 and b.px[a][k] == b.px[a][k]:
                fee = book._buy(a, share * money, float(b.px[a][k]), day(k), "", "").fee
                book.cash += fee                                # le plan d'épargne ne paie pas d'ordre
    invest(i0, monthly)
    for k in sorted(set(changes) | {m + 1 for m in b.month_ends if i0 <= m < i0 + h}):
        if k in changes:
            w = changes[k]
            need = set(w) | set(book.positions) | {"cash"}
            prices = {a: float(b.px[a][k]) for a in need if b.px[a][k] == b.px[a][k]}
            book.rebalance({a: v for a, v in w.items() if a in prices}, prices, day(k), "", {a: "" for a in need})
        if k - 1 in b.month_ends:
            duty = sum(p["qty"] * b.px[a][k] for a, p in book.positions.items() if a != "cash") * config.TAX["bollo"] / 12
            book.cash += monthly - duty
            paid += monthly
            invest(k, max(0.0, book.cash))
    z = i0 + h
    value = book.cash + sum(p["qty"] * b.px[a][z] for a, p in book.positions.items())
    lots = [(config.ASSETS[a]["tax"], p["qty"] * (b.px[a][z] - p["avg"])) for a, p in book.positions.items()]
    return float(value - italia.latent(lots, sum(c[1] for c in book.tax["carry"]), sum(c[1] for c in book.tax["carry_btc"]))), paid


def plan(b: Bench, dec: list, monthly: float = 100.0, start: str = START) -> dict:
    """Le même plan d'épargne de 5 ans, commencé à toutes les dates possibles (une par mois)."""
    r = [savings(b, dec, i, monthly) for i in range(int(b.cal.searchsorted(pd.Timestamp(start))), len(b.cal) - 1261, 21)]
    x = np.array([v / p for v, p in r])
    return {"n": len(x), "deposits": round(float(np.median([p for _, p in r])) / monthly), "worst": round(float(x.min()), 3), "median": round(float(np.median(x)), 3),
            "best": round(float(x.max()), 3), "lost": round(float((x < 1).mean() * 100))}


def bubble(hist: dict[str, pd.DataFrame], parts: list[dict]) -> dict | None:
    """Pire chute dans l'éclatement de la bulle Internet, en dollars, sans frais ni impôt. Le bitcoin n'existait pas : sa part attend."""
    cal = hist["^GSPC"]["1998":"2010"].index
    fill = lambda t: hist[t]["Close"].reindex(hist[t].index.union(cal)).ffill().reindex(cal)
    rf = fill("^IRX") / 100 / 252
    r = {a: fill(t).pct_change().fillna(0) + {"sp500": .015, "nasdaq": .001, "or": 0}[a] / 252 for a, t in LONG.items()}
    x, used = 0.0, 0.0
    for p in parts:
        base = p["trend"] if "trend" in p else p["hold"]
        if base not in r:
            if base == "bitcoin":
                continue
            return None
        if "hold" in p:
            x = x + p["w"] * r[base]
        else:
            c = config.TRENDS[base]
            on = (trend_states(hist[LONG[base]]["Close"], c["n"], c["band"]).reindex(cal).ffill().shift(2) == 1).astype(float)   # exécuté à la clôture du lendemain, comme plus haut
            x = x + p["w"] * (on * (2 * r[base] - rf - .011 / 252) + (1 - on) * rf)
        used += p["w"]
    v = (1 + (x + (1 - used) * rf)[BUBBLE[0]:BUBBLE[1]]).cumprod().to_numpy()
    v = np.concatenate([[1.0], v])
    return {"max_dd": round(float((v / np.maximum.accumulate(v) - 1).min()) * 100, 1), "end": round(float(v[-1] - 1) * 100, 1)}


def one_day_crash(hist: dict[str, pd.DataFrame], parts: list[dict]) -> float:
    """Perte en une seule séance si le lundi noir de 1987 revenait pendant que tout est investi : aucune règle du soir n'a le temps
    d'agir. Toutes les actions comptées comme le S&P 500, le produit ×2 au double, l'or à zéro, le bitcoin à sa pire journée depuis 2018."""
    stock = float(hist["^GSPC"]["Close"].pct_change()[BLACK_MONDAY])
    btc = float(hist["BTC-EUR"]["Close"].pct_change()[BTC_START:].min())
    shock = lambda a: 2 * stock if a.endswith("x2") else {"or": 0.0, "bitcoin": btc}.get(a, stock)
    return round(sum(p["w"] * shock(p.get("hold") or p["on"]) for p in parts) * 100, 1)


def weekend(b: Bench, dec: list[tuple[int, dict]]) -> list[tuple[int, dict]]:
    """Les mêmes décisions, mais suivies le week-end seulement : l'ordre part le lundi, avec la dernière décision de la semaine."""
    iso = b.cal.isocalendar()
    friday = pd.Series(range(len(b.cal)), index=b.cal).groupby([iso.year.to_numpy(), iso.week.to_numpy()]).transform("max").to_numpy()
    return sorted({int(friday[i]): w for i, w in dec if friday[i] < len(b.cal) - 1}.items())


def best_trade(b: Bench, parts: list[dict], start: str) -> dict | None:
    """Stratégies tout ou rien : gain par an avant frais et impôts, avec puis sans leur meilleur trade."""
    if len(parts) != 1 or "trend" not in parts[0]:
        return None
    on, px, i0, a, trades = b.states(parts[0]["trend"]) == 1, b.px[parts[0]["on"]], int(b.cal.searchsorted(pd.Timestamp(start))), None, []
    for i in range(i0, len(b.cal)):
        z = min(i + 1, len(b.cal) - 1)
        if on[i] and a is None:
            a = z
        if a is not None and (not on[i] or i == len(b.cal) - 1):
            trades.append(px[z] / px[a])
            a = None
    years, total = (b.cal[-1] - pd.Timestamp(start)).days / 365.25, float(np.prod(trades))
    pct = lambda x: round(float(x ** (1 / years) - 1) * 100, 1)
    return {"trades": len(trades), "with": pct(total), "without": pct(total / max(trades))}


def summary(r: dict) -> dict:
    c, cap = r["curve"], config.CAPITAL
    years = (c.index[-1] - c.index[0]).days / 365.25
    v = np.concatenate([[cap], c.to_numpy()])
    dd = float((v / np.maximum.accumulate(v) - 1).min())
    ye = c.resample("YE").last()
    an = ye.pct_change()
    an.iloc[0] = ye.iloc[0] / cap - 1
    full = an[1:] if c.index[0].month > 1 else an
    one = (c.shift(-252) / c - 1).dropna()
    deep = [float((w / np.maximum.accumulate(w) - 1).min()) for w in (v[i:i + 253] for i in range(0, len(v) - 252, 5))]      # pire baisse de chaque année
    horizon = {}
    for h in HORIZONS:
        x = (c.shift(-h) / c - 1).dropna() * 100
        horizon[str(h)] = {"p10": round(float(x.quantile(.1)), 2), "p50": round(float(x.median()), 2), "p90": round(float(x.quantile(.9)), 2),
                           "positive": round(float((x > 0).mean() * 100)), "worst": round(float(x.min()), 1)}
    pct = lambda x: round(float(x) * 100, 1)
    return {"from": c.index[0].strftime("%Y-%m-%d"), "to": c.index[-1].strftime("%Y-%m-%d"), "net_cagr": pct((r["net_end"] / cap) ** (1 / years) - 1),
            "max_dd": pct(dd), "year_dd": pct(np.quantile(deep, .05)) if deep else pct(dd), "worst_year": {"year": int(full.idxmin().year), "pct": pct(full.min())},
            "best_year": {"year": int(full.idxmax().year), "pct": pct(full.max())}, "years_positive": round(float((full > 0).mean() * 100)),
            "months12_positive": round(float((one > 0).mean() * 100)), "orders_per_year": round(r["orders"] / years, 1),
            "x": round(float(r["net_end"] / cap), 2), "horizon": horizon, "yearly": {str(d.year): pct(v_) for d, v_ in full.items()}}


def download() -> dict[str, pd.DataFrame]:
    import yfinance as yf
    out = {}
    for t in sorted(set(config.signal_tickers()) | set(LONG.values()) | {config.FX, "^IRX", "XEON.DE", "BTC-EUR"}):
        d = yf.Ticker(t).history(period="max", auto_adjust=False)
        d.index = pd.to_datetime([x.date() for x in d.index])
        out[t] = d[~d.index.duplicated(keep="last")]
    return out


def main(hist: dict[str, pd.DataFrame] | None = None) -> dict:
    hist = hist or download()
    b = Bench(hist)
    ref5 = five_years(b, b.mix(config.strategy(config.BENCHMARK)["parts"]))
    out = {"generated": datetime.now(timezone.utc).isoformat(timespec="seconds"), "from": START, "to": b.cal[-1].strftime("%Y-%m-%d"),
           "strategies": {}, "retired": {}, "assets": {}}
    for s in config.STRATEGIES:
        if s["kind"] == "ai":
            continue
        dec = b.rotation() if s["kind"] == "rotation" else b.mix(s["parts"])
        only_btc = all(p.get("trend") == "bitcoin" for p in s.get("parts", [{}]))
        out["strategies"][s["id"]] = summary(b.run(dec, BTC_START if only_btc else START))
        item = out["strategies"][s["id"]]
        item["bubble"] = bubble(hist, s["parts"]) if "parts" in s and not only_btc else None
        item["best_trade"] = best_trade(b, s.get("parts", []), item["from"])
        item["one_day"] = one_day_crash(hist, s["parts"] if "parts" in s else [{"w": 1.0, "hold": "sp500"}])
        item["weekend"] = None if s.get("benchmark") else {k: v for k, v in summary(b.run(weekend(b, dec), item["from"])).items() if k in ("net_cagr", "max_dd")}
        if not only_btc:
            five = ref5 if s.get("benchmark") else five_years(b, dec)
            item["five"] = {"n": len(five), "ahead": None if s.get("benchmark") else round(float((five > ref5).mean() * 100)),
                            "worst": round((float(five.min()) ** .2 - 1) * 100, 1), "median": round((float(np.median(five)) ** .2 - 1) * 100, 1),
                            "lost": round(float((five < 1).mean() * 100))}
            item["plan"] = plan(b, dec)
            out["strategies"][s["id"]]["since_2018"] = {k: v for k, v in summary(b.run(dec, BTC_START)).items() if k in ("net_cagr", "max_dd")}
        log.info("%s : %s", s["id"], {k: out["strategies"][s["id"]][k] for k in ("net_cagr", "max_dd", "orders_per_year")})
    ref = b.run(b.mix(config.strategy(config.BENCHMARK)["parts"]), BTC_START)
    out["benchmark_since_btc"] = {k: v for k, v in summary(ref).items() if k in ("net_cagr", "max_dd")}
    out["retired"] = {"Tendance 8 actifs": summary(b.run(b.trend8(), START)), "Double momentum": summary(b.run(b.momentum(), START))}
    for v in out["retired"].values():
        v.pop("horizon"), v.pop("yearly")
    for a in config.ASSETS:
        if a == "cash":
            continue
        start = BTC_START if a == "bitcoin" else max(START, b.cal[int(np.argmax(~np.isnan(b.px[a])))].strftime("%Y-%m-%d"))
        s = summary(b.run([(0, {a: 1.0})], start))
        out["assets"][a] = {k: s[k] for k in ("from", "net_cagr", "max_dd", "worst_year", "months12_positive")}
    store.save_json(store.HISTORY, out)
    return out
