"""Sube a la rama datos-base los paneles diarios que GitHub no tiene (GitHub recibe 403 del portal de
SEPA, así que depende de lo que procesa cada PC). Lo llama control.ps1 -Subir en cada nodo.

Sube todos los que falten, no solo los últimos: así, si una PC tiene días viejos que GitHub no tiene
(por ejemplo, de octubre de 2026, que falta del 1 al 23), quedan en GitHub y el panel del mes se
rearma completo. Tope de 40 por corrida para no trabar la tarea diaria."""
import base64, subprocess, sys
from pathlib import Path
import requests

REPO, RAMA, TOPE = "tadeobessega/ipceer", "datos-base", 40
tok = subprocess.run(["gh", "auth", "token"], capture_output=True, text=True).stdout.strip()
if not tok:
    sys.exit("gh no está conectado")
H = {"Authorization": f"token {tok}", "Accept": "application/vnd.github+json"}
r = requests.get(f"https://api.github.com/repos/{REPO}/contents/panel/diario", headers=H, params={"ref": RAMA}, timeout=60)
arriba = {x["name"] for x in r.json()} if r.status_code == 200 else set()
locales = sorted((Path(__file__).resolve().parents[1] / "data/panel/diario").glob("*.parquet"))
faltan = [f for f in locales if f.name not in arriba]
print(f"paneles locales {len(locales)} ({locales[0].stem if locales else '-'} a {locales[-1].stem if locales else '-'}); "
      f"en GitHub {len(arriba)}; faltan arriba {len(faltan)}")
for f in faltan[-TOPE:][::-1]:  # primero los más recientes
    url = f"https://api.github.com/repos/{REPO}/contents/panel/diario/{f.name}"
    r = requests.put(url, headers=H, timeout=300, json={"message": f"Panel diario {f.stem} de la PC", "branch": RAMA,
                     "content": base64.b64encode(f.read_bytes()).decode()})
    print(f.name, r.status_code)
