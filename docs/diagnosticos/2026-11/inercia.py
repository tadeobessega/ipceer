"""Inercia mayorista -> INDEC GBA por clase. Evaluación fuera de muestra con ventana creciente (cada mes se estima con datos hasta t-1)."""
import numpy as np, pandas as pd, itertools, json, warnings; warnings.filterwarnings('ignore')
D=pd.read_csv('/home/claude/sim/mensual.csv',index_col=0)
CASOS={'01.1.2':['carne_novillito','carne_consumo','carne_total'],'01.1.7':['verd_cepa','verd_igual'],'01.1.6':['fru_cepa']}
INICIO={'01.1.2':'2019-01','01.1.7':'2025-09','01.1.6':'2025-09'}
def diseno(y,x,K,ar,cte):
    Z=pd.concat({f'x{k}':x.shift(k) for k in range(K+1)},axis=1)
    if ar: Z['ar']=y.shift(1)
    if cte: Z['c']=1.0
    return Z
res=[]; preds={}
for c,xs in CASOS.items():
    y=D[c]
    for xn,K,ar,cte in itertools.product(xs,range(4),(0,1),(0,1)):
        Z=diseno(y,D[xn],K,ar,cte); df=pd.concat([y.rename('y'),Z],axis=1).dropna()
        fechas=[m for m in df.index if m>=INICIO[c] and m<='2026-10']
        e=[]; 
        for m in fechas:
            tr=df[df.index<m]
            if len(tr)<len(Z.columns)+4: continue
            b=np.linalg.lstsq(tr[Z.columns].values,tr.y.values,rcond=None)[0]
            e.append((m,df.loc[m,'y']-df.loc[m,Z.columns].values@b))
        if len(e)<6: continue
        tr=df[df.index<='2026-10']; b=np.linalg.lstsq(tr[Z.columns].values,tr.y.values,rcond=None)[0]
        zn=Z.loc['2026-11'] if '2026-11' in Z.index else None
        pn=float(zn.values@b) if zn is not None and zn.notna().all() else np.nan
        E=pd.Series(dict(e)); rec=E[E.index>='2025-07']
        nombre=f"{xn} | rezagos 0-{K}"+(" + inercia propia" if ar else "")+(" + cte" if cte else "")
        tras=float(sum(b[i] for i,col in enumerate(Z.columns) if col.startswith('x')))
        res.append(dict(clase=c,modelo=nombre,n=len(E),RMSE=np.sqrt((E**2).mean()),MAE=E.abs().mean(),RMSE_ult16=np.sqrt((rec**2).mean()) if len(rec) else np.nan,
                        traspaso=tras,pesos=' '.join(f"{col}={b[i]:.2f}" for i,col in enumerate(Z.columns)),nov=pn,nov_indec=D.loc['2026-11',c]))
        preds[(c,nombre)]=pn
# referencias: el mismo rubro t-1 y cero
for c in CASOS:
    y=D[c]; f=[m for m in y.index if m>=INICIO[c] and m<='2026-10']; 
    for nom,p in (('ref: el rubro del mes anterior',y.shift(1)),('ref: promedio histórico',y.expanding().mean().shift(1))):
        E=(y-p).loc[f].dropna(); rec=E[E.index>='2025-07']
        res.append(dict(clase=c,modelo=nom,n=len(E),RMSE=np.sqrt((E**2).mean()),MAE=E.abs().mean(),RMSE_ult16=np.sqrt((rec**2).mean()),traspaso=np.nan,pesos='',nov=float(p.loc['2026-11']),nov_indec=D.loc['2026-11',c]))
R=pd.DataFrame(res).sort_values(['clase','RMSE']).round(3)
R.to_csv('/home/claude/sim/inercia_resultados.csv',index=False)
pd.set_option('display.width',260); pd.set_option('display.max_colwidth',60)
for c in CASOS: print(R[R.clase==c].head(10).drop(columns='clase').to_string(index=False)); print()
