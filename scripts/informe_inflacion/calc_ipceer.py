"""Medidas de inflación del IPCEER a nivel producto-comercio (paneles de SEPA) y publicadas en el tablero.

Los paneles diarios traen un precio por (comercio, bandera, producto, región, día). Semanas y meses se
arman como en el pipeline (`src/ipceer/panel.py`): media geométrica de los precios diarios del período.
La variación de un par es log(precio_t / precio_{t-1}) y solo entran pares presentes en ambos períodos.

Importante: el "mes" de octubre del panel tiene solo 8 días de datos (24 a 31/10), así que la
comparación mensual de noviembre es contra esa base corta (ver D-81 en METODOLOGIA.md).
"""

from __future__ import annotations

import datetime as dt
import json
from pathlib import Path

import numpy as np
import polars as pl

from .calc_tendencia import peso_nacional_clase
from .comun import (ESQUEMAS, REGIONES, frecuentes, histograma, limpiar, medidas_tendencia, moda_por_bins, outliers_tukey, resumen_dist)

CLAVE = ["id_comercio", "id_bandera", "id_producto", "region"]
UMBRAL_QUIETO = 0.0005  # |Δlog| < 0,05 %: precio sin cambio (descarta ruido de redondeo de la media geométrica)


def semana_iso(d: dt.date) -> str:
    y, w, _ = d.isocalendar()
    return f"{y}-W{w:02d}"


# ---------------------------------------------------------------------------------------------
# Paneles
# ---------------------------------------------------------------------------------------------
def cadena_mapa(path: Path) -> dict[tuple[str, str], str]:
    import csv
    out = {}
    with open(path, encoding="utf-8") as f:
        for r in csv.DictReader(f):
            out[(r["id_comercio"], r["id_bandera"])] = r["cadena"]
    return out


# ---------------------------------------------------------------------------------------------
# Distribución de variaciones entre dos períodos
# ---------------------------------------------------------------------------------------------
def pares_variacion(a: pl.DataFrame, b: pl.DataFrame, clases: pl.DataFrame | None = None) -> pl.DataFrame:
    """Pares presentes en ambos períodos: dlog = lp_b - lp_a. a y b tienen CLAVE + lp."""
    j = a.select(CLAVE + [pl.col("lp").alias("lp0")]).join(b.select(CLAVE + [pl.col("lp").alias("lp1")]), on=CLAVE, how="inner")
    j = j.with_columns((pl.col("lp1") - pl.col("lp0")).alias("dlog"))
    if clases is not None:
        j = j.join(clases, on=CLAVE, how="left").with_columns(pl.col("clase").fill_null("sin_clasificar"))
    return j


def resumen_pares(j: pl.DataFrame, filtro_relativo: tuple[float, float] = (0.33, 3.0)) -> tuple[dict, np.ndarray]:
    """Mide la distribución de cambios de precio entre dos períodos (en %)."""
    d = j["dlog"].to_numpy()
    lo, hi = np.log(filtro_relativo[0]), np.log(filtro_relativo[1])
    bruto = len(d)
    d = d[(d >= lo) & (d <= hi)]
    pct = (np.exp(d) - 1) * 100
    out = {"pares": bruto, "pares_validos": len(d), "descartados_pct": 100 * (1 - len(d) / max(bruto, 1))}
    quieto = np.abs(d) < UMBRAL_QUIETO
    sube, baja = d >= UMBRAL_QUIETO, d <= -UMBRAL_QUIETO
    out.update({"pct_igual": 100 * quieto.mean(), "pct_sube": 100 * sube.mean(), "pct_baja": 100 * baja.mean(),
                "var_jevons": (np.exp(d.mean()) - 1) * 100,
                "media_suben": float(pct[sube].mean()) if sube.any() else None,
                "mediana_suben": float(np.median(pct[sube])) if sube.any() else None,
                "media_bajan": float(pct[baja].mean()) if baja.any() else None,
                "mediana_bajan": float(np.median(pct[baja])) if baja.any() else None,
                "pct_sube_mas_5": 100 * (pct >= 5).mean(), "pct_sube_mas_10": 100 * (pct >= 10).mean(),
                "pct_baja_mas_5": 100 * (pct <= -5).mean()})
    out["dist"] = resumen_dist(pct)
    out["dist_cambian"] = resumen_dist(pct[~quieto])
    out["moda_cambian"] = moda_por_bins(pct[~quieto], 1.0)
    return out, pct


def hist_pct(pct: np.ndarray, con_ceros: bool = True) -> dict:
    return histograma(pct, 1.0, -20.0, 30.0)


def frecuentes_valores(pct: np.ndarray, tope: int = 20) -> list[dict]:
    """Valores de variación (en puntos enteros y en medios puntos) más frecuentes, con y sin 0 %."""
    quieto = np.abs(pct) < 0.05
    cambian = pct[~quieto]
    return {"cero": 100 * quieto.mean(),
            "enteros": frecuentes(cambian, 0, tope), "medios": frecuentes(np.round(cambian * 2) / 2, 1, tope),
            "enteros_todos": frecuentes(pct, 0, tope)}


# ---------------------------------------------------------------------------------------------
def outliers_pares(pct: np.ndarray) -> dict:
    """Outliers entre los cambios de precio de los pares (en %): cuántos son y cuánto pesan en el promedio.

    Con dos tercios de los precios sin cambio, los límites de Tukey se calculan sobre los que cambian.
    El peso en el promedio se mide sobre el logaritmo del cambio (la media del panel es geométrica).
    """
    pct = np.asarray(pct, dtype=float)
    d = np.log1p(pct / 100)
    n = len(d)
    cambia = np.abs(pct) >= 0.05
    out: dict = {"n": int(n), "n_cambian": int(cambia.sum()), "media_log_pp": float(d.mean() * 100)}
    t = outliers_tukey(pct[cambia])
    alto = cambia & (pct > t["lim_sup"])
    bajo = cambia & (pct < t["lim_inf"])
    out["tukey"] = {"lim_inf": t["lim_inf"], "lim_sup": t["lim_sup"], "pct_de_todos": 100 * float((alto | bajo).sum() / n),
                    "pct_de_los_que_cambian": 100 * float((alto | bajo).sum() / max(cambia.sum(), 1)),
                    "pct_alto": 100 * float(alto.sum() / n), "pct_bajo": 100 * float(bajo.sum() / n),
                    "aporte_alto_pp": float(d[alto].sum() / n * 100), "aporte_bajo_pp": float(d[bajo].sum() / n * 100),
                    "media_sin_pct": float((np.exp(d[~(alto | bajo)].mean()) - 1) * 100)}
    out["umbrales"] = []
    for u in (10, 20, 50):
        a, b = pct >= u, pct <= -u * 100 / (100 + u)  # baja equivalente (relativo inverso)
        out["umbrales"].append({"umbral": u, "pct_alto": 100 * float(a.mean()), "pct_bajo": 100 * float(b.mean()),
                                "aporte_alto_pp": float(d[a].sum() / n * 100), "aporte_bajo_pp": float(d[b].sum() / n * 100)})
    # recortes simétricos sobre todos los precios (escalera) y con los esquemas de la Fed
    out["recortes"] = []
    ds = np.sort(d)
    for a in (0.0, 0.005, 0.01, 0.025, 0.05, 0.10):
        lo, hi = int(a * n), n - int(a * n)
        out["recortes"].append({"recorte": a * 100, "media_pct": float((np.exp(ds[lo:hi].mean()) - 1) * 100)})
    out["fed"] = {k: float((np.exp(medidas_tendencia(d, np.ones(n))[k]) - 1) * 100) for k in ESQUEMAS}
    return out


def clases_medidas(df: pl.DataFrame, pesos: dict[str, float], minimo: int = 500) -> dict:
    """Variación Jevons por clase y medidas de tendencia entre clases, con los pesos del INDEC."""
    g = (df.filter(pl.col("clase") != "sin_clasificar").group_by("clase")
           .agg(pl.len().alias("n"), pl.col("dlog").mean().alias("lm")).filter(pl.col("n") >= minimo))
    comp = [{"clase": r["clase"], "n": r["n"], "var": (np.exp(r["lm"]) - 1) * 100, "peso": pesos.get(r["clase"], 0.0)} for r in g.to_dicts()]
    comp = [c for c in comp if c["peso"] > 0]
    if len(comp) < 5:
        return {}
    x, w = np.array([c["var"] for c in comp]), np.array([c["peso"] for c in comp])
    o = outliers_tukey(x, w)
    return {"componentes": sorted(comp, key=lambda c: c["var"]), "medidas": medidas_tendencia(x, w),
            "outliers": {k: o[k] for k in ("lim_inf", "lim_sup", "n_alto", "n_bajo", "pct_n", "pct_peso", "efecto_pp")},
            "n_clases": len(comp), "peso_total_pct": float(w.sum()) * 1.0}


def cargar_clases(dir_panel: Path) -> pl.DataFrame:
    """Clase COICOP por par, tomada del panel mensual de octubre y los semanales (la última vale)."""
    fr = []
    for a in sorted((dir_panel / "mensual").glob("*.parquet")) + sorted((dir_panel / "semanal").glob("*.parquet")):
        fr.append(pl.read_parquet(a, columns=CLAVE + ["clase"]))
    return pl.concat(fr).unique(CLAVE, keep="last")


def ponderadores_clase(tab: dict) -> dict[str, dict[str, float]]:
    out = {}
    for r in tab["ponderadores"]["clase"]:
        out[r["codigo"]] = {k: r[k] for k in REGIONES if k in r and r[k] is not None}
    return out


def leer_dia(path: Path) -> pl.DataFrame:
    """Un diario: clave del par y logaritmo de los precios de lista y efectivo."""
    return (pl.read_parquet(path, columns=CLAVE + ["precio_lista", "precio_efectivo"])
              .with_columns(pl.col("precio_lista").log().alias("lp"), pl.col("precio_efectivo").log().alias("lpe"))
              .select(CLAVE + ["lp", "lpe"]))


def _acumular(acc: pl.DataFrame | None, dia: pl.DataFrame) -> pl.DataFrame:
    """Suma corrida de logaritmos y días por par (para la media geométrica del período)."""
    d = dia.select(CLAVE + [pl.col("lp").alias("s"), pl.col("lpe").alias("se"), pl.lit(1, dtype=pl.UInt32).alias("n")])
    if acc is not None:
        d = pl.concat([acc, d])
    return d.group_by(CLAVE).agg(pl.col("s").sum(), pl.col("se").sum(), pl.col("n").sum())


def _media(acc: pl.DataFrame, efectivo: bool = False) -> pl.DataFrame:
    return acc.select(CLAVE + [((pl.col("se") if efectivo else pl.col("s")) / pl.col("n")).alias("lp")])


def calcular(dir_panel: Path, json_tablero: Path, dir_datos: Path | None = None) -> dict:
    dir_panel = Path(dir_panel)
    tab = json.loads(Path(json_tablero).read_text(encoding="utf-8"))
    cad = pl.DataFrame([{"id_comercio": k[0], "id_bandera": k[1], "cadena": v} for k, v in cadena_mapa(dir_panel / "cadenas.csv").items()])
    clases = cargar_clases(dir_panel)
    res: dict = {}

    # ---- Recorrido día por día --------------------------------------------------------------------
    archivos = sorted((dir_panel / "diario").glob("*.parquet"))
    fechas = [dt.date.fromisoformat(a.stem) for a in archivos]
    semanas: dict[str, pl.DataFrame] = {}
    nov: pl.DataFrame | None = None
    prev = None
    filas_dia, pares_dia = [], []
    primero_nov = ultimo_nov = None
    for f, a in zip(fechas, archivos):
        d = leer_dia(a)
        pares_dia.append(d.height)
        if prev is not None and (f - prev[0]).days == 1:
            jd = pares_variacion(prev[1], d.select(CLAVE + ["lp"]))
            dd = jd["dlog"].to_numpy()
            dd = dd[(dd > np.log(0.33)) & (dd < np.log(3))]
            filas_dia.append({"fecha": f.isoformat(), "pares": len(dd), "pct_cambia": 100 * float((np.abs(dd) >= UMBRAL_QUIETO).mean()),
                              "pct_sube": 100 * float((dd >= UMBRAL_QUIETO).mean()), "pct_baja": 100 * float((dd <= -UMBRAL_QUIETO).mean()),
                              "var_jevons": (np.exp(dd.mean()) - 1) * 100})
        prev = (f, d.select(CLAVE + ["lp"]))
        s = semana_iso(f)
        semanas[s] = _acumular(semanas.get(s), d)
        if f.strftime("%Y-%m") == "2026-11":
            nov = _acumular(nov, d)
            if primero_nov is None:
                primero_nov = d.select(CLAVE + ["lp"])
            ultimo_nov = (f, d.select(CLAVE + ["lp"]))
        del d
    res["cobertura_diaria"] = {"dias": [f.isoformat() for f in fechas], "pares_por_dia": pares_dia}
    res["diario"] = filas_dia
    dias_sem: dict[str, list[dt.date]] = {}
    for f in fechas:
        dias_sem.setdefault(semana_iso(f), []).append(f)
    res["semanas_diario"] = [{"semana": s, "dias": len(v), "desde": min(v).isoformat(), "hasta": max(v).isoformat()} for s, v in sorted(dias_sem.items())]

    oct_raw = pl.read_parquet(dir_panel / "mensual" / "2026-10.parquet", columns=CLAVE + ["precio_lista", "precio_efectivo", "dias_con_datos"])
    res["base_octubre_dias"] = int(oct_raw["dias_con_datos"][0])
    res["noviembre_dias"] = int(sum(1 for f in fechas if f.strftime("%Y-%m") == "2026-11"))
    oct_m = oct_raw.select(CLAVE + [pl.col("precio_lista").log().alias("lp")])
    oct_e = oct_raw.select(CLAVE + [pl.col("precio_efectivo").log().alias("lp")])
    nov_l, nov_e = _media(nov), _media(nov, True)

    # ---- C. Semana a semana --------------------------------------------------------------------------
    paneles: dict[str, pl.DataFrame] = {}
    for a in sorted((dir_panel / "semanal").glob("2026-W*.parquet")):
        p = pl.read_parquet(a, columns=CLAVE + ["precio_lista"])
        paneles[a.stem] = p.select(CLAVE + [pl.col("precio_lista").log().alias("lp")])
    for r in res["semanas_diario"]:  # semanas completas del diario que no tienen panel semanal
        if r["dias"] >= 7 and r["semana"] not in paneles:
            paneles[r["semana"]] = _media(semanas[r["semana"]])
    orden = sorted(paneles)
    filas, hist_sem = [], {}
    for a, b in zip(orden[:-1], orden[1:]):
        jw = pares_variacion(paneles[a], paneles[b], clases)
        rw, pw = resumen_pares(jw)
        ow = outliers_pares(pw)
        cw = clases_medidas(jw.filter((pl.col("dlog") >= np.log(0.33)) & (pl.col("dlog") <= np.log(3.0))), peso_nacional_clase(tab), 300)
        filas.append({"outliers": ow, "clases": {k: v for k, v in cw.items() if k != "componentes"}, "desde": a, "hasta": b, **{k: rw[k] for k in ("pares_validos", "pct_igual", "pct_sube", "pct_baja", "var_jevons", "media_suben", "media_bajan", "mediana_suben", "mediana_bajan", "pct_sube_mas_5", "pct_baja_mas_5")},
                      "mediana": rw["dist"]["mediana"], "desvio": rw["dist"]["desvio"], "iqr": rw["dist"]["iqr"], "p5": rw["dist"]["p5"], "p95": rw["dist"]["p95"],
                      "desvio_cambian": rw["dist_cambian"].get("desvio"), "dist_cambian_iqr": rw["dist_cambian"].get("iqr"), "asimetria_cambian": rw["dist_cambian"].get("asimetria"),
                      "curtosis_cambian": rw["dist_cambian"].get("curtosis_exceso")})
        hist_sem[b] = histograma(pw[np.abs(pw) >= 0.05], 1.0, -15.0, 20.0)
    res["semanales"] = {"serie": filas, "hist_cambian": hist_sem, "semanas": orden}
    # la última semana (parcial, 2 días) contra la anterior
    ult_sem = res["semanas_diario"][-1]
    if ult_sem["dias"] < 7 and ult_sem["semana"] not in paneles:
        jw = pares_variacion(paneles[orden[-1]], _media(semanas[ult_sem["semana"]]))
        rw, _pw = resumen_pares(jw)
        res["semana_parcial"] = {"semana": ult_sem["semana"], "dias": ult_sem["dias"], "desde": orden[-1],
                                 **{k: rw[k] for k in ("pares_validos", "pct_igual", "pct_sube", "pct_baja", "var_jevons")}}

    # ---- A. Variación en horizonte mensual: tres definiciones ------------------------------------------
    def bloque(j: pl.DataFrame, detalle: bool = True, rango_rel=(0.33, 3.0)) -> dict:
        """Resumen de la distribución de cambios de precio, con cortes por región, cadena y clase."""
        rr, pp = resumen_pares(j, rango_rel)
        rr["hist"] = hist_pct(pp)
        rr["hist_cambian"] = histograma(pp[np.abs(pp) >= 0.05], 1.0, -20.0, 30.0)
        rr["frecuentes"] = frecuentes_valores(pp)
        rr["outliers"] = outliers_pares(pp)
        rr["clases_medidas"] = clases_medidas(j.filter((pl.col("dlog") >= np.log(rango_rel[0])) & (pl.col("dlog") <= np.log(rango_rel[1]))), pesos_n) if "clase" in j.columns else {}
        if detalle:
            jj = j.filter((pl.col("dlog") >= np.log(rango_rel[0])) & (pl.col("dlog") <= np.log(rango_rel[1]))).join(cad, on=["id_comercio", "id_bandera"], how="left")
            jj = jj.with_columns(pl.col("cadena").fill_null("?"), pl.col("clase").str.slice(0, 2).alias("division"))

            def por(col, minimo=500):
                g = (jj.group_by(col).agg(pl.len().alias("n"), pl.col("dlog").mean().alias("lm"), pl.col("dlog").std().alias("sd"),
                                          (pl.col("dlog").abs() < UMBRAL_QUIETO).mean().alias("igual"),
                                          (pl.col("dlog") >= UMBRAL_QUIETO).mean().alias("sube"),
                                          (pl.col("dlog") <= -UMBRAL_QUIETO).mean().alias("baja"),
                                          pl.col("dlog").median().alias("med"))
                       .filter(pl.col("n") >= minimo).sort("n", descending=True))
                return [{col: r[col], "n": r["n"], "var_jevons": (np.exp(r["lm"]) - 1) * 100, "mediana": (np.exp(r["med"]) - 1) * 100,
                         "desvio": r["sd"] * 100, "pct_igual": 100 * r["igual"], "pct_sube": 100 * r["sube"], "pct_baja": 100 * r["baja"]} for r in g.to_dicts()]
            rr["por_region"] = por("region")
            rr["por_cadena"] = por("cadena", 2000)
            rr["por_clase"] = por("clase", 1500)
            # Jevons por clase de alimentos ponderado con los pesos del INDEC (control contra lo publicado)
            ali = [r for r in rr["por_clase"] if r["clase"].startswith("01.") and r["clase"] in pc]
            if ali:
                w = np.array([np.mean(list(pc[r["clase"]].values())) for r in ali])
                v = np.array([r["var_jevons"] for r in ali])
                rr["alimentos_ponderado_indec"] = float((w * v).sum() / w.sum())
                rr["alimentos_clases"] = len(ali)
        return rr

    pc = ponderadores_clase(tab)
    pesos_n = peso_nacional_clase(tab)
    res["nombres_clases"] = {k: tab["nombres"].get(k, k) for k in tab["nombres"]}
    # (1) semana 44 -> semana 48: 28 días entre promedios semanales (medida principal)
    res["horizonte_mes_semanas"] = bloque(pares_variacion(paneles["2026-W44"], paneles["2026-W48"], clases))
    res["horizonte_mes_semanas"]["desde"], res["horizonte_mes_semanas"]["hasta"] = "2026-W44", "2026-W48"
    # (2) 1/11 -> 30/11, punto a punto (29 días)
    # (3) promedio de noviembre contra los 8 días de octubre (horizonte efectivo ~18 días)
    res["nov_vs_oct8"] = bloque(pares_variacion(oct_m, nov_l, clases), detalle=False)
    # robustez: precio efectivo en (3)
    re_, _ = resumen_pares(pares_variacion(oct_e, nov_e))
    res["nov_vs_oct8_efectivo"] = {k: re_[k] for k in ("pares_validos", "pct_igual", "pct_sube", "pct_baja", "var_jevons", "media_suben", "media_bajan")}
    # robustez con precio efectivo en (2), que se calcula desde los diarios de esas dos fechas
    p1e = leer_dia(archivos[fechas.index(dt.date(2026, 11, 1))]).select(CLAVE + [pl.col("lpe").alias("lp")])
    p30e = leer_dia(archivos[fechas.index(ultimo_nov[0])]).select(CLAVE + [pl.col("lpe").alias("lp")])
    re2, _ = resumen_pares(pares_variacion(p1e, p30e))
    res["intramensual_efectivo"] = {k: re2[k] for k in ("pares_validos", "pct_igual", "pct_sube", "pct_baja", "var_jevons", "media_suben", "media_bajan")}

    # ---- E. Dentro del mes: primer día vs último día de noviembre ------------------------------------
    re_ = bloque(pares_variacion(primero_nov, ultimo_nov[1], clases), detalle=False)
    re_["dias"] = (ultimo_nov[0] - dt.date(2026, 11, 1)).days
    res["intramensual_1_a_30"] = re_

    # ---- F. Otros períodos: semana 17 -> 18 de 2025 ---------------------------------------------------
    def _w(p):
        return pl.read_parquet(p, columns=CLAVE + ["precio_lista"]).select(CLAVE + [pl.col("precio_lista").log().alias("lp")])
    j25 = pares_variacion(_w(dir_panel / "semanal" / "2025-W17.parquet"), _w(dir_panel / "semanal" / "2025-W18.parquet"))
    r25, p25 = resumen_pares(j25)
    r25["hist"] = histograma(p25[np.abs(p25) >= 0.05], 1.0, -15.0, 20.0)
    res["semana_2025_w17_w18"] = r25

    # ---- G. Acumulado abril 2025 -> octubre 2026 -------------------------------------------------------
    a25 = pl.read_parquet(dir_panel / "mensual" / "2025-04.parquet", columns=CLAVE + ["precio_lista", "clase"])
    j18 = pares_variacion(a25.select(CLAVE + [pl.col("precio_lista").log().alias("lp")]), oct_m, a25.select(CLAVE + ["clase"]).unique(CLAVE))
    r18, p18 = resumen_pares(j18, (0.1, 10.0))
    r18["hist"] = histograma(p18, 10.0, -50.0, 250.0)
    r18["frecuentes"] = frecuentes(np.round(p18 / 5) * 5, 0, 15)
    res["acumulado_abr25_oct26"] = r18

    # ---- H. Lo publicado por el IPCEER ---------------------------------------------------------------
    res["publicado"] = publicado(tab)
    return limpiar(res)


def publicado(tab: dict) -> dict:
    out = {"generado": tab["generado"]}
    # semanales (TOTAL y 01) por región
    sem = {}
    for reg, series in tab["series"].items():
        for cod in ("TOTAL", "01"):
            if cod in series:
                sem[f"{reg}|{cod}"] = [{k: r.get(k) for k in ("semana", "desde", "hasta", "var", "var_mensualizada", "prom4", "prom4_mensualizada", "parcial", "n")} for r in series[cod]["semanal"]]
    out["semanales"] = sem
    out["alimentos_web"] = tab["alimentos_web"]
    out["proyeccion_dic"] = {f"{reg}|{cod}": s["proyeccion"] for reg, series in tab["series"].items() for cod, s in series.items()}
    out["rubros_nov"] = [r for r in tab["rubros"] if r.get("mes") == "2026-11"]
    pn = peso_nacional_clase(tab)
    cl = [(r["codigo"], r["nombre"], r["var_mes"], pn.get(r["codigo"], 0.0)) for r in tab["rubros"] if r["region"] == "Nacional" and r.get("var_mes") is not None and pn.get(r["codigo"], 0.0) > 0]
    if cl:
        x, w = np.array([c[2] for c in cl]), np.array([c[3] for c in cl])
        o = outliers_tukey(x, w)
        out["clases_nov"] = {"n": len(cl), "peso_pct": float(w.sum()), "medidas": medidas_tendencia(x, w),
                             "outliers": {k: o[k] for k in ("lim_inf", "lim_sup", "n_alto", "n_bajo", "pct_n", "pct_peso", "efecto_pp")},
                             "componentes": sorted([{"codigo": c[0], "nombre": c[1], "var": c[2], "peso": c[3]} for c in cl], key=lambda c: c["var"])}
    out["rotacion"] = tab["indicadores"]["rotacion"]
    out["dispersion_cadenas"] = tab["indicadores"]["dispersion"]
    out["inflacion_cadenas"] = tab["indicadores"]["inflacion_cadenas"]
    out["ic"] = tab["ic"]
    out["consultoras_error"] = tab["errores_consultoras"]
    out["historico_backtest"] = tab["carrera_historico"]["base"] if "base" in tab["carrera_historico"] else None
    out["carrera_variantes"] = [{"id": v["id"], "nombre": v["nombre"], "cobertura_pct": v["cobertura_pct"], "meses": v["meses"],
                                 "hist_general": v.get("historico_vs_general"), "hist_replica": v.get("historico_vs_replica")} for v in tab["carrera"]["variantes"]]
    # acumulado abr-25 a oct-26: propio vs INDEC por clase y región
    pares = tab["validacion"]["pares"]
    acum = []
    for p in pares:
        if p["tramo"] == 1 and p["nivel"] in ("clase", "total", "grupo", "division") and len(p["serie"]) >= 2:
            s = p["serie"][-1]
            if s.get("propio") and s.get("indec"):
                acum.append({"codigo": p["codigo"], "codigo_indec": p["codigo_indec"], "nivel": p["nivel"], "region": p["region"], "nombre": p["nombre"],
                             "propio": s["propio"] - 100, "indec": s["indec"] - 100, "desde": p["desde"], "hasta": p["hasta"]})
    out["acumulado_vs_indec"] = acum
    out["backtest_pares"] = [{"codigo": p["codigo"], "region": p["region"], "nivel": p["nivel"], "nombre": p["nombre"],
                              "serie": [{k: s[k] for k in ("mes", "var_propio", "var_indec")} for s in p["serie"] if s.get("var_propio") is not None]}
                             for p in pares if p["tramo"] == 0 and p["codigo"] in ("TOTAL", "01") and p["region"] == "Nacional"]
    out["ponderadores_clase"] = tab["ponderadores"]["clase"]
    out["nombres"] = tab["nombres"]
    out["parametros"] = {k: tab["parametros"][k] for k in ("precio", "relativo_min", "relativo_max", "min_dias_mes", "min_dias_semana", "min_productos_clase", "populares")}
    return out
