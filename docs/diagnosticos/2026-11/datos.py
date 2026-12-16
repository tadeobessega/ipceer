"""Arma las series mensuales: INDEC GBA por clase, mayoristas reconstruidos (CEPA 2024-10 a 2025-12 + Mercado Central propio 2026) y hacienda (Liniers/Cañuelas desde 2017)."""
import json, numpy as np, pandas as pd
a=pd.read_csv('/tmp/indec/serie_ipc_aperturas.csv',sep=';',encoding='latin1',dtype=str)
a=a[a.Region=='GBA']; a['v']=pd.to_numeric(a.v_m_IPC.str.replace(',','.'),errors='coerce'); a['mes']=a.Periodo.str[:4]+'-'+a.Periodo.str[4:]
Y=a.pivot_table(index='mes',columns='Codigo',values='v')[['01.1.2','01.1.6','01.1.7','01']]
d=json.load(open('/tmp/indec/d.json'))
# mayoristas: CEPA (solo filas donde la variación calculada coincide con la publicada) + Mercado Central propio en 2026
cepa=json.load(open('/tmp/cepa/cepa.json')); R={}
for mes,sp in cepa.items():
    if mes>='2026-01': continue
    for e,x in sp.items():
        r=(x['act']/x['ant']-1)*100
        if abs(r-x['vim'])<0.6: R[(mes,e)]=r
s=d['otras']['frutas_hortalizas_mcba']['serie']; P=pd.DataFrame(s); P=P[P.mes<='2026-11']
M=P.pivot_table(index='mes',columns='especie',values='precio')
for e in M.columns:
    for m0,m1 in zip(M.index,M.index[1:]):
        if not np.isnan(M.loc[m0,e]) and not np.isnan(M.loc[m1,e]): R[(m1,e)]=(M.loc[m1,e]/M.loc[m0,e]-1)*100
Rm=pd.Series(R).unstack()
def canasta(pesos):
    sub=Rm[[e for e in pesos if e in Rm]]; w=pd.Series(pesos)[sub.columns]
    ok=sub.notna().mul(w,axis=1).sum(1)/w.sum()>=0.7     # al menos 70% del peso con dato
    lg=(np.log1p(sub/100)*w).sum(1)/sub.notna().mul(w,axis=1).sum(1)
    return ((np.exp(lg)-1)*100).where(ok)
X=pd.DataFrame({
 'verd_cepa': canasta({'PAPA':38,'TOMATE':13,'CEBOLLA':13,'ZAPALLO':7,'LECHUGA':3,'BATATA':1.3}),
 'verd_igual': canasta({e:1 for e in ['PAPA','TOMATE','CEBOLLA','ZAPALLO','LECHUGA','BATATA']}),
 'fru_cepa': canasta({'NARANJA':18,'BANANA':16,'MANZANA':13,'LIMON':8}),
})
mh=json.load(open('/tmp/mag_hist.json')); 
for m in d['otras']['hacienda_canuelas']['meses']: mh[m['mes']]=m['grupos']
H=pd.DataFrame({k:{g:v['precio'] for g,v in g_.items()} for k,g_ in mh.items() if g_ and 'error' not in g_}).T.sort_index()
H=H[H.index<='2026-11']
X=X.join(pd.DataFrame({'carne_novillito':H.NOVILLITOS.pct_change()*100,'carne_consumo':((H.NOVILLITOS+H.VAQUILLONAS)/2).pct_change()*100,'carne_total':H.TOTAL.pct_change()*100}),how='outer')
D=Y.join(X,how='outer').sort_index()
D.to_csv('/home/claude/sim/mensual.csv')
print(D.notna().sum())
