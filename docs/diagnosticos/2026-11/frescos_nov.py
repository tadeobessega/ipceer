import json, math, itertools, numpy as np, pandas as pd
d=json.load(open('data/d.json'))
a=pd.read_csv('data/serie_ipc_aperturas.csv',sep=';',encoding='latin1',dtype=str)
a['v']=pd.to_numeric(a.v_m_IPC.str.replace(',','.'),errors='coerce'); a['I']=pd.to_numeric(a.Indice_IPC.str.replace(',','.'),errors='coerce')
a=a[a.Region=='GBA']; a['mes']=a.Periodo.str[:4]+'-'+a.Periodo.str[4:]
V=a.pivot_table(index='mes',columns='Codigo',values='v'); IL=a.pivot_table(index='mes',columns='Codigo',values='I')
# ---- proxies mayoristas
s=d['otras']['frutas_hortalizas_mcba']['serie']; P=pd.DataFrame(s); P=P[~P.parcial.astype(bool)|(P.mes<='2026-11')]
M=P.pivot_table(index='mes',columns='especie',values='precio')
def canasta(esp,pesos=None):
    r=np.log(M[esp]).diff()
    w=pd.Series(pesos if pesos else {e:1 for e in esp})[esp]; w=w/w.sum()
    return (np.exp((r*w).sum(axis=1,min_count=len(esp)//2))-1)*100
VERD_INDEC=['PAPA','CEBOLLA','BATATA','LECHUGA','TOMATE','ZAPALLO']
VERD_AMPL=VERD_INDEC+['ZANAHORIA','ACELGA','ZAPALLITO','PIMIENTO','BERENJENA','REPOLLO','CHOCLO','ESPINACA']
PESO_V={'PAPA':25,'TOMATE':20,'CEBOLLA':15,'LECHUGA':10,'ZANAHORIA':8,'ZAPALLO':8,'BATATA':5,'ZAPALLITO':3,'PIMIENTO':3,'ACELGA':3}
FRU_INDEC=['MANZANA','NARANJA','BANANA','LIMON']; FRU_AMPL=FRU_INDEC+['MANDARINA','PERA','DURAZNO','FRUTILLA','UVA','PALTA']
h=d['otras']['hacienda_canuelas']['meses']
H=pd.DataFrame({m['mes']:{g:v['precio'] for g,v in m['grupos'].items()} for m in h}).T.sort_index()
prox={
 '01.1.7':{'MC 6 del INDEC':canasta(VERD_INDEC),'MC 14 especies':canasta(VERD_AMPL),'MC ponderada':canasta(list(PESO_V),PESO_V)},
 '01.1.6':{'MC 4 del INDEC':canasta(FRU_INDEC),'MC 10 especies':canasta(FRU_AMPL)},
 '01.1.2':{'Cañuelas total':H.TOTAL.pct_change()*100,'Cañuelas novillito':H.NOVILLITOS.pct_change()*100,
           'Cañuelas consumo (novillito+vaquillona)':((H.NOVILLITOS+H.VAQUILLONAS)/2).pct_change()*100}}
NOMB={'01.1.7':'Verduras','01.1.6':'Frutas','01.1.2':'Carnes'}
# ---- validación histórica de cada regla: traspaso b*(lambda*x_t+(1-lambda)*x_{t-1}), b estimado sin el mes evaluado (LOO)
filas=[]; pred_nov={}
for c,ps in prox.items():
    y=V[c]
    for nom,x in ps.items():
        for lam in (1,.5,0):
            z=(lam*x+(1-lam)*x.shift(1)).rename('z'); df=pd.concat([y.rename('y'),z],axis=1).dropna()
            hist=df[df.index<='2026-10']
            if len(hist)<5: continue
            for tipo in ('b=1','b estimado'):
                err=[]
                for m in hist.index:
                    t=hist.drop(m)
                    b=1.0 if tipo=='b=1' else float((t.z*t.y).sum()/(t.z**2).sum())
                    err.append(hist.y[m]-b*hist.z[m])
                b=1.0 if tipo=='b=1' else float((hist.z*hist.y).sum()/(hist.z**2).sum())
                zn=z.get('2026-11',np.nan); pn=b*zn
                key=(c,nom,lam,tipo); pred_nov[key]=pn
                filas.append(dict(clase=NOMB[c],proxy=nom,mes_actual=lam,traspaso=tipo,b=round(b,2),n=len(hist),
                    MAE=round(np.mean(np.abs(err)),2),sesgo=round(np.mean(err),2),corr=round(np.corrcoef(hist.y,hist.z)[0,1],2),
                    nov_pred=round(pn,2),nov_indec=round(V[c]['2026-11'],2)))
R=pd.DataFrame(filas).sort_values(['clase','MAE'])
pd.set_option('display.width',250); print(R.to_string(index=False))
R.to_csv('docs/diagnosticos/2026-11/validacion_proxies.csv',index=False)
json.dump({'|'.join(map(str,k)):v for k,v in pred_nov.items()},open('docs/diagnosticos/2026-11/pred_nov.json','w'))
