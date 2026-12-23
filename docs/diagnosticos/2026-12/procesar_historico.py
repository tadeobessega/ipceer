"""Arma los paneles del IPCEER con el archivo público de SEPA (agosto de 2024 a hoy), con el código del repo (D-89, D-92).

Uso: python procesar_historico.py dias <proy>      baja cada día, lo procesa y borra el crudo (reanudable; empieza por miércoles y sábados)
     python procesar_historico.py periodos <proy>  consolida meses y semanas con los días que haya
<proy> es una carpeta de proyecto aparte, con la carpeta config del repo copiada, para no mezclar con los datos de la PC."""
import logging
import os
import sys
import time
from concurrent.futures import ProcessPoolExecutor, as_completed
from datetime import date
from pathlib import Path

os.environ.setdefault("POLARS_MAX_THREADS", "1")
sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "src"))
from ipceer import archivo_publico, lectura, panel  # noqa: E402
from ipceer.config import cargar_config  # noqa: E402

ORDEN = [2, 5, 0, 4, 1, 3, 6]  # con miércoles y sábados ya se puede calcular todo; el resto suma precisión


def un_dia(dia: str, urls: list[str], proy: Path) -> str:
    destino = proy / "data/panel/diario" / f"{dia}.parquet"
    if destino.exists():
        return f"{dia} ya estaba"
    logging.disable(logging.WARNING)
    lectura.actualizar_cadenas = lambda c, f: None  # no toca la lista de cadenas del repo
    cfg, t, error = cargar_config(proy), time.time(), "sin copias"
    propio = archivo_publico.ruta_dia(cfg, dia)  # en la PC ya puede estar bajado: se usa y no se borra
    if propio.exists():
        lectura.procesar_zip_diario(propio, date.fromisoformat(dia), cfg, geo=False)
        return f"{dia} ok {time.time() - t:.0f} s"
    crudo = proy / "crudo" / f"{dia}.tar.zst"
    crudo.parent.mkdir(parents=True, exist_ok=True)
    for url in urls:
        try:
            archivo_publico._bajar_uno(url, crudo)
            lectura.procesar_zip_diario(crudo, date.fromisoformat(dia), cfg, geo=False)
            return f"{dia} ok {time.time() - t:.0f} s"
        except Exception as e:  # un día que falla no corta el resto: queda en la salida y se reintenta al volver a correr
            error = f"{type(e).__name__}: {e}"
        finally:
            crudo.unlink(missing_ok=True)
    return f"{dia} ERROR {error}"


def main() -> None:
    que, proy = sys.argv[1], Path(sys.argv[2]).resolve()
    if que == "periodos":
        cfg = cargar_config(proy)
        for f in ("mensual", "semanal"):
            print(f, len(panel.actualizar_paneles(cfg, f)), "períodos consolidados", flush=True)
        return
    items = archivo_publico.listar()
    dias = sorted(items, key=lambda d: (ORDEN.index(date.fromisoformat(d).weekday()), d))
    with ProcessPoolExecutor(2) as ex:
        for f in as_completed([ex.submit(un_dia, d, items[d], proy) for d in dias]):
            print(f.result(), flush=True)


if __name__ == "__main__":
    main()
