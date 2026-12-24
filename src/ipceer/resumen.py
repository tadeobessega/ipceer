"""Indicadores derivados para el tablero: semanal mensualizada, promedio de 4 semanas,
mes en curso y proyección mensual. Arma el JSON que consume el sitio."""

from __future__ import annotations

import math
from datetime import date, datetime

import polars as pl

from .config import REGIONES, Config, ponderadores_region
from .indice import NACIONAL
from .panel import mes_de_semana, rango_semana

DIAS_MES = 365.25 / 12  # 30,44
# El índice publicado arranca en la última semana de octubre de 2026 (base: la semana 43). Los puntos
# sueltos anteriores (la copia de abril de 2025 de la Wayback Machine) no van a las series del tablero.
INICIO_SEMANA, INICIO_MES = "2026-W43", "2026-10"


def _inicio(cfg) -> tuple[str, str]:
    """Primer período publicado: config.yaml (indice.publicado_desde_semana / _mes). Sin esa clave
    (por ejemplo en los tests, con datos sintéticos de otras fechas) no se recorta nada."""
    ic = (cfg["indice"] if cfg is not None else {}) or {}
    return ic.get("publicado_desde_semana", ""), ic.get("publicado_desde_mes", "")


def mensualizar(var_pct: float | None, dias: float) -> float | None:
    """Lleva una variación de `dias` días a 30,44 días por interés compuesto."""
    if var_pct is None or (isinstance(var_pct, float) and math.isnan(var_pct)):
        return None
    return ((1 + var_pct / 100) ** (DIAS_MES / dias) - 1) * 100


def serie_semanal(sem: pl.DataFrame) -> list[dict]:
    """Por semana: variación, variación mensualizada y promedio móvil de 4 semanas."""
    sem = sem.sort("periodo")
    filas, rels = [], []
    for r in sem.iter_rows(named=True):
        v = r["var_pct"]
        rels.append(None if v is None else 1 + v / 100)
        ult4 = [x for x in rels[-4:] if x is not None]
        prom4 = (math.prod(ult4) ** (1 / len(ult4)) - 1) * 100 if len(ult4) == 4 else None
        ini, fin = rango_semana(r["periodo"])
        filas.append({
            "semana": r["periodo"], "desde": ini.isoformat(), "hasta": fin.isoformat(),
            "mes": mes_de_semana(r["periodo"]), "indice": r["indice"],
            "var": v, "var_mensualizada": mensualizar(v, 7),
            "prom4": prom4, "prom4_mensualizada": mensualizar(prom4, 7) if prom4 is not None else None,
            "parcial": r["parcial"], "n": r["n_productos"],
        })
    return filas


def saltos(df: pl.DataFrame, frecuencia: str) -> list[dict]:
    """Tramos entre períodos no consecutivos (ej. de la copia de la Wayback Machine a hoy):
    variación acumulada y su equivalente mensual."""
    out = []
    if "salto" not in df.columns:
        return out
    for r in df.filter(pl.col("salto")).sort("periodo").iter_rows(named=True):
        if r["var_salto_pct"] is None:
            continue
        if frecuencia == "semanal":
            d0, _ = rango_semana(r["periodo_anterior"])
            d1, _ = rango_semana(r["periodo"])
            meses = (d1 - d0).days / DIAS_MES
            desde, hasta = rango_semana(r["periodo_anterior"]), rango_semana(r["periodo"])
            desde, hasta = [desde[0].isoformat(), desde[1].isoformat()], [hasta[0].isoformat(), hasta[1].isoformat()]
        else:
            a0, m0 = map(int, r["periodo_anterior"].split("-"))
            a1, m1 = map(int, r["periodo"].split("-"))
            meses = (a1 - a0) * 12 + (m1 - m0)
            desde, hasta = r["periodo_anterior"], r["periodo"]
        out.append({"frecuencia": frecuencia, "desde": desde, "hasta": hasta, "var": r["var_salto_pct"],
                    "meses": meses, "var_mensual": ((1 + r["var_salto_pct"] / 100) ** (1 / meses) - 1) * 100})
    return out


def proyeccion_mes(semanal: list[dict], mes: str) -> dict | None:
    """Variación del mes `mes` con el índice semanal promedio del mes contra el del mes anterior.

    Las semanas que faltan del mes se completan de dos formas:
      - arrastre: el nivel de la última semana se mantiene (piso si los precios no bajan)
      - proyección: el nivel crece al ritmo del promedio de las últimas 4 semanas
    """
    por_mes: dict[str, list[dict]] = {}
    for s in semanal:
        por_mes.setdefault(s["mes"], []).append(s)
    anio, m = map(int, mes.split("-"))
    previo = f"{anio - 1}-12" if m == 1 else f"{anio}-{m - 1:02d}"
    if mes not in por_mes or previo not in por_mes:
        return None
    nivel_prev = sum(s["indice"] for s in por_mes[previo]) / len(por_mes[previo])
    obs = por_mes[mes]
    # semanas ISO cuyo jueves cae en el mes
    semanas_mes = 0
    d = date(anio, m, 1)
    while d.month == m:
        if d.isoweekday() == 4:
            semanas_mes += 1
        d = date.fromordinal(d.toordinal() + 1)
    faltan = max(0, semanas_mes - len(obs))
    ultimo = obs[-1]
    g = 1 + (ultimo["prom4"] or ultimo["var"] or 0) / 100
    niveles_obs = [s["indice"] for s in obs]
    arr = niveles_obs + [ultimo["indice"]] * faltan
    proy = niveles_obs + [ultimo["indice"] * g ** (k + 1) for k in range(faltan)]
    relevado = sum(niveles_obs) / len(niveles_obs) / nivel_prev * 100 - 100
    return {
        "mes": mes, "semanas_observadas": len(obs), "semanas_mes": semanas_mes,
        "relevado": relevado,
        "arrastre": sum(arr) / len(arr) / nivel_prev * 100 - 100,
        "proyeccion": sum(proy) / len(proy) / nivel_prev * 100 - 100,
        "ritmo_semanal": (g - 1) * 100,
    }


def _cobertura(cfg, ruta: str) -> dict:
    """Parte de los días de cada período con archivo SEPA (dias_con_datos / dias_periodo del panel)."""
    out = {}
    if cfg is None:
        return out
    try:
        import polars as pl
        for f in cfg.ruta(ruta).glob("*.parquet"):
            if f.stem[:2] != "20":
                continue
            r = pl.read_parquet(f, columns=["dias_con_datos", "dias_periodo"], n_rows=1).row(0)
            if r[1]:
                out[f.stem] = r[0] / r[1]
    except Exception:
        pass
    return out


def recortar_series(datos: dict, cfg=None) -> None:
    """Deja en las series del tablero solo el tramo publicado (desde INICIO_SEMANA / INICIO_MES), con
    base 100 en su primer período, y lo aplica también sobre un datos.json armado antes de este cambio."""
    INICIO_SEMANA, INICIO_MES = _inicio(cfg)
    if not INICIO_SEMANA and not INICIO_MES:
        return
    cob = {"semanal": _cobertura(cfg, "panel_semanal"), "mensual": _cobertura(cfg, "panel_mensual")}
    for cods in (datos.get("series") or {}).values():
        for d in cods.values():
            if d.get("semanal"):
                d["semanal"] = [x for x in d["semanal"] if x["semana"] >= INICIO_SEMANA]
                d["saltos"] = [x for x in d.get("saltos", []) if str(x.get("desde", [""])[0] if isinstance(x.get("desde"), list) else x.get("desde", "")) >= "2026-10"]
            if d.get("mensual"):
                d["mensual"] = [x for x in d["mensual"] if x["mes"] >= INICIO_MES]
            # D-81: un período con menos de la mitad de sus días relevados no sirve de base. Si está al
            # principio se saca (la serie arranca en el primero completo); si está en el medio, la
            # variación del período siguiente queda sin dato. Ej.: octubre de 2026 tiene 8 de 31 días,
            # y noviembre contra esos 8 días daba la mitad de lo que suman sus semanas.
            for k, clave in (("semanal", "semana"), ("mensual", "mes")):
                xs = d.get(k) or []
                c = cob[k]
                while len(xs) > 1 and c.get(xs[0][clave], 1) < 0.5:
                    xs = xs[1:]
                    xs[0] = {**xs[0], "var": None}
                for i in range(1, len(xs)):
                    if c.get(xs[i - 1][clave], 1) < 0.5 and xs[i].get("var") is not None:
                        xs[i] = {**xs[i], "var": None, "nota": f"{xs[i - 1][clave]} tiene menos de la mitad de sus días con datos"}
                if k in d:
                    d[k] = xs
            # base = 100 en el primer período publicado (semana 43 y octubre de 2026)
            for k in ("semanal", "mensual"):
                xs = d.get(k) or []
                if xs and xs[0].get("indice"):
                    b = xs[0]["indice"]
                    for x in xs:
                        if x.get("indice") is not None:
                            x["indice"] = round(x["indice"] / b * 100, 4)
                d["saltos_mensual"] = [x for x in d.get("saltos_mensual", []) if str(x.get("desde", "")) >= INICIO_MES]
    # el nivel general se muestra recién desde que el índice cubre todo lo que se releva (config:
    # indice.nivel_general_desde_semana / _mes); antes queda solo en vintages.csv y en la validación
    ic = (cfg["indice"] if cfg is not None else {}) or {}
    ng_s, ng_m = ic.get("nivel_general_desde_semana", ""), ic.get("nivel_general_desde_mes", "")
    for cods in (datos.get("series") or {}).values():
        for cod_ng in ("TOTAL", "NUC", "EST", "REG", "BIE", "SER"):  # D-84: las categorías siguen al nivel general
            d = cods.get(cod_ng)
            if not d:
                continue
            if ng_s:
                d["semanal"] = [x for x in d.get("semanal") or [] if x["semana"] >= ng_s]
            if ng_m:
                d["mensual"] = [x for x in d.get("mensual") or [] if x["mes"] >= ng_m]
                if (d.get("proyeccion") or {}).get("mes", "9999") < ng_m:
                    d["proyeccion"] = None
            for k in ("semanal", "mensual"):
                xs = d.get(k) or []
                if xs and xs[0].get("indice"):
                    b = xs[0]["indice"]
                    for x in xs:
                        if x.get("indice") is not None:
                            x["indice"] = round(x["indice"] / b * 100, 4)
    # los datos originales del nivel general (dot plot de consultoras) siguen la misma regla
    if ng_s:
        for cods in (datos.get("originales") or {}).values():
            if isinstance(cods.get("TOTAL"), dict):
                cods["TOTAL"] = {w: v for w, v in cods["TOTAL"].items() if w >= ng_s}


def _seguro(f, defecto=None):
    try:
        return f()
    except Exception as e:  # un extra que falla no frena el tablero
        import logging
        logging.getLogger(__name__).warning("Extra del tablero: %s", e)
        return defecto if defecto is not None else {}


def _limpio(x):
    if isinstance(x, float):
        return None if math.isnan(x) or math.isinf(x) else round(x, 4)
    if isinstance(x, dict):
        return {k: _limpio(v) for k, v in x.items()}
    if isinstance(x, list):
        return [_limpio(v) for v in x]
    return x


def armar_datos(cfg: Config, mensual: pl.DataFrame | None, semanal: pl.DataFrame | None,
                cobertura: pl.DataFrame | None, demo: bool = False, validacion: dict | None = None,
                indicadores: dict | None = None) -> dict:
    series = {}
    # El tablero principal muestra el tramo actual; los tramos anteriores (ej. 2016-2018) van a validación.
    if semanal is not None and "tramo" in semanal.columns:
        semanal = semanal.filter(pl.col("tramo") == semanal["tramo"].max())
    if mensual is not None and "tramo" in mensual.columns:
        mensual = mensual.filter(pl.col("tramo") == mensual["tramo"].max())
    ini_s, ini_m = _inicio(cfg)
    if semanal is not None and ini_s:
        semanal = semanal.filter(pl.col("periodo") >= ini_s)
    if mensual is not None and ini_m:
        mensual = mensual.filter(pl.col("periodo") >= ini_m)
    regiones = [NACIONAL, *REGIONES]
    if semanal is not None:
        for reg in regiones:
            for niv, cod in [("total", "TOTAL"), *[("division", c) for c in ("01", "02", "05", "09", "12")],
                             *[("categoria", c) for c in ("NUC", "EST", "REG", "BIE", "SER")]]:
                s = semanal.filter(pl.col("region") == reg, pl.col("nivel") == niv, pl.col("codigo") == cod)
                if s.height:
                    series.setdefault(reg, {})[cod] = {"semanal": serie_semanal(s), "saltos": saltos(s, "semanal")}
    if mensual is not None:
        for reg in regiones:
            for cod in list(series.get(reg, {})) or ["TOTAL"]:
                s = mensual.filter(pl.col("region") == reg, pl.col("codigo") == cod,
                                   pl.col("nivel") == ("total" if cod == "TOTAL" else "categoria" if cod in ("NUC", "EST", "REG", "BIE", "SER") else "division")).sort("periodo")
                if s.height:
                    series.setdefault(reg, {}).setdefault(cod, {})["saltos_mensual"] = saltos(s, "mensual")
                    series.setdefault(reg, {}).setdefault(cod, {})["mensual"] = [
                        {"mes": r["periodo"], "indice": r["indice"], "var": r["var_pct"],
                         "var_ia": r["var_interanual_pct"], "parcial": r["parcial"]}
                        for r in s.iter_rows(named=True)]
    for reg, cods in series.items():
        for cod, d in cods.items():
            if d.get("semanal"):
                d["proyeccion"] = proyeccion_mes(d["semanal"], d["semanal"][-1]["mes"])

    rubros = []
    if semanal is not None:
        cl = semanal.filter(pl.col("nivel") == "clase")
        mes_cl = mensual.filter(pl.col("nivel") == "clase") if mensual is not None else None
        for (reg, cod), g in cl.group_by(["region", "codigo"], maintain_order=True):
            ss = serie_semanal(g)
            ult = ss[-1]
            fila = {"region": reg, "codigo": cod, "nombre": g["nombre"][0], "semana": ult["semana"],
                    "var": ult["var"], "prom4_mensualizada": ult["prom4_mensualizada"], "n": ult["n"]}
            if mes_cl is not None:
                gm = mes_cl.filter(pl.col("region") == reg, pl.col("codigo") == cod).sort("periodo")
                if gm.height:
                    fila |= {"mes": gm["periodo"][-1], "var_mes": gm["var_pct"][-1],
                             "mes_parcial": gm["parcial"][-1]}
            rubros.append(fila)
        rubros.sort(key=lambda r: (r["region"], r["codigo"]))
    nombres = {}
    for df in (mensual, semanal):
        if df is not None:
            nombres.update(dict(df.select("codigo", "nombre").unique("codigo").iter_rows()))

    pond_div = pl.read_csv(cfg.dir_config / "ponderadores_division.csv", schema_overrides={"codigo": pl.Utf8})
    ruta_cl = cfg.dir_config / "ponderadores_clase.csv"
    pond_cl = pl.read_csv(ruta_cl, schema_overrides={"codigo": pl.Utf8}).to_dicts() if ruta_cl.exists() else []
    return _limpio({
        "generado": datetime.now().isoformat(timespec="minutes"),
        "demo": demo,
        "regiones": regiones,
        "nombres": nombres,
        "series": series,
        "rubros": rubros,
        "incidencias": _seguro(lambda: _inc_publicadas(incidencias(semanal, mensual), series)),
        "cobertura": cobertura.to_dicts() if cobertura is not None else [],
        "ponderadores": {
            "region": [{"region": k, "ponderacion": v} for k, v in ponderadores_region(cfg).items()],
            "division": pond_div.to_dicts(),
            "clase": pond_cl,
        },
        "validacion": validacion or {},
        "indicadores": indicadores or {},
        "parametros": {k: cfg["indice"][k] for k in cfg["indice"]} | {
            "factor_atipico_sucursal": cfg["limpieza"]["factor_atipico_sucursal"],
            "relativo_min": cfg["limpieza"]["relativo_min"], "relativo_max": cfg["limpieza"]["relativo_max"],
            "radio_gba_km": cfg["regiones"]["radio_gba_km"]},
    })


def incidencias(semanal: pl.DataFrame | None, mensual: pl.DataFrame | None, n_sem: int = 12, n_mes: int = 6) -> dict:
    """D-85 y D-87: factores que explican cada variación del nivel general ("TOTAL") y de alimentos ("01").
    Incidencia de cada clase (pp): el aporte que calcula el índice (D-96), con los pesos de la canasta
    actualizados por el nivel de precios, como en el Laspeyres encadenado. De ahí salen
    las aperturas: por división (o por clase en alimentos), por categoría del INDEC (núcleo, estacionales,
    regulados), por bienes y servicios, las clases que más empujaron para arriba y para abajo, y la
    difusión (qué parte de las clases subió). Lo que no explican las clases con precios propios va como
    "Rubros con dato mensual o modelo", así cada apertura suma la variación publicada."""
    from .categorias import bien_servicio, categoria
    NOM = {"NUC": "Núcleo", "EST": "Estacionales", "REG": "Regulados", "BIE": "Bienes", "SER": "Servicios"}
    out = {}
    for frec, df, n in (("semanal", semanal, n_sem), ("mensual", mensual, n_mes)):
        if df is None or not {"ponderacion", "indice", "var_pct", "nivel"} <= set(df.columns):
            continue
        # los NaN (clases sin precios en el período) cuentan como faltantes, no contaminan las sumas
        df = df.sort("periodo").with_columns([pl.col(c).cast(pl.Float64).fill_nan(None) for c in ("ponderacion", "indice", "var_pct")])
        if "nombre" not in df.columns:
            df = df.with_columns(pl.col("codigo").alias("nombre"))
        for reg in (NACIONAL, "GBA"):
            dr = df.filter(pl.col("region") == reg)
            nombres = {r["codigo"]: r["nombre"] for r in dr.select("codigo", "nombre").unique("codigo").iter_rows(named=True)}
            varde = {(r["periodo"], r["codigo"]): r["var_pct"] for r in dr.filter(pl.col("nivel") != "clase").select("periodo", "codigo", "var_pct").iter_rows(named=True)}
            for padre in ("TOTAL", "01"):
                filtro = pl.col("nivel") == "clase"
                if padre != "TOTAL":
                    filtro = filtro & pl.col("codigo").str.starts_with(padre + ".")
                exacto = "aporte" in dr.columns and dr["aporte"].is_not_null().any()
                if exacto:  # D-96: pesos del propio cálculo del índice (canasta x nivel de precios actualizado con el INDEC)
                    comp = (dr.filter(filtro, pl.col("aporte").is_not_null(), pl.col("peso") > 0)
                            .with_columns(pl.coalesce("var_pct", 100 * pl.col("aporte") / pl.col("peso")).alias("var_pct"),
                                          pl.col("peso").alias("_w")))
                else:       # sin aportes calculados (series viejas): peso de la canasta x nivel propio
                    comp = (dr.filter(filtro).with_columns(pl.col("indice").shift(1).over("codigo").alias("_prev"))
                            .filter(pl.col("var_pct").is_not_null(), pl.col("_prev").is_not_null())
                            .with_columns((pl.col("ponderacion") * pl.col("_prev")).alias("_w")).filter(pl.col("_w").is_not_null()))
                if not comp.height:
                    continue
                wt = pl.col("_w").sum().over("periodo")
                comp = comp.with_columns(((100 * pl.col("aporte") if exacto else pl.col("_w") * pl.col("var_pct")) / wt).alias("inc"),
                                         (pl.col("_w") / wt).alias("_p"))
                filas = []
                for per in comp["periodo"].unique().sort().to_list()[-n:]:
                    g = comp.filter(pl.col("periodo") == per)
                    cl = list(g.iter_rows(named=True))
                    tot = varde.get((per, padre))
                    if tot is None:
                        continue

                    def apertura(clave, nombre_de, var_de):
                        acc = {}
                        for r in cl:
                            k = clave(r["codigo"])
                            acc[k] = acc.get(k, 0.0) + r["inc"]
                        items = [{"codigo": k, "nombre": nombre_de(k), "inc": round(v, 4),
                                  "var": None if var_de(k) is None else round(var_de(k), 3)} for k, v in acc.items()]
                        items.sort(key=lambda x: -x["inc"])
                        res = tot - sum(x["inc"] for x in items)
                        if abs(res) >= 0.0005:
                            items.append({"codigo": "otros", "nombre": "Rubros con dato mensual o modelo", "inc": round(res, 4), "var": None, "otros": True})
                        return items

                    if padre == "TOTAL":
                        rubro = apertura(lambda c: c[:2], lambda k: nombres.get(k, k), lambda k: varde.get((per, k)))
                    else:
                        rubro = apertura(lambda c: c, lambda k: nombres.get(k, k), lambda k: next((r["var_pct"] for r in cl if r["codigo"] == k), None))
                    cat = apertura(categoria, lambda k: NOM[k], lambda k: varde.get((per, k)) if padre == "TOTAL" else None)
                    bys = apertura(bien_servicio, lambda k: NOM[k], lambda k: varde.get((per, k)) if padre == "TOTAL" else None)
                    orden = sorted(cl, key=lambda r: -r["inc"])
                    top = lambda rs: [{"codigo": r["codigo"], "nombre": nombres.get(r["codigo"], r["codigo"]),
                                       "division": nombres.get(r["codigo"][:2], ""), "inc": round(r["inc"], 4), "var": round(r["var_pct"], 3)} for rs_ in [rs] for r in rs_]
                    suben = [r for r in cl if r["var_pct"] > 0.005]
                    bajan = [r for r in cl if r["var_pct"] < -0.005]
                    filas.append({"periodo": per, "parcial": bool(g["parcial"].any()) if "parcial" in g.columns else False,
                                  "var": round(tot, 4), "items": rubro, "categorias": cat, "bys": bys,
                                  "suben": top([r for r in orden if r["inc"] > 0][:10]),
                                  "bajan": top([r for r in orden[::-1] if r["inc"] < 0][:10]),
                                  "difusion": {"clases": len(cl), "suben": len(suben), "bajan": len(bajan),
                                               "suben_peso": round(100 * sum(r["_p"] for r in suben), 1),
                                               "bajan_peso": round(100 * sum(r["_p"] for r in bajan), 1)}})
                out.setdefault(reg, {}).setdefault(padre, {})[frec] = filas
    return out


def _inc_publicadas(inc: dict, series: dict) -> dict:
    """Solo los períodos con variación publicada en la serie del agregado (D-81: no se explican
    variaciones contra una base incompleta) y con esa misma variación como total."""
    for reg, por in inc.items():
        for padre, frecs in por.items():
            for frec, filas in frecs.items():
                k = "semana" if frec == "semanal" else "mes"
                pub = {x[k]: x.get("var") for x in ((series.get(reg) or {}).get(padre) or {}).get(frec, []) if x.get("var") is not None}
                filas = [f for f in filas if f["periodo"] in pub]
                for f in filas:  # si la serie publicada difiere (recorte o rebase), la diferencia va al residuo
                    d = pub[f["periodo"]] - f["var"]
                    if abs(d) >= 0.0005:
                        f["var"] = round(pub[f["periodo"]], 4)
                        for ap in ("items", "categorias", "bys"):
                            o = next((x for x in f[ap] if x.get("otros")), None)
                            if o is None:
                                o = {"codigo": "otros", "nombre": "Rubros con dato mensual o modelo", "inc": 0.0, "var": None, "otros": True}
                                f[ap].append(o)
                            o["inc"] = round(o["inc"] + d, 4)
                frecs[frec] = filas
    return inc


def canasta_cobertura(cfg) -> list[dict]:
    """Cada clase (hoja) de la canasta del IPC con su peso nacional (ponderador de la clase en cada
    región por el peso de la región), si es bien o servicio y su estado en el ipceer según
    config/cobertura.yaml. Para el gráfico de torta de la Metodología."""
    import csv
    import yaml
    d = cfg.dir_config
    est = yaml.safe_load(open(d / "cobertura.yaml", encoding="utf-8"))
    filas = list(csv.DictReader(open(d / "ponderadores_clase.csv", encoding="utf-8")))
    wr = {r["region"]: float(r["ponderacion"]) for r in csv.DictReader(open(d / "ponderadores_region.csv", encoding="utf-8"))}
    cods = [r["codigo"] for r in filas]
    hojas = [r for r in filas if not any(o != r["codigo"] and o.startswith(r["codigo"] + ".") for o in cods)]

    def busca(c, lista):
        return max((len(p) for p in lista if c == p or c.startswith(p + ".")), default=0)

    out = []
    for r in hojas:
        c = r["codigo"]
        peso = sum(w * float(r.get(g) or 0) for g, w in wr.items())
        ls = {k: busca(c, est.get(k) or []) for k in ("incluido", "relevado", "estimado")}
        estado = max(ls, key=ls.get) if max(ls.values()) else "sin_relevar"
        out.append({"codigo": c, "nombre": r["nombre"], "peso": round(peso, 3),
                    "tipo": "servicio" if busca(c, est.get("servicios") or []) else "bien", "estado": estado})
    return out


def registrar_vintages(cfg, datos: dict) -> int:
    """Guarda cada valor publicado la primera vez que aparece y cada vez que cambia
    (resultados/vintages.csv): región, rubro, frecuencia, período, variación, si era parcial y la
    fecha del cálculo. Así queda el registro de lo que se estimó originalmente aunque después el
    INDEC publique otro mes y los pesos se actualicen (D-11). También la proyección del mes."""
    import csv
    ruta = cfg.ruta("resultados") / "vintages.csv"
    campos = ["calculado", "region", "codigo", "frecuencia", "periodo", "var", "parcial"]
    ultimo = {}
    if ruta.exists():
        for r in csv.DictReader(open(ruta, encoding="utf-8")):
            ultimo[(r["region"], r["codigo"], r["frecuencia"], r["periodo"])] = (r["var"], r["parcial"])
    cuando = datos.get("generado") or ""
    nuevas = []
    for reg, cods in (datos.get("series") or {}).items():
        for cod, s in cods.items():
            filas = [("semanal", x.get("semana"), x.get("var"), x.get("parcial")) for x in s.get("semanal") or []]
            filas += [("mensual", x.get("mes"), x.get("var"), x.get("parcial")) for x in s.get("mensual") or []]
            p = s.get("proyeccion") or {}
            if p.get("mes"):
                filas += [("proyeccion", p["mes"], p.get("proyeccion"), True), ("relevado", p["mes"], p.get("relevado"), True)]
            for frec, per, v, parc in filas:
                if per is None or v is None:
                    continue
                val = (f"{float(v):.4f}", str(bool(parc)))
                k = (reg, cod, frec, per)
                if ultimo.get(k) != val:
                    nuevas.append([cuando, reg, cod, frec, per, *val])
                    ultimo[k] = val
    if nuevas:
        nuevo = not ruta.exists()
        with open(ruta, "a", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            if nuevo:
                w.writerow(campos)
            w.writerows(nuevas)
    return len(nuevas)


def originales(cfg, codigos=("TOTAL", "01")) -> dict:
    """Dato semanal original de cada índice: el primero registrado con la semana completa
    (config/vintages_semilla.csv para lo publicado antes de que existiera el registro, y después
    resultados/vintages.csv). Es lo que se conocía cuando publicaban las consultoras."""
    import csv
    filas = []
    for ruta in (cfg.raiz / "config" / "vintages_semilla.csv", cfg.ruta("resultados") / "vintages.csv"):
        if ruta.exists():
            filas += list(csv.DictReader(open(ruta, encoding="utf-8")))
    out: dict = {}
    for r in filas:
        if r.get("frecuencia") != "semanal" or r.get("codigo") not in codigos or r.get("parcial") == "True":
            continue
        d = out.setdefault(r["region"], {}).setdefault(r["codigo"], {})
        if r["periodo"] not in d:
            try:
                d[r["periodo"]] = round(float(r["var"]), 4)
            except (TypeError, ValueError):
                pass
    return out
