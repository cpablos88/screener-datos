from v43 import *
import datetime
a,b=ix('2021-12-27'),ND-1
# --- comprobación del motor nuevo contra el de la mañana: mismo universo (190), misma F (la de hoy), letras al 0 %
F0={t:st0.fscore(t,B0[t])[0] for t in B0 if B0[t].get('opm') is not None}
FH=np.full((ND,NT),-1,np.int8)
for t,f in F0.items():
    if t in J: FH[:,J[t]]=f
U190=[J[t] for t in B0 if t in J]; u190=lambda i:[c for c in U190 if np.isfinite(C[i,c])]
rf=RF.copy(); RF[:]=0; S=senales(a,b,u190,FH); v,tr=filav('motor nuevo, F de hoy, 190',S,a,b); print('total',round((v[-1]-1)*100,1),'(motor anterior: 46 a 68)'); RF[:]=rf
def tot(v): return round((v[-1]/v[0]-1)*100,1)
print('\nINFORMATIVO 2022-2026'); 
sp=simular(fijo('SPY'),a,b,0)[0]; print('SPY',tot(sp),st(sp))
for nm,o in (('universo S&P igual peso',igual()),('SPY sobre MA200',idx_tend(200)),('SPY sobre MA150',idx_tend(150)),('SPY sobre MA250',idx_tend(250)),('QQQ',fijo('QQQ')),('RSP',fijo('RSP'))):
    v,ops,_=simular(o,a,b,.001); print(nm,tot(v),{k:round(float(x),2) for k,x in st(v).items()},'neto',round(st(simular(o,a,b,.001,imp=.21)[0])['cagr'],1),'ops',ops)
R={}
for nm,u,F in (('S&P 500, F época',mb,FP),('190, F época',u190,FP),('190, F hoy',u190,FH)):
    S=senales(a,b,u,F)
    for br in (False,True):
        v,tr=filav(nm+(' + SPY' if br else ''),S,a,b,barrido=br); R[nm,br]=v; print('   total',tot(v))
e=sorted(c for c in U190 if FP[a,c]>=6); print('190 con F época>=6 el 27-12-21:',len(e),'comprar y mantener',round(np.nanmean(CF[b,e]/CF[a,e]-1)*100,1),'| los 190 disponibles',round(np.nanmean([CF[b,c]/CF[a,c]-1 for c in U190 if np.isfinite(C[a,c])])*100,1))
# --- idea 6 en validación y todo el periodo 2012-2021
for x,y in (PER['valid'],(ix('2012-01-01'),PER['valid'][1])):
    S=senales(x,y,mb,FP); v,tr,_=cartera(S,x,y); s=simular(fijo('SPY'),x,y,0)[0]
    for w in (.6,.7):
        rs,rv=s[1:]/s[:-1]-1,v[1:]/v[:-1]-1; m=np.cumprod(np.insert(1+w*rs+(1-w)*rv,0,1)); print(D[x][:7],f'6 núcleo {w:.0%} SPY + v4.3',{k:round(float(z),2) for k,z in st(m).items()},'SPY',{k:round(float(z),2) for k,z in st(s).items()})
x,y=ix('2008-01-01'),ND-1
for nm,o in (('SPY',fijo('SPY')),('SPY MA150',idx_tend(150)),('SPY MA200',idx_tend(200)),('SPY MA250',idx_tend(250))):
    v,ops,_=simular(o,x,y,.001 if 'MA' in nm else 0); print('2008-2026',nm,{k:round(float(z),2) for k,z in st(v).items()},'neto',round(st(simular(o,x,y,.001,imp=.21)[0])['cagr'],2),'ops',ops)
# cuántas ventanas de 3 años gana v4.3 a SPY, 2012-2026
S=senales(ix('2012-01-01'),ND-1,mb,FP); v,tr,ex=cartera(S,ix('2012-01-01'),ND-1); s=simular(fijo('SPY'),ix('2012-01-01'),ND-1,0)[0]; w=[(v[i+756]/v[i])>(s[i+756]/s[i]) for i in range(0,len(v)-756,21)]
print('2012-2026 v4.3 S&P',{k:round(float(z),2) for k,z in st(v).items()},'SPY',{k:round(float(z),2) for k,z in st(s).items()},'ventanas de 3 años que gana',sum(w),'de',len(w),'ops/año',len(tr)/15)
yr=lambda q,o:{}
