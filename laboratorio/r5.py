from momsp import *
O1,_=regla(); CU=capuniv()
SP={max(k for k in range(0,ix('2007-01-05'))):{SPY:1.}}
f=lambda s:f"anual {s['cagr']:5.1f} caída {s['dd']:6.1f} Sharpe {s['sh']:.2f}"
def linea(nm,o,a,b,c=.001):
    v,ops,rot=curva(o,a,b,c); n=curva(o,a,b,c,.21)[0]; print(f"{D[a]}→{D[b]} {nm:26s} {f(st(v))} neto imp. {st(n)['cagr']:5.1f} rot {rot:.2f}",flush=True); return v
P_={'NUEVO 2008-15':(ix('2008-01-01'),ix('2016-01-01')-1),'2016-26':(ix('2016-01-01'),ND-1),'2008-26':(ix('2008-01-01'),ND-1),'2008-11':(ix('2008-01-01'),ix('2012-01-01')-1),'2012-15':(ix('2012-01-01'),ix('2016-01-01')-1),'2017-21':PER['valid'],'2022-26':PER['examen']}
V={}
for k,(a,b) in P_.items():
    print('==',k); V[k]=(linea('regla',O1,a,b),linea('SPY',SP,a,b,0),linea('universo por capitaliz.',CU,a,b))
print('\n== robustez 2008-26 y 2008-15 (exceso anual sobre SPY / caída)'); gan=[0,0,0]
for n in (50,100,150):
    for m in (6,9,12):
        for w in ('cap','igual'):
            o,_=regla(n,m,w); r=[]
            for q,p in enumerate(('2008-26','NUEVO 2008-15','2016-26')):
                a,b=P_[p]; s=st(curva(o,a,b)[0]); e=s['cagr']-st(V[p][1])['cagr']; r.append(f"{e:+5.1f}/{s['dd']:.0f}"); gan[q]+=e>0
            print(n,m,w,r,flush=True)
print('baten a SPY de 18:',gan)
v,s,u=V['2008-26']; 
for an,L in ((1,252),(3,756),(5,1260)): z=[v[i+L]/v[i]>s[i+L]/s[i] for i in range(0,len(v)-L,21)]; print('ventanas de',an,'años',sum(z),'de',len(z),round(np.mean(z)*100)); 
a=P_['2008-26'][0]; y={}
for i in range(len(v)): y[D[a+i][:4]]=(v[i],s[i],u[i])
p=(1,1,1); L=[]
for k,q in y.items(): L.append((k,round((q[0]/p[0]-1)*100,1),round((q[1]/p[1]-1)*100,1))); p=q
print(L); print('años que gana',sum(x[1]>x[2] for x in L),'de',len(L))
me=[i for i in range(len(v)) if a+i in set(FINMES)]; d=np.diff(np.log(v[me]))-np.diff(np.log(s[me])); print('exceso anual medio',d.mean()*1200,'t',d.mean()/d.std(ddof=1)*len(d)**.5)
b0=P_['NUEVO 2008-15']; n=[i for i in me if i<=b0[1]-b0[0]]; d=np.diff(np.log(v[n]))-np.diff(np.log(s[n])); print('2008-15 t',d.mean()/d.std(ddof=1)*len(d)**.5)
z=v/s; pk=np.maximum.accumulate(z); i=np.argmin(z/pk-1); print('peor racha relativa a SPY',round((z/pk-1).min()*100,1),D[a+int(np.argmax(z[:i+1]))],D[a+i],'recupera',next((D[a+j] for j in range(i,len(z)) if z[j]>=pk[i]),None))
# sin NVDA en 2023-24
o={k:{c:w/(1-x.get(J['NVDA'],0)) for c,w in x.items() if c!=J['NVDA']} for k,x in O1.items()}; aa,bb=P_['2016-26']; print('2016-26 sin NVDA',f(st(curva(o,aa,bb)[0])))
