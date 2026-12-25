from base import *
SPY=J['SPY']; MES=FINMES
def mom(k,modo):
    """momento a cierre k por columna"""
    f=lambda a,b:CF[k-b]/CF[k-a]-1 if k-a>=0 else np.full(NT,np.nan)
    ok=np.isfinite(C[k])&(np.isfinite(C[k-252]) if k>=252 else False)
    r={'12-1':lambda:f(252,21),'6-12':lambda:(f(126,0)+f(252,0))/2,'3-6-12':lambda:(f(63,0)+f(126,0)+f(252,0))/3,'6':lambda:f(126,0),'12':lambda:f(252,0)}[modo]()
    return np.where(ok,r,np.nan)
MA={n:ma(C[:,SPY],n) for n in (150,200,250)}
def alcista(k,n=200): return C[k,SPY]>MA[n][k]
def idx_tend(n): return {k:({SPY:1.0} if alcista(k,n) else {}) for k in MES if k>=n}
SECT=[J[t] for t in ('XLK','XLF','XLE','XLV','XLI','XLP','XLY','XLB','XLU','XLC','XLRE')]
def rot_etf(n,modo,extra=(),absol=True):
    cols=SECT+[J[t] for t in extra]; o={}
    for k in MES:
        if k<260: continue
        m=mom(k,modo); L=sorted((c for c in cols if np.isfinite(m[c])),key=lambda c:-m[c])[:n]
        o[k]={c:1/n for c in L if not absol or m[c]>0}
    return o
_mb={}
def mb(k):
    if k not in _mb: _mb[k]=[c for c in miembros(D[k])[0] if np.isfinite(C[k,c])]
    return _mb[k]
def acc_mom(n,modo,filtro=True,calidad=None,buffer=1.5,parada=None,peso='igual'):
    """n líderes por momento del S&P 500 de la fecha; se mantiene un valor mientras siga entre los n*buffer primeros."""
    o={}; ant=[]
    for k in MES:
        if k<260: continue
        if filtro and not alcista(k): o[k]=dict(parada or {}); ant=[]; continue
        m=mom(k,modo); U=[c for c in mb(k) if np.isfinite(m[c]) and (calidad is None or calidad(k,c))]
        R=sorted(U,key=lambda c:-m[c]); top=set(R[:int(n*buffer)])
        s=[c for c in ant if c in top][:n]; s+=[c for c in R if c not in s][:n-len(s)]; ant=s
        o[k]={c:1/n for c in s}
        if len(s)<n and parada:
            for c,w in parada.items(): o[k][c]=o[k].get(c,0)+w*(1-len(s)/n)
    return o
def igual():  return {k:{c:1/len(mb(k)) for c in mb(k)} for k in MES}
def fijo(t): return {MES[0]:{J[t]:1.0}}
def fila(nm,obj,per,coste=.001):
    a,b=PER[per]; v,ops,rot=simular(obj,a,b,coste); s=st(v); vi,_,_=simular(obj,a,b,coste,imp=.21); si=st(vi)
    print(f"{per:7s}{nm:34s} anual {s['cagr']:5.1f}%  caída {s['dd']:6.1f}%  Sharpe {s['sh']:.2f}  neto imp. {si['cagr']:5.1f}%  órdenes/año {ops/((b-a+1)/252):5.0f}",flush=True); return s
