"""Variantes del cálculo del IPCEER sobre el SEPA histórico, para compararlas con el INDEC (D-92). No cambia el índice publicado.

Uso: python variantes.py <proy> <mensual|semanal> <salida.parquet> ["nombre 1|nombre 2"]"""
import gc
import logging
import os
import sys
import time
import types
from pathlib import Path

os.environ.setdefault("POLARS_MAX_THREADS", "2")
sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "src"))
import polars as pl  # noqa: E402

from ipceer import indice, variedades as V  # noqa: E402
from ipceer.config import cargar_config  # noqa: E402

logging.basicConfig(level=logging.ERROR)
FRESCAS = ["papa", "hortalizas_frescas", "fruta_fresca", "carne_vacuna", "pollo", "cerdo"]
KILO = pl.col("unidad").str.to_lowercase().str.starts_with("k")
INTERNO = (pl.col("id_producto").str.strip_chars_start("0").str.len_chars() < 8) | pl.col("id_producto").str.contains(r"^0*2\d{12}$")
_original = V.con_variedad


def frescos_por_kilo(df, dc):
    """En las variedades frescas quedan solo los artículos por kilo con código interno de la cadena."""
    d = _original(df, dc)
    return d.with_columns(pl.when(pl.col("variedad").is_in(FRESCAS) & ~(INTERNO & KILO)).then(pl.lit("otros")).otherwise(pl.col("variedad")).alias("variedad"))


def modulo_exento() -> types.ModuleType:
    """El mismo cálculo, sin pedirles a los artículos por kilo con código interno que estén en tres cadenas (el código es propio de cada una)."""
    fuente = Path(indice.__file__).read_text(encoding="utf-8")
    a = 'act = act.filter(pl.col("id_comercio").n_unique().over("id_producto", "region") >= populares)'
    assert fuente.count(a) == 1, "cambió indice.py: revisar esta variante"
    nuevo = fuente.replace(a, 'act = act.filter((pl.col("id_comercio").n_unique().over("id_producto", "region") >= populares) | (((pl.col("id_producto").str.strip_chars_start("0").str.len_chars()<8)|pl.col("id_producto").str.contains(r"^0*2\\d{12}$"))&pl.col("unidad").str.to_lowercase().str.starts_with("k")))')
    m = types.ModuleType("ipceer.indice_exento")
    m.__package__, m.__file__ = "ipceer", indice.__file__
    sys.modules["ipceer.indice_exento"] = m
    exec(compile(nuevo, "indice_exento", "exec"), m.__dict__)
    return m


def main() -> None:
    cfg, frec, salida = cargar_config(Path(sys.argv[1]).resolve()), sys.argv[2], sys.argv[3]
    ex = modulo_exento()
    sem = dict(estratificar=False, populares=0, directo=False)  # semanal publicado (D-37)
    est = dict(estratificar=True, populares=0, directo=False)
    men = dict(estratificar=True, populares=3, directo=True)  # mensual publicado (D-15)
    enc = dict(estratificar=True, populares=3, directo=False)
    casos = [("publicado semanal", indice, False, sem), ("publicado mensual", indice, False, men),
             ("semanal por sucursales", indice, False, dict(sem, peso="sucursales")), ("mensual por sucursales", indice, False, dict(men, peso="sucursales")),
             ("estratificado", indice, False, est), ("estratificado por sucursales", indice, False, dict(est, peso="sucursales")),
             ("estratificado, frescos por kilo", indice, True, est), ("estratificado, frescos por kilo, por sucursales", indice, True, dict(est, peso="sucursales")),
             ("mensual, frescos por kilo", ex, True, men), ("mensual, frescos por kilo, por sucursales", ex, True, dict(men, peso="sucursales")),
             ("mensual encadenado", indice, False, enc), ("mensual encadenado, frescos por kilo", ex, True, enc),
             ("mensual encadenado, frescos por kilo, por sucursales", ex, True, dict(enc, peso="sucursales")),
             ("semanal con promos", indice, False, dict(sem, precio="efectivo")), ("mensual con promos", indice, False, dict(men, precio="efectivo"))]
    if len(sys.argv) > 4:
        casos = [c for c in casos if c[0] in sys.argv[4].split("|")]
    t, partes = time.time(), []
    for nombre, mod, kilo, kw in casos:
        V.con_variedad = frescos_por_kilo if kilo else _original
        try:
            r = mod.calcular(cfg, frec, **kw)["indices"]
        finally:
            V.con_variedad = _original
        cols = [c for c in ("periodo", "region", "nivel", "codigo", "var_pct", "n_productos", "salto", "tramo") if c in r.columns]
        partes.append(r.select(pl.lit(nombre).alias("metodo"), *cols))
        del r
        gc.collect()
        print(nombre, round(time.time() - t), "s", flush=True)
    pl.concat(partes, how="diagonal_relaxed").write_parquet(salida)


if __name__ == "__main__":
    main()
