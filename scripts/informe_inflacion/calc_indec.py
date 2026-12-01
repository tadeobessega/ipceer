"""Medidas de inflación del INDEC: serie, distribución por componente, dispersión regional y de precios.

Fuentes (se bajan con `bajar_datos.py`):
  serie_ipc_divisiones.csv  nivel general, divisiones, categorías (núcleo, estacional, regulados) y bienes/servicios
  serie_ipc_aperturas.csv   grupos y clases por región
  sh_ipc_precios_promedio.xls  precios promedio de ~60 productos (GBA) y de una selección por región
  ponderadores (de datos_github.json del tablero del IPCEER): pesos del INDEC por región y división
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import numpy as np
import pandas as pd

from .calc_tendencia import outliers_productos, tendencia_indec
from .comun import (REGIONES, etiqueta_mes, frecuentes, histograma, limpiar, moda_por_bins,
                    periodo_indec, resumen_dist)

MESES_NOMBRE = {"enero": 1, "febrero": 2, "marzo": 3, "abril": 4, "mayo": 5, "junio": 6, "julio": 7,
                "agosto": 8, "septiembre": 9, "setiembre": 9, "octubre": 10, "noviembre": 11, "diciembre": 12}


def _leer(path: Path) -> pd.DataFrame:
    df = pd.read_csv(path, sep=";", dtype=str, encoding="latin-1", keep_default_na=False)
    for c in ("Indice_IPC", "v_m_IPC", "v_i_a_IPC"):
        df[c] = pd.to_numeric(df[c].str.replace(",", "."), errors="coerce")
    df["mes"] = df["Periodo"].map(periodo_indec)
    return df


def _var_m(idx: pd.Series) -> pd.Series:
    return (idx / idx.shift(1) - 1) * 100


def _var_n(idx: pd.Series, n: int) -> pd.Series:
    return (idx / idx.shift(n) - 1) * 100


def pesos_efectivos(piv: pd.DataFrame, w_div: pd.DataFrame, w_reg: dict[str, float]) -> dict[str, pd.DataFrame]:
    """Pesos de cada división en el mes anterior (Laspeyres encadenado): w0 * I(t-1) / suma.

    Con ellos, la suma de peso*variación reproduce la variación del nivel general (error medio < 0,01 pp).
    Nacional se arma sumando las regiones con su peso efectivo.
    """
    out: dict[str, pd.DataFrame] = {}
    divs = [c for c in w_div.index]
    share_reg = {}
    for r in REGIONES:
        I = piv[r][divs]
        w0 = w_div[r] / w_div[r].sum()
        rel = I / I.iloc[0]
        wt = rel.shift(1) * w0
        out[r] = wt.div(wt.sum(axis=1), axis=0)
        gen = piv[r]["0"]
        share_reg[r] = w_reg[r] * (gen / gen.iloc[0]).shift(1)
    tot = pd.concat(share_reg, axis=1).sum(axis=1)
    nac = sum(out[r].mul(share_reg[r] / tot, axis=0) for r in REGIONES)
    out["Nacional"] = nac
    return out


def _tabla_mensual(var: pd.Series, ia: pd.Series | None = None) -> list[dict]:
    return [{"mes": m, "var": v, **({"ia": ia.get(m)} if ia is not None else {})} for m, v in var.items()]


def _ventanas(var: pd.Series) -> dict:
    """Estadísticas de la variación mensual en ventanas comparables."""
    meses = list(var.index)
    ult = meses[-1]
    def sel(a, b):
        return var.loc[a:b].dropna()
    pos = {m: i for i, m in enumerate(meses)}
    i = pos[ult]
    def ult_n(n, desplazo=0):
        fin = i - desplazo
        return var.iloc[fin - n + 1: fin + 1].dropna()
    vent = {
        "ult3": ult_n(3), "ult6": ult_n(6), "ult12": ult_n(12),
        "prev12": ult_n(12, 12),
        "ano2025": sel("2025-01", "2025-12"),
        "ano2026": sel("2026-01", ult),
        "ano2024": sel("2024-01", "2024-12"),
        "desde2017": sel("2017-01", ult),
    }
    res = {}
    for k, s in vent.items():
        d = resumen_dist(s.values)
        d["desde"], d["hasta"] = s.index[0], s.index[-1]
        d["moda"] = moda_por_bins(s.values, 0.5)
        d["acumulada"] = ((1 + s / 100).prod() - 1) * 100
        res[k] = d
    return res


def _por_mes_corte(df_var: pd.DataFrame, pesos: pd.DataFrame | None, general: pd.Series) -> list[dict]:
    """Para cada mes, dispersión entre componentes (filas=mes, columnas=componente)."""
    out = []
    for m, fila in df_var.iterrows():
        x = fila.dropna().values
        if len(x) < 4:
            continue
        w = pesos.loc[m, fila.dropna().index].values if pesos is not None and m in pesos.index else None
        d = resumen_dist(x, w)
        g = general.get(m)
        d["mes"] = m
        d["general"] = g
        d["pct_sobre_general"] = 100 * float((x > g).mean()) if g is not None else None
        d["pct_sobre_3"] = 100 * float((x >= 3).mean())
        d["pct_bajo_1"] = 100 * float((x < 1).mean())
        d["rpv"] = d.get("desvio_ponderado")  # variabilidad de precios relativos (desvío ponderado)
        out.append(d)
    return out


def _leer_precios_promedio(path: Path) -> dict[str, pd.DataFrame]:
    """Devuelve {'GBA': df(producto, unidad, meses...), 'Nacional': df(region, producto, unidad, meses...)}."""
    res = {}
    x = pd.ExcelFile(path)
    for hoja in x.sheet_names:
        raw = x.parse(hoja, header=None)
        hdr_anio, hdr_mes = raw.iloc[2], raw.iloc[3]
        col0 = 3 if hoja == "Nacional" else 2
        periodos: dict[int, str] = {}
        anio = None
        for c in range(col0, raw.shape[1]):
            a = hdr_anio.iloc[c]
            if isinstance(a, str) and re.search(r"\d{4}", a):
                anio = int(re.search(r"\d{4}", a).group())
            elif isinstance(a, (int, float)) and not pd.isna(a):
                anio = int(a)
            m = hdr_mes.iloc[c]
            if isinstance(m, str) and anio and m.strip().lower() in MESES_NOMBRE:
                periodos[c] = f"{anio}-{MESES_NOMBRE[m.strip().lower()]:02d}"
        filas = []
        reg_act = None
        for r in range(6, raw.shape[0]):
            nombre = raw.iloc[r, 1] if hoja == "Nacional" else raw.iloc[r, 0]
            if hoja == "Nacional" and isinstance(raw.iloc[r, 0], str) and raw.iloc[r, 0].strip():
                reg_act = raw.iloc[r, 0].strip()
            if not isinstance(nombre, str) or not nombre.strip() or nombre.startswith("///") or nombre.startswith("Nota"):
                continue
            if all(pd.isna(raw.iloc[r, c]) for c in periodos):
                continue
            fila = {"producto": nombre.strip(), "unidad": str(raw.iloc[r, 2 if hoja == "Nacional" else 1]).strip()}
            if hoja == "Nacional":
                fila["region"] = reg_act
            for c, p in periodos.items():
                v = raw.iloc[r, c]
                fila[p] = pd.to_numeric(v, errors="coerce") if not (isinstance(v, str) and v.strip().startswith("/")) else np.nan
            filas.append(fila)
        res[hoja] = pd.DataFrame(filas)
    return res


def _estadisticas_productos(df: pd.DataFrame, meses: list[str], banda: float = 0.5) -> dict:
    """Variación mensual de precios promedio por producto: distribución mes a mes."""
    P = df.set_index([c for c in ("region", "producto") if c in df.columns])[meses]
    V = (P / P.shift(1, axis=1) - 1) * 100
    V = V.iloc[:, 1:]
    out = {"meses": []}
    for m in V.columns:
        x = V[m].dropna().values
        if len(x) < 8:
            continue
        d = resumen_dist(x)
        d.update({"mes": m,
                  "pct_sube": 100 * float((x > banda).mean()), "pct_baja": 100 * float((x < -banda).mean()),
                  "pct_quieto": 100 * float((np.abs(x) <= banda).mean()),
                  "pct_sube_mas_5": 100 * float((x > 5).mean()), "pct_sube_mas_10": 100 * float((x > 10).mean()),
                  "media_suben": float(x[x > banda].mean()) if (x > banda).any() else None,
                  "media_bajan": float(x[x < -banda].mean()) if (x < -banda).any() else None})
        out["meses"].append(d)
    return out, V


def calcular(dir_datos: Path, json_tablero: Path) -> dict:
    dir_datos = Path(dir_datos)
    tab = json.loads(Path(json_tablero).read_text(encoding="utf-8"))
    dv = _leer(dir_datos / "serie_ipc_divisiones.csv")
    ap = _leer(dir_datos / "serie_ipc_aperturas.csv")
    ultimo = dv["mes"].max()
    nombres_div = {r["codigo"]: r["nombre"] for r in tab["ponderadores"]["division"]}
    w_div = pd.DataFrame(tab["ponderadores"]["division"]).set_index("codigo")[REGIONES]
    w_reg = {r["region"]: r["ponderacion"] for r in tab["ponderadores"]["region"]}

    res: dict = {"ultimo_mes": ultimo, "descarga": "serie_ipc_divisiones.csv / serie_ipc_aperturas.csv / sh_ipc_precios_promedio.xls"}

    # ---------- 1. Nivel general ----------
    base = dv[dv.Clasificador.str.startswith("Nivel")]
    piv = base.pivot_table(index="mes", columns=["Region", "Codigo"], values="Indice_IPC").sort_index()
    gen = piv["Nacional"]["0"]
    v_m, v_ia = _var_m(gen), _var_n(gen, 12)
    ser = pd.DataFrame({"indice": gen, "mensual": v_m, "interanual": v_ia,
                        "acum3": _var_n(gen, 3), "acum6": _var_n(gen, 6)})
    ser["anualizada3"] = ((1 + ser["acum3"] / 100) ** 4 - 1) * 100
    ser["anualizada6"] = ((1 + ser["acum6"] / 100) ** 2 - 1) * 100
    res["general"] = {"serie": [dict(mes=m, **{k: v for k, v in r.items()}) for m, r in ser.iterrows()]}
    res["general"]["ventanas"] = _ventanas(v_m)
    res["general"]["hist_24m"] = histograma(v_m.iloc[-24:].values, 0.25, 1.0, 4.0)
    res["general"]["hist_12m"] = histograma(v_m.iloc[-12:].values, 0.25, 1.0, 4.0)
    res["general"]["hist_hist"] = histograma(v_m.loc["2017-01":].values, 1.0, 0.0, 28.0)
    # percentil del último dato dentro de las ventanas
    ult = v_m.iloc[-1]
    res["general"]["percentil_ult"] = {
        "vs_12m": 100 * float((v_m.iloc[-12:] <= ult).mean()), "vs_36m": 100 * float((v_m.iloc[-36:] <= ult).mean()),
        "vs_2017": 100 * float((v_m.loc["2017-01":] <= ult).mean())}
    # los números más frecuentes del nivel general (redondeo a 0,1 pp) en 12 y 36 meses
    res["general"]["frecuentes_12m"] = frecuentes(v_m.iloc[-12:].round(1).values, 1)
    res["general"]["frecuentes_36m"] = frecuentes(v_m.iloc[-36:].round(1).values, 1)
    # rachas: cuántos meses seguidos bajo cierto umbral
    res["general"]["meses_bajo_3"] = int((v_m.iloc[::-1] < 3).cumprod().sum())
    res["general"]["meses_bajo_2_5"] = int((v_m.iloc[::-1] < 2.5).cumprod().sum())

    # ---------- 2. Corte por divisiones (Nacional) ----------
    pesos = pesos_efectivos(piv, w_div, w_reg)
    divs = list(w_div.index)
    var_div = pd.DataFrame({d: _var_m(piv["Nacional"][d]) for d in divs})
    pe_nac = pesos["Nacional"]
    est = (pe_nac * var_div).sum(axis=1, min_count=len(divs))
    err = (est - v_m).dropna()
    res["control_pesos"] = {"error_abs_medio_pp": float(err.abs().mean()), "error_abs_max_pp": float(err.abs().max()),
                            "nota": "Σ(peso efectivo × variación de la división) contra la variación oficial del nivel general (Nacional)."}
    res["divisiones"] = {
        "nombres": nombres_div,
        "por_mes": _por_mes_corte(var_div.loc["2017-02":], pe_nac, v_m),
    }
    # tabla del último mes con contribuciones y comparación
    ult_m = var_div.index[-1]
    prev12 = var_div.iloc[-13:-1]
    tabla = []
    for d in divs:
        s = var_div[d]
        w = float(pe_nac.loc[ult_m, d])
        z = (s.iloc[-1] - prev12[d].mean()) / prev12[d].std() if prev12[d].std() > 0 else None
        tabla.append({"codigo": d, "nombre": nombres_div[d], "var": s.iloc[-1], "var_prev": s.iloc[-2],
                      "ia": float(_var_n(piv["Nacional"][d], 12).iloc[-1]), "peso": 100 * w, "contribucion": w * s.iloc[-1],
                      "media12": prev12[d].mean(), "desvio12": prev12[d].std(), "z": z,
                      "min12": prev12[d].min(), "max12": prev12[d].max()})
    res["divisiones"]["ultimo"] = tabla
    res["divisiones"]["mapa"] = {"meses": list(var_div.index[-24:]), "codigos": divs,
                                 "valores": var_div.iloc[-24:].round(3).values.tolist()}
    # frecuencias de variaciones por división (12 y 24 meses)
    for n in (12, 24):
        x = var_div.iloc[-n:].values.flatten()
        res["divisiones"][f"frecuentes_{n}m_pp"] = frecuentes(x, 0)
        res["divisiones"][f"frecuentes_{n}m_dec"] = frecuentes(x, 1)
        res["divisiones"][f"moda_{n}m"] = moda_por_bins(x, 0.5)
        res["divisiones"][f"hist_{n}m"] = histograma(x, 0.5, -1.0, 8.0)
        res["divisiones"][f"resumen_{n}m"] = resumen_dist(x)
    res["divisiones"]["hist_ult"] = histograma(var_div.iloc[-1].values, 0.5, -1.0, 8.0)
    res["divisiones"]["hist_prev"] = histograma(var_div.iloc[-2].values, 0.5, -1.0, 8.0)
    # persistencia de la dispersión: correlación de ranking entre meses consecutivos (últimos 12)
    rc = []
    for a, b in zip(var_div.index[-13:-1], var_div.index[-12:]):
        rc.append({"mes": b, "spearman": float(var_div.loc[a].corr(var_div.loc[b], method="spearman"))})
    res["divisiones"]["persistencia_ranking"] = rc

    # ---------- 2b. Media podada, mediana y outliers (medidas de tendencia tipo Fed) ----------
    res["tendencia"] = tendencia_indec(piv, pe_nac, var_div, v_m, ap, tab, nombres_div)

    # ---------- 3. Regiones ----------
    reg_var = pd.DataFrame({r: _var_m(piv[r]["0"]) for r in REGIONES + ["Nacional"]})
    reg_ia = pd.DataFrame({r: _var_n(piv[r]["0"], 12) for r in REGIONES + ["Nacional"]})
    rows = []
    for m, fila in reg_var.loc["2017-02":].iterrows():
        x = fila[REGIONES]
        rows.append({"mes": m, "desvio": x.std(ddof=1), "rango": x.max() - x.min(), "max": x.max(), "min": x.min(),
                     "reg_max": x.idxmax(), "reg_min": x.idxmin(), "nacional": fila["Nacional"]})
    res["regiones"] = {"dispersion": rows,
                       "ultimos": [{"mes": m, **{r: reg_var.loc[m, r] for r in REGIONES + ["Nacional"]}} for m in reg_var.index[-24:]],
                       "ultimo_ia": {r: reg_ia[r].iloc[-1] for r in REGIONES + ["Nacional"]},
                       "acum12": {r: float(((1 + reg_var[r].iloc[-12:] / 100).prod() - 1) * 100) for r in REGIONES + ["Nacional"]}}
    # dispersión regional por división (último mes y promedio de 12 meses previos)
    dr = []
    for d in divs:
        vals = pd.DataFrame({r: _var_m(piv[r][d]) for r in REGIONES})
        sd = vals.std(axis=1, ddof=1)
        dr.append({"codigo": d, "nombre": nombres_div[d], "desvio_ult": sd.iloc[-1], "desvio_prom12": sd.iloc[-13:-1].mean(),
                   "max_ult": vals.iloc[-1].max(), "min_ult": vals.iloc[-1].min(),
                   "reg_max": vals.iloc[-1].idxmax(), "reg_min": vals.iloc[-1].idxmin()})
    res["regiones"]["por_division"] = dr

    # ---------- 4. Categorías y bienes/servicios ----------
    cat = dv[(dv.Region == "Nacional") & (dv.Clasificador.isin(["Categorias", "Bienes y servicios"]))]
    pc = cat.pivot_table(index="mes", columns="Codigo", values="Indice_IPC").sort_index()
    cats = {c: _var_m(pc[c]) for c in pc.columns}
    cats_ia = {c: _var_n(pc[c], 12) for c in pc.columns}
    res["categorias"] = {
        "serie": [{"mes": m, **{c: cats[c].get(m) for c in cats}, **{f"{c}_ia": cats_ia[c].get(m) for c in cats}} for m in pc.index[-24:]],
        "ventanas": {c: {"ult12": resumen_dist(cats[c].iloc[-12:].values), "prev12": resumen_dist(cats[c].iloc[-24:-12].values),
                         "acum12": float(((1 + cats[c].iloc[-12:] / 100).prod() - 1) * 100)} for c in cats},
    }
    # diferencia entre núcleo y nivel general, servicios menos bienes
    sbd = (cats["S"] - cats["B"]).dropna()
    res["categorias"]["servicios_menos_bienes"] = [{"mes": m, "dif": v} for m, v in sbd.iloc[-24:].items()]
    res["categorias"]["brecha_estac_regul"] = [{"mes": m, "estacional": cats["Estacional"].get(m), "regulados": cats["Regulados"].get(m),
                                               "nucleo": cats["Núcleo"].get(m)} for m in pc.index[-24:]]

    # ---------- 5. Aperturas (grupos y clases) por región ----------
    g = ap[ap.Clasificador.isin(["Grupos"])].copy()
    g["Codigo"] = g["Codigo"].str.strip()
    # unificar nombres de un mismo código
    nom = g.groupby("Codigo")["Descripcion_aperturas"].agg(lambda s: s.iloc[0]).to_dict()
    pg = g.pivot_table(index="mes", columns=["Region", "Codigo"], values="Indice_IPC").sort_index()
    var_g = pg.pct_change(fill_method=None) * 100
    filas = []
    for m in var_g.index[-26:]:
        x = var_g.loc[m].dropna()
        if len(x) < 20:
            continue
        d = resumen_dist(x.values)
        d.update({"mes": m, "pct_sobre_3": 100 * float((x >= 3).mean()), "pct_bajo_1": 100 * float((x < 1).mean()),
                  "pct_baja": 100 * float((x < 0).mean())})
        filas.append(d)
    res["aperturas"] = {"nombres": nom, "por_mes": filas,
                        "hist_ult": histograma(var_g.iloc[-1].dropna().values, 0.5, -2.0, 10.0),
                        "hist_prev": histograma(var_g.iloc[-2].dropna().values, 0.5, -2.0, 10.0),
                        "hist_12m": histograma(var_g.iloc[-12:].values.flatten()[~np.isnan(var_g.iloc[-12:].values.flatten())], 0.5, -2.0, 10.0),
                        "frecuentes_12m": frecuentes(var_g.iloc[-12:].values.flatten(), 0),
                        "frecuentes_ult": frecuentes(var_g.iloc[-1].dropna().values, 0)}
    # último mes: promedio de regiones por grupo (simple) y rango
    ult_g = var_g.iloc[-1].unstack(level=0)
    ult_g_prev = var_g.iloc[-2].unstack(level=0)
    tg = []
    for c in ult_g.index:
        s = ult_g.loc[c].dropna()
        sp = ult_g_prev.loc[c].dropna()
        tg.append({"codigo": c, "nombre": nom.get(c, c), "media": s.mean(), "min": s.min(), "max": s.max(),
                   "prev": sp.mean(), "n_reg": len(s)})
    res["aperturas"]["ultimo"] = sorted(tg, key=lambda r: -r["media"])

    # ---------- 6. Precios promedio de productos ----------
    pp = _leer_precios_promedio(dir_datos / "sh_ipc_precios_promedio.xls")
    meses_g = [c for c in pp["GBA"].columns if re.fullmatch(r"\d{4}-\d{2}", c)]
    est_g, V_g = _estadisticas_productos(pp["GBA"], meses_g)
    meses_n = [c for c in pp["Nacional"].columns if re.fullmatch(r"\d{4}-\d{2}", c)]
    est_n, V_n = _estadisticas_productos(pp["Nacional"], meses_n)
    res["productos"] = {"GBA": {"n_productos": len(pp["GBA"]), "por_mes": est_g["meses"][-36:]},
                        "Nacional": {"n_productos": len(pp["Nacional"]), "por_mes": est_n["meses"][-36:]}}
    res["productos"]["GBA"]["outliers"] = outliers_productos(V_g)[-36:]
    res["productos"]["Nacional"]["outliers"] = outliers_productos(V_n)[-36:]
    # distribuciones del último mes y los previos (GBA, 59 productos)
    last = V_g.columns[-1]
    res["productos"]["GBA"]["hist_ult"] = histograma(V_g[last].dropna().values, 1.0, -10.0, 15.0)
    res["productos"]["GBA"]["hist_prev"] = histograma(V_g[V_g.columns[-2]].dropna().values, 1.0, -10.0, 15.0)
    ult12 = V_g.iloc[:, -12:].values.flatten()
    res["productos"]["GBA"]["hist_12m"] = histograma(ult12[~np.isnan(ult12)], 1.0, -10.0, 15.0)
    res["productos"]["GBA"]["frecuentes_ult_pp"] = frecuentes(V_g[last].dropna().values, 0)
    res["productos"]["GBA"]["frecuentes_12m_pp"] = frecuentes(ult12, 0, 14)
    res["productos"]["GBA"]["frecuentes_ult_dec"] = frecuentes(V_g[last].dropna().values, 1)
    # tabla de productos del último mes (GBA)
    P = pp["GBA"].set_index("producto")
    tp = []
    for prod in V_g.index:
        s = V_g.loc[prod]
        if pd.isna(s.get(last)):
            continue
        ia = (P.loc[prod, meses_g[-1]] / P.loc[prod, meses_g[-13]] - 1) * 100 if not pd.isna(P.loc[prod, meses_g[-13]]) else None
        tp.append({"producto": prod, "unidad": P.loc[prod, "unidad"], "precio": P.loc[prod, meses_g[-1]], "var": s[last],
                   "var_prev": s.get(V_g.columns[-2]), "ia": ia})
    res["productos"]["GBA"]["tabla_ult"] = sorted(tp, key=lambda r: -r["var"])
    # variación interanual por producto (distribución a 12 meses)
    ia_all = [(P.loc[p, meses_g[-1]] / P.loc[p, meses_g[-13]] - 1) * 100 for p in P.index if not pd.isna(P.loc[p, meses_g[-13]]) and not pd.isna(P.loc[p, meses_g[-1]])]
    res["productos"]["GBA"]["interanual"] = {"resumen": resumen_dist(ia_all), "hist": histograma(ia_all, 5.0, -10.0, 90.0), "headline_ia": float(v_ia.iloc[-1])}
    # acumulado abr-2025 a oct-2026 (para comparar con el panel propio)
    a, b = "2025-04", meses_g[-1]
    cum = [(P.loc[p, b] / P.loc[p, a] - 1) * 100 for p in P.index if a in P.columns and not pd.isna(P.loc[p, a]) and not pd.isna(P.loc[p, b])]
    res["productos"]["GBA"]["acumulado_abr25_oct26"] = {"resumen": resumen_dist(cum), "hist": histograma(cum, 10.0, -20.0, 160.0)}
    res["productos"]["GBA"]["meses_cols"] = [meses_g[0], meses_g[-1]]

    # ---------- 7. Datos para cruzar con el IPCEER ----------
    res["clases_alimentos_ult"] = {}
    clases = ap[ap.Clasificador == "Clase"].copy()
    pcl = clases.pivot_table(index="mes", columns=["Region", "Codigo"], values="Indice_IPC").sort_index()
    var_cl = pcl.pct_change(fill_method=None) * 100
    cl_nom = clases.groupby("Codigo")["Descripcion_aperturas"].first().to_dict()
    res["clases"] = {"nombres": cl_nom,
                     "ultimo": {r: {c: var_cl[(r, c)].iloc[-1] for c in cl_nom if (r, c) in var_cl.columns} for r in REGIONES},
                     "serie_gba": [{"mes": m, **{c: var_cl[("GBA", c)].get(m) for c in cl_nom if ("GBA", c) in var_cl.columns}} for m in var_cl.index[-14:]]}
    # alimentos (división 01) y bienes (B) Nacional
    res["alimentos"] = {"serie": [{"mes": m, "var": v, "ia": ia} for m, v, ia in zip(var_div.index[-24:], var_div["01"].iloc[-24:], _var_n(piv["Nacional"]["01"], 12).iloc[-24:])]}
    return limpiar(res)


if __name__ == "__main__":
    import sys
    r = calcular(Path(sys.argv[1]), Path(sys.argv[2]))
    print(json.dumps(r, ensure_ascii=False)[:2000])
