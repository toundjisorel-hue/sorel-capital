"""Répétition générale avant de publier un changement du moteur : on part de l'état réel du robot (copie jetable), on fabrique la suite
du marché, et on lance le vrai programme trois fois par jour. Rien n'est envoyé, aucun fichier du robot n'est touché.

    python labo/repetition.py [graine] [jours] [-v]      # 14 jours par défaut ; 0 = jusqu'à la fin de la saison ; -v montre les messages
    python labo/repetition.py 1 14 --panne=2026-12-27:2026-12-30     # GitHub ne lance plus rien entre ces deux dates
    python labo/repetition.py 1 14 --chance=0.3                      # seulement 3 passages sur 10 ont lieu
    python labo/repetition.py 1 0 --pas=1                            # toute la saison, un seul passage par nuit (plus rapide)"""
import html
import json
import os
import re
import shutil
import sys
import tempfile
import warnings
from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np
import pandas as pd

warnings.filterwarnings("ignore")
ROOT = Path(__file__).resolve().parent.parent
RUN = Path(os.environ.get("SOREL_REPETITION", Path(tempfile.gettempdir()) / "sorel_repetition"))
args = [a for a in sys.argv[1:] if not a.startswith("-")]
OPT = dict(a[2:].split("=", 1) for a in sys.argv[1:] if a.startswith("--") and "=" in a)
SEED, DAYS = int(args[0]) if args else 1, int(args[1]) if len(args) > 1 else 14

shutil.rmtree(RUN, ignore_errors=True)
shutil.copytree(ROOT / "data" / "2027", RUN / "data")
shutil.copytree(ROOT / "site", RUN / "site")
os.environ.update(SOREL_DATA_DIR=str(RUN / "data"), SOREL_SITE_DATA=str(RUN / "site" / "data"), GROQ_API_KEY="essai",
                  SOREL_REPO_URL="https://github.com/toundjisorel-hue/sorel-capital", SOREL_DASHBOARD_URL="https://toundjisorel-hue.github.io/sorel-capital/")
sys.path.insert(0, str(ROOT))
from sorel import __main__ as robot, config, data, engine, llm, report, store  # noqa: E402
from sorel.broker import Book  # noqa: E402

real = data.fetch()
END = datetime.fromisoformat(config.SEASON["end"]).replace(tzinfo=timezone.utc) + timedelta(days=4)
stop = min(END, real.now + timedelta(days=DAYS)) if DAYS else END
OFF_US = {"2026-12-25", "2027-01-01", "2027-01-18", "2027-02-15", "2027-03-26", "2027-05-31", "2027-06-18", "2027-07-05", "2027-09-06", "2027-11-25", "2027-12-24"}
OFF_EU = {"2026-12-24", "2026-12-25", "2026-12-31", "2027-01-01", "2027-03-26", "2027-03-29", "2027-12-24", "2027-12-31"}
rng, future = np.random.default_rng(SEED), {}
for t, df in real.bars.items():
    kind, first = data._kind(t), df.index[-1] + pd.Timedelta(days=1)
    off = OFF_EU if kind == "eu" else OFF_US
    days = [d for d in pd.bdate_range(first, stop.date()) if d.strftime("%Y-%m-%d") not in off] if kind in ("eu", "us") else list(pd.date_range(first, stop.date()))
    base = df[["Open", "High", "Low", "Close", "Dividends", "Volume"]].copy()
    px, rows = float(base["Close"].iloc[-1]), []
    for _ in days:
        o = px * (1 + rng.normal(0, .006))
        c = o * (1 + rng.normal(.001, .012))
        rows.append([o, max(o, c), min(o, c), c, 0.0, 1000.0])
        px = c
    future[t] = data.add_features(pd.concat([base, pd.DataFrame(rows, index=pd.DatetimeIndex(days), columns=base.columns)]) if rows else base)


class Reply:
    status_code, headers = 200, {}

    def __init__(self, text):
        self.text = text

    def json(self):
        return {"choices": [{"finish_reason": "stop", "message": {"content": self.text}}]}


def fake_post(url, headers=None, json=None, timeout=None, _dumps=json.dumps):
    bold = "offensif" in json["messages"][0]["content"]
    w = {"energie": .3, "sante": .3, "nasdaq": .3} if bold else {"sp500": .3, "or": .2, "oblig10": .2}
    return Reply(_dumps({"weights": w, "conviction": 60, "summary": "Réponse d'essai.", "main_risk": "essai"}))


luck = np.random.default_rng(1000 + SEED)


def down(ts) -> bool:
    """Passage perdu : panne entre deux dates, ou malchance."""
    a, b = (OPT.get("panne") or ":").split(":")
    return bool(a and a <= ts.strftime("%Y-%m-%d") <= b) or luck.random() > float(OPT.get("chance", 1))


sent, now = [], real.now
llm.requests.post = fake_post
report.send = lambda text, quiet=False: (sent.append((now, quiet, text)), True)[1]
known, day = len(store.read_jsonl(store.RUNS)), real.now.replace(hour=0, minute=0, second=0, microsecond=0)
while day <= stop:
    for h, m in ((1, 39), (3, 27), (12, 34)) if OPT.get("pas") != "1" else ((3, 27),):
        now = day.replace(hour=h, minute=m)
        if now <= real.now or now > stop or down(now):
            continue
        robot._market = lambda: data.Market(bars=future, now=now, hourly_btc=real.hourly_btc, repaired={})
        assert robot.main(["run"]) == 0
    day += timedelta(days=1)

state, equity, trades = store.load_json(store.STATE), store.read_equity(), store.read_trades()
market = data.Market(bars=future, now=now)
sessions = [d for d in market.sessions(config.SEASON["start"]) if d <= config.SEASON["end"]]
failed, wrong = [r for r in store.read_jsonl(store.RUNS)[known:] if not r["ok"]], 0
if sessions:
    prices = engine.closes(market, sessions[-1])
    for c in config.STRATEGIES:                 # le timbre peut faire passer le liquide un peu sous zéro : 0,2 % par an, toléré jusqu'à 0,3 %
        book = Book(c["id"], state["strategies"][c["id"]]["book"])
        value = book.value(prices)
        ledger = equity[(equity.strategy == c["id"]) & (equity.date == sessions[-1])].equity.iloc[0]
        bad = abs(value - ledger) > .01 or book.cash < -value * 0.003 or any(p["qty"] < 0 for p in book.positions.values())
        wrong += bad
        n = sum(t["strategy"] == c["id"] and t["asset"] != "cash" and t["side"] in ("ACHAT", "VENTE") for t in trades)
        print(f"{c['name']:22s} portefeuille {value:9.2f}  registre {ledger:9.2f}  ordres {n:3d}  {'PROBLÈME' if bad else 'ok'}")
    print(f"du {sessions[0]} au {sessions[-1]} : {len(sessions)} séances")
print(f"passages en alerte : {len(failed)} | écarts : {wrong} | messages Telegram : {len(sent)} | page d'essai : {RUN / 'site'}")
if "-v" in sys.argv:
    for ts, quiet, text in sent:
        print("\n=====", ts.astimezone(data.ROME).strftime("%d/%m %H h %M"), "sans son" if quiet else "avec son")
        print(html.unescape(re.sub(r"<[^>]+>", "", text)))
sys.exit(1 if failed or wrong else 0)
