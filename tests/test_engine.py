"""Tests du moteur sur des données synthétiques (aucun accès réseau)."""
from datetime import datetime, timezone

import numpy as np
import pandas as pd
import pytest

from sorel import config
from sorel.broker import Book
from sorel.data import Market, add_features
from sorel.engine import new_state, run_day


def make_bars(start="2025-01-01", end="2027-03-31", drift=0.0005, base=100.0, crypto=False, div_every=0, div=0.0):
    idx = pd.date_range(start, end, freq="D" if crypto else "B")
    rng = np.random.default_rng(7)
    rets = drift + rng.normal(0, 0.002, len(idx))
    close = base * np.cumprod(1 + rets)
    open_ = np.r_[close[0], close[:-1]] * (1 + rng.normal(0, 0.001, len(idx)))
    df = pd.DataFrame({"Open": open_, "High": np.maximum(open_, close) * 1.002, "Low": np.minimum(open_, close) * 0.998,
                       "Close": close, "Dividends": 0.0}, index=idx)
    if div_every:
        df.iloc[::div_every, df.columns.get_loc("Dividends")] = div
    return add_features(df)


@pytest.fixture
def full_bars():
    bars = {s: make_bars(drift=0.0006 if s in ("SPY", "GLD") else -0.0004) for s in config.ASSETS if s != "BTC-USD"}
    bars["SHY"] = make_bars(drift=0.00005, div_every=21, div=0.25)
    bars["BTC-USD"] = make_bars(drift=0.002, base=40000, crypto=True)
    return bars


def market_at(bars, day, hour=21, minute=35):
    t = pd.Timestamp(day)
    now = datetime(t.year, t.month, t.day, hour, minute, tzinfo=timezone.utc)
    return Market(bars={s: df[df.index <= t] for s, df in bars.items()}, now=now)


@pytest.fixture(autouse=True)
def season(monkeypatch, tmp_path):
    monkeypatch.setitem(config.SEASON, "start", "2026-12-14")
    monkeypatch.setitem(config.SEASON, "end", "2027-02-14")
    monkeypatch.setenv("SOREL_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("SOREL_SITE_DATA", str(tmp_path / "site"))


def test_broker_fees_slippage_and_realized():
    b = Book("x")
    fills = b.rebalance({"SPY": 1.0}, {"SPY": 100.0}, "2026-12-14", "test", {})
    assert len(fills) == 1 and fills[0].side == "ACHAT"
    f = fills[0]
    assert f.price == pytest.approx(100.05)                       # glissement défavorable
    assert f.fee == pytest.approx(f.notional * config.FEE_RATE)
    assert b.cash >= -1e-6 and b.cash < 10                         # presque tout investi, jamais de dette
    sell = b.rebalance({}, {"SPY": 110.0}, "2026-12-20", "test", {})
    assert sell[0].side == "VENTE" and sell[0].realized > 0 and b.wins == 1
    assert not b.positions
    expected = config.CAPITAL - f.fee - sell[0].fee + sell[0].realized
    assert b.cash == pytest.approx(expected, rel=1e-9)             # liquidités = capital + gain - frais


def test_nothing_executes_before_season_start(full_bars):
    state = new_state(datetime(2026, 12, 13, tzinfo=timezone.utc))
    res = run_day(state, market_at(full_bars, "2026-12-13"))
    assert res.fills == []
    assert state["strategies"]["sp500"]["pending"] is not None
    res2 = run_day(state, market_at(full_bars, "2026-12-14"))
    spy = [f for f in res2.fills if f.strategy == "sp500"]
    assert spy and spy[0].date == "2026-12-14"
    assert spy[0].market_price == pytest.approx(full_bars["SPY"].loc["2026-12-14", "Open"])   # ouverture réelle


def test_fill_uses_next_open_not_decision_close(full_bars):
    state = new_state(datetime(2026, 12, 14, tzinfo=timezone.utc))
    run_day(state, market_at(full_bars, "2026-12-14"))           # décision sur la clôture du 14
    res = run_day(state, market_at(full_bars, "2026-12-15"))
    f = [x for x in res.fills if x.strategy == "momentum"]
    assert f and f[0].market_price == pytest.approx(full_bars[f[0].symbol].loc["2026-12-15", "Open"])


def test_order_waits_when_price_missing(full_bars):
    bars = dict(full_bars)
    state = new_state(datetime(2026, 12, 14, tzinfo=timezone.utc))
    run_day(state, market_at(bars, "2026-12-14"))
    bars["SPY"] = bars["SPY"][bars["SPY"].index <= "2026-12-14"]   # plus aucune donnée SPY
    res = run_day(state, market_at(bars, "2026-12-16"))
    assert not [f for f in res.fills if f.symbol == "SPY"]
    assert state["strategies"]["sp500"]["pending"] is not None


def test_dividend_only_for_holders_before_ex_date(full_bars):
    b = Book("t")
    b.positions = {"SHY": {"qty": 10.0, "avg_cost": 80.0, "opened": "2026-12-01"}}
    f = b.credit_dividend("SHY", 0.25, "2026-12-20")
    assert f.notional == pytest.approx(2.5) and b.dividends == pytest.approx(2.5)


def test_bitcoin_executes_live_when_in_trend(full_bars):
    state = new_state(datetime(2026, 12, 14, tzinfo=timezone.utc))
    res = run_day(state, market_at(full_bars, "2026-12-14"))
    btc = [f for f in res.fills if f.strategy == "bitcoin"]
    assert btc and btc[0].side == "ACHAT"
    assert "prix en direct" in btc[0].source


def test_total_return_momentum_counts_dividends():
    df = make_bars(drift=0.0, div_every=21, div=1.0)
    assert df["r252"].dropna().iloc[-1] > (df["Close"].iloc[-1] / df["Close"].iloc[-253] - 1) + 0.05


def test_ai_validation_clips_and_rejects_unknown():
    from sorel.ai_manager import validate
    w = validate({"weights": {"SPY": 0.5, "btc": 20, "TSLA": 0.3, "GLD": 0.25, "IEF": "x"}})
    assert set(w) == {"SPY", "BTC-USD", "GLD"}
    assert all(v <= config.AI_MAX_WEIGHT + 1e-9 for v in w.values())
    assert sum(w.values()) <= 1 + 1e-9


def test_ai_decision_and_outage(full_bars, monkeypatch):
    from sorel import ai_manager
    monkeypatch.setattr(ai_manager, "headlines", lambda: [{"title": "Test", "source": "BBC", "date": "11/12"}])
    monkeypatch.setattr(ai_manager.llm, "ask_json",
                        lambda s, p: ({"weights": {"SPY": 0.3, "GLD": 0.2}, "conviction": 60, "summary": "Prudence."}, "mock"))
    state = new_state(datetime(2026, 12, 14, tzinfo=timezone.utc))
    run_day(state, market_at(full_bars, "2026-12-14"), decide_ai=ai_manager.decide)
    pend = state["strategies"]["ia"]["pending"]
    assert pend and pend["targets"] == {"SPY": 0.3, "GLD": 0.2}
    monkeypatch.setattr(ai_manager.llm, "ask_json", lambda s, p: (None, None))
    st2 = new_state(datetime(2026, 12, 14, tzinfo=timezone.utc))
    res = run_day(st2, market_at(full_bars, "2026-12-14"), decide_ai=ai_manager.decide)
    assert any(j["kind"] == "alerte" and j["strategy"] == "ia" for j in res.journal)
    assert st2["strategies"]["ia"]["pending"] is None


def test_dashboard_payload(full_bars):
    from sorel import dashboard, store
    state = new_state(datetime(2026, 12, 13, tzinfo=timezone.utc))
    for day in pd.date_range("2026-12-13", "2026-12-31", freq="D"):
        m = market_at(full_bars, day)
        res = run_day(state, m)
        store.append_trades(res.fills, m.now.isoformat())
        store.upsert_equity(res.equity_rows)
        store.append_jsonl(store.JOURNAL, res.journal)
    p = dashboard.build(state, m)
    comps = [s for s in p["strategies"] if not s["benchmark"]]
    assert sorted(s["rank"] for s in comps) == [1, 2, 3, 4]
    assert p["holding"]["equity"] == pytest.approx(sum(s["equity"] for s in comps), rel=1e-6)
    assert p["season"]["day"] == 18 and p["trades"] and p["journal"]
    for s in p["strategies"]:
        assert s["equity"] == pytest.approx(s["cash"] + s["invested"], rel=1e-6)


def test_second_run_same_day_repeats_nothing(full_bars):
    """Lancement manuel puis exécution planifiée le même soir : mêmes ordres, aucune note en double."""
    from sorel import dashboard, store
    state = new_state(datetime(2026, 12, 13, tzinfo=timezone.utc))
    pendings = []
    for minute in (15, 40):
        m = market_at(full_bars, "2026-12-13", minute=minute)
        res = run_day(state, m)
        store.append_jsonl(store.JOURNAL, store.unseen_journal(res.journal))
        pendings.append({sid: (st["pending"] or {}).get("targets") for sid, st in state["strategies"].items()})
        assert not res.fills
    assert pendings[0] == pendings[1]
    keys = [(r["date"], r["strategy"], r["kind"], r["text"]) for r in store.read_jsonl(store.JOURNAL)]
    assert keys and len(keys) == len(set(keys))
    shown = [(j["date"], j["strategy"], j["kind"], j["text"]) for j in dashboard.build(state, m)["journal"]]
    assert len(shown) == len(set(shown))
    twice = [{"date": "2026-12-13", "strategy": "ia", "kind": "alerte", "text": "x"}] * 2
    assert len(store.dedupe_journal(twice)) == 1


def test_page_is_self_contained_and_data_cannot_escape(tmp_path, monkeypatch):
    """La page publiée embarque styles, script et données ; un texte piégé ne peut pas sortir du bloc de données."""
    import json
    import re
    import shutil
    from pathlib import Path
    from sorel import dashboard
    site = tmp_path / "site"
    (site / "data").mkdir(parents=True)
    root = Path(__file__).resolve().parents[1] / "site"
    for name in ("index.template.html", "styles.css", "app.js"):
        shutil.copy(root / name, site / name)
    monkeypatch.setenv("SOREL_SITE_DATA", str(site / "data"))
    payload = {"season": {"name": "Saison 1"}, "generated_at": "2026-12-13T21:15:36+00:00",
               "journal": [{"text": "</script><script>alert(1)</script> <!-- x"}]}
    dashboard.write(payload)
    page = (site / "index.html").read_text(encoding="utf-8")
    assert "<style>" in page and 'href="styles.css"' not in page and 'src="app.js"' not in page
    assert "<!--SOREL:" not in page and "alert(1)</script>" not in page
    block = re.search(r'<script id="sorel-data" type="application/json">(.*?)</script>', page, re.S).group(1)
    assert json.loads(block) == payload
    assert json.loads((site / "data" / "dashboard.json").read_text(encoding="utf-8")) == payload


def test_ai_retries_after_outage_on_same_bar(full_bars, monkeypatch):
    """Clés absentes au 1er passage, ajoutées ensuite : le gérant IA réessaie dès l'exécution suivante."""
    from sorel import ai_manager
    monkeypatch.setattr(ai_manager, "headlines", lambda: [])
    calls = []
    answers = [(None, None), ({"weights": {"GLD": 0.25}, "conviction": 55, "summary": "Prudence."}, "mock")]
    monkeypatch.setattr(ai_manager.llm, "ask_json", lambda s, p: (calls.append(1), answers[min(len(calls) - 1, 1)])[1])
    state = new_state(datetime(2026, 12, 13, tzinfo=timezone.utc))
    first = run_day(state, market_at(full_bars, "2026-12-13", minute=15), decide_ai=ai_manager.decide)
    assert any(j["kind"] == "alerte" and j["strategy"] == "ia" for j in first.journal)
    run_day(state, market_at(full_bars, "2026-12-13", minute=40), decide_ai=ai_manager.decide)
    assert state["strategies"]["ia"]["pending"]["targets"] == {"GLD": 0.25}
    run_day(state, market_at(full_bars, "2026-12-13", minute=50), decide_ai=ai_manager.decide)
    assert len(calls) == 2  # une fois la décision prise, pas de nouvel appel sur la même séance


def test_order_decided_during_session_waits_for_next_open(full_bars):
    """Ordre décidé pendant la séance (11 h à New York) : exécuté à l'ouverture suivante, jamais à une ouverture déjà passée."""
    state = new_state(datetime(2026, 12, 14, tzinfo=timezone.utc))
    run_day(state, market_at(full_bars, "2026-12-14", hour=16, minute=0))
    assert state["strategies"]["sp500"]["pending"]["after"]["SPY"] == "2026-12-14"
    res = run_day(state, market_at(full_bars, "2026-12-14"))
    assert not [f for f in res.fills if f.symbol == "SPY"]
    res = run_day(state, market_at(full_bars, "2026-12-15"))
    spy = [f for f in res.fills if f.symbol == "SPY" and f.strategy == "sp500"]
    assert spy and spy[0].date == "2026-12-15"
    assert spy[0].market_price == pytest.approx(full_bars["SPY"].loc["2026-12-15", "Open"])


def test_valuation_dated_by_trading_session():
    """Une exécution retardée en pleine nuit reste datée de la séance qu'elle évalue."""
    from sorel.engine import valuation_date
    assert valuation_date(datetime(2026, 12, 14, 21, 35, tzinfo=timezone.utc)) == "2026-12-14"   # 16 h 35 à New York
    assert valuation_date(datetime(2026, 12, 15, 7, 48, tzinfo=timezone.utc)) == "2026-12-14"    # 2 h 48 : séance de lundi
    assert valuation_date(datetime(2026, 12, 15, 5, 40, tzinfo=timezone.utc)) == "2026-12-14"    # horaire de rattrapage
    assert valuation_date(datetime(2026, 12, 15, 15, 0, tzinfo=timezone.utc)) == "2026-12-15"    # séance de mardi ouverte


def test_one_telegram_report_per_trading_day(tmp_path, monkeypatch, full_bars):
    """Plusieurs exécutions le même soir : un seul rapport, sauf si de nouveaux ordres sont exécutés."""
    import sorel.__main__ as cli
    from sorel import data as sdata
    sent = []
    def fake_send(text):
        sent.append(text)
        cli.report.last_status = "envoyé"
        return True
    monkeypatch.setattr(cli.report, "send", fake_send)
    monkeypatch.setattr(cli, "_ai_decider", lambda: None)
    for hour, minute in ((21, 35), (22, 20), (23, 5)):
        monkeypatch.setattr(sdata, "fetch", lambda h=hour, mi=minute: market_at(full_bars, "2026-12-15", hour=h, minute=mi))
        monkeypatch.setattr(cli.data, "fetch", sdata.fetch)
        assert cli.cmd_run(type("A", (), {"no_telegram": False})()) == 0
    assert len(sent) == 1
    from sorel import store
    assert store.load_state()["telegram"]["status"] == "envoyé"   # le statut du seul envoi de la séance est conservé
