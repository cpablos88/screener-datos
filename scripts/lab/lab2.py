#!/usr/bin/env python3
"""Cierre sin ajustar por dividendos y splits, para calcular PER con el precio y el BPA de cada época."""
import json, os, time
import numpy as np, pandas as pd, yfinance as yf
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))); OUT = os.path.join(ROOT, 'datos', 'lab')
I = json.load(open(os.path.join(OUT, 'indice.json'))); T = I['tickers']; fechas = I['fechas']; pos = {t: j for j, t in enumerate(T)}
C = np.full((len(fechas), len(T)), np.nan, np.float32); SP = {}; ok = set()
for intento in range(3):
    falt = [t for t in T if t not in ok]
    for i in range(0, len(falt), 50):
        L = falt[i:i + 50]
        try:
            df = yf.download(L, start='2006-01-01', interval='1d', group_by='ticker', auto_adjust=False, actions=True, threads=True, progress=False)
        except Exception as e:
            print(e, flush=True); time.sleep(15); continue
        for t in L:
            try:
                s = df[t]; s = s[s['Close'].notna()]
                if len(s) < 60: continue
                s.index = [x.date().isoformat() for x in s.index]; s = s[~s.index.duplicated()]
                C[:, pos[t]] = s['Close'].reindex(fechas).values
                z = s['Stock Splits']; SP[t] = [(d, float(v)) for d, v in z[z > 0].items()]; ok.add(t)
            except Exception as e:
                print(t, e, flush=True)
        time.sleep(3)
    print(intento, len(ok), flush=True); time.sleep(15)
np.savez_compressed(os.path.join(OUT, 'cierre_sin_div.npz'), c=C); json.dump(SP, open(os.path.join(OUT, 'splits.json'), 'w'))
