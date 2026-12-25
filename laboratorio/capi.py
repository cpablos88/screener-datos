"""Capitalización aproximada de cada valor y día: acciones diluidas de la SEC (base de splits de hoy) x cierre sin dividendos."""
from base import *
import base as _b
# símbolos que hoy pertenecen a otra empresa: fuera (o al símbolo actual de la empresa original)
REUSO='GP EC CD ASO ACV LU ET PD H ADCT CC CCU BUD WB EQ SGP DYN SII KG MI AGL CPWR EP MMI SUN S LIFE BEAM NU ACT ADT POM TE SE APC STI LB PARA MBC'.split()
_b.MAP['BBT']='TFC'
_mb0=_b.miembros
def miembros(d):
    import bisect
    L=_b._c[bisect.bisect_right(_b._cd,d)-1][1]; mal=set()
    U,n=_mb0(d); ex={J[t] for t in REUSO if t in J and t in L and not (t in ('LB','PARA','ADT','S','SE','H','NU') and d>'2024')}
    return [c for c in U if c not in ex],n
import datetime as dt
S=pickle.load(gzip.open(P+'sec.pkl.gz')); FA=S['F']; SPL=json.load(open(P+'splits.json')); CX=np.load(P+'cierre_sin_div.npz')['c'].astype(float)
O=lambda s:dt.date.fromisoformat(s).toordinal(); OD=np.array([O(d) for d in D])
def fac(t,fl):
    f=1.
    for d,v in SPL.get(t,[]):
        if d>fl: f*=v
    return f
SH=np.full((ND,NT),np.nan)
for t in FA:
    L=FA[t].get('WeightedAverageNumberOfDilutedSharesOutstanding')
    if not L: continue
    X={}
    for s,e,v,fl in L:
        if s and 75<=O(e)-O(s)<=385 and v>0: X[fl]=max(X.get(fl,('',0)),(e,v*fac(t,fl)))
    k=sorted((O(f),v[1]) for f,v in X.items())
    if not k: continue
    # corrige unidades (miles/millones) frente a la mediana
    med=np.median([v for _,v in k]); k=[(a,v/10**(3*round(np.log10(v/med)/3))) for a,v in k]
    j=J[t]; i=np.searchsorted([a for a,_ in k],OD,'right')-1; vals=np.array([v for _,v in k]); SH[:,j]=vals[np.maximum(i,0)]
for a,b in (('GOOG','GOOGL'),('FOX','FOXA'),('NWS','NWSA'),('UA','UAA')):
    if a in J and b in J:
        z=np.where(np.isfinite(SH[:,J[a]]),SH[:,J[a]],SH[:,J[b]]); both=np.isfinite(C[:,J[a]])&np.isfinite(C[:,J[b]]); z=np.where(both,z/2,z); SH[:,J[a]]=SH[:,J[b]]=z
CXF=CX.copy()
for i in range(1,ND):
    m=~np.isfinite(CXF[i]); CXF[i,m]=CXF[i-1,m]
# acciones aproximadas (miles de millones, base de splits de hoy) de las que no traen el dato en la SEC
MAN={'XOM':[('2006',5.6),('2008',5.2),('2010',5.0),('2012',4.6),('2014',4.3),('2017',4.25),('2024',4.4),('2026',4.2)],'V':[('2006',3.0),('2012',2.65),('2016',2.4),('2020',2.2),('2024',2.05),('2026',1.9)],
 'BRK-B':[('2006',2.32),('2010',2.47),('2020',2.35),('2022',2.2),('2024',2.16)],'SYY':[('2006',.6),('2016',.56),('2020',.51),('2024',.5)],'STZ':[('2006',.21),('2014',.2),('2020',.19)],'AJG':[('2006',.19),('2021',.21),('2025',.255)],'KKR':[('2006',.89)],'ARES':[('2006',.22)],'ERIE':[('2006',.0522)]}
for t,L in MAN.items():
    if t in J:
        for a,v in L: SH[ix(a+'-01-01'):,J[t]]=v*1e9
FLOT={'WMT':.5,'ORCL':.6,'AMZN':.88,'META':.87,'TSLA':.82}   # capital flotante aproximado
CAP=SH*CXF
for j in range(NT):      # empresas que informan en millones: su mediana queda por debajo de 1.000 M$
    m=np.nanmedian(CAP[:,j]) if np.isfinite(CAP[:,j]).any() else np.nan
    while np.isfinite(m) and T[j] not in MAN and 0<m<3e8 and T[j] not in ('^IRX',): CAP[:,j]*=1000; m*=1000
for t,f in FLOT.items(): CAP[:,J[t]]*=f
if __name__=='__main__':
    for y in ('2008-02-29','2012-02-29','2016-02-29','2020-02-28','2024-02-29','2026-11-30'):
        k=ix(y); U=[c for c in miembros(D[k])[0] if np.isfinite(C[k,c])]; falta=[T[c] for c in U if not np.isfinite(CAP[k,c])]
        top=sorted((c for c in U if np.isfinite(CAP[k,c])),key=lambda c:-CAP[k,c])[:16]
        print(y,len(U),'sin capitalización',len(falta),falta[:60]); print('   ',[(T[c],round(CAP[k,c]/1e9)) for c in top], 'mín',[(T[c],round(CAP[k,c]/1e9,2)) for c in sorted((c for c in U if np.isfinite(CAP[k,c])),key=lambda c:CAP[k,c])[:6]])
