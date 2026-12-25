import json,gzip,pickle,bisect,numpy as np,os
P='/home/claude/screener-datos/datos/lab/'
I=json.load(open(P+'indice.json')); D=I['fechas']; T=I['tickers']; J={t:j for j,t in enumerate(T)}
C=np.load(P+'cierres.npz')['c'].astype(np.float64); ND,NT=C.shape
MAP=dict(FB='META',PCLN='BKNG',UTX='RTX',HRS='LHX',WLP='ELV',ANTM='ELV',KFT='MDLZ',LTD='BBWI',SYMC='GEN',NLOK='GEN',HCN='WELL',HCP='DOC',PEAK='DOC',RE='EG',BLL='BALL',PKI='RVTY',ABC='COR',FBHS='FBIN',
 FLT='CPAY',CBG='CBRE',COH='TPR',KORS='CPRI',JEC='J',PX='LIN',TMK='GL',WMI='WM',MHP='SPGI',MHFI='SPGI',HDI='HOG',MWD='MS',LTR='L',FPL='NEE',GPS='GAP',ADS='BFH',SCH='SCHW',MOT='MSI',MYL='VTRS',BHI='BKR',BHGE='BKR',
 CTL='LUMN',WLTW='WTW',JDSU='VIAV',DPS='KDP',WPO='GHC',HFC='DINO',NCR='VYX',SAI='LDOS',IACI='IAC',DWDP='DD',FII='FHI',PMTC='PTC',LUK='JEF',MMC='MRSH',SQ='XYZ',FISV='FISV',FI='FISV',JOYG='JOY',CDAY='DAY',GMCR='KDP',
 HOLX='HOLX',ESV='VAL',DNR='DEN',TECH='TECH',SHPG='',BK='BNY')
SINCIK=set(json.load(open(P+'resumen.json'))['sin_cik'])
_c=json.load(gzip.open(P+'componentes.json.gz')); _cd=[x[0] for x in _c]
FALT={}
def miembros(d):
    """columnas de los valores que estaban en el S&P 500 en la fecha d y tienen precio; y nº total de componentes"""
    L=_c[bisect.bisect_right(_cd,d)-1][1]; o=set()
    for t in L:
        t=t.replace('.','-'); u=MAP.get(t,t) or t
        if u in J and u not in SINCIK: o.add(J[u])
        else: FALT[t]=FALT.get(t,0)+1
    return sorted(o),len(L)
FINMES=[i for i in range(ND-1) if D[i][:7]!=D[i+1][:7]]
IRX=C[:,J['^IRX']].copy() if '^IRX' in J else None
for i in range(1,ND):
    if not np.isfinite(IRX[i]): IRX[i]=IRX[i-1]
RF=np.nan_to_num(IRX)/100/252
def ix(d): return bisect.bisect_left(D,d)
def ma(v,n):
    x=np.nan_to_num(v); c=np.cumsum(np.insert(x,0,0)); r=np.full(len(v),np.nan); r[n-1:]=(c[n:]-c[:-n])/n
    bad=~np.isfinite(v); b=np.cumsum(np.insert(bad,0,0)); m=np.zeros(len(v),bool); m[n-1:]=(b[n:]-b[:-n])>0; r[m]=np.nan; return r
CF=C.copy()   # último precio conocido (valor que deja de cotizar: se liquida a su último cierre)
for i in range(1,ND):
    m=~np.isfinite(CF[i]); CF[i,m]=CF[i-1,m]
def simular(obj,a,b,coste=.001,imp=0.0,final=True):
    """obj: {índice de sesión de la señal: {col: peso}}; se ejecuta al cierre de la sesión siguiente. Devuelve curva diaria (desde 1.0),
    con liquidez a letras. imp: impuesto anual sobre la ganancia neta realizada con compensación de pérdidas."""
    cash=1.0; n={}; cb={}; cur=[]; real=0.; arr=0.; ops=0; rot=0.
    ejec={k+1:v for k,v in obj.items() if a<=k+1<=b}
    prev=[k for k in obj if k<a]
    if prev: ejec.setdefault(a,obj[max(prev)])
    for i in range(a,b+1):
        if i>a: cash*=1+RF[i-1]
        px=CF[i]; nav=cash+sum(q*px[c] for c,q in n.items())
        if i in ejec:
            w=ejec[i]
            for c in list(n):
                tgt=w.get(c,0)*nav; val=n[c]*px[c]
                if tgt<val*0.999 and (c not in w or val-tgt>nav*.002):
                    dv=val-tgt; f=dv/val; real+=dv*(1-coste)-cb[c]*f; cb[c]*=1-f; n[c]*=1-f; cash+=dv*(1-coste); ops+=1; rot+=dv/nav
                    if c not in w: n.pop(c); cb.pop(c)
            for c,x in w.items():
                val=n.get(c,0)*px[c]; tgt=x*nav
                if tgt-val>nav*.002:
                    dv=min(tgt-val,cash/(1+coste))
                    if dv<=0: continue
                    n[c]=n.get(c,0)+dv/px[c]; cb[c]=cb.get(c,0)+dv*(1+coste); cash-=dv*(1+coste); ops+=1
        if imp and (i==b or D[i][:4]!=D[min(i+1,ND-1)][:4]):
            if i==b and final:
                for c in list(n): real+=n[c]*px[c]-cb[c]
            g=real+arr
            if g>0: 
                t=g*imp; arr=0.
                if cash>=t or i==b: cash-=t
                else:
                    f=min(1,(t-cash)/max(1e-9,sum(q*px[c] for c,q in n.items()))); 
                    for c in n: cash+=n[c]*px[c]*f; n[c]*=1-f; cb[c]*=1-f
                    cash-=t
            else: arr=g
            real=0.
        cur.append(cash+sum(q*px[c] for c,q in n.items()))
    return np.array(cur),ops,rot/((b-a+1)/252)
def st(v):
    r=v[1:]/v[:-1]-1; an=len(r)/252; dd=(v/np.maximum.accumulate(v)-1).min()
    return dict(cagr=(v[-1]/v[0])**(1/an)*100-100,dd=dd*100,vol=r.std()*252**.5*100,sh=(r.mean()*252)/(r.std()*252**.5))
PER={'diseño':(ix('2008-01-01'),ix('2017-01-01')-1),'valid':(ix('2017-01-01'),ix('2022-01-01')-1),'examen':(ix('2022-01-01'),ND-1)}
