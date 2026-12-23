"""Sube a la rama datos-base lo que GitHub no puede bajar solo y no tiene:
  - los paneles diarios de SEPA (GitHub recibe 403 del portal);
  - las copias diarias de "Precios en surtidor" (el portal de Energía no le responde, D-91).
Depende de lo que procesa cada PC. Lo llaman subir_sepa.ps1 (cada 2 h) y control.ps1 -Subir en cada nodo.

Sube todo lo que falte, no solo lo último: así, si una PC tiene días viejos que GitHub no tiene (por
ejemplo, de octubre de 2026, que falta del 1 al 23), quedan en GitHub y el panel del mes se rearma
completo. Tope de 40 archivos por carpeta y corrida para no trabar la tarea diaria."""
import base64, subprocess, sys
from pathlib import Path
import requests

REPO, RAMA, TOPE = "tadeobessega/ipceer", "datos-base", 40
CARPETAS = [  # qué es, carpeta local, patrón, carpeta en datos-base
    ("Panel diario", "data/panel/diario", "*.parquet", "panel/diario"),
    ("Precios en surtidor", "data/combustibles/surtidor", "20*.csv.gz", "combustibles/surtidor"),
]
tok = subprocess.run(["gh", "auth", "token"], capture_output=True, text=True).stdout.strip()
if not tok:
    sys.exit("gh no está conectado")
H = {"Authorization": f"token {tok}", "Accept": "application/vnd.github+json"}
fallas = 0
for que, local, patron, remota in CARPETAS:
    base = f"https://api.github.com/repos/{REPO}/contents/{remota}"
    r = requests.get(base, headers=H, params={"ref": RAMA}, timeout=60)
    if r.status_code not in (200, 404):  # sin la lista no se sabe qué falta: subir a ciegas da conflictos
        print(f"{que}: no se pudo leer {remota} en GitHub ({r.status_code})")
        fallas += 1
        continue
    arriba = {x["name"] for x in r.json()} if r.status_code == 200 else set()
    locales = sorted((Path(__file__).resolve().parents[1] / local).glob(patron))
    dia = lambda f: f.name.split(".")[0]  # noqa: E731
    faltan = [f for f in locales if f.name not in arriba]
    print(f"{que}: locales {len(locales)} ({dia(locales[0]) if locales else '-'} a {dia(locales[-1]) if locales else '-'}); "
          f"en GitHub {len(arriba)}; faltan arriba {len(faltan)}")
    for f in faltan[-TOPE:][::-1]:  # primero los más recientes
        r = requests.put(f"{base}/{f.name}", headers=H, timeout=300, json={
            "message": f"{que} {dia(f)} de la PC", "branch": RAMA, "content": base64.b64encode(f.read_bytes()).decode()})
        print(f.name, r.status_code)
        fallas += r.status_code not in (200, 201, 409, 422)  # 409 y 422: otro nodo lo subió recién
sys.exit(1 if fallas else 0)
