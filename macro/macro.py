#!/usr/bin/env python3
"""Situación macro: descarga diaria de indicadores de ciclo, crédito, sentimiento y amplitud.

Se ejecuta en GitHub Actions (workflow «Situación macro») y escribe en datos/macro/:

- series.json   {rows: [{serie, fecha, valor}], meta}   historia de cada serie para los gráficos
- ultimos.json  {rows: [...], meta}                     último dato, cambios, estado y publicación
- macro.json    resumen para la tarea de Claude: sesión, fuentes que fallaron, banderas
- mensaje.txt   mensaje del commit

Fuentes (todas públicas y sin clave):
- FRED (fredgraph.csv): diferenciales ICE BofA (high yield, CCC, BB, grado de inversión),
  curva de tipos, NFCI, peticiones de subsidio, regla de Sahm, VIX y VIX3M (respaldo).
- Yahoo Finance (yfinance): índices, VIX, VIX3M, ETFs sectoriales, dólar, cobre, oro.
- S&P 500 componente a componente (Yahoo): % sobre la media de 200, línea avance-descenso,
  nuevos máximos menos nuevos mínimos de 52 semanas.
- CNN Fear & Greed (y su ratio put/call de 5 días).
- AAII (encuesta semanal de sentimiento), si la web deja descargarla.

Si una fuente falla, se conserva su última historia guardada y se marca como no actualizada.
Nunca se rellena un dato inventado.
"""
import datetime as dt
import io
import json
import math
import os
import sys
import time
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd
import requests

NY = ZoneInfo('America/New_York')
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, 'datos', 'macro')
CIERRE_OK = dt.time(16, 20)
UA = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) '
                    'Chrome/124.0 Safari/537.36',
      'Accept': '*/*'}
HOY = dt.datetime.now(NY).date()
ERRORES = []


def log(*a):
    print(*a, flush=True)


def fallo(fuente, e):
    msg = f'{fuente}: {type(e).__name__}: {str(e)[:160]}'
    ERRORES.append(msg)
    log('FALLO', msg)


# ---------------------------------------------------------------- catálogo
# id: nombre, unidad, frecuencia, cuándo se publica, web, desfase típico (texto para el panel)
CATALOGO = {
    'hy':        ('Diferencial high yield EE. UU. (ICE BofA OAS)', '%', 'diaria',
                  'Día hábil siguiente, hacia las 16:00 de Madrid (FRED)', 'https://fred.stlouisfed.org/series/BAMLH0A0HYM2'),
    'ccc_bb':    ('Brecha CCC − BB (high yield)', 'pp', 'diaria',
                  'Día hábil siguiente, hacia las 16:00 de Madrid (FRED)', 'https://fred.stlouisfed.org/series/BAMLH0A3HYC'),
    'ig':        ('Diferencial grado de inversión EE. UU. (ICE BofA OAS)', '%', 'diaria',
                  'Día hábil siguiente, hacia las 16:00 de Madrid (FRED)', 'https://fred.stlouisfed.org/series/BAMLC0A0CM'),
    'vix':       ('VIX (volatilidad implícita del S&P 500 a 30 días)', 'pts', 'diaria',
                  'Al cierre de Nueva York, 22:15 de Madrid (Cboe / Yahoo)', 'https://www.cboe.com/tradable_products/vix/'),
    'vix_ratio': ('Estructura temporal VIX / VIX3M', 'ratio', 'diaria',
                  'Al cierre de Nueva York (Cboe / Yahoo)', 'https://www.cboe.com/us/indices/dashboard/vix3m/'),
    'putcall':   ('Ratio put/call (media de 5 días, Cboe)', 'ratio', 'diaria',
                  'Al cierre de Nueva York (CNN Fear & Greed)', 'https://edition.cnn.com/markets/fear-and-greed'),
    'fg':        ('Índice CNN Fear & Greed', '0-100', 'diaria',
                  'En tiempo real; se toma el cierre (CNN)', 'https://edition.cnn.com/markets/fear-and-greed'),
    'aaii':      ('Encuesta AAII: alcistas − bajistas', 'pp', 'semanal',
                  'Jueves por la mañana en EE. UU. (AAII)', 'https://www.aaii.com/sentimentsurvey'),
    'sp_200':    ('% de acciones del S&P 500 sobre su media de 200 sesiones', '%', 'diaria',
                  'Al cierre; calculado con los 500 componentes (Yahoo)', 'https://stockcharts.com/sc3/ui/?s=$SPXA200R'),
    'ad_line':   ('Línea avance-descenso del S&P 500 (acumulada)', 'neto', 'diaria',
                  'Al cierre; calculada con los 500 componentes (Yahoo)', 'https://stockcharts.com/sc3/ui/?s=$SPXADP'),
    'nh_nl':     ('Nuevos máximos − nuevos mínimos de 52 semanas (S&P 500, media 10 sesiones)', 'nº', 'diaria',
                  'Al cierre; calculado con los 500 componentes (Yahoo)', 'https://www.wsj.com/market-data/stocks/marketsdiary'),
    'rsp_spy':   ('S&P 500 equiponderado / ponderado por capitalización (RSP/SPY)', 'ratio', 'diaria',
                  'Al cierre de Nueva York (Yahoo)', 'https://finance.yahoo.com/quote/RSP'),
    't10y2y':    ('Curva de tipos EE. UU.: 10 años − 2 años', 'pp', 'diaria',
                  'Día hábil siguiente (FRED / Tesoro)', 'https://fred.stlouisfed.org/series/T10Y2Y'),
    't10y3m':    ('Curva de tipos EE. UU.: 10 años − 3 meses', 'pp', 'diaria',
                  'Día hábil siguiente (FRED / Tesoro)', 'https://fred.stlouisfed.org/series/T10Y3M'),
    'dxy':       ('Índice dólar (DXY)', 'pts', 'diaria',
                  'Al cierre de Nueva York (ICE / Yahoo)', 'https://finance.yahoo.com/quote/DX-Y.NYB'),
    'nfci':      ('Condiciones financieras (NFCI, Fed de Chicago)', 'índice', 'semanal',
                  'Miércoles 14:30 de Madrid, datos hasta el viernes anterior (FRED)', 'https://fred.stlouisfed.org/series/NFCI'),
    'xly_xlp':   ('Consumo discrecional / consumo básico (XLY/XLP)', 'ratio', 'diaria',
                  'Al cierre de Nueva York (Yahoo)', 'https://stockcharts.com/sc3/ui/?s=XLY:XLP'),
    'sox_spx':   ('Semiconductores / S&P 500 (SOX/SPX)', 'ratio', 'diaria',
                  'Al cierre de Nueva York (Yahoo)', 'https://stockcharts.com/sc3/ui/?s=$SOX:$SPX'),
    'iwm_spy':   ('Small caps / S&P 500 (IWM/SPY)', 'ratio', 'diaria',
                  'Al cierre de Nueva York (Yahoo)', 'https://stockcharts.com/sc3/ui/?s=IWM:SPY'),
    'iyt':       ('Transporte EE. UU. (IYT)', '$', 'diaria',
                  'Al cierre de Nueva York (Yahoo)', 'https://finance.yahoo.com/quote/IYT'),
    'cobre_oro': ('Ratio cobre / oro (×1000)', 'ratio', 'diaria',
                  'Al cierre de los futuros (COMEX / Yahoo)', 'https://stockcharts.com/sc3/ui/?s=$COPPER:$GOLD'),
    'icsa':      ('Peticiones iniciales de subsidio de desempleo (media 4 semanas)', 'miles', 'semanal',
                  'Jueves 14:30 de Madrid, semana hasta el sábado anterior (FRED / DOL)', 'https://fred.stlouisfed.org/series/ICSA'),
    'sahm':      ('Regla de Sahm (recesión si ≥ 0,50)', 'pp', 'mensual',
                  'Con el informe de empleo, primer viernes de mes (FRED)', 'https://fred.stlouisfed.org/series/SAHMREALTIME'),
    'spx':       ('S&P 500 y sus medias de 50 y 200 sesiones', 'pts', 'diaria',
                  'Al cierre de Nueva York (Yahoo)', 'https://finance.yahoo.com/quote/%5EGSPC'),
    'ndx':       ('Nasdaq 100 y su media de 200 sesiones', 'pts', 'diaria',
                  'Al cierre de Nueva York (Yahoo)', 'https://finance.yahoo.com/quote/%5ENDX'),
}

# Historia guardada por serie (días naturales)
VENTANA = {'diaria': 760, 'semanal': 365 * 5, 'mensual': 365 * 12}


# ---------------------------------------------------------------- utilidades
def quitar_abierta(s):
    """Quita el dato de hoy si la sesión de Nueva York aún no ha cerrado."""
    if s is None or s.empty:
        return s
    ahora = dt.datetime.now(NY)
    if s.index[-1].date() == ahora.date() and ahora.time() < CIERRE_OK:
        s = s.iloc[:-1]
    return s


def limpia(s):
    s = pd.to_numeric(s, errors='coerce').dropna()
    s.index = pd.to_datetime(s.index).tz_localize(None).normalize()
    s = s[~s.index.duplicated(keep='last')].sort_index()
    return s


def fred(ids, desde='2015-01-01'):
    """Descarga varias series de FRED. Devuelve {id: Series}."""
    out = {}
    for sid in ids:
        url = f'https://fred.stlouisfed.org/graph/fredgraph.csv?id={sid}&cosd={desde}'
        for intento in range(3):
            try:
                r = requests.get(url, headers=UA, timeout=40)
                r.raise_for_status()
                df = pd.read_csv(io.StringIO(r.text))
                col_fecha = df.columns[0]
                s = pd.Series(pd.to_numeric(df[sid], errors='coerce').values, index=pd.to_datetime(df[col_fecha]))
                out[sid] = limpia(s)
                log(f'FRED {sid}: {len(out[sid])} datos, último {out[sid].index[-1].date()}')
                break
            except Exception as e:  # noqa: BLE001
                if intento == 2:
                    fallo(f'FRED {sid}', e)
                time.sleep(3)
    return out


def yahoo(tickers, period='4y'):
    import yfinance as yf
    out = {}
    try:
        df = yf.download(tickers, period=period, interval='1d', auto_adjust=True, progress=False,
                         group_by='column', threads=True)
        close = df['Close'] if isinstance(df.columns, pd.MultiIndex) else df[['Close']].rename(columns={'Close': tickers[0]})
        for t in tickers:
            if t in close.columns:
                s = quitar_abierta(limpia(close[t]))
                if len(s) > 50:
                    out[t] = s
                    log(f'Yahoo {t}: {len(s)} datos, último {s.index[-1].date()}')
                else:
                    fallo(f'Yahoo {t}', ValueError('sin datos suficientes'))
    except Exception as e:  # noqa: BLE001
        fallo('Yahoo (lote)', e)
    return out


def sp500_tickers():
    try:
        html = requests.get('https://en.wikipedia.org/wiki/List_of_S%26P_500_companies', headers=UA, timeout=30).text
        t = pd.read_html(io.StringIO(html), attrs={'id': 'constituents'})[0]
        lst = t['Symbol'].astype(str).str.replace('.', '-', regex=False).tolist()
        if len(lst) > 450:
            return lst
    except Exception as e:  # noqa: BLE001
        fallo('Lista S&P 500 (Wikipedia)', e)
    try:
        df = pd.read_csv('https://raw.githubusercontent.com/datasets/s-and-p-500-companies/main/data/constituents.csv')
        return df['Symbol'].astype(str).str.replace('.', '-', regex=False).tolist()
    except Exception as e:  # noqa: BLE001
        fallo('Lista S&P 500 (respaldo)', e)
    return []


def amplitud():
    """% sobre MA200, línea A/D acumulada y nuevos máximos − mínimos con los componentes del S&P 500."""
    import yfinance as yf
    tick = sp500_tickers()
    if not tick:
        return {}
    closes = []
    for i in range(0, len(tick), 100):
        lote = tick[i:i + 100]
        for intento in range(2):
            try:
                df = yf.download(lote, period='4y', interval='1d', auto_adjust=True, progress=False,
                                 group_by='column', threads=True)
                closes.append(df['Close'])
                break
            except Exception as e:  # noqa: BLE001
                if intento == 1:
                    fallo(f'Amplitud lote {i}', e)
                time.sleep(5)
        time.sleep(2)
    if not closes:
        return {}
    c = pd.concat(closes, axis=1)
    c.index = pd.to_datetime(c.index).tz_localize(None).normalize()
    c = c[~c.index.duplicated(keep='last')].sort_index()
    ahora = dt.datetime.now(NY)
    if c.index[-1].date() == ahora.date() and ahora.time() < CIERRE_OK:
        c = c.iloc[:-1]
    # sesiones con datos de la mayoría de componentes
    validos = c.notna().sum(axis=1)
    c = c[validos >= 0.8 * c.shape[1]]
    log(f'Amplitud: {c.shape[1]} componentes, {c.shape[0]} sesiones, última {c.index[-1].date()}')
    ma200 = c.rolling(200, min_periods=200).mean()
    sobre = (c > ma200).where(ma200.notna())
    pct200 = (sobre.sum(axis=1) / sobre.notna().sum(axis=1) * 100).where(sobre.notna().sum(axis=1) > 300)
    ret = c.pct_change(fill_method=None)
    adv = (ret > 0).sum(axis=1)
    dec = (ret < 0).sum(axis=1)
    ad = (adv - dec).iloc[1:].cumsum()
    mx = c.rolling(252, min_periods=240).max()
    mn = c.rolling(252, min_periods=240).min()
    nh = (c >= mx).where(mx.notna()).sum(axis=1)
    nl = (c <= mn).where(mn.notna()).sum(axis=1)
    nhnl = (nh - nl).where(mx.notna().sum(axis=1) > 300).rolling(10).mean()
    return {'sp_200': pct200.dropna(), 'ad_line': ad.dropna(), 'nh_nl': nhnl.dropna(),
            'nh': nh.where(mx.notna().sum(axis=1) > 300).dropna(), 'nl': nl.where(mx.notna().sum(axis=1) > 300).dropna()}


def cnn():
    inicio = (HOY - dt.timedelta(days=760)).isoformat()
    url = f'https://production.dataviz.cnn.io/index/fearandgreed/graphdata/{inicio}'
    h = dict(UA, Referer='https://edition.cnn.com/', Origin='https://edition.cnn.com', Accept='application/json')
    out = {}
    try:
        j = requests.get(url, headers=h, timeout=30).json()

        def serie(key):
            d = j[key]['data']
            s = pd.Series([p['y'] for p in d], index=pd.to_datetime([p['x'] for p in d], unit='ms'))
            return limpia(s)
        out['fg'] = serie('fear_and_greed_historical')
        try:
            out['putcall'] = serie('put_call_options')
        except Exception as e:  # noqa: BLE001
            fallo('CNN put/call', e)
        # el dato de hoy en tiempo real
        try:
            hoy = j['fear_and_greed']
            ts = pd.to_datetime(hoy['timestamp']).tz_localize(None).normalize()
            out['fg'].loc[ts] = float(hoy['score'])
            out['fg'] = out['fg'].sort_index()
        except Exception:  # noqa: BLE001
            pass
        log(f"CNN: F&G {len(out['fg'])} datos, último {out['fg'].index[-1].date()}")
    except Exception as e:  # noqa: BLE001
        fallo('CNN Fear & Greed', e)
    return out


def aaii():
    try:
        r = requests.get('https://www.aaii.com/files/surveys/sentiment.xls', headers=UA, timeout=30)
        r.raise_for_status()
        df = pd.read_excel(io.BytesIO(r.content), header=None, engine='xlrd')
        filas = []
        for _, row in df.iterrows():
            f = row.iloc[0]
            if isinstance(f, (dt.datetime, pd.Timestamp)):
                try:
                    bull, bear = float(row.iloc[1]), float(row.iloc[3])
                    if 0 <= bull <= 1 and 0 <= bear <= 1:
                        filas.append((pd.Timestamp(f), (bull - bear) * 100))
                except Exception:  # noqa: BLE001
                    continue
        if len(filas) < 50:
            raise ValueError('formato no reconocido')
        s = limpia(pd.Series([v for _, v in filas], index=[d for d, _ in filas]))
        log(f'AAII: {len(s)} datos, último {s.index[-1].date()}')
        return {'aaii': s}
    except Exception as e:  # noqa: BLE001
        fallo('AAII', e)
        return {}


# ---------------------------------------------------------------- cálculo de series
def construir():
    S = {}
    f = fred(['BAMLH0A0HYM2', 'BAMLH0A3HYC', 'BAMLH0A1HYBB', 'BAMLC0A0CM', 'T10Y2Y', 'T10Y3M',
              'NFCI', 'ICSA', 'SAHMREALTIME', 'VIXCLS', 'VXVCLS'])
    if 'BAMLH0A0HYM2' in f:
        S['hy'] = f['BAMLH0A0HYM2']
    if 'BAMLH0A3HYC' in f and 'BAMLH0A1HYBB' in f:
        S['ccc'] = f['BAMLH0A3HYC']
        S['bb'] = f['BAMLH0A1HYBB']
        S['ccc_bb'] = (f['BAMLH0A3HYC'] - f['BAMLH0A1HYBB']).dropna()
    for a, b in [('ig', 'BAMLC0A0CM'), ('t10y2y', 'T10Y2Y'), ('t10y3m', 'T10Y3M'), ('nfci', 'NFCI'),
                 ('sahm', 'SAHMREALTIME')]:
        if b in f:
            S[a] = f[b]
    if 'ICSA' in f:
        S['icsa_sem'] = f['ICSA'] / 1000
        S['icsa'] = (f['ICSA'] / 1000).rolling(4).mean().dropna()

    y = yahoo(['^GSPC', '^NDX', '^VIX', '^VIX3M', '^SOX', 'DX-Y.NYB', 'HG=F', 'GC=F',
               'XLY', 'XLP', 'RSP', 'SPY', 'IWM', 'IYT'])
    # VIX: Yahoo (mismo día) con FRED como respaldo
    vix = y.get('^VIX', f.get('VIXCLS'))
    vix3m = y.get('^VIX3M', f.get('VXVCLS'))
    if vix is not None:
        S['vix'] = vix
    if vix is not None and vix3m is not None:
        S['vix3m'] = vix3m
        S['vix_ratio'] = (vix / vix3m).dropna()

    def ratio(a, b, k=1.0):
        if a in y and b in y:
            return (y[a] / y[b] * k).dropna()
        return None
    for nombre, a, b, k in [('xly_xlp', 'XLY', 'XLP', 1), ('sox_spx', '^SOX', '^GSPC', 1),
                            ('iwm_spy', 'IWM', 'SPY', 1), ('rsp_spy', 'RSP', 'SPY', 1),
                            ('cobre_oro', 'HG=F', 'GC=F', 1000)]:
        r = ratio(a, b, k)
        if r is not None:
            S[nombre] = r
    if 'IYT' in y:
        S['iyt'] = y['IYT']
    if 'DX-Y.NYB' in y:
        S['dxy'] = y['DX-Y.NYB']
    if '^GSPC' in y:
        S['spx'] = y['^GSPC']
    if '^NDX' in y:
        S['ndx'] = y['^NDX']
    S.update(cnn())
    S.update(aaii())
    try:
        S.update(amplitud())
    except Exception as e:  # noqa: BLE001
        fallo('Amplitud', e)
    for k in ['spx', 'ndx', 'xly_xlp', 'sox_spx', 'iwm_spy', 'rsp_spy', 'cobre_oro', 'iyt', 'ad_line', 'dxy']:
        if k in S:
            S[k + '_ma50'] = S[k].rolling(50).mean().dropna()
            S[k + '_ma200'] = S[k].rolling(200).mean().dropna()
    return S


# ---------------------------------------------------------------- estados
def ultimo(s):
    return float(s.iloc[-1]), s.index[-1].date()


def cambio(s, n):
    if len(s) <= n:
        return None
    return float(s.iloc[-1] - s.iloc[-1 - n])


def tramo(v, lim_verde, lim_rojo, alto_malo=True):
    """Verde, ámbar o rojo según dos límites."""
    if alto_malo:
        return 'verde' if v < lim_verde else ('rojo' if v > lim_rojo else 'ambar')
    return 'verde' if v > lim_verde else ('rojo' if v < lim_rojo else 'ambar')


def tendencia(S, k):
    v = S[k].iloc[-1]
    m50 = S.get(k + '_ma50')
    m200 = S.get(k + '_ma200')
    if m50 is None or m200 is None or m50.empty or m200.empty:
        return 'ambar', ''
    a50, a200 = v > m50.iloc[-1], v > m200.iloc[-1]
    txt = f"{'sobre' if a50 else 'bajo'} su media de 50 y {'sobre' if a200 else 'bajo'} la de 200"
    return ('verde' if a50 and a200 else 'rojo' if not a50 and not a200 else 'ambar'), txt


def estados(S):
    E = {}

    def put(k, estado, extremo='', nota=''):
        E[k] = (estado, extremo, nota)

    if 'hy' in S:
        v = S['hy'].iloc[-1]
        e = tramo(v, 3.5, 4.5)
        c = cambio(S['hy'], 21) or 0
        if e == 'verde' and c > 0.5:
            e = 'ambar'
        mx = S['hy'].iloc[-60:].max()
        put('hy', e, '', f'máximo de 60 sesiones {mx:.2f}; cambio en 21 sesiones {c:+.2f}')
    if 'ccc_bb' in S:
        put('ccc_bb', tramo(S['ccc_bb'].iloc[-1], 8, 11))
    if 'ig' in S:
        put('ig', tramo(S['ig'].iloc[-1], 1.0, 1.3))
    if 'vix' in S:
        v = S['vix'].iloc[-1]
        put('vix', tramo(v, 20, 30), 'complacencia' if v < 13 else ('pánico' if v > 35 else ''))
    if 'vix_ratio' in S:
        v = S['vix_ratio'].iloc[-1]
        put('vix_ratio', tramo(v, 0.9, 1.0), 'pánico (curva invertida)' if v > 1.0 else ('complacencia' if v < 0.8 else ''))
    if 'putcall' in S:
        v = S['putcall'].iloc[-1]
        put('putcall', 'rojo' if v > 1.0 else ('ambar' if v > 0.85 or v < 0.7 else 'verde'),
            'miedo' if v > 1.0 else ('complacencia' if v < 0.7 else ''))
    if 'fg' in S:
        v = S['fg'].iloc[-1]
        put('fg', 'rojo' if v < 25 else ('ambar' if v < 45 or v > 75 else 'verde'),
            'miedo extremo' if v < 25 else ('codicia extrema' if v > 75 else ''))
    if 'aaii' in S:
        v = S['aaii'].iloc[-1]
        put('aaii', 'rojo' if v < -20 else ('ambar' if v < 0 or v > 30 else 'verde'),
            'pesimismo extremo' if v < -20 else ('euforia' if v > 30 else ''))
    if 'sp_200' in S:
        v = S['sp_200'].iloc[-1]
        put('sp_200', tramo(v, 60, 40, alto_malo=False), 'capitulación' if v < 20 else ('sobrecompra' if v > 85 else ''))
    if 'nh_nl' in S:
        v = S['nh_nl'].iloc[-1]
        put('nh_nl', 'verde' if v > 0 else ('ambar' if v > -20 else 'rojo'))
    if 'ad_line' in S:
        e, txt = tendencia(S, 'ad_line')
        put('ad_line', e, '', txt)
    for k in ['rsp_spy', 'xly_xlp', 'sox_spx', 'iwm_spy', 'cobre_oro', 'iyt', 'spx', 'ndx']:
        if k in S:
            e, txt = tendencia(S, k)
            put(k, e, '', txt)
    if 't10y2y' in S:
        s = S['t10y2y']
        v = s.iloc[-1]
        minimo2a = s.iloc[-500:].min()
        sube6m = cambio(s, 126) or 0
        if minimo2a < 0 < v and sube6m > 0.5:
            put('t10y2y', 'rojo', 'desinversión rápida', f'mínimo de 2 años {minimo2a:.2f}; +{sube6m:.2f} en 6 meses')
        elif v < 0:
            put('t10y2y', 'ambar', 'curva invertida')
        else:
            put('t10y2y', 'verde', '', f'mínimo de 2 años {minimo2a:.2f}; {sube6m:+.2f} en 6 meses')
    if 't10y3m' in S:
        s = S['t10y3m']
        v = s.iloc[-1]
        put('t10y3m', 'ambar' if v < 0 else 'verde', 'curva invertida' if v < 0 else '')
    if 'dxy' in S:
        s = S['dxy']
        c = (s.iloc[-1] / s.iloc[-22] - 1) * 100 if len(s) > 22 else 0
        put('dxy', 'rojo' if c > 3 else ('ambar' if c > 1.5 else 'verde'), '', f'{c:+.1f} % en 21 sesiones')
    if 'nfci' in S:
        put('nfci', tramo(S['nfci'].iloc[-1], -0.3, 0))
    if 'icsa' in S:
        s = S['icsa']
        minimo = s.iloc[-26:].min()
        sube = (s.iloc[-1] / minimo - 1) * 100
        put('icsa', 'rojo' if sube > 20 else ('ambar' if sube > 10 else 'verde'), '',
            f'{sube:+.1f} % sobre el mínimo de 26 semanas ({minimo:.0f} mil)')
    if 'sahm' in S:
        put('sahm', tramo(S['sahm'].iloc[-1], 0.3, 0.5), 'señal de recesión' if S['sahm'].iloc[-1] >= 0.5 else '')
    return E


# ---------------------------------------------------------------- salida
def fmt(x, nd=3):
    if x is None or (isinstance(x, float) and (math.isnan(x) or math.isinf(x))):
        return None
    return round(float(x), nd)


def guardar(S, previo):
    os.makedirs(OUT, exist_ok=True)
    # sesión de referencia: último cierre del S&P 500
    sesion = S['spx'].index[-1].date() if 'spx' in S else None

    # las series que hoy fallaron se recuperan de la última historia guardada
    conservadas = []
    previas = {}
    for r in previo.get('rows', []):
        if r['serie'] not in S:
            previas.setdefault(r['serie'], []).append((r['fecha'], r['valor']))
    for k, pares in previas.items():
        S[k] = limpia(pd.Series([v for _, v in pares], index=[d for d, _ in pares]))
        conservadas.append(k)
    if conservadas:
        log('Series conservadas de la historia guardada:', ', '.join(conservadas))

    # series que se publican (las medias de 50 solo para los índices)
    freq_de = {}
    for k, v in CATALOGO.items():
        freq_de[k] = v[2]
    rows = []
    hoy_ids = set()
    for k, s in S.items():
        if k.endswith('_ma50') and k not in ('spx_ma50', 'ndx_ma50'):
            continue
        base = k.split('_ma')[0] if '_ma' in k else k
        base = {'ccc': 'ccc_bb', 'bb': 'ccc_bb', 'vix3m': 'vix_ratio', 'icsa_sem': 'icsa', 'nh': 'nh_nl', 'nl': 'nh_nl'}.get(base, base)
        fr = freq_de.get(base, 'diaria')
        desde = pd.Timestamp(HOY - dt.timedelta(days=VENTANA[fr]))
        s = s[s.index >= desde]
        nd = 0 if k in ('ad_line', 'ad_line_ma50', 'ad_line_ma200', 'nh', 'nl') else 4
        for d, val in s.items():
            v = fmt(val, nd)
            if v is not None:
                rows.append({'serie': k, 'fecha': d.date().isoformat(), 'valor': v})
        hoy_ids.add(k)
    rows.sort(key=lambda r: (r['serie'], r['fecha']))
    meta = [{'label': 'Generado', 'value': dt.datetime.now(dt.timezone.utc).isoformat(timespec='seconds')},
            {'label': 'Sesión de referencia', 'value': str(sesion)},
            {'label': 'Código', 'value': 'macro/macro.py en github.com/cpablos88/screener-datos'}]
    if conservadas:
        meta.append({'label': 'Series no actualizadas hoy (se conserva la última historia)', 'value': ', '.join(conservadas)})
    json.dump({'rows': rows, 'meta': meta}, open(os.path.join(OUT, 'series.json'), 'w', encoding='utf-8'),
              ensure_ascii=False, separators=(',', ':'))

    # últimos
    E = estados(S)
    ult = []
    sesiones = S['spx'].index if 'spx' in S else None
    for k, (nombre, unidad, freq, publica, web) in CATALOGO.items():
        if k not in S or S[k].empty:
            ult.append({'id': k, 'indicador': nombre, 'valor': None, 'fecha': None, 'unidad': unidad,
                        'frecuencia': freq, 'publicacion': publica, 'web': web, 'estado': 'sin_dato',
                        'extremo': '', 'nota': 'Sin datos hoy: la tarea lo buscará en la web', 'actualizado_hoy': False})
            continue
        s = S[k]
        v, f = ultimo(s)
        n1, n2 = (5, 21) if freq == 'diaria' else ((1, 4) if freq == 'semanal' else (1, 3))
        desfase = None
        if sesiones is not None and freq == 'diaria':
            desfase = int((sesiones > pd.Timestamp(f)).sum())
        e = E.get(k, ('ambar', '', ''))
        un_ano = s[s.index >= s.index[-1] - pd.Timedelta(days=365)]
        ult.append({'id': k, 'indicador': nombre, 'valor': fmt(v, 4), 'fecha': f.isoformat(), 'unidad': unidad,
                    'cambio_corto': fmt(cambio(s, n1), 4), 'cambio_largo': fmt(cambio(s, n2), 4),
                    'periodo_corto': f'{n1} {"sesiones" if freq == "diaria" else ("semana" if n1 == 1 and freq == "semanal" else "semanas" if freq == "semanal" else "mes")}',
                    'periodo_largo': f'{n2} {"sesiones" if freq == "diaria" else ("semanas" if freq == "semanal" else "meses")}',
                    'max_1a': fmt(un_ano.max(), 4), 'min_1a': fmt(un_ano.min(), 4),
                    'sesiones_de_retraso': desfase, 'frecuencia': freq, 'publicacion': publica, 'web': web,
                    'estado': e[0], 'extremo': e[1], 'nota': e[2], 'actualizado_hoy': k not in conservadas})
    json.dump({'rows': ult, 'meta': meta}, open(os.path.join(OUT, 'ultimos.json'), 'w', encoding='utf-8'),
              ensure_ascii=False, indent=1)

    # resumen para la tarea
    cuenta = {'verde': 0, 'ambar': 0, 'rojo': 0, 'sin_dato': 0}
    for r in ult:
        cuenta[r['estado']] = cuenta.get(r['estado'], 0) + 1
    banderas = {}
    if 'spx' in S and 'ad_line' in S:
        spx, ad = S['spx'], S['ad_line']
        banderas['spx_vs_max_1a_pct'] = fmt((spx.iloc[-1] / spx.iloc[-252:].max() - 1) * 100, 2)
        banderas['ad_vs_max_1a'] = fmt(ad.iloc[-1] - ad.iloc[-252:].max(), 0)
        banderas['spx_vs_min_3m_pct'] = fmt((spx.iloc[-1] / spx.iloc[-63:].min() - 1) * 100, 2)
    if 'hy' in S:
        hy = S['hy']
        banderas['hy_max_3m'] = fmt(hy.iloc[-63:].max(), 2)
        banderas['hy_fecha_max_3m'] = hy.iloc[-63:].idxmax().date().isoformat()
        banderas['hy_desde_max_pb'] = fmt((hy.iloc[-1] - hy.iloc[-63:].max()) * 100, 0)
    if 'vix' in S:
        banderas['vix_max_3m'] = fmt(S['vix'].iloc[-63:].max(), 2)
    resumen = {'sesion': str(sesion), 'generado': meta[0]['value'], 'estados': cuenta,
               'errores': ERRORES, 'series_conservadas': conservadas, 'banderas': banderas}
    json.dump(resumen, open(os.path.join(OUT, 'macro.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    open(os.path.join(OUT, 'mensaje.txt'), 'w').write(
        f"macro {sesion}: {cuenta['verde']} verde, {cuenta['ambar']} ámbar, {cuenta['rojo']} rojo"
        + (f", {len(ERRORES)} fallos" if ERRORES else ''))
    log(json.dumps(resumen, ensure_ascii=False, indent=1))


def main():
    previo = {}
    p = os.path.join(OUT, 'series.json')
    if os.path.exists(p):
        try:
            previo = json.load(open(p, encoding='utf-8'))
        except Exception:  # noqa: BLE001
            previo = {}
    S = construir()
    if 'spx' not in S:
        log('Sin S&P 500: no se publica nada nuevo')
        sys.exit(1)
    guardar(S, previo)


if __name__ == '__main__':
    main()
