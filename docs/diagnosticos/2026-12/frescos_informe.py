"""Tablas de Frescos por componente (D-98): errores, signo, consultoras, mes en curso y mes a mes."""
import json, sys, math; from datetime import date
from pathlib import Path; sys.path.insert(0,str(Path(__file__).resolve().parent)); from frescos_componentes import *
sys.path.insert(0,str(D.parents[2]/"src")); from ipceer.resumen import proyeccion_mes; from ipceer.panel import mes_de_semana
PROP={"Vigente":("vigente","vigente","vigente"),"Carnes por kilo":("kilo","vigente","vigente"),"Frescos SEPA":("kilo","kilo","SEPA"),"Frescos":("kilo","kilo","promedio")}
S={k:serie(*v) for k,v in PROP.items()}
t=pd.read_csv("salidas/alimentos_gba.csv",index_col="mes"); E={k:t[k] for k in("EcoGo","LCG","Econviews")}; E["Mediana consultoras"]=t[list(E)].median(axis=1)
P=lambda n,d:print("\n"+n+"\n"+d.to_string(float_format=lambda x:f"{x:.2f}")); T={**S,**E}
com=[m for m in ms if all(pd.notna(E[c].get(m,np.nan)) for c in("EcoGo","LCG"))]; c3=[m for m in com if pd.notna(E["Econviews"].get(m,np.nan))]
def fila(s,q):
    q=[m for m in q if pd.notna(s.get(m,np.nan))]; return med(s,q)
for n,q in (("23 MESES",ms),("PRIMERA MITAD",A),("SEGUNDA MITAD",B),("MESES CON LAS TRES CONSULTORAS",c3)): P(f"{n} ({len(q)})",pd.DataFrame({k:fila(s,q) for k,s in T.items()}).T)
print("\nINDEC negativo en:",[m for m in ms if I[m]<0],"| propuestas negativas:",{k:[m for m in ms if s[m]<0] for k,s in S.items()})
rng=np.random.default_rng(7)
for k in list(S)[1:]:
    for n,q in (("23",ms),("2a mitad",B)):
        x=((S["Vigente"]-I)[q]**2-(S[k]-I)[q]**2).to_numpy(); g=rng.choice([-1,1],size=(200000,len(x))); p=(abs((g*x).mean(1))>=abs(x.mean())-1e-12).mean()
        j=[np.delete(x,i).mean() for i in range(len(x))]; i=int(np.argmin(j)); print(f"{k:16s} {n:8s} mejora ECM {x.mean():+.2f}; sin {q[i]} {j[i]:+.2f}; p dos colas {p:.2f}; meses que gana {(np.abs((S[k]-I)[q])<np.abs((S['Vigente']-I)[q])).sum()}/{len(q)}")
tab=pd.DataFrame({"INDEC":I,**{k:s for k,s in T.items() if k!="Mediana consultoras"}}).loc[ms+["2026-12"]]
cand=["Vigente","Carnes por kilo","Frescos SEPA","Frescos","EcoGo","LCG","Econviews"]
err=tab[cand].sub(tab.INDEC,axis=0).abs(); tab["más cerca"]=[err.loc[m].idxmin() if err.loc[m].notna().any() else "" for m in tab.index]
tab["erró signo"]=[", ".join(k for k in cand if pd.notna(tab.loc[m,k]) and pd.notna(tab.loc[m,"INDEC"]) and np.sign(tab.loc[m,k]-ant[m])!=np.sign(tab.loc[m,"INDEC"]-ant[m])) for m in tab.index]
P("MES A MES",tab); print(tab["más cerca"].value_counts().to_dict()); tab.to_csv("sim1/mes_a_mes.csv")
# semanas: los envasados quedan con el semanal vigente; frescos por kilo y verduras por especie con SEPA
sp=sorted(p.stem for p in Path("dic/data/panel/semanal").glob("*.parquet")); W=clase("salidas/dic_semanal.parquet","publicado semanal"); K=clase("salidas/dic_semanal.parquet","estratificado, frescos por kilo")
es=especies(Path("dic/data/panel/semanal"),sp); ult=I.dropna().index.max(); ref=lambda w:min(antes(mes_de_semana(w)),ult)
vs=pd.Series({w:juntar(es.loc[w],C.VERDURAS,ref(w)) for w in es.index})
def sem(c,f,v):
    y=W.copy()
    if c=="kilo": y["01.1.2"]=K["01.1.2"]
    if f=="kilo": y["01.1.6"]=K["01.1.6"]
    if v!="vigente": y["01.1.7"]=vs.reindex(y.index)
    return total(y,ref)
SW={k:sem(*v) for k,v in PROP.items() if k!="Frescos"}
par=set(["2026-W52"]); out={}
for k,s in SW.items():
    s=s[s.index>="2026-W45"]; nv=100.0; q=[dict(mes="2026-10",semana="2026-W44",indice=100.0,var=None,prom4=None)]; r=[]
    for w,x in s.items():
        nv*=1+x/100; r.append(1+x/100); p4=(math.prod(r[-4:])**(1/4)-1)*100 if len(r)>=4 else None; q.append(dict(mes=mes_de_semana(w),semana=w,indice=nv,var=x,prom4=p4))
    pj=proyeccion_mes(q,"2026-12"); out[k]={**{w[5:]:x for w,x in s.items()},"acum 49 a 52":(math.prod(r[-4:])-1)*100,"proyección dic":pj["proyeccion"]}
P("SEMANAS",pd.DataFrame(out)); print("verduras SEPA por semana",vs.round(2).to_dict())
print("mensual parcial dic",{k:round(s["2026-12"],2) for k,s in S.items()},"nov",{k:round(s["2026-11"],2) for k,s in S.items()},"INDEC nov",round(I["2026-11"],2))
for a,bb in (("Vigente","Frescos"),("Vigente","Frescos SEPA"),("Vigente","Carnes por kilo")): print("umbral dic",a,bb,round((S[a]["2026-12"]+S[bb]["2026-12"])/2,2))
json.dump({"meses":list(tab.index),**{k:[None if pd.isna(x) else round(float(x),3) for x in tab[k]] for k in ["INDEC"]+cand},"Mediana":[None if pd.isna(E["Mediana consultoras"].get(m,np.nan)) else round(float(E["Mediana consultoras"][m]),3) for m in tab.index]},open("sim1/grafico.json","w"))
