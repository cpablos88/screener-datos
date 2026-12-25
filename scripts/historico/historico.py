#!/usr/bin/env python3
"""Histórico para el backtest: velas diarias ajustadas (splits y dividendos) de los valores y ETF de universo.json.

Se ejecuta solo en la rama backtest-historico y escribe datos/historico/<TICKER>.csv
(Date,Open,High,Low,Close,Volume; de la más antigua a la más reciente) y datos/historico_resultados.json
(fechas de resultados pasadas, si Yahoo las da). Empieza en 2020-06-01 para tener un año de calentamiento.
"""
import json
import os
import time

import pandas as pd
import yfinance as yf

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OUT = os.path.join(ROOT, 'datos', 'historico')
DESDE = '2020-06-01'
U = json.load(open(os.path.join(ROOT, 'universo.json'), encoding='utf-8'))
TODOS = U['acciones'] + U['etf']
COLS = ['Open', 'High', 'Low', 'Close', 'Volume']


def precios():
    os.makedirs(OUT, exist_ok=True)
    hechos = {}
    for intento in range(4):
        faltan = [t for t in TODOS if t not in hechos]
        if not faltan:
            break
        for i in range(0, len(faltan), 40):
            lote = faltan[i:i + 40]
            try:
                df = yf.download(lote, start=DESDE, interval='1d', group_by='ticker', auto_adjust=True,
                                 actions=False, threads=True, progress=False)
            except Exception as e:  # noqa: BLE001
                print('error en el lote:', e, flush=True)
                time.sleep(20)
                continue
            for t in lote:
                try:
                    s = (df[t] if isinstance(df.columns, pd.MultiIndex) else df)[COLS]
                    s = s.dropna(subset=COLS[:4])
                    if len(s) < 60:
                        continue
                    s.index = [x.date().isoformat() for x in s.index]
                    s.index.name = 'Date'
                    s.round(4).to_csv(os.path.join(OUT, f'{t}.csv'))
                    hechos[t] = (len(s), s.index[0], s.index[-1])
                except Exception as e:  # noqa: BLE001
                    print(t, 'error:', e, flush=True)
            time.sleep(4)
        print(f'intento {intento + 1}: {len(hechos)}/{len(TODOS)}', flush=True)
        time.sleep(15)
    return hechos


def resultados():
    out = {}
    for t in U['acciones']:
        for _ in range(2):
            try:
                e = yf.Ticker(t).get_earnings_dates(limit=40)
                if e is not None and len(e):
                    out[t] = sorted({x.date().isoformat() for x in e.index})
                break
            except Exception as ex:  # noqa: BLE001
                print(t, 'resultados:', str(ex)[:120], flush=True)
                time.sleep(3)
        time.sleep(0.4)
    return out


h = precios()
r = resultados()
json.dump(r, open(os.path.join(ROOT, 'datos', 'historico_resultados.json'), 'w'))
json.dump({'desde': DESDE, 'valores': h, 'faltan': [t for t in TODOS if t not in h], 'con_resultados': len(r)},
          open(os.path.join(ROOT, 'datos', 'historico_resumen.json'), 'w'), indent=1)
print('precios', len(h), '· resultados', len(r))
