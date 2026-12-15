import json, itertools, numpy as np, pandas as pd
d=json.load(open('data/d.json')); pn=json.load(open('docs/diagnosticos/2026-11/pred_nov.json'))
a=pd.read_csv('data/serie_ipc_aperturas.csv',sep=';',encoding='latin1',dtype=str)
a=a[a.Region=='GBA']; a['v']=pd.to_numeric(a.v_m_IPC.str.replace(',','.'),errors='coerce'); a['I']=pd.to_numeric(a.Indice_IPC.str.replace(',','.'),errors='coerce')
vN=a[a.Periodo=='202611'].set_index('Codigo').v; iO=a[a.Periodo=='202610'].set_index('Codigo').I; i16=a[a.Periodo=='201612'].set_index('Codigo').I
W={p['codigo']:p['GBA'] for p in d['ponderadores']['clase']}
CL=['01.1.1','01.1.2','01.1.3','01.1.4','01.1.5','01.1.6','01.1.7','01.1.8','01.1.9','01.2.1','01.2.2']
weff={c:W[c]*iO.get(c,iO['01'])/i16.get(c,i16['01']) for c in CL}   # Laspeyres: peso base x precio relativo a octubre
def agrega(v): 
    s=sum(weff[c] for c in CL if v.get(c) is not None and not np.isnan(v[c])); return sum(weff[c]*v[c] for c in CL if v.get(c) is not None and not np.isnan(v[c]))/s
indec={c:vN.get(c,np.nan) for c in CL}; indec['01.1.3']=indec['01.1.9']=vN['01.1']   # sin dato propio: el de alimentos
print('control: INDEC reagregado %.2f (publicado %.1f)'%(agrega(indec),vN['01']))
# SEPA por clase: 4 semanas encadenadas, y promedio de nov contra la semana 44 (fin de octubre)
L={f['periodo']:{x['codigo']:x['var'] for x in f['items'] if x['var'] is not None} for f in d['incidencias']['GBA']['01']['semanal']}
enc,prom={},{}
for c in CL:
    lv=[1.0]; 
    for w in ('2026-W45','2026-W46','2026-W47','2026-W48'): lv.append(lv[-1]*(1+L[w].get(c,0)/100))
    enc[c]=(lv[-1]-1)*100; prom[c]=(np.mean(lv[1:])-1)*100
SEPA={'encadenado':enc,'promedio nov / fin oct':prom}
P=lambda k:pn[k]
CARNE={'SEPA':None,'Cañuelas novillito 50/50 b est':P('01.1.2|Cañuelas novillito|0.5|b estimado'),'Cañuelas novillito 50/50 b=1':P('01.1.2|Cañuelas novillito|0.5|b=1'),'Cañuelas consumo mes b est':P('01.1.2|Cañuelas consumo (novillito+vaquillona)|1|b estimado')}
VERD={'SEPA':None,'MC ponderada mes b est':P('01.1.7|MC ponderada|1|b estimado'),'MC 6 INDEC mes b est':P('01.1.7|MC 6 del INDEC|1|b estimado'),'MC ponderada 50/50 b est':P('01.1.7|MC ponderada|0.5|b estimado')}
FRUT={'SEPA':None,'MC 4 INDEC mes b est':P('01.1.6|MC 4 del INDEC|1|b estimado')}
filas=[]
for (sn,sv),(cn,cv),(vn,vv),(fn,fv),alfa in itertools.product(SEPA.items(),CARNE.items(),VERD.items(),FRUT.items(),(0,.25,.5,.75)):
    if alfa and cn=='SEPA' and vn=='SEPA' and fn=='SEPA': continue
    v=dict(sv)
    for c,px in (('01.1.2',cv),('01.1.7',vv),('01.1.6',fv)):
        if px is not None: v[c]=alfa*sv[c]+(1-alfa)*px
    r=agrega(v); filas.append(dict(sepa=sn,carnes=cn,verduras=vn,frutas=fn,peso_sepa=alfa,alim_gba=round(r,2),error=round(r-vN['01'],2)))
R=pd.DataFrame(filas).drop_duplicates(['sepa','carnes','verduras','frutas','alim_gba'])
R['abs']=R.error.abs(); R=R.sort_values('abs')
pd.set_option('display.width',250); pd.set_option('display.max_colwidth',34)
print('n pruebas',len(R)); print(R.head(25).drop(columns='abs').to_string(index=False))
print('--- referencias'); print(R[(R.carnes=='SEPA')&(R.verduras=='SEPA')&(R.frutas=='SEPA')].drop(columns='abs').to_string(index=False))
R.drop(columns='abs').to_csv('docs/diagnosticos/2026-11/alimentos_nov_pruebas.csv',index=False)
print('--- clase por clase'); print(pd.DataFrame({'INDEC':indec,'SEPA enc':enc,'SEPA prom':prom,'peso ef %':{c:100*weff[c]/sum(weff.values()) for c in CL}}).round(2).to_string())
