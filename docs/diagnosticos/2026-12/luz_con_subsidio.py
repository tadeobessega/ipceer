"""Lee las tarifas con y sin subsidio de Edenor y Edesur de los anexos ya bajados (feb a dic de 2026).

Uso: python luz_con_subsidio.py <carpeta data/otras/normas/textos>"""
import re,glob,sys
T=sys.argv[1].rstrip("/\\")+"/"
ids=[('Edesur','422789'),('Edenor','422790'),('Edesur','423435'),('Edenor','423442'),('Edesur','424393'),('Edenor','424394'),('Edenor','425421'),('Edesur','425422'),('Edesur','426257'),('Edenor','426258'),('Edesur','427257'),('Edenor','427258'),('Edesur','428452'),('Edenor','428454'),('Edenor','429488'),('Edesur','429491'),('Edenor','430767'),('Edesur','430772'),('Edenor','431857'),('Edesur','431858'),('Edenor','432838')]
num=lambda s: float(s.replace(',','')) if re.search(r'\.\d+$',s) else float(s.replace('.','').replace(',','.'))
out=[]
for d,i in ids:
    for f in sorted(glob.glob(T+i+'_*.txt')):
        t=open(f,encoding='utf-8',errors='replace').read()
        if f.endswith('_norma.txt'): continue
        v=re.search(r'vigencia a partir del (.{4,30}20\d\d)',t); s='con subsidio' in t.lower(); b=re.search(r'primeros\s+(\d+)',t)
        R={}
        for m in re.finditer(r'R(\d) Cargo Fijo[^\n]*?\$/mes ([\d.,]+) ?([\d.,]+|-)?\s*\n?Cargo Variable[^\n]*?\$/kWh ([\d.,]+) ?([\d.,]+|-)?',t): R[int(m[1])]=(m[2],m[3],m[4],m[5])
        print(d,i,f[-12:],v and v[1],'subs' if s else '-',b and b[1],{k:R[k] for k in (1,2,3) if k in R})
