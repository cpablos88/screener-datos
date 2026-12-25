"""F «de época»: en cada sesión usa solo cuentas ya presentadas a la SEC. Crecimiento pasado en lugar de previsto."""
from base import *
import datetime as dt
S=pickle.load(gzip.open(P+'sec.pkl.gz')); FA=S['F']; SIC={t:int(v[0]) for t,v in S['sic'].items() if v and v[0]}
SPL=json.load(open(P+'splits.json')); CX=np.load(P+'cierre_sin_div.npz')['c'].astype(float)
O=lambda s:dt.date.fromisoformat(s).toordinal()
def fac(t,filed):  # splits posteriores a la presentación
    f=1.0
    for d,v in SPL.get(t,[]): 
        if d>filed: f*=v
    return f
def ttm(facts,adj=None):
    """[(end, filed, valor TTM)]"""
    X=[]
    for s,e,v,fl in facts:
        if not s: continue
        X.append((O(s),O(e),v*(adj(fl) if adj else 1),O(fl)))
    An=[x for x in X if 345<=x[1]-x[0]<=385]; out={}
    for s,e,v,f in An: out[e]=(f,v)
    for s,e,v,f in X:
        L=e-s
        if L>=345 or L<75 or e in out and out[e][0]<=f: continue
        a=[x for x in An if abs(x[1]-s)<=12]; p=[x for x in X if abs((e-x[1])-365)<=12 and abs((x[1]-x[0])-L)<=12]
        if a and p:
            ff=max(f,a[0][3],p[0][3]); 
            if e not in out: out[e]=(ff,a[0][2]+v-p[0][2])
    return sorted((e,f,v) for e,(f,v) in out.items())
def inst(facts): return sorted((O(e),O(fl),v) for s,e,v,fl in facts if not s)
def ult(L,hoy,e_max=None,tol=None):
    """último dato con presentación <= hoy (y, si se pide, con cierre cercano a e_max)"""
    b=None
    for e,f,v in L:
        if f<=hoy and (e_max is None or abs(e-e_max)<=tol):
            if b is None or e>b[0]: b=(e,v)
    return b
REV=['RevenueFromContractWithCustomerExcludingAssessedTax','Revenues','SalesRevenueNet','RevenueFromContractWithCustomerIncludingAssessedTax','RevenuesNetOfInterestExpense','SalesRevenueGoodsNet']
def banco(t): return 6000<=SIC.get(t,0)<=6499
def ciclica(t):
    s=SIC.get(t,0); return 1000<=s<1500 or 2900<=s<3000 or 3300<=s<3400 or 2800<=s<2830 or 2850<=s<2900
def puntuar(t):
    """[(ordinal de presentación, dict de métricas)]"""
    A=FA[t]; g=lambda k:ttm(A[k]) if k in A else []
    G={k:g(k) for k in REV+['OperatingIncomeLoss','NetIncomeLoss','ProfitLoss','NetCashProvidedByUsedInOperatingActivities','NetCashProvidedByUsedInOperatingActivitiesContinuingOperations','PaymentsToAcquirePropertyPlantAndEquipment','PaymentsToAcquireProductiveAssets','GrossProfit','CostOfRevenue','CostOfGoodsAndServicesSold','DepreciationDepletionAndAmortization','DepreciationAndAmortization','DepreciationAmortizationAndAccretionNet','InterestExpense','IncomeLossFromContinuingOperationsBeforeIncomeTaxesExtraordinaryItemsNoncontrollingInterest']}
    E=ttm(A['EarningsPerShareDiluted'],lambda f:1/fac(t,f)) if 'EarningsPerShareDiluted' in A else []
    SH=sorted((O(e),O(fl),v*fac(t,fl)) for s,e,v,fl in A.get('WeightedAverageNumberOfDilutedSharesOutstanding',[]) if s and 75<=O(e)-O(s)<=385)
    N={k:inst(A[k]) for k in ('Assets','StockholdersEquity','LongTermDebt','LongTermDebtNoncurrent','LongTermDebtCurrent','DebtCurrent','ShortTermBorrowings','CashAndCashEquivalentsAtCarryingValue','ShortTermInvestments','MarketableSecuritiesCurrent','AssetsCurrent','LiabilitiesCurrent') if k in A}
    pres=sorted({f for _,f,_ in N.get('Assets',[])}|{f for _,f,_ in E}); out=[]
    for h in pres:
        a0=ult(N.get('Assets',[]),h)
        if not a0 or a0[1]<=0 or h-a0[0]>200: continue
        e=a0[0]
        def fl(ks,ee=e,tol=12):
            for k in ks:
                x=ult(G[k],h,ee,tol)
                if x: return x[1]
        def ns(k,ee=e): 
            x=ult(N.get(k,[]),h,ee,12); return x[1] if x else None
        r=rp=r3=None
        for k in REV:
            x=ult(G[k],h,e,12); y=ult(G[k],h,e-365,15)
            if x and x[1]>0 and (r is None or (rp is None and y)): 
                r=x[1]; rp=y[1] if y and y[1]>0 else rp; z=ult(G[k],h,e-1096,25); r3=z[1] if z and z[1]>0 else r3
        if r is not None and rp is None:
            for k in REV:
                y=ult(G[k],h,e-365,15)
                if y and y[1]>0: rp=y[1]; break
        if r is not None and r3 is None:
            for k in REV:
                y=ult(G[k],h,e-1096,25)
                if y and y[1]>0: r3=y[1]; break
        gr=[]; 
        if r and rp: gr.append(r/rp-1)
        if r and r3: gr.append((r/r3)**(1/3)-1)
        ni,nip=fl(['NetIncomeLoss','ProfitLoss']),fl(['NetIncomeLoss','ProfitLoss'],e-365,15)
        cfo=['NetCashProvidedByUsedInOperatingActivities','NetCashProvidedByUsedInOperatingActivitiesContinuingOperations']; cf,cfp=fl(cfo),fl(cfo,e-365,15)
        cx=fl(['PaymentsToAcquirePropertyPlantAndEquipment','PaymentsToAcquireProductiveAssets'])
        oi=fl(['OperatingIncomeLoss']); pt=fl(['IncomeLossFromContinuingOperationsBeforeIncomeTaxesExtraordinaryItemsNoncontrollingInterest'])
        if oi is None or banco(t): oi=(pt+(0 if banco(t) else (fl(['InterestExpense']) or 0))) if pt is not None else oi
        da=fl(['DepreciationDepletionAndAmortization','DepreciationAmortizationAndAccretionNet','DepreciationAndAmortization'])
        eq=ns('StockholdersEquity'); cash=ns('CashAndCashEquivalentsAtCarryingValue'); inv=ns('ShortTermInvestments') or ns('MarketableSecuritiesCurrent') or 0
        def deuda(ee):
            nc,cu=ns('LongTermDebtNoncurrent',ee),ns('LongTermDebtCurrent',ee); l=ns('LongTermDebt',ee)
            b=(nc+(cu or 0)) if nc is not None else l
            s=ns('ShortTermBorrowings',ee) or 0
            if b is None: return s or None
            return b+s
        de=deuda(e); dp=deuda(e-365)
        x1=ult(E,h,e,12); xp=ult(E,h,e-365,15); x3=ult(E,h,e-1096,25)
        eg=[]
        if x1 and xp and xp[1]>0: eg.append(max(-1,x1[1]/xp[1]-1))
        if x1 and x3 and x3[1]>0 and x1[1]>0: eg.append((x1[1]/x3[1])**(1/3)-1)
        ap=ns('Assets',e-365) or None; gp=fl(['GrossProfit']); gpp=fl(['GrossProfit'],e-365,15)
        cr=fl(['CostOfRevenue','CostOfGoodsAndServicesSold']); crp=fl(['CostOfRevenue','CostOfGoodsAndServicesSold'],e-365,15)
        if gp is None and r and cr is not None: gp=r-cr
        if gpp is None and rp and crp is not None: gpp=rp-crp
        ac,lc,acp,lcp=ns('AssetsCurrent'),ns('LiabilitiesCurrent'),ns('AssetsCurrent',e-365),ns('LiabilitiesCurrent',e-365)
        s0,s1=ult(SH,h,e,12),ult(SH,h,e-365,15); q=[]
        if ni is not None: q.append(ni>0)
        if cf is not None: q.append(cf>0)
        if None not in(ni,nip,ap): q.append(ni/a0[1]>nip/ap)
        if None not in(ni,cf): q.append(cf>ni)
        if None not in(ap,) and (de is not None or dp is not None): q.append((de or 0)/a0[1]<=(dp or 0)/ap)
        if None not in(ac,lc,acp,lcp) and lc and lcp: q.append(ac/lc>acp/lcp)
        if s0 and s1: q.append(s0[1]<=s1[1]*1.005)
        if gp is not None and gpp is not None and r and rp: q.append(gp/r>gpp/rp)
        if r and rp and ap: q.append(r/a0[1]>rp/ap)
        ebitda=(oi+(da or 0)) if oi is not None else None
        out.append((h,dict(rg=sum(gr)/len(gr)*100 if gr else None,opm=oi/r*100 if oi is not None and r else None,fcf=(cf-(cx or 0)) if cf is not None else None,
            fcfm=(cf-(cx or 0))/r*100 if cf is not None and r else None,net=(cash or 0)+inv-(de or 0) if cash is not None else None,
            deb=(de/ebitda if ebitda and ebitda>0 else (99 if de else 0)) if de is not None else None,roe=ni/eq*100 if ni is not None and eq and eq>0 else None,
            eps=x1[1] if x1 else None,eg=sum(eg)/len(eg)*100 if eg else None,pio=round(sum(q)*9/len(q)) if len(q)>=6 else None)))
    return out
def nota(t,m,px):
    n=0; r=m['rg'] if m['rg'] is not None else -99; n+=3 if r>=20 else 2 if r>=10 else 1 if r>=4 else 0
    o=m['opm'] if m['opm'] is not None else -99
    if banco(t): n+=2 if o>15 and (m['roe'] or 0)>=12 else (1 if o>0 else 0); n+=1 if (m['roe'] or 0)>=12 else 0
    else:
        n+=2 if (m['fcfm'] or -1)>10 and o>15 else (1 if (m['fcf'] or 0)>0 else 0)
        n+=1 if (m['net'] is not None and m['net']>0) or (m['deb'] is not None and m['deb']<2.5) else 0
    g=m['eg']; pe=px/m['eps'] if m['eps'] and np.isfinite(px) else None
    if pe is not None and g is not None: pe=pe/(1+min(.3,max(0,g/100))) if pe>0 else pe
    if ciclica(t) or pe is None or g is None or g<4 or pe<=0: n+=0 if pe is None or pe<=0 or pe>25 else (2 if pe<=15 else 1)
    else: n+=2 if pe/g<=1.5 else 1 if pe/g<=2.5 else 0
    n+=(1 if g is not None and g>=15 else 0)+(1 if (m['pio'] or 0)>=6 else 0)
    return n
if __name__=='__main__':
    OD=np.array([O(d) for d in D]); FP=np.full((ND,NT),-1,np.int8); MET={}
    for t in FA:
        j=J[t]; pp=puntuar(t); MET[t]=pp
        for a,(h,m) in enumerate(pp):
            i0=np.searchsorted(OD,h,'right')           # se usa desde la sesión siguiente a la presentación
            i1=min(ND,np.searchsorted(OD,min(h+200,pp[a+1][0] if a+1<len(pp) else 10**9),'right'))
            for i in range(i0,i1,5):                     # la parte de valoración se refresca cada 5 sesiones
                FP[i:min(i+5,i1),j]=nota(t,m,CX[i-1,j])
    np.save('fp.npy',FP); pickle.dump(MET,open('met.pkl','wb'))
    b=json.load(open('/home/claude/tools/base.json')); import sys; sys.path.insert(0,'/home/claude/tools'); import screener_tools as st0
    x=[(t,st0.fscore(t,b['S'][t])[0],FP[-1,J[t]]) for t in b['S'] if b['S'][t].get('opm') is not None and t in J and FP[-1,J[t]]>=0]
    a=np.array([(u,v) for _,u,v in x],float); print('valores comparables',len(x),'correlación',np.corrcoef(a.T)[0,1].round(2),'media',a.mean(0),'coinciden >=6',np.mean((a[:,0]>=6)==(a[:,1]>=6)).round(2))
    for t in ('AAPL','NVDA','MSFT','XOM','JPM','KO'): print(t,MET[t][-1] if t in MET else None, FP[-1,J[t]])
    for y in range(2010,2027,2):
        k=ix(f'{y}-06-01'); U=miembros(D[k])[0]; v=FP[k,U]; print(y,'con F',(v>=0).sum(),'de',len(U),'F>=6',(v>=6).sum(),'F>=8',(v>=8).sum())
