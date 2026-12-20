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
import signal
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


T0 = time.time()


def log(*a):
    print(f'[{time.time() - T0:6.0f}s]', *a, flush=True)


class Tiempo(Exception):
    pass


def con_limite(fn, segundos, nombre, defecto=None):
    """Ejecuta fn() con un límite de tiempo (SIGALRM). Si se pasa, lo registra como fallo."""
    def _alarma(signum, frame):
        raise Tiempo(f'más de {segundos} s')
    viejo = signal.signal(signal.SIGALRM, _alarma)
    signal.alarm(segundos)
    try:
        log('Empieza', nombre)
        r = fn()
        log('Termina', nombre)
        return r
    except Exception as e:  # noqa: BLE001
        fallo(nombre, e)
        return {} if defecto is None else defecto
    finally:
        signal.alarm(0)
        signal.signal(signal.SIGALRM, viejo)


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
    """Descarga series de FRED. Con FRED_API_KEY usa la API oficial; si no, el CSV público.

    Desde algunos servidores en la nube el CSV público no responde: si las dos primeras series
    fallan por todas las vías, se deja de intentar y se avisa (la tarea lo dirá en el informe).
    """
    out = {}
    clave = os.environ.get('FRED_API_KEY', '').strip()
    vias = []
    if clave:
        vias.append(('api', None))
    vias += [('csv', {}), ('csv', {'User-Agent': 'curl/8.5.0'}), ('csv', UA)]
    seguidos = 0
    for sid in ids:
        ok = False
        for via, cab in vias:
            try:
                if via == 'api':
                    r = requests.get('https://api.stlouisfed.org/fred/series/observations',
                                     params={'series_id': sid, 'api_key': clave, 'file_type': 'json',
                                             'observation_start': desde}, timeout=(10, 30))
                    r.raise_for_status()
                    obs = r.json()['observations']
                    s = pd.Series([o['value'] for o in obs], index=pd.to_datetime([o['date'] for o in obs]))
                else:
                    r = requests.get(f'https://fred.stlouisfed.org/graph/fredgraph.csv?id={sid}&cosd={desde}',
                                     headers=cab, timeout=(8, 20))
                    r.raise_for_status()
                    df = pd.read_csv(io.StringIO(r.text))
                    s = pd.Series(df[sid].values, index=pd.to_datetime(df[df.columns[0]]))
                s = limpia(s)
                if s.empty:
                    raise ValueError('serie vacía')
                out[sid] = s
                log(f'FRED {sid} ({via}{" " + cab.get("User-Agent", "requests")[:8] if cab is not None else ""}): '
                    f'{len(s)} datos, último {s.index[-1].date()}')
                vias = [(via, cab)] + [v for v in vias if v != (via, cab)]   # la que funciona, primero
                ok = True
                break
            except Exception as e:  # noqa: BLE001
                log(f'  FRED {sid} vía {via} falló: {type(e).__name__}')
        if ok:
            seguidos = 0
        else:
            fallo(f'FRED {sid}', RuntimeError('ninguna vía respondió'))
            seguidos += 1
            if seguidos >= 2 and not out:
                fallo('FRED', RuntimeError('no responde desde este servidor: se omiten el resto de series '
                                           '(añade el secreto FRED_API_KEY al repositorio)'))
                break
    return out


def tesoro():
    """Curva de tipos del Tesoro de EE. UU. (se publica el mismo día). Devuelve t10y2y y t10y3m."""
    partes = []
    for ano in range(HOY.year - 3, HOY.year + 1):
        url = ('https://home.treasury.gov/resource-center/data-chart-center/interest-rates/daily-treasury-rates.csv/'
               f'{ano}/all?type=daily_treasury_yield_curve&field_tdr_date_value={ano}&page&_format=csv')
        try:
            r = requests.get(url, headers=UA, timeout=(10, 30))
            r.raise_for_status()
            partes.append(pd.read_csv(io.StringIO(r.text)))
        except Exception as e:  # noqa: BLE001
            fallo(f'Tesoro {ano}', e)
    if not partes:
        return {}
    df = pd.concat(partes)
    df.index = pd.to_datetime(df['Date'])
    out = {'t10y2y': limpia(df['10 Yr'] - df['2 Yr']), 't10y3m': limpia(df['10 Yr'] - df['3 Mo'])}
    log(f"Tesoro: {len(out['t10y2y'])} datos, último {out['t10y2y'].index[-1].date()}")
    return out


def chicago_nfci():
    r = requests.get('https://www.chicagofed.org/-/media/publications/nfci/nfci-data-series-csv.csv',
                     headers=UA, timeout=(10, 30))
    r.raise_for_status()
    df = pd.read_csv(io.StringIO(r.text))
    col_f = [c for c in df.columns if 'week' in c.lower() or 'date' in c.lower()][0]
    s = limpia(pd.Series(df['NFCI'].values, index=pd.to_datetime(df[col_f])))
    log(f'NFCI (Fed de Chicago): {len(s)} datos, último {s.index[-1].date()}')
    return {'nfci': s}


def bls_sahm():
    """Regla de Sahm calculada con la tasa de paro de la BLS (si FRED no responde)."""
    hoy = HOY.year
    r = requests.post('https://api.bls.gov/publicAPI/v1/timeseries/data/',
                      json={'seriesid': ['LNS14000000'], 'startyear': str(hoy - 2), 'endyear': str(hoy)},
                      headers={'Content-type': 'application/json'}, timeout=(10, 30))
    datos = r.json()['Results']['series'][0]['data']
    filas = []
    for d in datos:
        try:
            if d['period'].startswith('M') and d['period'] != 'M13':
                filas.append((pd.Timestamp(int(d['year']), int(d['period'][1:]), 1), float(d['value'])))
        except (ValueError, KeyError):
            continue
    u = limpia(pd.Series([v for _, v in filas], index=[f for f, _ in filas]))
    m3 = u.rolling(3).mean()
    sahm = (m3 - m3.shift(1).rolling(12).min()).dropna()
    log(f'Sahm (BLS): {len(sahm)} datos, último {sahm.index[-1].date()}')
    return {'sahm': sahm}


def yahoo(tickers, period='4y'):
    import yfinance as yf
    out = {}
    try:
        df = yf.download(tickers, period=period, interval='1d', auto_adjust=True, progress=False,
                         group_by='column', threads=True, timeout=30)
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
                df = yf.download(lote, period='3y', interval='1d', auto_adjust=True, progress=False,
                                 group_by='column', threads=True, timeout=30)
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
    sobre = (c > ma200).astype(float).where(ma200.notna())
    n200 = sobre.notna().sum(axis=1).astype(float)
    pct200 = (sobre.sum(axis=1) / n200.where(n200 > 300) * 100)
    ret = c.pct_change(fill_method=None)
    adv = (ret > 0).astype(float).sum(axis=1)
    dec = (ret < 0).astype(float).sum(axis=1)
    ad = (adv - dec).iloc[1:].cumsum()
    mx = c.rolling(252, min_periods=240).max()
    mn = c.rolling(252, min_periods=240).min()
    nh = (c >= mx).astype(float).where(mx.notna()).sum(axis=1)
    nl = (c <= mn).astype(float).where(mn.notna()).sum(axis=1)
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
        df = pd.read_excel(io.BytesIO(r.content), header=None, engine='xlrd')  # noqa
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
    if os.environ.get('FRED_API_KEY', '').strip():
        f = con_limite(lambda: fred(['BAMLH0A0HYM2', 'BAMLH0A3HYC', 'BAMLH0A1HYBB', 'BAMLC0A0CM', 'T10Y2Y', 'T10Y3M',
                                     'NFCI', 'ICSA', 'SAHMREALTIME', 'VIXCLS', 'VXVCLS']), 300, 'FRED')
    else:
        # Sin clave, FRED no responde a GitHub: los diferenciales de crédito, los subsidios y el NFCI los lee
        # online la tarea semanal de Claude (últimas 5 observaciones) y va acumulando la historia en el panel.
        log('FRED: sin clave, se omite (lo completa la tarea semanal)')
        f = {}
    # respaldos si FRED no respondió
    if 'T10Y2Y' not in f or 'T10Y3M' not in f:
        t = con_limite(tesoro, 120, 'Tesoro de EE. UU.')
        if 'T10Y2Y' not in f and 't10y2y' in t:
            f['T10Y2Y'] = t['t10y2y']
        if 'T10Y3M' not in f and 't10y3m' in t:
            f['T10Y3M'] = t['t10y3m']
    if 'NFCI' not in f:
        n = con_limite(chicago_nfci, 60, 'NFCI Fed de Chicago')
        if 'nfci' in n:
            f['NFCI'] = n['nfci']
    if 'SAHMREALTIME' not in f:
        b = con_limite(bls_sahm, 60, 'Sahm con BLS')
        if 'sahm' in b:
            f['SAHMREALTIME'] = b['sahm']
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

    y = con_limite(lambda: yahoo(['^GSPC', '^NDX', '^VIX', '^VIX3M', '^SOX', 'DX-Y.NYB', 'HG=F', 'GC=F',
                                  'XLY', 'XLP', 'RSP', 'SPY', 'IWM', 'IYT']), 180, 'Yahoo índices y ETFs')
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
    S.update(con_limite(cnn, 60, 'CNN Fear & Greed'))
    S.update(con_limite(aaii, 60, 'AAII'))
    S.update(con_limite(amplitud, 600, 'Amplitud S&P 500'))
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
        dias = (HOY - f).days
        if (freq == 'semanal' and dias > 16) or (freq == 'mensual' and dias > 45):
            e = ('sin_dato', '', f'Dato antiguo: última publicación descargada el {f.isoformat()}; la tarea busca el último en la web')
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
