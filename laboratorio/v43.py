"""Reglas v4.3 sobre el histórico largo, con F de época y componentes del S&P 500 de cada fecha. Simulación de cartera completa."""
from ideas import *
import sys; sys.path.insert(0,'/home/claude/tools'); import screener_tools as st0
from collections import namedtuple
_q=lambda k:np.load(P+k+'.npz')['x']
def _r(k): x=_q(k).astype(float); x[x==-32768]=np.nan; return C*(1+x/10000)
OP,HI,LO=_r('open'),_r('high'),_r('low')
S0=pickle.load(gzip.open(P+'sec.pkl.gz')); SIC={t:int(v[0]) for t,v in S0['sic'].items() if v and v[0]}
B0=json.load(open('/home/claude/tools/base.json'))['S']; FP=np.load('fp.npy')
def etf_de(t):
    if t in B0: return st0.etfs(t,B0[t]['blk'])
    s=SIC.get(t,0); r=lambda *z:any(a<=s<=b for a,b in z)
    if s==3674: return ['SMH']
    if r((7370,7374)): return ['IGV']
    if r((3570,3579),(3661,3679)): return ['XLK']
    if s==6798 or r((6500,6599)): return ['XLRE']
    if s==6324: return ['XLV']
    if r((6000,6499),(6700,6799)): return ['XLF']
    if r((1040,1049)): return ['GDX']
    if r((1200,1399),(2900,2999)): return ['XLE']
    if r((4900,4999)): return ['XLU']
    if s==2836: return ['XBI']
    if r((2833,2835),(3840,3851),(8000,8099),(5122,5122),(5047,5047)): return ['XLV']
    if r((2000,2199),(5140,5149),(5400,5499),(2840,2844),(5912,5912)): return ['XLP']
    if r((4800,4899),(2700,2799),(7800,7841)): return ['XLC']
    if r((1000,1099),(2600,2899),(3200,3399)): return ['XLB']
    if r((3720,3728),(3760,3769)): return ['ITA']
    if r((5200,5999),(7000,7099),(3711,3716),(2300,2399),(3140,3149),(7900,7999),(1520,1531),(2500,2599)): return ['XLY']
    return ['XLI']
ALT={'XLC':'XLY','XLRE':'XLF','IBIT':'XLF','JETS':'XLI','GDX':'XLB','ITA':'XLI','XBI':'XLV'}
M50=np.column_stack([ma(C[:,j],50) for j in range(NT)]); M200=np.column_stack([ma(C[:,j],200) for j in range(NT)])
import pandas as pd
HI52=pd.DataFrame(HI).rolling(252,min_periods=200).max().values
PC=np.vstack([np.full(NT,np.nan),C[:-1]]); TR=np.maximum(HI-LO,np.maximum(abs(HI-PC),abs(LO-PC))); ATR=pd.DataFrame(TR).rolling(14).mean().values
CH=np.full_like(C,np.nan); CH[252:]=(C[252:]/C[:-252]-1)*100
R50=np.full_like(C,np.nan); R50[49:]=(C[49:]/C[:-49]-1)*100
_ret=pd.DataFrame(C).pct_change(fill_method=None); _s=_ret[SPY]; BETA=(_ret.rolling(252,min_periods=200).cov(_s)).div(_s.rolling(252,min_periods=200).var(),axis=0).values
def _rsi():
    d=np.diff(C,axis=0,prepend=np.nan*C[:1]); u=pd.DataFrame(np.where(np.isfinite(d),np.maximum(d,0),np.nan)).ewm(alpha=1/14,adjust=False,ignore_na=True).mean(); w=pd.DataFrame(np.where(np.isfinite(d),np.maximum(-d,0),np.nan)).ewm(alpha=1/14,adjust=False,ignore_na=True).mean(); return (100-100/(1+u/w)).values
RSI=_rsi()
RR=3*(C<M200)+2*(M50<M200)+(C<M50)+(CH<0)+((CH-CH[:,[SPY]])<-15)+(RSI<40)
QQQ=J['QQQ']; ET={}
def estado_etf(e):
    if e not in ET:
        c,m=C[:,J[e]],M50[:,J[e]]; o=np.zeros(ND,bool); p=False
        for i in range(1,ND):
            a=c[i]>m[i]; p=bool(a and (p or c[i]>m[i]*1.01 or c[i-1]>m[i-1])); o[i]=p
        ET[e]=o
    return ET[e]
def ab(E,i):
    for e in E:
        if not np.isfinite(M50[i,J[e]]): e=ALT.get(e,'SPY')
        if not np.isfinite(M50[i,J[e]]): e='SPY'
        if not estado_etf(e)[i]: return False
    return True
REG=np.zeros(ND,np.int8); BR=np.zeros(ND)
def regimenes():
    p=0
    for i in range(260,ND):
        U=mb(i); BR[i]=np.mean(C[i,U]>M200[i,U])*100
        s=lambda j,k=0:(C[i-k,j],M50[i-k,j])
        if C[i,SPY]<M200[i,SPY]: p=-1; REG[i]=-1; continue
        a,q=s(SPY),s(QQQ); ok=a[0]>a[1] and q[0]>q[1] and C[i,QQQ]>M200[i,QQQ] and BR[i]>=50
        if not ok: p=0
        elif p!=1:
            a1,q1=s(SPY,1),s(QQQ,1); p=1 if (a[0]>a[1]*1.005 and q[0]>q[1]*1.005) or (a1[0]>a1[1] and q1[0]>q1[1]) else 0
        REG[i]=p
regimenes()
ETF_T=[etf_de(t) for t in T]; FAC={1:1.0,0:.75,-1:.5}
def senales(a,b,univ,Fm,pt=.145):
    """{i:[(S,col,plan)]}. univ(i)->columnas; Fm: matriz F"""
    out={}
    for i in range(max(a-1,300),b+1):
        if REG[i]<0: continue
        U=np.array(univ(i)); 
        ok=(Fm[i,U]>=6)&(R50[i,U]>0)&(HI52[i,U]*.75<=C[i,U])&np.isfinite(M200[i,U])&np.isfinite(CH[i,U])&np.isfinite(ATR[i,U]); L=[]
        for c in U[ok]:
            if not ab(ETF_T[c],i): continue
            w=slice(i-49,i+1)
            if not np.isfinite(C[w,c]).all(): continue
            rows=[dict(Close=x,High=h,Low=l) for x,h,l in zip(C[w,c].tolist(),HI[w,c].tolist(),LO[w,c].tolist())]
            F=int(Fm[i,c]); p=C[i,c]; info=dict(ma50=M50[i,c],ma200=M200[i,c],F=F,ch52=CH[i,c],pt=p*(1+pt),hi52=HI52[i,c],buy=4,tot=10,buy3=4,tot3=10,beta=BETA[i,c],maxw=8 if F>=8 else 5,spy1y=CH[i,SPY],spy50=R50[i,SPY])
            r=st0.fase2(rows,info,FAC[REG[i]],'Alcista' if REG[i]==1 else 'Neutral')
            if r['S']<7.5 or not r['lider'] or r['ext'] or not r['ma50_up']: continue
            pl=[(z,q) for z,q in r['planes'].items() if q.get('valido') and q.get('permitido')]
            if not pl: continue
            pl.sort(key=lambda zp:-zp[1]['limite']); g=[pl[0]]
            for z,q in pl[1:]:
                if q['zona'][1]>=g[-1][1]['zona'][0]: g.append((z,q))
                else: break
            z,q=g[-1]; w_=q['peso_obj']*sum(st0.TRAMOS[y] for y,_ in g)/sum(st0.TRAMOS[y] for y,_ in pl)
            if w_>=1: L.append((-r['S'],T[c],int(c),dict(z=z,lim=q['limite'],lo=q['rango'][0],stop=q['stop'][0],atr=r['atr'],w=w_,F=F,E=ETF_T[c])))
        if L: out[i]=sorted(L,key=lambda x:x[:2])
    return out
def cartera(SIG,a,b,coste=.001,barrido=False,lr=6.,ls=30.,imp=0.):
    """barrido: la liquidez va a SPY mientras el régimen no sea bajista (coste 0,02 % sobre lo que se mueve)."""
    cash=1.; pos={}; pend=[]; cur=[]; tr=[]; inv=0.; expo=[]; real=arr=0.
    def cerrar(c,px,i,m):
        nonlocal cash,real
        p=pos.pop(c); cash+=p['n']*px*(1-coste); g=p['n']*(px*(1-coste)-p['e']*(1+coste)); real+=g; tr.append((T[c],D[p['i']],D[i],(px*(1-coste)-p['e']*(1+coste))/p['R0'],p['F'],m,g))
    def rev(c,p,i):
        cl=C[i,c]; at=ATR[i,c]
        if cl<p['s']-.25*at: p['sal']='stop'
        elif cl<p['s']:
            p['k']+=1
            if p['k']>=2: p['sal']='stop'
        else: p['k']=0
        if RR[i,c]>=7: p['sal']=p.get('sal') or 'R7'
        s=p['s']
        if p['z'] in('T1','T2'): s=max(s,min(M50[i,c]-.5*at,p['e']-1.5*at))
        if cl>=p['e']+1.5*p['R0']: s=max(s,p['e'])
        if cl>=p['e']+3*p['R0']: s=max(s,M50[i,c])
        if s>p['s']: p['s']=s; p['d']=s-at
        p['u']=cl
    for i in range(a,b+1):
        if i>a:
            r=RF[i-1]
            if inv>0: 
                g=inv*(C[i,SPY]/C[i-1,SPY]-1); cash+=g+(cash-inv)*r; real+=g   # simplificación: ganancia del barrido tributa cada año
            else: cash*=1+r
        for c in list(pos):
            p=pos[c]
            if not np.isfinite(C[i,c]): 
                if not np.isfinite(C[i:i+5,c]).any(): cerrar(c,p['u'],i,'fin')
                continue
            if p.get('sal'): cerrar(c,OP[i,c],i,p['sal'])
            elif LO[i,c]<=p['d']: cerrar(c,min(OP[i,c],p['d']),i,'duro')
            else: rev(c,p,i)
        for s_,t,c,o in pend:
            if c in pos or not np.isfinite(C[i,c]) or OP[i,c]<o['lo'] or LO[i,c]>o['lim']: continue
            e=min(OP[i,c],o['lim']); R0=e-(o['stop']-.25*o['atr']); tot=cash+sum(p['n']*p['u'] for p in pos.values())
            if R0<=0: continue
            rk=sum(max(0,p['n']*(p['u']-(p['s']-.25*ATR[i-1,k]))) for k,p in pos.items())/tot*100
            w=min(o['w'],max(0,lr-rk)/(R0/e*100)*100,cash/tot*100/(1+coste))
            for g in o['E']: w=min(w,ls-sum(p['n']*p['u'] for p in pos.values() if g in p['E'])/tot*100)
            if w<1: continue
            n=w/100*tot/e; cash-=n*e*(1+coste); p=dict(n=n,e=e,s=o['stop'],d=o['stop']-o['atr'],R0=R0,z=o['z'],E=o['E'],F=o['F'],i=i,k=0,u=e); pos[c]=p
            if LO[i,c]<=p['d']: cerrar(c,p['d'],i,'duro')
            else: rev(c,p,i)
        nuevo=cash if barrido and REG[i]>=0 else 0.
        cash-=abs(nuevo-inv)*.0002; inv=min(nuevo,cash)
        if imp and (i==b or D[i][:4]!=D[min(i+1,ND-1)][:4]):
            if i==b: real+=sum(p['n']*(p['u']-p['e']) for p in pos.values())
            g=real+arr
            if g>0: cash-=g*imp; arr=0.; inv=min(inv,cash)
            else: arr=g
            real=0.
        v=cash+sum(p['n']*p['u'] for p in pos.values()); cur.append(v); expo.append(1-cash/v); pend=SIG.get(i,[])
    return np.array(cur),tr,np.mean(expo)
def filav(nm,SIG,a,b,**k):
    v,tr,ex=cartera(SIG,a,b,**k); s=st(v); vi=cartera(SIG,a,b,imp=.21,**k)[0]; R=[x[3] for x in tr]
    print(f"{D[a][:7]}–{D[b][:7]} {nm:36s} anual {s['cagr']:5.1f}%  caída {s['dd']:6.1f}%  Sharpe {s['sh']:.2f}  neto imp. {st(vi)['cagr']:5.1f}%  ops {len(tr):4d}  R medio {np.mean(R) if R else 0:5.2f}  invertido {ex*100:3.0f}%",flush=True); return v,tr
