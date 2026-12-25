"""Regla del S&P 500 Momentum (metodología oficial) sobre los componentes de cada fecha."""
from capi import *
import calendar
PX=CXF; SPY=J['SPY']
def finmes(y,m):
    while m<1: m+=12; y-=1
    return ix(f'{y+(m==12)}-{m%12+1:02d}-01')-1
def tercer_viernes(y,m):
    v=[d for d in range(1,22) if dt.date(y,m,d).weekday()==4][2]; f=f'{y}-{m:02d}-{v:02d}'; i=ix(f); return i if i<ND and D[i]==f else i-1
REB=[(y,m) for y in range(2007,2027) for m in (3,9) if f'{y}-{m:02d}'>='2007-09']
_u={}
def univ(r):
    if r not in _u: _u[r]=[c for c in miembros(D[r])[0] if np.isfinite(C[r,c]) and np.isfinite(CAP[r,c]) and CAP[r,c]>0]
    return _u[r]
def pesos(base,mc,emp,capm=.09,veces=3):
    w=base/base.sum(); lim=np.minimum(capm,veces*mc)
    g=[i for i,c in enumerate(emp) if T[c] in ('GOOG','GOOGL')]
    if len(g)==2: lim[g]=np.minimum(lim[g],capm*base[g]/base[g].sum())   # el 9 % es por empresa
    lib=np.ones(len(w),bool)
    for _ in range(60):
        ex=w>lim+1e-12
        if not ex.any(): break
        lib&=~ex; w[ex]=lim[ex]; r=1-w[~lib].sum()
        if not lib.any() or r<=0: break
        w[lib]=base[lib]/base[lib].sum()*r
    return w/w.sum()
def regla(n=100,meses=12,peso='cap',anios=None):
    obj={}; ant=set(); info=[]
    for y,m in REB:
        e=tercer_viernes(y,m) if D[-1]>=f'{y}-{m:02d}-20' else None
        if e is None or e>=ND: continue
        r=finmes(y,m-1); a1=finmes(y,m-2); a0=finmes(y,m-2-meses)
        if a0<0: continue
        U=univ(r); seg=C[a0:a1+1][:,U]; ok=np.isfinite(seg).sum(0)>=.6*(a1-a0); U=[c for c,o in zip(U,ok) if o and np.isfinite(PX[a0,c])]
        q=PX[a0:a1+1][:,U]; ret=q[1:]/q[:-1]-1; v=(q[-1]/q[0]-1)/ret.std(0)
        z=np.clip((v-v.mean())/v.std(),-3,3); s=np.where(z>0,1+z,1/(1-z)); od=np.argsort(-s,kind='stable'); rk=np.empty(len(U),int); rk[od]=np.arange(len(U))
        N=min(n,int(len(U)*n/500)+0) if False else n
        sel=[i for i in od if rk[i]<.8*N]; sel+=[i for i in od if .8*N<=rk[i]<1.2*N and U[i] in ant][:N-len(sel)]; ss=set(sel); sel+=[i for i in od if i not in ss][:N-len(sel)]
        ant={U[i] for i in sel}; mcT=CAP[r,univ(r)].sum(); mc=CAP[r,[U[i] for i in sel]]
        w=pesos(mc*s[sel],mc/mcT,[U[i] for i in sel]) if peso=='cap' else np.full(len(sel),1/len(sel))
        dr=PX[e-1,[U[i] for i in sel]]/PX[r,[U[i] for i in sel]]; w=w*dr if peso=='cap' else w; w=w/w.sum()
        obj[e-1]={U[i]:float(x) for i,x in zip(sel,w)}; info.append((D[e],len(U)))
    return obj,info
def capuniv():
    o={}
    for y,m in REB:
        if D[-1]<f'{y}-{m:02d}-20': continue
        e=tercer_viernes(y,m)-1; U=univ(e); w=CAP[e,U]/CAP[e,U].sum(); o[e]={c:float(x) for c,x in zip(U,w)}
    return o
def curva(o,a,b,coste=.001,imp=0): return simular(o,a,b,coste,imp=imp)
if __name__=='__main__':
    O1,inf=regla(); print(inf[0],inf[-1],len(O1))
    for k in (list(O1)[17],list(O1)[-6],list(O1)[-1]): print(D[k+1],[(T[c],round(w*100,1)) for c,w in sorted(O1[k].items(),key=lambda x:-x[1])[:14]])
    # 1) fidelidad
    a,b=ix('2015-11-02'),ND-1; v,_,rot=curva(O1,a,b,0); r=C[a:b+1,J['SPMO']]
    me=[i-a for i in FINMES if a<=i<=b]; x,y=v[me],r[me]; rx,ry=x[1:]/x[:-1]-1,y[1:]/y[:-1]-1; rs=C[a:b+1,SPY][me]; rs=rs[1:]/rs[:-1]-1
    print('FIDELIDAD corr mensual',np.corrcoef(rx,ry)[0,1].round(3),'corr del exceso sobre SPY',np.corrcoef(rx-rs,ry-rs)[0,1].round(3),'| copia',round(st(v)['cagr'],1),'SPMO',round(st(r)['cagr'],1),'SPY',round(st(C[a:b+1,SPY])['cagr'],1),'rotación/año',round(rot,2))
