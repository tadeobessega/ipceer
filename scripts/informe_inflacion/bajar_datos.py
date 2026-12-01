"""Baja los datos que usa el informe de inflación.

    python -m scripts.informe_inflacion.bajar_datos --destino DIR [--diarios-desde 2026-10-25]

Qué baja (todo público o del repo; necesita `gh` autenticado con acceso a tadeobessega/ipceer):
  - INDEC: serie_ipc_divisiones.csv, serie_ipc_aperturas.csv, sh_ipc_precios_promedio.xls
  - Release `sepa-archivo`: datos_github.json (el tablero publicado)
  - Rama `datos-base`: panel/cadenas.csv, paneles mensuales y semanales y los diarios desde la fecha indicada
Pesa más de 1 GB (cada panel diario son ~18 MB). Lo ya bajado no se vuelve a bajar.
Se usa `gh api` (REST): `gh release download` no anda desde las sesiones de Claude Code.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import urllib.request
from pathlib import Path

REPO = "tadeobessega/ipceer"
INDEC = {
    "serie_ipc_divisiones.csv": "https://www.indec.gob.ar/ftp/cuadros/economia/serie_ipc_divisiones.csv",
    "serie_ipc_aperturas.csv": "https://www.indec.gob.ar/ftp/cuadros/economia/serie_ipc_aperturas.csv",
    "sh_ipc_precios_promedio.xls": "https://www.indec.gob.ar/ftp/cuadros/economia/sh_ipc_precios_promedio.xls",
}


def gh(*args: str) -> bytes:
    return subprocess.run(["gh", "api", *args], check=True, capture_output=True).stdout


def bajar_indec(destino: Path) -> None:
    for nombre, url in INDEC.items():
        out = destino / nombre
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (IPCEER)"})
        with urllib.request.urlopen(req, timeout=120) as r:
            out.write_bytes(r.read())
        print("INDEC", nombre, out.stat().st_size // 1024, "KB")


def bajar_release(destino: Path, nombre: str = "datos_github.json") -> None:
    info = json.loads(gh(f"repos/{REPO}/releases/tags/sepa-archivo"))
    activo = next(a for a in info["assets"] if a["name"] == nombre)
    data = gh("-H", "Accept: application/octet-stream", f"repos/{REPO}/releases/assets/{activo['id']}")
    (destino / nombre).write_bytes(data)
    print("release", nombre, len(data) // 1024, "KB")


def bajar_paneles(destino: Path, diarios_desde: str) -> None:
    arbol = json.loads(gh(f"repos/{REPO}/git/trees/datos-base?recursive=1"))["tree"]
    rutas = [t["path"] for t in arbol if t["type"] == "blob" and t["path"].startswith("panel/")]
    for ruta in rutas:
        if ruta.startswith("panel/diario/") and Path(ruta).stem < diarios_desde:
            continue
        out = destino / ruta
        if out.exists() and out.stat().st_size > 0:
            continue
        out.parent.mkdir(parents=True, exist_ok=True)
        for intento in range(3):
            try:
                out.write_bytes(gh("-H", "Accept: application/vnd.github.raw", f"repos/{REPO}/contents/{ruta}?ref=datos-base"))
                break
            except subprocess.CalledProcessError:
                if intento == 2:
                    raise
        print("panel", ruta, out.stat().st_size // 1024, "KB")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--destino", required=True)
    ap.add_argument("--diarios-desde", default="2026-10-25")
    a = ap.parse_args()
    d = Path(a.destino)
    d.mkdir(parents=True, exist_ok=True)
    bajar_indec(d)
    bajar_release(d)
    bajar_paneles(d, a.diarios_desde)


if __name__ == "__main__":
    main()
