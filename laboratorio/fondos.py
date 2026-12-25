import json,numpy as np
J=json.load(open('/home/claude/screener-datos/datos/lab/fondos.json')); N={k:v for k,v in J['nav'].items() if k not in 'EGFIX OLGAX BPTRX PJFAX TRGIX TRLCX POAGX CPODX MEIAX LSGRX'.split()}; I=J['info']
print('pedidos',len(set(J['pedidos'])),'con datos',len(N),'faltan',[t for t in J['pedidos'] if t not in N])
d=sorted(N['SPY']); a=[x for x in d if x<='2017-12-29'][-1]; m=[x for x in d if x<='2021-12-31'][-1]; b='2026-11-30'; 
def px(t,x): 
    k=[z for z in N[t] if z<=x]; return N[t][max(k)] if k and (np.datetime64(x)-np.datetime64(max(k)))<np.timedelta64(8,'D') else None
def an(t,x,y):
    p,q=px(t,x),px(t,y); 
    return None if not p or not q else ((q/p)**(365.25/(np.datetime64(y)-np.datetime64(x)).astype(int))-1)*100
def dd(t):
    v=np.array([N[t][x] for x in sorted(N[t]) if a<=x<=b]); return (v/np.maximum.accumulate(v)-1).min()*100
yrs=[a]+[[x for x in d if x<=f'{y}-12-31'][-1] for y in range(2018,2026)]+[b]
R=[]
for t in N:
    x=an(t,a,b)
    if x is None: print('sin tramo',t); continue
    w=sum((an(t,p,q) or -99)>an('SPY',p,q) for p,q in zip(yrs,yrs[1:])); R.append((x,t,an(t,a,m),an(t,m,b),dd(t),w,I.get(t,[None]*4)))
R.sort(reverse=True); s=[r for r in R if r[1]=='SPY'][0]; print('SPY',[round(x,1) for x in s[:1]+s[2:5]], 'total x',px('SPY',b)/px('SPY',a))
for r in R[:75]: print(f"{r[1]:6s}{r[0]:6.1f} | 18-21 {r[2]:6.1f} | 22-26 {r[3]:6.1f} | caída {r[4]:6.1f} | años {r[5]}/9 | {(r[6][0] or '')[:44]:44s} | {r[6][1]}")
IDX=set('SPY VFIAX QQQ SPMO MTUM QUAL USMV VLUE SCHG VUG MGK IWF RSP MOAT VIG SCHD SPGP COWZ XLK SMH BRK-B PSHZF VQNPX'.split()); SEC=set('FSPTX FSELX FSCSX PRGTX PRSCX JAGTX SHGTX SLMCX RSIFX KTCAX FADTX WFSTX PRMTX TEDIX MUTHX CWGIX SMCWX'.split())
A=[r for r in R if r[1] not in IDX|SEC]; g=[r for r in A if r[0]>s[0]]; print('activos generales',len(A),'baten',len(g),'sin contar',len(set(J['pedidos']))-len(N),'pedidos sin datos')
g1=[r for r in A if r[2]>s[2]]; print('batieron 18-21',len(g1),'de ellos también 22-26',sum(r[3]>s[3] for r in g1),'| los que no batieron 18-21 y sí 22-26',sum(r[3]>s[3] for r in A if r[2]<=s[2]),'de',len(A)-len(g1))
print('ambos tramos',[r[1] for r in A if r[2]>s[2] and r[3]>s[3]]); print('caída mediana ganadores',np.median([r[4] for r in g]),'SPY',s[4])
print('BPTIX 5 a\u00f1os a 30-9-26',an('BPTIX','2021-09-30','2026-09-30'),'oficial 13,24 (estrategia)')
print('SMH aparte')
SM=[r for r in R if r[1]=='SMH'][0]
# correlación del exceso con QQQ
def men(t):
    M=sorted({x[:7] for x in d if '2018-01'<=x<=b}); L=[a]+[max(x for x in d if x[:7]==q) for q in M]; v=[px(t,x) for x in L]; return np.array([q/p-1 for p,q in zip(v,v[1:])])
S=men('SPY'); Q=men('QQQ')-S
for r in g:
    try:
        y=men(r[1])-S; c=np.corrcoef(y,Q)[0,1]; be=np.polyfit(Q,y,1); print(r[1],'corr exceso con QQQ',round(c,2),'beta',round(be[0],2),'alfa anual tras tecnología',round(be[1]*1200,1))
    except Exception as e: print(r[1],e)
print('QQQ exceso',Q.mean()*1200)
