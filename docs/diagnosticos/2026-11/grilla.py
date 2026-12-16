import numpy as np, pandas as pd
exec(open('simular_nov.py').read().split("N=50000")[0].replace("for c in CAND:\n    extra","for c in []:\n    extra"))
best={c:R[(R.clase==c)&R.nov.notna()&~R.modelo.str.startswith('ref')].nsmallest(1,'RMSE').iloc[0] for c in ('01.1.2','01.1.7','01.1.6')}
alt_v=R[(R.clase=='01.1.7')&(R.modelo.str.startswith('verd_igual'))].nsmallest(1,'RMSE').iloc[0]
for c,b in best.items(): print(c,b.modelo,'nov',round(b.nov,2))
print('verduras alternativa',alt_v.modelo,round(alt_v.nov,2))
al=[0,.25,.5,.75,1]
for sn in ('promedio','encadenado'):
  for vn,vp in (('verduras con 6 especies ponderadas por volumen (CEPA)',best['01.1.7'].nov),('verduras con 6 especies iguales',alt_v.nov)):
    T=pd.DataFrame(index=[f'carnes {int(x*100)}% SEPA' for x in al],columns=[f'verd {int(x*100)}%' for x in al],dtype=float)
    for i,ac in enumerate(al):
      for j,av in enumerate(al):
        v=SEPA[sn].copy(); v[ix['01.1.2']]=ac*v[ix['01.1.2']]+(1-ac)*best['01.1.2'].nov
        v[ix['01.1.7']]=av*v[ix['01.1.7']]+(1-av)*vp; v[ix['01.1.6']]=.5*v[ix['01.1.6']]+.5*best['01.1.6'].nov
        T.iloc[i,j]=w@v-AG_INDEC+vN['01']
    print(f'\nSEPA {sn} | {vn} | frutas 50%'); print(T.round(2).to_string())
