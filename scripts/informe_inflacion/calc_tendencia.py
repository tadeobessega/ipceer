"""Media podada, mediana y proporción de outliers sobre la inflación del INDEC y del IPCEER.

Idea de la Fed (Dallas, para el PCE) y del Cleveland Fed (para el IPC): en vez de excluir rubros fijos (alimentos
y energía), cada mes se ordenan los componentes por su variación, se descartan los más bajos y los más altos
(por peso en el gasto) y se promedian los del medio. Acá se aplica a las 12 divisiones del IPC, a los grupos por
región y a las clases del IPCEER, con los mismos recortes que usan Dallas (24% abajo y 31% arriba), Cleveland
(8% y 8%) y la variante "extendida" de Boston (19% y 23%).
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from .comun import (ESQUEMAS, REGIONES, medidas_tendencia, outliers_tukey)

# grupos del IPC que no se superponen entre sí (cubren ~87% del gasto)
GRUPOS = ["01.1", "01.2", "02.1", "02.2", "03.1", "03.2", "04.1", "04.3", "04.5", "05.6", "06.1", "07.1", "07.2", "07.3",
          "08.3", "09.1", "09.4", "09.5", "11.1", "12.1"]


def peso_nacional_clase(tab: dict) -> dict[str, float]:
    """Peso nacional de cada clase (o grupo): promedio de los pesos regionales ponderado por el peso de la región."""
    wr = {r["region"]: r["ponderacion"] for r in tab["ponderadores"]["region"]}
    out = {}
    for r in tab["ponderadores"]["clase"]:
        out[r["codigo"]] = sum(wr[k] * (r.get(k) or 0) for k in REGIONES)
    return out


def _acum12(serie: pd.Series) -> pd.Series:
    return ((1 + serie / 100).rolling(12).apply(np.prod, raw=True) - 1) * 100


def tendencia_indec(piv: pd.DataFrame, pe_nac: pd.DataFrame, var_div: pd.DataFrame, v_m: pd.Series, ap: pd.DataFrame,
                    tab: dict, nombres_div: dict[str, str]) -> dict:
    out: dict = {"esquemas": {k: {"inferior": a * 100, "superior": b * 100} for k, (a, b) in ESQUEMAS.items()}}

    # ---- A. 12 divisiones (nacional): cobertura total del gasto ---------------------------------------
    filas = []
    for m in var_div.index[1:]:
        x, w = var_div.loc[m].values, pe_nac.loc[m].values
        if np.isnan(x).any() or np.isnan(w).any():
            continue
        t = medidas_tendencia(x, w)
        o = outliers_tukey(x, w)
        marcadas = [var_div.columns[i] for i in range(len(x)) if x[i] > o["lim_sup"] or x[i] < o["lim_inf"]]
        filas.append({"mes": m, "general": float(v_m.get(m)), **t, "out_codigos": ",".join(marcadas),
                      "out_pct_n": o["pct_n"], "out_pct_peso": o["pct_peso"], "out_alto": o["pct_peso_alto"], "out_bajo": o["pct_peso_bajo"],
                      "out_efecto_pp": o["efecto_pp"], "out_lim_sup": o["lim_sup"], "out_lim_inf": o["lim_inf"], "out_n_alto": o["n_alto"], "out_n_bajo": o["n_bajo"]})
    df = pd.DataFrame(filas).set_index("mes")
    out["divisiones"] = {"serie": df.reset_index().to_dict("records")}
    # acumulado de 12 meses de cada medida (tasa interanual construida con las variaciones mensuales)
    ia = pd.DataFrame({c: _acum12(df[c]) for c in ("general", "media", "mediana", "p8_8", "p24_31", "p19_23")})
    out["divisiones"]["interanual"] = ia.dropna().reset_index().to_dict("records")
    # brecha: nivel general menos la media podada (Dallas), últimos 12 y 12 previos
    brecha = (df["general"] - df["p24_31"])
    out["divisiones"]["brecha"] = {"ult12": float(brecha.iloc[-12:].mean()), "prev12": float(brecha.iloc[-24:-12].mean()),
                                   "desde2017": float(brecha.loc["2017-02":].mean()), "pct_meses_general_mayor": 100 * float((brecha.iloc[-24:] > 0).mean())}
    # qué se recorta en el último mes
    m = var_div.index[-1]
    x, w = var_div.loc[m].values, pe_nac.loc[m].values
    o = np.argsort(x)
    c = np.cumsum(w[o]) - w[o]
    comp = []
    for i, j in enumerate(o):
        d = var_div.columns[j]
        ini, fin = c[i], c[i] + w[j]
        fila = {"codigo": d, "nombre": nombres_div[d], "var": float(x[j]), "peso": 100 * float(w[j]), "desde": 100 * float(ini), "hasta": 100 * float(fin)}
        for k, (a, b) in ESQUEMAS.items():
            kept = max(0.0, min(fin, 1 - b) - max(ini, a)) / w[j]
            fila[k] = float(kept)
        comp.append(fila)
    out["divisiones"]["ultimo_recorte"] = comp
    out["divisiones"]["ultimo_mes"] = m

    # ---- B. Grupos por región (110 componentes con peso, ~87% del gasto) -------------------------------
    g = ap[ap.Clasificador == "Grupos"].copy()
    g["Codigo"] = g["Codigo"].str.strip()
    pg = g.pivot_table(index="mes", columns=["Region", "Codigo"], values="Indice_IPC").sort_index()
    var_g = pg.pct_change(fill_method=None) * 100
    wc = pd.DataFrame(tab["ponderadores"]["clase"]).set_index("codigo")
    wreg = {r["region"]: r["ponderacion"] for r in tab["ponderadores"]["region"]}
    gen = {r: piv[r]["0"] for r in REGIONES}
    filas = []
    for m in var_g.index[1:]:
        prev = var_g.index[var_g.index.get_loc(m) - 1]
        xs, ws, ids = [], [], []
        for r in REGIONES:
            cols = [c for c in GRUPOS if (r, c) in var_g.columns and not np.isnan(var_g.loc[m, (r, c)]) and not np.isnan(pg.loc[prev, (r, c)])]
            if not cols:
                continue
            w0 = np.array([float(wc.loc[c, r]) if c in wc.index and pd.notna(wc.loc[c, r]) else 0.0 for c in cols])
            drift = np.array([pg.loc[prev, (r, c)] / 100.0 for c in cols])
            wr = w0 * drift
            if wr.sum() == 0:
                continue
            reg_w = wreg[r] * gen[r].loc[prev] / gen[r].iloc[0]
            ws.extend(list(reg_w * wr / wr.sum()))   # peso de la región por el peso del grupo dentro de la región
            xs.extend([var_g.loc[m, (r, c)] for c in cols])
            ids.extend([(r, c) for c in cols])
        if len(xs) < 40:
            continue
        xs, ws = np.array(xs), np.array(ws)
        t = medidas_tendencia(xs, ws)
        o = outliers_tukey(xs, ws)
        filas.append({"mes": m, "general": float(v_m.get(m)), "n": len(xs), **t,
                      "out_pct_n": o["pct_n"], "out_pct_peso": o["pct_peso"], "out_alto": o["pct_peso_alto"], "out_bajo": o["pct_peso_bajo"],
                      "out_efecto_pp": o["efecto_pp"], "out_lim_sup": o["lim_sup"], "out_lim_inf": o["lim_inf"]})
    dg = pd.DataFrame(filas).set_index("mes")
    out["grupos"] = {"serie": dg.reset_index().to_dict("records"),
                     "nota": "Grupos de las 6 regiones con los pesos de la canasta, actualizados por precios; cubren ~87% del gasto y la media se renormaliza.",
                     "brecha": {"ult12": float((dg["general"] - dg["p24_31"]).iloc[-12:].mean()), "prev12": float((dg["general"] - dg["p24_31"]).iloc[-24:-12].mean())}}
    return out


def outliers_productos(V: pd.DataFrame) -> list[dict]:
    """Por mes, outliers entre los productos de precios promedio del INDEC (valores fuera de Tukey 1,5 IQR)."""
    out = []
    for m in V.columns:
        x = V[m].dropna().values
        if len(x) < 8:
            continue
        o = outliers_tukey(x)
        t = medidas_tendencia(x, np.ones(len(x)))
        out.append({"mes": m, "n": len(x), **{k: o[k] for k in ("pct_n", "lim_inf", "lim_sup", "n_alto", "n_bajo", "media", "media_sin", "efecto_pp")},
                    "mediana": t["mediana"], "p8_8": t["p8_8"], "p24_31": t["p24_31"], "p19_23": t["p19_23"]})
    return out
