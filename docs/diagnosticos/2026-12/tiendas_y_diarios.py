"""Simula dos cambios propuestos el 25/12/2026, SIN aplicar: tiendas en línea en el mensual y diarios a precio regular.

Uso: python tiendas_y_diarios.py <carpeta con config/ y data/> <prefijo de salida>
Calcula con el código del repo: V (vigente), D (diarios), T (tiendas) y DT (los dos), y escribe
<prefijo>_<variante>_<semanal|mensual>.parquet. T está fijado para diciembre de 2026 (clases sin dato en octubre)."""
import sys,time,math; 
from pathlib import Path; sys.path.insert(0,str(Path(__file__).resolve().parents[3]/'src'))
from pathlib import Path; from ipceer.config import cargar_config, REGIONES; from ipceer import servicios,indice,cli,telefonia as T
import polars as pl
raiz=sys.argv[1]; out=sys.argv[2]
cfg=cargar_config(Path(raiz)); iw=cfg["indice"]["web"]; isv=cfg["indice"]["servicios"]
kw=dict(web=True,web_excluir=tuple(iw.get("excluir_divisiones") or ())); f=tuple(x for x in isv["fuentes"] if x!="educacion")
ext0={q:servicios.relativos(cfg,q,f) for q in ("semanal","mensual")}
# --- D: diarios a precio regular ("Luego $X" o de lista), por producto; una promoción no es una baja
raw=pl.concat([pl.read_parquet(a) for a in sorted(T._dir(cfg).glob('20*.parquet'))],how='diagonal_relaxed').filter(pl.col('clase')=='09.5.2')
dias=sorted(raw['fecha'].unique().to_list()); cl={'Digital':18780.,'Digital 365':22400.,'Digital 365 Plus':25200.,'Digital Dúo':19780.}
S={}
for d in dias:
    x=raw.filter(pl.col('fecha')==d); c=x.filter(pl.col('empresa')=='clarin'); k=x.filter(pl.col('empresa')=='cronista')
    reg=set(c.filter(pl.col('antes'))['precio'].to_list())
    for n,p in cl.items():
        if p in reg: S.setdefault(('clarin',n),{})[d]=p
    raro=reg-set(cl.values())
    if raro: print('clarin regular distinto',d,raro)
    kp=set(k['precio'].to_list())
    if 20000. in kp and d>='2026-11-26': S.setdefault(('cronista','mensual'),{})[d]=20000.
    elif 17150. in kp: S.setdefault(('cronista','mensual'),{})[d]=17150.
    if 39000. in kp: S.setdefault(('cronista','anual'),{})[d]=39000.
    elif 36000. in kp: S.setdefault(('cronista','anual'),{})[d]=36000.
print({k:(len(v),sorted(set(v.values()))) for k,v in S.items()})
import datetime as dt
def rel(frec):
    P={}
    for k,v in S.items():
        for d,p in v.items():
            y=dt.date.fromisoformat(d); q="%d-W%02d"%y.isocalendar()[:2] if frec=='semanal' else d[:7]; P.setdefault(q,{}).setdefault(k,[]).append(math.log(p))
    qs=sorted(P); r=[]
    for a,b in zip(qs,qs[1:]):
        e={}
        for k in P[b]:
            if k in P[a]: e.setdefault(k[0],[]).append(sum(P[b][k])/len(P[b][k])-sum(P[a][k])/len(P[a][k]))
        if e: r.append((b,sum(sum(z)/len(z) for z in e.values())/len(e)))
    return r
def con_diarios(ext):
    o={}
    for q in ext:
        r=rel(q); print('diarios',q,[(a,round(100*(math.exp(b)-1),2)) for a,b in r])
        n=pl.DataFrame([{"periodo":a,"codigo":"09.5.2","region":g,"logrel":b,"fuente":"telefonia"} for a,b in r for g in REGIONES])
        o[q]=pl.concat([ext[q].filter(pl.col('codigo')!='09.5.2'),n.select(ext[q].columns)],how='vertical_relaxed')
    return o
# --- T: en el mensual, clases sin dato propio porque las tiendas empezaron en noviembre: contra el mes anterior
import copy
cfg2=cargar_config(Path(raiz)); cfg2.datos=copy.deepcopy(cfg.datos); cfg2.datos['indice'].update(directo=False,populares=0,estratificar=False)
s=indice.calcular(cfg2,'mensual',**kw)['indices'].filter(pl.col('nivel')=='clase',pl.col('region')!='Nacional',pl.col('periodo')=='2026-12',pl.col('aporte').is_not_null()).with_columns((100*pl.col('aporte')/pl.col('peso')).alias('var_pct'))
v0=indice.calcular(cfg,'mensual',**kw)['indices'].filter(pl.col('nivel')=='clase',pl.col('periodo')=='2026-12',pl.col('aporte').is_not_null()).select('codigo','region')
nuevo=s.join(v0,on=['codigo','region'],how='anti').join(ext0['mensual'].filter(pl.col('periodo')=='2026-12').select('codigo','region').unique(),on=['codigo','region'],how='anti')
nuevo=nuevo.filter(pl.col('codigo')!='02.2').select('periodo','codigo','region',(1+pl.col('var_pct')/100).log().alias('logrel'),pl.lit('tiendas').alias('fuente')); nuevo.write_parquet(out+'_tiendas.parquet'); print('clases que suma',nuevo.filter(pl.col('region')=='GBA').with_columns(((pl.col('logrel').exp()-1)*100).round(2)).select('codigo','logrel').rows())
def con_tiendas(ext): return {'semanal':ext['semanal'],'mensual':pl.concat([ext['mensual'],nuevo.select(ext['mensual'].columns)],how='vertical_relaxed')}
for n,e in (('V',ext0),('D',con_diarios(ext0)),('T',con_tiendas(ext0)),('DT',con_tiendas(con_diarios(ext0)))):
    x,_=cli._modelos_d62(cfg,kw,dict(e))
    for q in ('semanal','mensual'): indice.calcular(cfg,q,**kw,extra=x[q])['indices'].write_parquet(f'{out}_{n}_{q}.parquet')
    print(n,'ok')
