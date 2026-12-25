"""Alquiler (04.1.1, GBA): ICL y Zonaprop contra el INDEC (D-99). Se corre desde la raíz de un nodo con data/.
Necesita datos_github.json del release en publicado/."""
import json,pandas as pd,numpy as np
a=pd.read_csv('data/indec/serie_ipc_aperturas.csv',sep=';',encoding='latin1',dtype=str);a=a[(a.Region=='GBA')&(a.Codigo=='04.1.1')]
i=pd.Series(a.Indice_IPC.str.replace(',','.').astype(float).values,index=a.Periodo.str[:4]+'-'+a.Periodo.str[4:]).sort_index();i=(i/i.shift(1)-1)*100
g=pd.read_csv('data/otras/bcra/icl.csv');g['m']=g.fecha.str[:7];m=g.groupby('m').valor.mean();v=(m/m.shift(1)-1)*100
S={'ICL del mes':v,'ICL mes anterior':v.shift(1),'ICL 6 meses':v.rolling(6).mean(),'ICL 6 meses, rezago 1 (vigente, D-64)':v.rolling(6).mean().shift(1),'INDEC mes anterior':i.shift(1)}
z=pd.DataFrame(json.load(open('publicado/datos_github.json',encoding='utf-8'))['otras']['alquileres_zonaprop']).dropna(subset=['var_alquiler']);zz=z.pivot_table(index='mes',columns='zona',values='var_alquiler');print(zz)
S['Zonaprop Ciudad']=zz['CABA'];S['Zonaprop, zonas con dato']=zz.mean(axis=1)
def t(q):
    o={}
    for k,s in S.items():
        e=(s.reindex(q)-i.reindex(q)).dropna()
        if len(e): o[k]=dict(n=len(e),error=e.abs().mean(),sesgo=e.mean(),rmse=(e**2).mean()**.5,mape=(e.abs()/i[e.index].abs()).mean()*100,signo=int((np.sign(s[e.index]-i.shift(1)[e.index])==np.sign(i[e.index]-i.shift(1)[e.index])).sum()))
    return pd.DataFrame(o).T.round(2)
al=[x for x in i.index if x>='2025-01'];print('2025-01 en adelante');print(t(al));print('ultimos 12');print(t(al[-12:]));print('meses Zonaprop');print(t(list(zz.index)))
print(pd.DataFrame({**S,'INDEC':i}).loc['2026-05':'2026-12'].round(2).T.to_string())
