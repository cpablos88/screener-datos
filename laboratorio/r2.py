from v43 import *
import collections
# predice F? (diseño 2012-2016): rentabilidad del mes siguiente por grupo de F, sobre la media del universo
for nm,a,b in (('diseño 2012-16',ix('2012-01-01'),ix('2017-01-01')),('valid',*PER['valid'])):
    g=collections.defaultdict(list)
    for x,y in zip(MES,MES[1:]):
        if not a<=x<b: continue
        U=[c for c in mb(x) if FP[x,c]>=0]; r=CF[y,U]/CF[x,U]-1; m=r.mean()
        for lo,hi,k in ((0,3,'0-3'),(4,5,'4-5'),(6,7,'6-7'),(8,10,'8-10')):
            q=[r[j]-m for j,c in enumerate(U) if lo<=FP[x,c]<=hi]
            if len(q)>=3: g[k].append(np.mean(q))
    print(nm,{k:f"{np.mean(v)*1200:+.1f} %/año (t={np.mean(v)/np.std(v)*len(v)**.5:.1f})" for k,v in g.items()})
D0=(ix('2012-01-01'),PER['diseño'][1]); V0=PER['valid']
fila_=lambda nm,o,a,b:print(f"{D[a][:7]} {nm:30s}",{k:round(x,2) for k,x in st(simular(o,a,b,0)[0]).items()})
for a,b in (D0,V0): fila_('SPY',fijo('SPY'),a,b); fila_('universo igual peso',igual(),a,b); fila_('universo F>=6 igual peso',{k:{c:1/max(1,sum(FP[k,x]>=6 for x in mb(k))) for c in mb(k) if FP[k,c]>=6} for k in MES if k>=ix('2011-12-01')},a,b)
PER['d12']=D0
for p in ('d12','valid'):
    for q in (6,7,8):
        for f in (True,False):
            for m in ('12-1','6-12'):
                for n in (10,20,30): fila(f"4 F>={q} top{n} {m} {'filtro' if f else 'sin f.'}",acc_mom(n,m,f,calidad=lambda k,c,q=q:FP[k,c]>=q),p)
for a,b in (D0,V0):
    S=senales(a,b,mb,FP); print('señales',sum(map(len,S.values())))
    filav('5 v4.3 F época',S,a,b); filav('5b v4.3 + liquidez en SPY',S,a,b,barrido=True)
    F8=np.where(FP>=0,8,-1).astype(np.int8); S=senales(a,b,mb,F8); filav('5 v4.3 sin F (todos 8)',S,a,b)
