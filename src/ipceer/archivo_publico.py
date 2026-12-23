"""Archivo público de SEPA, un archivo por día desde el 19/8/2024 (D-89).

El portal oficial publica solo los últimos siete días y el archivo propio del IPCEER empieza el
12/11/2026. El proyecto Preciazo (github.com/catdevnull) guarda desde agosto de 2024 el zip que
publica el portal cada día, reempaquetado en .tar.zst con los mismos csv adentro, y mantiene un índice
público con la fecha y la dirección de cada archivo.

Sirve para probar el método contra el INDEC en más de dos años; el índice publicado no lo usa.

Cada día queda en <archivo SEPA>/historico/sepa_AAAA-MM-DD.tar.zst, con su línea en manifiesto.csv
(fecha, tamaño, sha256 y dirección de origen). La bajada es reanudable: saltea los días que ya están,
sea en historico/ o como zip oficial. Se procesan con el mismo código que los zips
(`lectura.procesar_zip_diario` lee los dos formatos).
"""

from __future__ import annotations

import hashlib
import json
import logging
import shutil
import time
from datetime import datetime
from pathlib import Path

import requests

from .config import Config

log = logging.getLogger(__name__)

INDICE = "https://raw.githubusercontent.com/catdevnull/sepa-precios-metadata/main/index.json"
UA = {"User-Agent": "Mozilla/5.0 (IPCEER)"}
FIRMA_ZSTD = b"\x28\xb5\x2f\xfd"
FALLAS_SEGUIDAS = 5  # con tantas fallas seguidas no es un archivo roto: no hay red o cambió la fuente


def listar(timeout: int = 60) -> dict[str, list[str]]:
    """Fecha -> direcciones de sus copias, primero la última archivada. Sin las que el índice marca con
    problemas (archivo demasiado chico, día de la semana que no corresponde)."""
    r = requests.get(INDICE, timeout=timeout, headers=UA)
    r.raise_for_status()
    dias = {}
    for dia, copias in r.json().items():
        sirven = [c for c in copias if c.get("link") and not c.get("warnings")]
        if sirven:
            dias[dia] = [c["link"] for c in sorted(sirven, key=lambda c: c.get("firstSeenAt") or "", reverse=True)]
    return dict(sorted(dias.items()))


def carpeta(cfg: Config) -> Path:
    d = cfg.ruta("crudos") / "historico"
    d.mkdir(parents=True, exist_ok=True)
    return d


def ruta_dia(cfg: Config, dia: str) -> Path:
    return carpeta(cfg) / f"sepa_{dia}.tar.zst"


def faltantes(cfg: Config, dias) -> list[str]:
    """Días publicados que no están ni en historico/ ni como zip oficial, del más nuevo al más viejo."""
    oficiales = cfg.ruta("crudos")
    return sorted((d for d in dias if not ruta_dia(cfg, d).exists() and not (oficiales / f"sepa_{d}.zip").exists()),
                  reverse=True)


def _bajar_uno(url: str, destino: Path, timeout: int = 120) -> tuple[int, str]:
    """Baja a un archivo .parcial y recién lo renombra si llegó entero. Devuelve (bytes, sha256)."""
    tmp = destino.with_name(destino.name + ".parcial")
    h, n, inicio = hashlib.sha256(), 0, b""
    try:
        with requests.get(url, stream=True, timeout=timeout, headers=UA) as r:
            r.raise_for_status()
            esperado = int(r.headers.get("Content-Length") or 0)
            with open(tmp, "wb") as f:
                for bloque in r.iter_content(chunk_size=1 << 20):
                    inicio = inicio or bloque[:4]
                    f.write(bloque)
                    h.update(bloque)
                    n += len(bloque)
        if esperado and n != esperado:
            raise OSError(f"llegó incompleto ({n} de {esperado} bytes)")
        if inicio != FIRMA_ZSTD:
            raise OSError("no es un archivo zstd")
        tmp.replace(destino)
        return n, h.hexdigest()
    finally:
        tmp.unlink(missing_ok=True)


def _registrar(dir_h: Path, dia: str, archivo: Path, n: int, sha: str, url: str) -> None:
    manifiesto = dir_h / "manifiesto.csv"
    nuevo = not manifiesto.exists()
    with open(manifiesto, "a", encoding="utf-8") as f:
        if nuevo:
            f.write("fecha,archivo,bytes,sha256,url,descargado\n")
        f.write(f"{dia},{archivo.name},{n},{sha},{url},{datetime.now().isoformat(timespec='seconds')}\n")


def bajar(cfg: Config, minutos: float | None = None, libre_gb: float = 30, pausa: float = 1.0) -> dict:
    """Baja los días que faltan, de a uno, hasta terminar o hasta que se cumplan los minutos.

    Corta si quedarían menos de `libre_gb` GB libres en el disco. Deja historico/estado.json con lo que
    hay, lo que falta y por qué cortó.
    """
    t0 = time.monotonic()
    dias = listar()
    dir_h = carpeta(cfg)
    for resto in dir_h.glob("*.parcial"):
        resto.unlink(missing_ok=True)
    pendientes = faltantes(cfg, dias)
    log.info("Archivo público de SEPA: %d días publicados, faltan %d", len(dias), len(pendientes))
    nuevos, fallas, seguidas, motivo = 0, [], 0, "completo"
    for dia in pendientes:
        if minutos is not None and time.monotonic() - t0 > minutos * 60:
            motivo = "tiempo"
            break
        if shutil.disk_usage(dir_h).free < libre_gb * 1e9:
            motivo = f"disco: quedan menos de {libre_gb:g} GB libres"
            log.error("Archivo público de SEPA: se corta, %s", motivo)
            break
        destino, ok = ruta_dia(cfg, dia), False
        for url in dias[dia]:
            try:
                n, sha = _bajar_uno(url, destino)
            except (requests.RequestException, OSError) as e:
                log.warning("Archivo público de SEPA, %s: %s", dia, e)
                continue
            _registrar(dir_h, dia, destino, n, sha, url)
            ok = True
            break
        if ok:
            nuevos, seguidas = nuevos + 1, 0
            if nuevos % 10 == 0:
                log.info("Archivo público de SEPA: %d días nuevos (último %s)", nuevos, dia)
        else:
            fallas.append(dia)
            seguidas += 1
            if seguidas >= FALLAS_SEGUIDAS:
                motivo = f"{seguidas} fallas seguidas"
                log.error("Archivo público de SEPA: se corta, %s", motivo)
                break
        time.sleep(pausa)
    if motivo == "completo" and fallas:
        motivo = f"quedaron {len(fallas)} días con falla"
    archivos = list(dir_h.glob("sepa_*.tar.zst"))
    estado = {
        "actualizado": datetime.now().isoformat(timespec="seconds"),
        "dias_publicados": len(dias), "desde": min(dias), "hasta": max(dias),
        "en_historico": len(archivos), "faltan": len(faltantes(cfg, dias)),
        "bajados_ahora": nuevos, "fallas": fallas, "motivo": motivo,
        "gb": round(sum(a.stat().st_size for a in archivos) / 1e9, 2),
        "libre_gb": round(shutil.disk_usage(dir_h).free / 1e9, 1),
        "minutos": round((time.monotonic() - t0) / 60, 1),
    }
    (dir_h / "estado.json").write_text(json.dumps(estado, ensure_ascii=False, indent=1), encoding="utf-8")
    log.info("Archivo público de SEPA: %s", json.dumps(estado, ensure_ascii=False))
    return estado
