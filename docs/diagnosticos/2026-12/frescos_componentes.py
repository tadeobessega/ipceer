"""Simulación 1: Frescos por componente. Elige en la primera mitad y prueba en la segunda. No cambia el índice.
(D-98). Se corre desde una carpeta de trabajo; ver el README.
Uso: python <repo>/docs/diagnosticos/2026-12/frescos_componentes.py"""
import sys, json, math, itertools
from pathlib import Path
import numpy as np, pandas as pd, polars as pl
D=Path(__file__).resolve().parent; sys.path.insert(0,str(D)); Path("sim1").mkdir(exist_ok=True)
import comparar as C
FUERA=C.FUERA; ig=C.indec(Path("proy/data/indec"),"GBA"); vg=(ig/ig.shift(1)-1)*100
b=pd.read_csv(D.parents[2]/"config/ponderadores_clase.csv",dtype={"codigo":str}).set_index("codigo")["GBA"]
CL=[c for c in b.index if c.startswith("01.") and c.count(".")==2]; antes=C.antes
def nivel(c,m):
    while c not in ig.columns: c=c.rsplit(".",1)[0]
    return ig.loc[m,c]/100
def total(x,ref=antes):
    o={}
    for p in x.index:
        f=x.loc[p].dropna(); w={c:b[c]*nivel(c,ref(p)) for c in f.index}; o[p]=sum(w[c]*f[c] for c in w)/sum(w.values())
    return pd.Series(o)
def clase(ruta,met,fuera=()):
    v=pl.read_parquet(ruta).to_pandas(); v=v[(v.metodo==met)&(v.region=="GBA")&(v.nivel=="clase")&v.codigo.isin(CL)&~v.periodo.isin(fuera)]
    return v.pivot_table(index="periodo",columns="codigo",values="var_pct")
pr=pd.read_csv(D/"indec_precios_frescos_gba.csv",index_col="mes")
def juntar(fila,vol,mp):   # mp: mes de los precios del INDEC para ponderar
    g={e:vol[e]*pr.loc[mp,e] for e in vol}; s=sum(g.values()); e=[k for k in vol if pd.notna(fila.get(k,np.nan))]; s2=sum(g[k] for k in e)/s if e else 0
    return (math.exp(sum(g[k]/s*fila[k] for k in e)/s2)-1)*100 if s2>=.7 else np.nan
def especies(paneles,orden):
    interno=(pl.col("id_producto").str.strip_chars_start("0").str.len_chars()<8)|pl.col("id_producto").str.contains(r"^0*2\d{12}$")
    low=pl.col("descripcion").str.to_lowercase(); e=pl.lit(None,dtype=pl.Utf8)
    for n,(si,no) in C.ESPECIES.items(): e=pl.when(low.str.contains(si)&~low.str.contains(no)).then(pl.lit(n)).otherwise(e)
    d={p:pl.scan_parquet(paneles/f"{p}.parquet").filter((pl.col("region")=="GBA")&pl.col("unidad").str.to_lowercase().str.starts_with("k")&interno&~pl.col("descripcion").str.contains(C.OTRAS)).select("id_comercio","id_bandera","id_producto","precio_lista","precio_efectivo",e.alias("esp")).collect().drop_nulls("esp") for p in orden}
    out={}
    for a,p in zip(orden,orden[1:]):
        if len(p)==7 and antes(p)!=a: continue
        j=d[p].join(d[a],on=["id_comercio","id_bandera","id_producto","esp"],suffix="_0").filter((pl.col("precio_lista")/pl.col("precio_lista_0")).log().abs()<1.5)
        r=j.group_by("esp","id_comercio").agg(l=(pl.col("precio_efectivo")/pl.col("precio_efectivo_0")).log().mean()).group_by("esp").agg(v=pl.col("l").mean(),n=pl.len())
        out[p]=dict(r.select("esp","v").iter_rows())
    return pd.DataFrame(out).T
may=pd.read_csv(D/"mayorista_especies.csv",index_col="mes")/100
mc={(x["mes"],x["especie"]):x.get("var") for x in json.load(open("publicado/datos_github.json",encoding="utf-8"))["otras"]["frutas_hortalizas_mcba"]["serie"]}
for m in ("2026-11","2026-12"):   # noviembre cerrado y diciembre con los últimos días del Mercado Central
    for e,k in {"Papa":"PAPA","Tomate redondo":"TOMATE","Cebolla":"CEBOLLA","Zapallo anco":"ZAPALLO","Lechuga":"LECHUGA","Batata":"BATATA"}.items():
        if mc.get((m,k)) is not None: may.loc[m,e]=mc[m,k]/100
lw,lr=np.log1p(may),np.log(pr/pr.shift(1))
L=pd.DataFrame([dict(mes=m,esp=e,w=lw.loc[m,e],w1=lw[e].get(antes(m),np.nan),r=lr[e].get(m,np.nan)) for m in lw.index for e in C.VERDURAS]).dropna(subset=["w"])
def mayorista(futuro):
    o,co={}, {}
    for m,te in L.groupby("mes"):
        cols=["w","w1"] if te.w1.notna().all() else ["w"]
        tr=(L[L.mes!=m] if futuro else L[L.mes<m]).dropna(subset=cols+["r"])
        if tr.mes.nunique()<3: continue            # menos de 3 meses previos: sin estimación
        c=np.linalg.lstsq(np.column_stack([np.ones(len(tr)),tr[cols]]),tr.r,rcond=None)[0]; co[m]=c
        o[m]=juntar(dict(zip(te.esp,c[0]+te[cols].to_numpy()@c[1:])),C.VERDURAS,antes(m))
    return pd.Series(o),co
esp=especies(Path("proy/data/panel/mensual"),sorted(p.stem for p in Path("proy/data/panel/mensual").glob("*.parquet")))
esp_d=especies(Path("dic/data/panel/mensual"),["2026-11","2026-12"]); esp.loc["2026-12"]=esp_d.loc["2026-12"]   # diciembre: panel completo hasta el 23/12
vsepa=pd.Series({m:juntar(esp.loc[m],C.VERDURAS,antes(m)) for m in esp.index}); fsepa=pd.Series({m:juntar(esp.loc[m],C.FRUTAS,antes(m)) for m in esp.index})
vmay,coef=mayorista(False); vmay_f,_=mayorista(True)
pu,ki=(pd.concat([clase("salidas/variantes_mensual.parquet",m,FUERA|{"2026-12"}),clase("salidas/dic_mensual.parquet",m).loc[["2026-12"]]]) for m in ("publicado mensual","mensual, frescos por kilo"))
prom=lambda a,c:pd.concat([a,c],axis=1).mean(axis=1)
VER={"vigente":pu["01.1.7"],"kilo":ki["01.1.7"],"SEPA":vsepa,"mayorista":vmay,"promedio":prom(vsepa,vmay)}
FRU={"vigente":pu["01.1.6"],"kilo":ki["01.1.6"],"SEPA":fsepa,"mixto":None}; FRU.pop("mixto")
CAR={"vigente":pu["01.1.2"],"kilo":ki["01.1.2"]}
def serie(car,fru,ver,futuro=False):
    y=pu.copy(); vv=prom(vsepa,vmay_f) if futuro and ver=="promedio" else VER[ver]
    for c,s,k in (("01.1.2",CAR[car],"k"),("01.1.6",FRU[fru],"k"),("01.1.7",vv,"k")): y[c]=s.reindex(y.index).fillna(ki[c])
    return total(y)
I=vg["01"]; ant=I.shift(1); ms=[m for m in pu.index if m<="2026-11"]; A,B=ms[:12],ms[12:]
def med(s,q):
    e=(s-I)[q]; a=e.abs()/I[q].abs()*100; q2=[m for m in q if m!="2026-11"]
    return dict(n=len(q),error=e.abs().mean(),sesgo=e.mean(),rmse=(e**2).mean()**.5,mape=a.mean(),mape_sin_nov=a[q2].mean(),signo=int((np.sign((s-ant)[q])==np.sign((I-ant)[q])).sum()))
if __name__=="__main__":
    P=lambda t,d:print("\n"+t+"\n"+d.to_string(float_format=lambda x:f"{x:.2f}"))
    print(len(ms),"meses; elige",A[0],A[-1],"| prueba",B[0],B[-1]); print("mayorista desde",vmay.index[0],"coef dic",coef["2026-12"].round(2),"coef 2025-09",coef["2025-09"].round(2))
    R=[]
    for c,f,v in itertools.product(CAR,FRU,VER):
        s=serie(c,f,v); a,bb,t=med(s,A),med(s,B),med(s,ms); R.append(dict(carnes=c,frutas=f,verduras=v,rmse_A=a["rmse"],error_A=a["error"],signo_A=a["signo"],rmse_B=bb["rmse"],error_B=bb["error"],signo_B=bb["signo"],rmse=t["rmse"],signo=t["signo"],dic=s["2026-12"]))
    R=pd.DataFrame(R).sort_values("rmse_A").reset_index(drop=True); R["puesto_B"]=R.rmse_B.rank().astype(int); R.to_csv("sim1/combinaciones.csv",index=False)
    P("COMBINACIONES por RMSE de la primera mitad",R.head(8)); P("mejores en la segunda",R.sort_values("rmse_B").head(5)); print("correlación de puestos A y B",round(R.rmse_A.corr(R.rmse_B,method="spearman"),2))
    P("EFECTO PROMEDIO DE CADA PIEZA",pd.concat({k:R.groupby(k)[["rmse_A","rmse_B","error_A","error_B","signo_A","signo_B"]].mean() for k in("carnes","frutas","verduras")}))
    cl=[]
    for cod,dic in (("01.1.2",CAR),("01.1.6",FRU),("01.1.7",VER)):
        for k,s in dic.items():
            for n,q in (("A",A),("B",B)):
                e=(s.reindex(q)-vg[cod].reindex(q)).dropna(); cl.append(dict(clase=cod,metodo=k,mitad=n,n=len(e),error=e.abs().mean(),sesgo=e.mean(),rmse=(e**2).mean()**.5))
    P("POR CLASE, contra la clase del INDEC",pd.DataFrame(cl).pivot(index=["clase","metodo"],columns="mitad",values=["n","error","sesgo","rmse"]))
    P("vieja (traspaso con meses futuros) y nueva",pd.DataFrame({"con futuro":med(serie("kilo","kilo","promedio",True),ms),"sin futuro":med(serie("kilo","kilo","promedio"),ms)}).T)
    print("dic por clase",{c:round(v,2) for c,v in dict(verd_sepa=vsepa["2026-12"],verd_may=vmay["2026-12"],verd_kilo=ki.loc["2026-12","01.1.7"],frutas_sepa=fsepa["2026-12"]).items()}); print("especies dic",(np.expm1(esp.loc["2026-12"])*100).round(1).to_dict())
