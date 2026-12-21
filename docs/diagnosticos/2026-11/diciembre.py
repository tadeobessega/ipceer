import json, numpy as np, pandas as pd, datetime as dt
exec(open('simular_nov.py').read().split("N=50000")[0].replace("for c in CAND:\n    extra","for c in []:\n    extra"))
R=pd.read_csv('inercia_resultados.csv')
mod={'01.1.2':R[(R.clase=='01.1.2')].iloc[0],'01.1.7':R[(R.clase=='01.1.7')].iloc[0],'01.1.6':R[(R.clase=='01.1.6')].iloc[0]}
coef=lambda r:{k:float(v) for k,v in (p.split('=') for p in r.pesos.split())}
# mayoristas diarios -> semanas ISO (promedio de los días de la semana)
mc=json.load(open('/tmp/mczip/diario.json'))
def sem(dia): y,wk,_=dt.date.fromisoformat(dia).isocalendar(); return f"{y}-W{wk:02d}"
def idx_sem(pesos):
    df=pd.DataFrame({e:pd.Series(mc[e]) for e in pesos if e in mc}); df.index=pd.to_datetime(df.index)
    lg=np.log(df).sub(np.log(df.loc['2026-10'].mean()))       # base: promedio de octubre
    w=pd.Series(pesos)[df.columns]; s=(lg*w).sum(1)/lg.notna().mul(w).sum(1)
    s.index=[sem(str(d.date())) for d in s.index]; return s.groupby(level=0).mean()
X={'01.1.7':idx_sem({'PAPA':38,'TOMATE':13,'CEBOLLA':13,'ZAPALLO':7,'LECHUGA':3,'BATATA':1.3}),'01.1.6':idx_sem({'NARANJA':18,'BANANA':16,'MANZANA':13,'LIMON':8})}
ms=json.load(open('/tmp/mag_sem.json')); X['01.1.2']=pd.Series({k:np.log(v['NOVILLITOS']['precio']) for k,v in ms.items() if 'NOVILLITOS' in v}).sort_index()
semanas=['2026-W52','2026-W45','2026-W46','2026-W47','2026-W48','2026-W49','2026-W50','2026-W51']
def proxy_sem(c,s):
    """Traspaso semanal: el cambio de la media móvil de 4 semanas del mayorista (equivale al promedio mensual) con los coeficientes mensuales del modelo; la constante, repartida en 4,33 semanas."""
    x=X[c]; ma=x.rolling(4,min_periods=2).mean(); g=ma.diff()*100; k=coef(mod[c]); i=list(g.index).index(s)
    return k.get('c',0)/4.33+sum(k[f'x{j}']*(g.iloc[i-4*j] if i>=4*j else np.nan) for j in range(3) if f'x{j}' in k)
CONF={'SEPA sola (lo publicado)':{'01.1.2':1,'01.1.7':1,'01.1.6':1},
      'carnes 50% SEPA, verduras 75%, frutas 50%':{'01.1.2':.5,'01.1.7':.75,'01.1.6':.5},
      'carnes 75%, verduras 75%, frutas 50%':{'01.1.2':.75,'01.1.7':.75,'01.1.6':.5}}
filas=[]
for s in semanas:
    if s not in L: continue
    base=np.array([L[s].get(c,np.nan) for c in CL]); ok=~np.isnan(base)
    px={c:proxy_sem(c,s) for c in X if s in X[c].index}
    for nom,al in CONF.items():
        v=base.copy()
        for c,a_ in al.items():
            if c in px and not np.isnan(px[c]) and not np.isnan(v[ix[c]]): v[ix[c]]=a_*v[ix[c]]+(1-a_)*px[c]
        r=float((w[ok]*v[ok]).sum()/w[ok].sum())
        filas.append(dict(semana=s,config=nom,alim_gba=round(r,2)))
    filas.append(dict(semana=s,config='mayorista traducido: carnes / verduras / frutas',alim_gba=' / '.join(f"{px.get(c,np.nan):.1f}" for c in ('01.1.2','01.1.7','01.1.6'))))
    filas.append(dict(semana=s,config='SEPA: carnes / verduras / frutas',alim_gba=' / '.join(f"{L[s].get(c,np.nan):.1f}" for c in ('01.1.2','01.1.7','01.1.6'))))
T=pd.DataFrame(filas).pivot(index='config',columns='semana',values='alim_gba'); print(T.to_string())
print({c:mod[c].modelo for c in mod})
