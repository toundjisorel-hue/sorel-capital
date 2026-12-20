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
    for div in ("saison1", "offensive"):
        comps = [s for s in p["strategies"] if s["division"] == div and not s["benchmark"]]
        assert sorted(s["rank"] for s in comps) == [1, 2, 3, 4]
    comps = [s for s in p["strategies"] if s["division"] == "saison1" and not s["benchmark"]]
    assert p["holding"]["equity"] == pytest.approx(sum(s["equity"] for s in comps), rel=1e-6)
    off = next(d for d in p["divisions"] if d["id"] == "offensive")
    assert off["capital"] == 25_000 and off["holding"]["equity"] == pytest.approx(
        sum(s["equity"] for s in p["strategies"] if s["division"] == "offensive"), rel=1e-6)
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
    offensive = ({"weights": {"QQQ": 0.4}, "conviction": 70, "summary": "Offensif."}, "mock")
    monkeypatch.setattr(ai_manager.llm, "ask_json", lambda s, p: (calls.append(1), answers[min(len(calls) - 1, 1)])[1]
                        if s == ai_manager.SYSTEM else offensive)   # on ne compte que le gérant IA de la Saison 1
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


# ---------------------------------------------------------------- v3 : valorisation, dividendes, offensive, Italie
def eu_bars(bars):
    """Ajoute des cotations européennes synthétiques (avec volumes) et le cours euro-dollar."""
    out = dict(bars)
    for i, m in enumerate(config.EU.values()):
        df = make_bars(base=50.0 + i, drift=0.0003)
        df["Volume"] = 1000.0
        out[m["ticker"]] = df
    fx = make_bars(base=1.10, drift=0.0)
    out[config.FX] = fx
    return out


def test_each_session_valued_at_its_own_close_even_after_missed_runs(full_bars):
    """Exécutions sautées (cela arrive avec GitHub) : chaque séance est rattrapée à sa propre clôture."""
    from sorel import store, valuation
    state = new_state(datetime(2026, 12, 13, tzinfo=timezone.utc))
    for day in ("2026-12-13", "2026-12-14", "2026-12-18"):          # rien les 15, 16 et 17
        m = market_at(full_bars, day)
        res = run_day(state, m)
        store.append_trades(res.fills, m.now.isoformat())
        store.write_equity(valuation.build_us(m, store.read_trades(), store.read_equity()))
    eq = store.read_equity()
    sp = eq[eq["strategy"] == "sp500"].set_index("date")["equity"]
    assert list(sp.index) == ["2026-12-13", "2026-12-14", "2026-12-15", "2026-12-16", "2026-12-17", "2026-12-18"]
    pos = state["strategies"]["sp500"]["book"]["positions"]["SPY"]
    for d in ("2026-12-15", "2026-12-16", "2026-12-17"):
        expected = state["strategies"]["sp500"]["book"]["cash"] + pos["qty"] * full_bars["SPY"].loc[d, "Close"]
        assert sp[d] == pytest.approx(expected, rel=1e-6)
    assert sp["2026-12-15"] != pytest.approx(sp["2026-12-14"])     # plus jamais une copie de la veille


def test_dividend_paid_once_on_shares_held_the_day_before(full_bars):
    bars = dict(full_bars)
    spy = bars["SPY"].copy()
    spy.loc["2026-12-18", "Dividends"] = 2.0
    bars["SPY"] = spy
    state = new_state(datetime(2026, 12, 13, tzinfo=timezone.utc))
    run_day(state, market_at(bars, "2026-12-13"))
    run_day(state, market_at(bars, "2026-12-14"))
    qty = state["strategies"]["sp500"]["book"]["positions"]["SPY"]["qty"]
    # exécution le matin du 18 : la séance (et son dividende) n'existe pas encore dans les données
    res = run_day(state, market_at({**bars, "SPY": spy[spy.index < "2026-12-18"]}, "2026-12-18", hour=11))
    assert not [f for f in res.fills if f.side == "DIVIDENDE" and f.symbol == "SPY"]
    res = run_day(state, market_at(bars, "2026-12-18"))
    divs = [f for f in res.fills if f.side == "DIVIDENDE" and f.symbol == "SPY" and f.strategy == "sp500"]
    assert len(divs) == 1 and divs[0].notional == pytest.approx(qty * 2.0) and divs[0].date == "2026-12-18"
    res = run_day(state, market_at(bars, "2026-12-21"))
    assert not [f for f in res.fills if f.side == "DIVIDENDE" and f.symbol == "SPY" and f.strategy == "sp500"]


def test_rotation_takes_top_three_and_parks_weak_ones_in_quasi_cash(full_bars):
    from sorel.strategies import rotation
    bars = dict(full_bars)
    for i, sym in enumerate(config.ROTATION_UNIVERSE):
        bars[sym] = make_bars(drift=0.0002 + 0.0001 * i)              # TLT (dernier) le plus fort
    bars["SHY"] = make_bars(drift=0.00155)                            # quasi-cash : bat GLD et EFA, pas TLT
    st = {}
    d = rotation(st, market_at(bars, "2026-12-14"), {})
    top = config.ROTATION_UNIVERSE[-3:]
    assert d is not None and st["picks"] == top[::-1]
    assert set(d.targets) == {"TLT", "SHY"} and d.targets["SHY"] == pytest.approx(0.6666, abs=1e-3)
    assert rotation(st, market_at(bars, "2026-12-15"), {}) is None   # une seule décision par mois


def test_leveraged_trend_holds_sso_only_above_the_200_day_average(full_bars):
    from sorel.strategies import lev_trend
    up = dict(full_bars, SPY=make_bars(drift=0.001))
    st = {}
    assert lev_trend(st, market_at(up, "2026-12-14"), {}).targets == {"SSO": 1.0}
    down = dict(full_bars, SPY=make_bars(drift=-0.001))
    st2 = {}
    assert lev_trend(st2, market_at(down, "2026-12-14"), {}).targets == {"SHY": 1.0}
    assert lev_trend(st2, market_at(down, "2026-12-15"), {}) is None   # pas de signal nouveau, pas d'ordre


def test_offensive_division_waits_for_its_own_start(full_bars):
    state = new_state(datetime(2026, 12, 19, tzinfo=timezone.utc))
    res = run_day(state, market_at(full_bars, "2026-12-18"))
    assert not [f for f in res.fills if f.strategy in ("turbo", "rotation")]
    assert state["strategies"]["turbo"]["pending"] is not None
    run_day(state, market_at(full_bars, "2026-12-19"))
    res = run_day(state, market_at(full_bars, "2026-12-21"))
    turbo = [f for f in res.fills if f.strategy == "turbo"]
    assert turbo and all(f.date == "2026-12-21" for f in turbo)
    assert turbo[0].market_price == pytest.approx(full_bars[turbo[0].symbol].loc["2026-12-21", "Open"])
    total = sum(f.notional + f.fee for f in turbo)
    assert total == pytest.approx(config.capital_of("turbo"), rel=1e-3)   # 8 000 $ engagés, pas 5 000


def test_guard_halves_offensive_exposure_after_a_25_pct_drawdown(full_bars, monkeypatch):
    from sorel.engine import update_guard
    monkeypatch.setitem(config.GUARD, "enabled", True)
    state = new_state(datetime(2026, 12, 21, tzinfo=timezone.utc))
    now = datetime(2026, 12, 22, 21, 35, tzinfo=timezone.utc)
    for sid in config.division_ids("offensive"):
        st = state["strategies"][sid]
        st["book"]["cash"] = 0.0
        st["book"]["positions"] = {"QQQ": {"qty": config.capital_of(sid) / 100, "avg_cost": 100.0, "opened": "2026-12-21"}}
        st["base_targets"] = {"QQQ": 1.0}
    assert update_guard(state, {"QQQ": 100.0}, now) == (1.0, None)
    assert update_guard(state, {"QQQ": 74.0}, now) == (0.5, "on")
    assert update_guard(state, {"QQQ": 78.0}, now) == (0.5, None)      # toujours au-delà de −20 %
    assert update_guard(state, {"QQQ": 81.0}, now) == (1.0, "off")
    q = make_bars(base=100.0)
    pre = float(q.loc["2026-12-21", "Close"])
    q.loc[q.index >= "2026-12-22", ["Open", "High", "Low", "Close"]] *= 0.7
    bars = dict(full_bars, QQQ=q)
    for sid in config.division_ids("offensive"):
        state["strategies"][sid]["book"]["positions"]["QQQ"] = {"qty": config.capital_of(sid) / pre, "avg_cost": pre,
                                                                "opened": "2026-12-21"}
        state["strategies"][sid]["book"]["qty_log"] = {}
    state["guards"]["offensive"] = {"active": False, "peak": 25_000.0}
    state["strategies"]["turbo"].update({"last_decision": "2026-12-21", "in_trend": True})   # pas de nouveau signal
    res = run_day(state, market_at(bars, "2026-12-22"))
    turbo = [j["text"] for j in res.journal if j["strategy"] == "turbo" and j["kind"] == "decision"]
    assert turbo and turbo[0].startswith("Garde-fou activé")
    assert state["strategies"]["turbo"]["pending"]["targets"] == {"QQQ": 0.5}
    texts = [j["text"] for j in res.journal if j["strategy"] == "rotation" and j["kind"] == "decision"]
    assert state["guards"]["offensive"]["active"] and texts
    pend = state["strategies"]["rotation"]["pending"]["targets"]
    assert sum(pend.values()) <= 0.5 + 1e-6                            # exposition divisée par deux


def test_italian_tax_rules():
    from sorel.italia import tax_on_sale
    tax = {"carry": [], "paid": 0.0}
    assert tax_on_sale(tax, "etf", 1000.0, 2026) == (pytest.approx(260.0), 0.0)        # 26 %, aucune compensation
    t, c = tax_on_sale(tax, "etf", -500.0, 2026)
    assert t == 0 and c == pytest.approx(500.0)
    assert tax_on_sale(tax, "etf", 100.0, 2026)[0] == pytest.approx(26.0)               # la perte d'ETF n'aide pas un gain d'ETF
    t, c = tax_on_sale(tax, "etc", 300.0, 2026)                                         # l'or (ETC) l'utilise
    assert t == 0 and c == pytest.approx(-300.0)
    t, c = tax_on_sale(tax, "etp", 400.0, 2026)
    assert t == pytest.approx(200.0 * 0.26) and c == pytest.approx(-200.0)            # reste 200 de pertes à utiliser
    assert tax_on_sale(tax, "etf_gov", 1000.0, 2026)[0] == pytest.approx(125.0)          # titres d'État : 12,5 %
    t, c = tax_on_sale(tax, "etf_gov", -1000.0, 2026)
    assert c == pytest.approx(1000.0 * 0.125 / 0.26)
    old = {"carry": [[2020, 1000.0]], "paid": 0.0}
    assert tax_on_sale(old, "etc", 100.0, 2026)[0] == pytest.approx(26.0)               # perte de 2020 expirée


def test_italy_mirror_executes_at_the_next_european_open(full_bars):
    from sorel import italia
    bars = eu_bars(full_bars)
    state = new_state(datetime(2026, 12, 13, tzinfo=timezone.utc))
    m = market_at(bars, "2026-12-14")                  # 21 h 35 UTC : Milan est fermé
    res = run_day(state, m)
    italia.run(state, m, res.decisions)
    m2 = market_at(bars, "2026-12-15")
    res2 = run_day(state, m2)
    out = italia.run(state, m2, res2.decisions)
    sp = [f for f in out.fills if f.strategy == "sp500"]
    assert sp and sp[0].symbol == "CSSPX.MI" and sp[0].date == "2026-12-15"
    assert sp[0].market_price == pytest.approx(bars["CSSPX.MI"].loc["2026-12-15", "Open"])
    assert italia.eligible_day("2026-12-15T07:30:00+00:00", "2026-12-14") == "2026-12-15"   # 8 h 30 à Rome
    assert italia.eligible_day("2026-12-15T08:30:00+00:00", "2026-12-14") == "2026-12-16"   # après 9 h


def test_italy_bollo_charged_at_quarter_end(full_bars):
    from sorel import italia, store, valuation
    bars = eu_bars(full_bars)
    state = new_state(datetime(2026, 12, 13, tzinfo=timezone.utc))
    for day in pd.date_range("2026-12-14", "2027-01-05", freq="B"):
        m = market_at(bars, day)
        res = run_day(state, m)
        out = italia.run(state, m, res.decisions)
        store.append_trades(res.fills, m.now.isoformat())
        store.append_it_trades(out.fills, m.now.isoformat())
    bollo = [t for t in store.read_it_trades() if t["side"] == "BOLLO" and t["strategy"] == "sp500"]
    assert len(bollo) == 1 and bollo[0]["date"] == "2026-12-31"
    value = 5000.0
    assert float(bollo[0]["notional"]) == pytest.approx(value * 0.002 * 16 / 365, rel=0.15)
    eq = valuation.build_it(m, store.read_it_trades(), store.read_it_equity())
    last = eq[eq["strategy"] == "sp500"].iloc[-1]
    assert last["net"] < last["equity"]                                # impôt latent et timbre déduits


def test_european_last_close_taken_from_metadata():
    from sorel.data import fill_last_close
    idx = pd.to_datetime(["2026-12-17", "2026-12-18"])
    df = pd.DataFrame({"Open": [710.0, 723.0], "High": [723.0, 730.0], "Low": [710.0, 722.0],
                       "Close": [723.2, float("nan")], "Volume": [5000, 6000]}, index=idx)
    meta = {"regularMarketPrice": 738.76, "regularMarketTime": pd.Timestamp("2026-12-18 17:35:29+01:00")}
    out = fill_last_close(df, meta)
    assert out["Close"].iloc[-1] == pytest.approx(738.76) and out["High"].iloc[-1] == pytest.approx(738.76)
    stale = {"regularMarketPrice": 700.0, "regularMarketTime": pd.Timestamp("2026-12-17 17:35:00+01:00")}
    assert pd.isna(fill_last_close(df, stale)["Close"].iloc[-1])      # prix d'un autre jour : ignoré


def test_offensive_ai_validation_allows_leverage_up_to_40_pct():
    from sorel.ai_manager import validate
    w = validate({"weights": {"SSO": 0.6, "QQQ": 0.35, "TSLA": 0.2, "BTC": 0.1}}, "offensive")
    assert w == {"SSO": 0.4, "QQQ": 0.35, "BTC-USD": 0.1}
    assert "SSO" not in validate({"weights": {"SSO": 0.3}}, "prudent")


def test_disabled_guard_never_cuts_exposure(full_bars, monkeypatch):
    from sorel.engine import update_guard
    monkeypatch.setitem(config.GUARD, "enabled", False)
    state = new_state(datetime(2026, 12, 21, tzinfo=timezone.utc))
    now = datetime(2026, 12, 22, 21, 35, tzinfo=timezone.utc)
    for sid in config.division_ids("offensive"):
        st = state["strategies"][sid]
        st["book"]["cash"] = 0.0
        st["book"]["positions"] = {"QQQ": {"qty": config.capital_of(sid) / 100, "avg_cost": 100.0, "opened": "2026-12-21"}}
    assert update_guard(state, {"QQQ": 100.0}, now) == (1.0, None)
    assert update_guard(state, {"QQQ": 60.0}, now) == (1.0, None)
    assert state["guards"]["offensive"]["dd"] == pytest.approx(-0.4)      # la baisse reste mesurée et affichée
