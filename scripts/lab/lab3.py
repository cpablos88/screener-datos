#!/usr/bin/env python3
"""Valor liquidativo ajustado (con distribuciones) de una lista amplia de fondos de renta variable de EE. UU., desde 2017-12."""
import json, os, time, yfinance as yf
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))); OUT = os.path.join(ROOT, 'datos', 'lab')
L = '''SPY VFIAX QQQ SPMO MTUM QUAL USMV VLUE SCHG VUG MGK IWF RSP MOAT VIG SCHD SPGP COWZ XLK SMH BRK-B PSHZF
FCNTX FBGRX FDGRX FOCPX FMAGX FDSVX FDCAX FFIDX FGRIX FEQTX FDEQX FTQGX FTRNX FLPSX FLCSX FDVLX FVDFX FMILX FEXPX FDFFX FSLVX FCVSX
TRBCX PRGFX PRWAX TRLGX PRNHX PRFDX PRDGX TRVLX PRCOX RPMGX PRMTX POGRX POAGX POSKX
AGTHX AMCPX ANEFX AIVSX AWSHX ANCFX AMRMX CWGIX SMCWX VPMCX VWUSX VHCOX VPCCX VDIGX VWNFX VWNDX VEIPX VQNPX VMRGX VASVX
SEEGX OLGAX JUEAX JPIAX HACAX PJFAX MSEGX CPODX BPTRX BFGFX BIOPX BFTHX BGRFX BSCFX BPTIX POLRX EGFIX AKREX SEQUX PRBLX PARWX DODGX OAKMX OAKLX OAKWX LLPFX MXXVX FAIRX CGMFX CGMGX
TWCUX TWCGX TWGTX JAMRX JACTX JAGIX JAENX SPECX ACAAX ALGRX MFOCX MGRIX LGRRX LSGRX HFCSX HFCGX HFMDX JENSX MPGFX TWEIX FPACX YACKX DFLVX DFQTX DFEOX
MFEGX MIGFX MITTX MEIAX PIODX PIGFX LMVTX LCEAX SMGIX CMNWX FKDNX FKGRX FRDPX PNOPX PEYAX PGOPX TILGX TIGRX TRGIX TRLCX NBSSX NGUAX NEFOX LSOFX HLFMX WPVLX WVALX WEHIX WBGSX SSHFX
GTLOX GABAX GABGX RYPNX BUFGX BMCFX TOCQX CAAPX ARGFX VLAAX VALLX VLIFX SGFFX PRDMX MERDX NMFAX PMEGX WGROX BRSVX AMAGX AMANX CIPMX MUHLX HWLIX TGCEX TGDFX CFGRX SGRAX EKJAX SLASX SVAAX LCGFX WCMFX
BRGAX MDLRX MDDVX MDCPX BEGRX TEDIX MUTHX CVGRX OSMAX QUASX ABPYX APGAX CHCLX STDFX ICTEX AADEX TMGFX
FSPTX FSELX FSCSX PRGTX PRSCX JAGTX SHGTX SLMCX RSIFX KTCAX FADTX WFSTX'''.split()
D = {}
for intento in range(3):
    f = [t for t in L if t not in D]
    for i in range(0, len(f), 40):
        try:
            df = yf.download(f[i:i+40], start='2017-12-20', interval='1d', group_by='ticker', auto_adjust=True, actions=False, threads=True, progress=False)
        except Exception as e:
            print(e); continue
        for t in f[i:i+40]:
            try:
                s = df[t]['Close'].dropna()
                if len(s) > 200: D[t] = {x.date().isoformat(): round(float(v), 4) for x, v in s.items()}
            except Exception: pass
        time.sleep(3)
    time.sleep(10)
N = {}
for t in D:
    try:
        i = yf.Ticker(t).get_info(); N[t] = [i.get('longName'), i.get('category'), i.get('totalAssets') or i.get('netAssets'), i.get('annualReportExpenseRatio') or i.get('netExpenseRatio')]
    except Exception as e: print(t, str(e)[:80])
    time.sleep(.3)
json.dump({'pedidos': L, 'nav': D, 'info': N}, open(os.path.join(OUT, 'fondos.json'), 'w')); print(len(L), len(D), len(N))
