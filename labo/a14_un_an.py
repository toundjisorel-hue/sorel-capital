"""Attaque : et un an de saison, est-ce assez pour désigner la meilleure stratégie ? Et que peut-on attendre d'une année ?"""
from outils import *
b=bench(); ids=["sorel","turbo","moteur","rotation","sp500"]
C=curves(b,ids,"2005-12-01"); LR={i:backtest.summary(b.run(decisions(b,i),"2005-12-01"))["net_cagr"] for i in ids}; order=sorted(ids,key=lambda i:-LR[i])
print("ordre long terme", order, LR)
for n,h in (("2 mois",42),("6 mois",126),("1 an",252),("2 ans",504),("3 ans",756),("5 ans",1260)):
    R=(C.shift(-h)/C-1).dropna(); win=R.idxmax(axis=1).value_counts(normalize=True); rk=R.rank(axis=1,ascending=False); ref=pd.Series({i:order.index(i)+1 for i in ids})
    rho=rk.apply(lambda r:r.corr(ref,method="spearman"),axis=1).mean()
    print(f"{n:6s} la meilleure est en tête {100*win.get(order[0],0):.0f} % | accord {rho:+.2f} | devant le S&P gardé :", {i:round(100*(R[i]>R.sp500).mean()) for i in ids if i!='sp500'})
print("\n1 an (net d'impôts si tout vendu, approché par la courbe après frais) : centiles et années perdantes")
def dd1y(c,h=252):
    v=c.to_numpy(); out=[]
    for i in range(0,len(v)-h,5):
        w=v[i:i+h+1]; out.append((w/np.maximum.accumulate(w)-1).min())
    return np.array(out)
B=curves(b,["bitcoin"],"2018-01-02")
for i in ids+["bitcoin"]:
    c=(C if i!="bitcoin" else B)[i]; R=(c.shift(-252)/c-1).dropna(); d=dd1y(c)
    print(f"{i:9s} p5 {100*R.quantile(.05):6.1f} p10 {100*R.quantile(.1):6.1f} p25 {100*R.quantile(.25):6.1f} médiane {100*R.median():6.1f} p75 {100*R.quantile(.75):6.1f} p90 {100*R.quantile(.9):6.1f} | perdantes {100*(R<0).mean():4.0f} % | pire an {100*R.min():6.1f} | chute dans l'année : médiane {100*np.median(d):5.1f} p90 {100*np.quantile(d,.1):5.1f} p95 {100*np.quantile(d,.05):5.1f} pire {100*d.min():5.1f}")
