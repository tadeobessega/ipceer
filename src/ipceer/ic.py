"""Intervalo de confianza al 95% de la variación semanal de alimentos (D-79, experimental).

No entra al hilo ni a los gráficos: queda en `datos.json` (clave "ic") y en
`resultados/ic_semanal.csv` para evaluarlo.

Método: el semanal de alimentos usa Jevons encadenado semana a semana, sin estratificar ni filtro de
populares (D-37) y solo con SEPA (D-52), así que se puede replicar exacto a partir de los paneles.
La incertidumbre sale de qué comercios (cadenas) informan a SEPA: se remuestrean los comercios con
reposición dentro de cada región (bootstrap por conglomerados, B réplicas) y en cada réplica se
recalcula la clase (media de log-relativos, con el mismo mínimo de productos y el mismo reemplazo
por la clase nacional), la división en la región (Laspeyres con los ponderadores de la canasta) y el
nacional (regiones por su peso). El intervalo es la variación publicada más/menos 1,96 errores
estándar de las réplicas. Como referencia se da también el error estándar remuestreando productos
(conglomerado = código de barras), que suele ser menor porque supone comercios independientes.

Limitaciones: el ponderador de cada clase se toma sin el nivel previo de la clase (en semanas es
casi 1); con pocas cadenas por región el bootstrap por conglomerados es aproximado.
"""
from __future__ import annotations

import logging

import numpy as np
import polars as pl

from .config import REGIONES, Config, ponderadores_clase, ponderadores_region
from .indice import _cargar, _info, _min_dias, resolver_codigo
from .lectura import CLAVE

log = logging.getLogger(__name__)
DIVISION = "01"


def _pares(cfg: Config, r0, r1, mapa) -> pl.DataFrame:
    ic = cfg["indice"]
    lim = cfg["limpieza"]
    col = "precio_lista" if ic["precio"] == "lista" else "precio_efectivo"
    p0, p1 = _cargar(r0, col, mapa), _cargar(r1, col, mapa)
    m0 = _min_dias(_info(r0)[0], ic["min_dias_semana"])
    m1 = _min_dias(_info(r1)[0], ic["min_dias_semana"])
    return (
        p0.filter(pl.col("n_dias") >= m0).select(*CLAVE, pl.col("precio").alias("p0"))
        .join(p1.filter(pl.col("n_dias") >= m1).select(*CLAVE, "codigo", pl.col("precio").alias("p1")), on=CLAVE)
        .with_columns((pl.col("p1") / pl.col("p0")).alias("rel"))
        .filter(pl.col("rel").is_between(lim["relativo_min"], lim["relativo_max"]),
                pl.col("codigo").str.starts_with(DIVISION))
        .select("region", "codigo", "id_comercio", "id_producto", pl.col("rel").log().alias("lr"))
    )


def _replicas(pares: pl.DataFrame, cluster: str, pond: dict, w_region: dict, minp: int, B: int,
              rng: np.random.Generator) -> dict[str, np.ndarray]:
    """Variación (%) de la división en cada región y en el nacional, para la estimación puntual
    (columna 0) y B réplicas (columnas 1..B)."""
    g = pares.group_by("region", "codigo", cluster).agg(pl.col("lr").sum().alias("s"), pl.len().alias("n"))
    codigos = sorted(g["codigo"].unique().to_list())
    ci = {c: i for i, c in enumerate(codigos)}
    S_nac = np.zeros((len(codigos), B + 1)); N_nac = np.zeros((len(codigos), B + 1))
    por_region = {}
    for reg in REGIONES:
        d = g.filter(pl.col("region") == reg)
        if d.is_empty():
            continue
        cl = d[cluster].unique().to_list(); k = {c: i for i, c in enumerate(cl)}
        # multiplicidad de cada conglomerado en cada réplica (la 0 es la muestra original)
        mult = np.ones((len(cl), B + 1))
        mult[:, 1:] = rng.multinomial(len(cl), np.full(len(cl), 1 / len(cl)), size=B).T
        S = np.zeros((len(codigos), B + 1)); N = np.zeros((len(codigos), B + 1))
        cod_i = np.array([ci[c] for c in d["codigo"]]); cl_i = np.array([k[c] for c in d[cluster]])
        np.add.at(S, cod_i, d["s"].to_numpy()[:, None] * mult[cl_i])
        np.add.at(N, cod_i, d["n"].to_numpy()[:, None] * mult[cl_i])
        S_nac += S; N_nac += N
        por_region[reg] = (S, N)
    lr_nac = np.where(N_nac >= minp, S_nac / np.maximum(N_nac, 1), np.nan)
    out, rel_reg, w_reg = {}, {}, {}
    for reg, (S, N) in por_region.items():
        lr = np.where(N >= minp, S / np.maximum(N, 1), lr_nac)  # sin datos propios: la clase nacional
        w = np.array([pond.get((c, reg), 0.0) for c in codigos])[:, None] * np.ones_like(lr)
        ok = ~np.isnan(lr)
        rel = (np.where(ok, w * np.exp(np.nan_to_num(lr)), 0).sum(0)) / np.where(ok, w, 0).sum(0)
        out[reg] = (rel - 1) * 100
        rel_reg[reg] = rel; w_reg[reg] = w_region.get(reg, 0) * np.where(ok, w, 0).sum(0)
    if len(rel_reg) == len(REGIONES):
        W = sum(w_reg.values())
        out["Nacional"] = (sum(rel_reg[r] * w_reg[r] for r in rel_reg) / W - 1) * 100
    return out


def calcular(cfg: Config, semanas: int = 8, B: int = 400, semilla: int = 2026) -> pl.DataFrame:
    rutas = sorted(cfg.ruta("panel_semanal").glob("*.parquet"))[-(semanas + 1):]
    if len(rutas) < 2:
        return pl.DataFrame()
    pond_df = ponderadores_clase(cfg)
    codigos = set(pond_df["codigo"].unique().to_list())
    clases = set()
    for r in rutas:
        clases |= set(pl.read_parquet(r, columns=["clase"])["clase"].drop_nulls().unique().to_list())
    mapa = {c: resolver_codigo(c, codigos) for c in sorted(clases)}
    pond = {(c, r): float(p) for c, r, p in pond_df.select("codigo", "region", "ponderacion").iter_rows()}
    w_region = ponderadores_region(cfg)
    minp = cfg["indice"]["min_productos_clase"]
    pub = {}
    p_ind = cfg.ruta("resultados") / "indices_semanal.csv"
    if p_ind.exists():
        ind = pl.read_csv(p_ind, schema_overrides={"codigo": pl.Utf8}, infer_schema_length=0).filter(
            pl.col("codigo") == DIVISION)
        pub = {(p, r): float(v) for p, r, v in ind.select("periodo", "region", "var_pct").iter_rows() if v not in (None, "")}
    rng = np.random.default_rng(semilla)
    filas = []
    for r0, r1 in zip(rutas[:-1], rutas[1:]):
        try:
            pares = _pares(cfg, r0, r1, mapa)
        except Exception as e:
            log.warning("IC %s: %s", r1.stem, e)
            continue
        if pares.is_empty():
            continue
        cad = _replicas(pares, "id_comercio", pond, w_region, minp, B, rng)
        prod = _replicas(pares, "id_producto", pond, w_region, minp, B, rng)
        for reg in ["Nacional", *REGIONES]:
            if reg not in cad:
                continue
            x = cad[reg]; y = prod.get(reg)
            se = float(np.nanstd(x[1:], ddof=1)); se_p = float(np.nanstd(y[1:], ddof=1)) if y is not None else None
            v = pub.get((r1.stem, reg), float(x[0]))
            q = np.nanpercentile(x[1:], [2.5, 97.5])
            sub = pares if reg == "Nacional" else pares.filter(pl.col("region") == reg)
            filas.append({
                "semana": r1.stem, "region": reg, "codigo": DIVISION, "var_pct": round(v, 4),
                "var_replica": round(float(x[0]), 4),
                "ee_cadenas": round(se, 4), "ic95_inf": round(v - 1.96 * se, 4), "ic95_sup": round(v + 1.96 * se, 4),
                "pct2_5": round(float(q[0]), 4), "pct97_5": round(float(q[1]), 4),
                "ee_productos": round(se_p, 4) if se_p is not None else None,
                "n_comercios": sub["id_comercio"].n_unique(), "n_pares": sub.height,
            })
    df = pl.DataFrame(filas)
    if not df.is_empty():
        df.write_csv(cfg.ruta("resultados") / "ic_semanal.csv")
    return df
