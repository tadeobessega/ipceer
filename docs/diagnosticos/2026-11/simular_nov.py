"""Miles de simulaciones de alimentos GBA de noviembre: SEPA (encadenado o promedio) mezclado con mayoristas, con distintas inercias."""
import json, numpy as np, pandas as pd, warnings; warnings.filterwarnings('ignore')
rng=np.random.default_rng(2026)
D=pd.read_csv('/home/claude/sim/mensual.csv',index_col=0); R=pd.read_csv('/home/claude/sim/inercia_resultados.csv')
d=json.load(open('/tmp/indec/d.json'))
a=pd.read_csv('/tmp/indec/serie_ipc_aperturas.csv',sep=';',encoding='latin1',dtype=str); a=a[a.Region=='GBA']
a['v']=pd.to_numeric(a.v_m_IPC.str.replace(',','.'),errors='coerce'); a['I']=pd.to_numeric(a.Indice_IPC.str.replace(',','.'),errors='coerce')
vN=a[a.Periodo=='202611'].set_index('Codigo').v; iO=a[a.Periodo=='202610'].set_index('Codigo').I; i16=a[a.Periodo=='201612'].set_index('Codigo').I
W={p['codigo']:p['GBA'] for p in d['ponderadores']['clase']}
CL=['01.1.1','01.1.2','01.1.3','01.1.4','01.1.5','01.1.6','01.1.7','01.1.8','01.1.9','01.2.1','01.2.2']
w=np.array([W[c]*iO.get(c,iO['01'])/i16.get(c,i16['01']) for c in CL]); w=w/w.sum()
ix={c:i for i,c in enumerate(CL)}
indec=np.array([vN.get(c,vN['01.1']) for c in CL]); AG_INDEC=float(w@indec)
L={f['periodo']:{x['codigo']:x['var'] for x in f['items'] if x['var'] is not None} for f in d['incidencias']['GBA']['01']['semanal']}
enc,prom=[],[]
for c in CL:
    lv=[1.0]
    for s in ('2026-W45','2026-W46','2026-W47','2026-W48'): lv.append(lv[-1]*(1+L[s].get(c,0)/100))
    enc.append((lv[-1]-1)*100); prom.append((np.mean(lv[1:])-1)*100)
SEPA={'encadenado':np.array(enc),'promedio':np.array(prom)}
# candidatos de inercia: los 12 mejores modelos fuera de muestra por clase (con predicción de noviembre)
CAND={c:R[(R.clase==c)&R.nov.notna()&~R.modelo.str.startswith('ref')].nsmallest(12,'RMSE')[['modelo','RMSE','nov']].values for c in ('01.1.2','01.1.7','01.1.6')}
# inercia de pesos fijos al azar (Montecarlo): proxy = beta * sum(lambda_k x_{t-k}); se mide su error histórico sin estimar nada
XS={'01.1.2':'carne_novillito','01.1.7':'verd_igual','01.1.6':'fru_cepa'}
def mc_fijo(c,n):
    x=D[XS[c]]; y=D[c]; out=[]
    for _ in range(n):
        lam=rng.dirichlet(np.ones(3)); b=rng.uniform(.2,1.1)
        p=b*sum(lam[k]*x.shift(k) for k in range(3))
        e=(y-p).loc[[m for m in y.index if '2019-01'<=m<='2026-10']].dropna()
        out.append((f"fijo b={b:.2f} rezagos {lam.round(2).tolist()}",float(np.sqrt((e**2).mean())),float(p.loc['2026-11'])))
    return out
for c in CAND:
    extra=sorted(mc_fijo(c,3000),key=lambda t:t[1])[:12]
    CAND[c]=np.vstack([CAND[c],np.array(extra,dtype=object)])
N=50000; filas=[]
for i in range(N):
    sn=rng.choice(['encadenado','promedio']); v=SEPA[sn].copy(); fila={'sepa':sn}
    for c,cn in (('01.1.2','carnes'),('01.1.7','verduras'),('01.1.6','frutas')):
        al=rng.choice(np.linspace(0,1,11)); k=rng.integers(len(CAND[c])); mod,rm,pn=CAND[c][k]
        v[ix[c]]=al*v[ix[c]]+(1-al)*float(pn)
        fila.update({f'peso_sepa_{cn}':al,f'inercia_{cn}':mod,f'rmse_{cn}':float(rm),f'{cn}_nov':v[ix[c]]})
    r=float(w@v); fila['alim_gba']=r; fila['equivalente_publicado']=r-AG_INDEC+vN['01']; filas.append(fila)
S=pd.DataFrame(filas); S['desvio']=S.equivalente_publicado-vN['01']
S.to_csv('/home/claude/sim/simulaciones_nov.csv',index=False)
print(f"reagregado INDEC con nuestros pesos {AG_INDEC:.2f}; publicado {vN['01']}; SEPA solo: enc {w@SEPA['encadenado']-AG_INDEC+vN['01']:.2f} prom {w@SEPA['promedio']-AG_INDEC+vN['01']:.2f}")
print(S.equivalente_publicado.describe(percentiles=[.05,.25,.5,.75,.95]).round(2).to_string())
cerca=S[S.desvio.abs()<=0.1]; print('a ±0,1 pp del 0,2%:',len(cerca),'de',N)
for cn in ('carnes','verduras','frutas'):
    print(cn,'peso SEPA (todas / cerca):',S[f'peso_sepa_{cn}'].mean().round(2),cerca[f'peso_sepa_{cn}'].mean().round(2))
print(cerca.sepa.value_counts(normalize=True).round(2).to_dict())
for cn in ('carnes','verduras'):
    t=S.groupby(f'peso_sepa_{cn}').desvio.agg(['mean','median']).round(2); print(cn); print(t.T.to_string())
