"""Attaque : et avec un vrai petit budget ? Montants de départ, versements mensuels, 1 € par ordre ou plan d'épargne sans frais."""
from outils import *
from sorel import italia
from sorel.broker import Book

b = bench()
ids = ["sorel", "turbo", "moteur", "sp500"]
D = {i: dict(decisions(b, i)) for i in ids}
FULL = {i: decisions(b, i) for i in ids}


def life(i, s, h, first, monthly, fee_buy):
    """Versement en fin de mois ; l'argent frais complète d'abord les lignes en retard. Vente seulement quand la règle le demande."""
    cap, fee = config.CAPITAL, config.FEE
    config.CAPITAL = first
    book = Book("x"); config.CAPITAL = cap
    paid = first; w = [d for d in FULL[i] if d[0] < s][-1][1]
    todo = True
    for k in range(s, s + h + 1):
        if k - 1 in D[i] and D[i][k - 1] != w: w, todo = D[i][k - 1], True
        if monthly and k - 1 in b.month_ends and k > s: book.cash += monthly; paid += monthly; todo = True
        if todo:
            need = set(w) | set(book.positions) | {"cash"}; pr = {a: float(b.px[a][k]) for a in need}
            config.FEE = fee_buy if monthly and k - 1 in b.month_ends else fee
            book.rebalance(w, pr, b.cal[k].strftime("%Y-%m-%d"), "", {a: "" for a in need}); todo = False
            config.FEE = fee
    pr = {a: float(b.px[a][s + h]) for a in book.positions}
    lots = [(config.ASSETS[a]["tax"], p["qty"] * (pr[a] - p["avg"])) for a, p in book.positions.items()]
    v = book.value(pr) - italia.latent(lots, sum(c[1] for c in book.tax["carry"]), sum(c[1] for c in book.tax["carry_btc"]))
    return v, paid


i0 = int(b.cal.searchsorted(pd.Timestamp("2005-12-01")))
print("1) Un seul versement, gardé 5 ans, 1 € par ordre : gain net médian par an")
for first in (300, 500, 1000, 5000):
    out = []
    for i in ids:
        x = [life(i, s, 1260, first, 0, 1)[0] / first for s in range(i0, len(b.cal) - 1261, 126)]; out.append(f"{i} {100 * (np.median(x) ** .2 - 1):.1f} %")
    print(f"  {first:5d} € : " + ", ".join(out))
print("2) 100 € au départ puis versement chaque mois, pendant 5 ans : argent récupéré net pour l'argent versé")
for m in (50, 100, 200):
    for fee, nm in ((1.0, "1 € par ordre"), (0.0, "plan d'épargne sans frais")):
        out = []
        for i in ids:
            r = [life(i, s, 1260, 100, m, fee) for s in range(i0, len(b.cal) - 1261, 126)]; x = np.array([v / p for v, p in r])
            out.append(f"{i} médiane ×{np.median(x):.2f}, pire ×{x.min():.2f}")
        print(f"  {m:3d} €/mois, {nm:26s} (versé {r[0][1]:.0f} €) : " + " ; ".join(out))
