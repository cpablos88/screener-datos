#!/usr/bin/env python3
"""Datos para el laboratorio de reglas: precios desde 2006, componentes históricos del S&P 500 y cuentas de la SEC con fecha de presentación."""
import csv, gzip, io, json, os, pickle, re, sys, time, zipfile
import numpy as np
import pandas as pd
import requests
import yfinance as yf

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OUT = os.path.join(ROOT, 'datos', 'lab'); os.makedirs(OUT, exist_ok=True)
U = json.load(open(os.path.join(ROOT, 'universo.json'), encoding='utf-8'))
ETF = U['etf'] + ['IWM', 'EFA', 'EEM', 'TLT', 'IEF', 'SHY', 'BIL', 'GLD', 'RSP', 'MTUM', 'QUAL', 'USMV', 'SPMO', 'VUG', 'VTV', 'MDY', '^IRX']
UA = {'User-Agent': os.environ['SEC_USER_AGENT'].strip(), 'Accept-Encoding': 'gzip, deflate'}
R = {}

# --- componentes históricos
fs = requests.get('https://api.github.com/repos/fja05680/sp500/contents/', timeout=60).json()
cands = [f for f in fs if f['name'].endswith('.csv') and 'Historical Components' in f['name']]
def fecha(n):
    m = re.search(r'\((\d\d)-(\d\d)-(\d{4})\)', n)
    return (m.group(3), m.group(1), m.group(2)) if m else ('0',)
f = max(cands, key=lambda x: fecha(x['name'])); R['componentes'] = f['name']
rows = list(csv.DictReader(io.StringIO(requests.get(f['download_url'], timeout=60).text)))
comp = [(r['date'], sorted(set(r['tickers'].split(',')))) for r in rows if r['date'] >= '2005-12-01']
json.dump(comp, gzip.open(os.path.join(OUT, 'componentes.json.gz'), 'wt'))
hist = sorted({t for _, L in comp for t in L})
yh = lambda t: t.replace('.', '-')
TODOS = sorted({yh(t) for t in hist} | set(U['acciones']) | set(ETF))
R['tickers_pedidos'] = len(TODOS); print(R, flush=True)

# --- precios
D = {}
for intento in range(3):
    falt = [t for t in TODOS if t not in D]
    for i in range(0, len(falt), 50):
        L = falt[i:i + 50]
        try:
            df = yf.download(L, start='2006-01-01', interval='1d', group_by='ticker', auto_adjust=True, actions=False, threads=True, progress=False)
        except Exception as e:
            print('lote', e, flush=True); time.sleep(15); continue
        for t in L:
            try:
                s = df[t][['Open', 'High', 'Low', 'Close']].dropna()
                if len(s) >= 60:
                    s.index = [x.date().isoformat() for x in s.index]; D[t] = s
            except Exception:
                pass
        time.sleep(3)
    print('precios', intento, len(D), flush=True); time.sleep(20)
fechas = list(D['SPY'].index); T = sorted(D)
A = {k: np.full((len(fechas), len(T)), np.nan, np.float32) for k in ('Open', 'High', 'Low', 'Close')}
for j, t in enumerate(T):
    s = D[t][~D[t].index.duplicated()].reindex(fechas)
    for k in A: A[k][:, j] = s[k].values
np.savez_compressed(os.path.join(OUT, 'cierres.npz'), c=A['Close'])
q = lambda k: np.where(np.isfinite(A[k]), np.clip(np.round((A[k] / A['Close'] - 1) * 10000), -32000, 32000), -32768).astype(np.int16)
for k in ('Open', 'High', 'Low'): np.savez_compressed(os.path.join(OUT, k.lower() + '.npz'), x=q(k))
json.dump({'fechas': fechas, 'tickers': T}, open(os.path.join(OUT, 'indice.json'), 'w'))
R['con_precio'] = len(T); R['sin_precio'] = [t for t in TODOS if t not in D]

# --- SEC
S = requests.Session(); S.headers.update(UA)
m = S.get('https://www.sec.gov/files/company_tickers.json', timeout=60).json()
cik = {v['ticker'].upper(): int(v['cik_str']) for v in m.values()}
need = {t: cik[t] for t in T if t in cik and t not in ETF}
R['con_cik'] = len(need); R['sin_cik'] = [t for t in T if t not in cik and t not in ETF]
TAGS = '''RevenueFromContractWithCustomerExcludingAssessedTax RevenueFromContractWithCustomerIncludingAssessedTax Revenues SalesRevenueNet SalesRevenueGoodsNet
RevenuesNetOfInterestExpense OperatingIncomeLoss NetIncomeLoss ProfitLoss NetCashProvidedByUsedInOperatingActivities NetCashProvidedByUsedInOperatingActivitiesContinuingOperations
PaymentsToAcquirePropertyPlantAndEquipment PaymentsToAcquireProductiveAssets Assets StockholdersEquity LongTermDebt LongTermDebtNoncurrent LongTermDebtCurrent DebtCurrent
ShortTermBorrowings CashAndCashEquivalentsAtCarryingValue ShortTermInvestments MarketableSecuritiesCurrent GrossProfit CostOfRevenue CostOfGoodsAndServicesSold AssetsCurrent LiabilitiesCurrent
WeightedAverageNumberOfDilutedSharesOutstanding EarningsPerShareDiluted DepreciationDepletionAndAmortization DepreciationAndAmortization DepreciationAmortizationAndAccretionNet
IncomeLossFromContinuingOperationsBeforeIncomeTaxesExtraordinaryItemsNoncontrollingInterest InterestExpense'''.split()
p = '/tmp/cf.zip'
with S.get('https://www.sec.gov/Archives/edgar/daily-index/xbrl/companyfacts.zip', stream=True, timeout=600) as r:
    r.raise_for_status()
    with open(p, 'wb') as fh:
        for ch in r.iter_content(1 << 22): fh.write(ch)
print('zip', os.path.getsize(p), flush=True)
Z = zipfile.ZipFile(p); names = set(Z.namelist()); F = {}
for t, c in need.items():
    n = f'CIK{c:010d}.json'
    if n not in names: continue
    g = json.loads(Z.read(n)).get('facts', {}).get('us-gaap', {}); o = {}
    for tag in TAGS:
        if tag not in g: continue
        best = {}
        for un, L in g[tag]['units'].items():
            if not (un.startswith('USD') or un == 'shares'): continue
            for x in L:
                if x.get('form', '')[:4] not in ('10-K', '10-Q', '20-F', '40-F', '8-K'): continue
                k = (x.get('start'), x['end'])
                if k not in best or x['filed'] < best[k][1]: best[k] = (x['val'], x['filed'])
        if best: o[tag] = sorted((a or '', b, v, fl) for (a, b), (v, fl) in best.items())
    if o: F[t] = o
sic = {}
for t, c in need.items():
    try:
        j = S.get(f'https://data.sec.gov/submissions/CIK{c:010d}.json', timeout=30).json(); sic[t] = (j.get('sic'), j.get('sicDescription'))
    except Exception as e:
        print(t, 'sic', e, flush=True)
    time.sleep(0.12)
pickle.dump({'F': F, 'sic': sic}, gzip.open(os.path.join(OUT, 'sec.pkl.gz'), 'wb'))
R['con_cuentas'] = len(F)
json.dump(R, open(os.path.join(OUT, 'resumen.json'), 'w'), indent=1)
print({k: (v if not isinstance(v, list) else len(v)) for k, v in R.items()})
