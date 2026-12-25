from ideas import *
for p in ('diseño','valid'):
    for t in ('SPY','QQQ','RSP','MTUM','QUAL','SPMO'):
        if np.isfinite(C[PER[p][0],J[t]]): fila(t,fijo(t),p,0)
    fila('CONTROL universo igual peso',igual(),p,0)
    for n in (150,200,250): fila(f'1 SPY sobre MA{n}',idx_tend(n),p)
    for m in ('6','12','3-6-12'):
        for n in (2,3,4): fila(f'2 sectores top{n} {m}',rot_etf(n,m),p)
    for f in (True,False):
        for m in ('12-1','6-12'):
            for n in (10,20,30): fila(f"3 acc top{n} {m} {'filtro' if f else 'sin filtro'}",acc_mom(n,m,f),p)
    print()
