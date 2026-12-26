"""Attaque : les étiquettes des verdicts tiennent-elles à un détail ? Cent réglages voisins des trois seuils."""
import collections
import itertools
import json

from outils import *
from sorel import verdict

S = json.loads((config.ROOT / "data" / "2027" / "historique.json").read_text(encoding="utf-8"))["strategies"]
ref = S[config.BENCHMARK]


def label(x, ahead, ratio, give):
    gains = x["five"]["ahead"] > ahead
    guards = verdict.worst(x) >= verdict.worst(ref) * ratio and x["net_cagr"] >= ref["net_cagr"] - give
    return ("double" if guards else "moteur") if gains else ("bouclier" if guards else "faible")


grid = list(itertools.product((40, 45, 50, 55, 60), (.5, .6, 2 / 3, .75), (0, .5, 1, 1.5, 2)))
print(f"{len(grid)} réglages : devant le S&P 40 à 60 fois sur 100, chute réduite d'un quart à la moitié, gain sacrifié de 0 à 2 points")
for sid in ("sorel", "turbo", "moteur", "rotation"):
    count = collections.Counter(label(S[sid], *g) for g in grid)
    print(f"  {config.strategy(sid)['name']:18s} publié : {verdict.role(S[sid], ref)[0]:9s} | " + ", ".join(f"{verdict.ROLES[k][0]} {n}" for k, n in count.most_common()))
