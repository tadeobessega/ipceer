"""Registros cargados a mano con fuente: precios regulados (por norma) y mediciones de terceros
(consultoras, universidades). Nada se completa: cada valor rige solo en las fechas que dice su
fila y lo que no está cargado queda sin dato."""

from __future__ import annotations

import logging
import math
from datetime import date, timedelta

import polars as pl

from .config import REGIONES, Config, ponderadores_clase, ponderadores_region
from .indice import NACIONAL

log = logging.getLogger(__name__)


def tarifas(cfg: Config, solo_conceptos_manuales: bool = False) -> pl.DataFrame:
    """Tarifas cargadas a mano (config/regulados/tarifas.csv) más las leídas automáticamente de los
    anexos de Infoleg y de los boletines de la Ciudad y la Provincia que pasaron el control
    (normas.tarifas_automaticas, D-34; boletines.tarifas_automaticas, D-40). Si un mismo concepto
    y fecha de inicio está en las dos, manda la carga manual."""
    ruta = cfg.dir_config / "regulados" / "tarifas.csv"
    sch = {"codigo": pl.Utf8, "valor": pl.Float64}
    manual = pl.read_csv(ruta, schema_overrides=sch) if ruta.exists() else pl.DataFrame()
    try:
        from . import boletines, normas
        auto = normas.tarifas_automaticas(cfg) + boletines.tarifas_automaticas(cfg)
    except Exception as e:
        log.warning("Tarifas automáticas: %s", e)
        auto = []
    if not auto:
        return manual
    a = pl.DataFrame(auto).with_columns(pl.col("valor").cast(pl.Float64), pl.col("codigo").cast(pl.Utf8))
    if manual.is_empty():
        return a
    a = a.join(manual.select("concepto", "vigente_desde"), on=["concepto", "vigente_desde"], how="anti")
    if solo_conceptos_manuales:
        # el índice de regulados usa solo los conceptos que ya estaban en la carga manual: lo leído
        # automáticamente le agrega meses, no conceptos nuevos (eso cambiaría el método, D-38)
        a = a.filter(pl.col("concepto").is_in(manual["concepto"].unique().to_list()))
    return pl.concat([manual, a.select(manual.columns)], how="vertical_relaxed")


COLS_BASE = ["jurisdiccion", "servicio", "empresa", "categoria", "subzona", "componente", "concepto", "valor", "unidad",
             "vigente_desde", "vigente_hasta", "rubro", "codigo", "region", "norma", "fuente_url", "origen", "control"]


def base_regulados(cfg: Config) -> pl.DataFrame:
    """Base única de tarifas reguladas para análisis posteriores (D-38): carga manual más todo lo
    leído automáticamente de Infoleg y de los boletines de la Ciudad y la Provincia, incluidos los
    valores que no pasaron el control (columna `control`). No se calcula nada: es el insumo para
    medir, por ejemplo, la variación real de las tarifas por jurisdicción o la canasta completa."""
    import csv as _csv
    from . import boletines, normas
    filas = []
    ruta = cfg.dir_config / "regulados" / "tarifas.csv"
    if ruta.exists():
        for r in _csv.DictReader(open(ruta, encoding="utf-8")):
            jur = "Ciudad" if "CABA" in r.get("norma", "") or r["concepto"].startswith(("Colectivo líneas de la Ciudad", "Subte")) \
                else "Provincia" if "PBA" in r.get("norma", "") else "Nación"
            filas.append({**r, "jurisdiccion": jur, "servicio": r["rubro"], "origen": "manual", "control": "ok"})
    for p in (normas._dir(cfg) / "tarifas_auto.csv", boletines._dir(cfg) / "tarifas_caba.csv",
              boletines._dir(cfg) / "tarifas_pba.csv"):
        if p.exists():
            filas += [{**r, "origen": r.get("origen") or "automatico", "jurisdiccion": r.get("jurisdiccion") or "Nación"}
                      for r in _csv.DictReader(open(p, encoding="utf-8"))]
    if not filas:
        return pl.DataFrame()
    df = pl.DataFrame([{c: (f.get(c) or None) for c in COLS_BASE} for f in filas], infer_schema_length=None)
    df = df.with_columns(pl.col("valor").cast(pl.Float64, strict=False)).sort("jurisdiccion", "servicio", "concepto", "vigente_desde")
    out = cfg.ruta("resultados") / "regulados_base.csv"
    df.write_csv(out)
    return df


def _meses(desde: date, hasta: date) -> list[str]:
    out, d = [], date(desde.year, desde.month, 1)
    while d <= hasta:
        out.append(d.strftime("%Y-%m"))
        d = date(d.year + (d.month == 12), 1 if d.month == 12 else d.month + 1, 1)
    return out


def precio_mensual(t: pl.DataFrame) -> pl.DataFrame:
    """Precio promedio de cada rubro, región y concepto en cada mes, ponderado por los días en que
    rige cada norma. Un mes entra solo si TODOS sus días tienen una tarifa vigente cargada."""
    filas = []
    for (rubro, codigo, region, concepto), g in t.group_by(["rubro", "codigo", "region", "concepto"]):
        vig = [(date.fromisoformat(a), date.fromisoformat(b), v) for a, b, v in
               g.select("vigente_desde", "vigente_hasta", "valor").iter_rows()]
        if not vig:
            continue
        for mes in _meses(min(v[0] for v in vig), max(v[1] for v in vig)):
            a, m = map(int, mes.split("-"))
            d, suma, n_dias, total = date(a, m, 1), 0.0, 0, 0
            while d.month == m:
                total += 1
                v = [x for x in vig if x[0] <= d <= x[1]]
                if v:
                    suma += v[-1][2]
                    n_dias += 1
                d += timedelta(days=1)
            if n_dias == total:
                filas.append({"rubro": rubro, "codigo": codigo, "region": region, "concepto": concepto,
                              "mes": mes, "precio": suma / total})
    return pl.DataFrame(filas, infer_schema_length=None) if filas else pl.DataFrame()


# peso en el IPC de GBA (INDEC): transporte automotor 3,32 y, por diferencia con el grupo 07.3 (4,02), sin
# aéreo (0,26) ni otros (0,04), subte y tren 0,40
PESO_MODO = {"colectivo": 3.32, "riel": 0.40, "": 1.0}


def indice_regulados(cfg: Config, todos_los_conceptos: bool = False) -> pl.DataFrame | None:
    """Índice mensual por clase y región (formato de indices_mensual.csv). La variación de un mes
    existe solo si el mes y el anterior tienen precio; si no, ese mes queda sin dato.
    `todos_los_conceptos`: también los conceptos que solo se leyeron automáticamente (variante
    "todo" de la carrera, D-45); por defecto, solo los que ya estaban en la carga manual (D-38)."""
    t = tarifas(cfg, solo_conceptos_manuales=not todos_los_conceptos)
    if t.is_empty():
        return None
    pm = precio_mensual(t)
    if pm.is_empty():
        return None
    # "Todas" = la misma tarifa en las seis regiones del IPC (norma de alcance nacional)
    pm = pl.concat([pm.filter(pl.col("region") != "Todas"),
                    *[pm.filter(pl.col("region") == "Todas").with_columns(pl.lit(r).alias("region")) for r in REGIONES]])
    rel = (pm.sort("codigo", "region", "concepto", "mes")
           .with_columns(pl.col("mes").shift(1).over("codigo", "region", "concepto").alias("mes0"),
                         pl.col("precio").shift(1).over("codigo", "region", "concepto").alias("p0")))
    consecutivo = pl.Series([m0 is not None and _meses(date.fromisoformat(m0 + "-01"), date.fromisoformat(m + "-01"))[1:] == [m]
                             for m0, m in rel.select("mes0", "mes").iter_rows()])
    rel = rel.with_columns(pl.when(consecutivo).then((pl.col("precio") / pl.col("p0")).log()).otherwise(None).alias("lr"))
    # D-97: en transporte público, promedio simple de los colectivos (Ciudad, Provincia y Nación) y promedio
    # simple de subte y tren, ponderados por el peso de cada grupo en el IPC de GBA. El resto, promedio simple.
    rel = rel.with_columns(pl.when(pl.col("concepto").str.contains("^Colectivo")).then(pl.lit("colectivo"))
                           .when(pl.col("concepto").str.contains("^(Subte|Tren)")).then(pl.lit("riel"))
                           .otherwise(pl.lit("")).alias("modo"))
    g = (rel.group_by("codigo", "region", "mes", "modo").agg(pl.col("lr").mean().alias("lr"), pl.len().alias("n"))
         .with_columns(pl.when(pl.col("lr").is_not_null()).then(pl.col("modo").replace_strict(PESO_MODO, default=1.0)).alias("pm"))
         .group_by("codigo", "region", "mes").agg(
             pl.when(pl.col("pm").sum() > 0).then((pl.col("lr") * pl.col("pm")).sum() / pl.col("pm").sum()).alias("lr"),
             pl.col("n").sum()))
    filas = []
    for (codigo, region), s in g.sort("mes").group_by(["codigo", "region"], maintain_order=True):
        nivel, tramo = 100.0, -1
        for mes, lr, n in s.select("mes", "lr", "n").iter_rows():
            if lr is None:  # sin el mes anterior no hay variación: empieza un tramo nuevo
                nivel, tramo, var = 100.0, tramo + 1, None
            else:
                nivel *= math.exp(lr)
                var = (math.exp(lr) - 1) * 100
            filas.append({"periodo": mes, "region": region, "codigo": codigo, "indice": nivel, "n_productos": n,
                          "tramo": tramo, "var_pct": var})
    if not filas:
        return None
    df = pl.DataFrame(filas, infer_schema_length=None)
    w_reg = ponderadores_region(cfg)
    pond = ponderadores_clase(cfg)
    w_cl = {(c, r): w for c, r, w in pond.select("codigo", "region", "ponderacion").iter_rows()}
    nac = []
    for (codigo, periodo), s in df.group_by(["codigo", "periodo"]):
        if s.height == len(REGIONES) and s["tramo"].n_unique() == 1:
            w = [w_reg[r] * w_cl.get((codigo, r), 0) for r in s["region"]]
            if sum(w):
                nac.append({"periodo": periodo, "region": NACIONAL, "codigo": codigo,
                            "indice": sum(i * x for i, x in zip(s["indice"], w)) / sum(w), "n_productos": int(s["n_productos"].sum()),
                            "tramo": int(s["tramo"][0]),
                            "var_pct": None if s["var_pct"].null_count() else (sum((1 + v / 100) * x for v, x in zip(s["var_pct"], w)) / sum(w) - 1) * 100})
    df = pl.concat([df, pl.DataFrame(nac, infer_schema_length=None)]) if nac else df
    nombres = dict(pond.select("codigo", "nombre").unique("codigo").iter_rows())
    return df.sort("codigo", "region", "periodo").with_columns(
        pl.lit("clase").alias("nivel"), pl.col("codigo").replace_strict(nombres, default="").alias("nombre"),
        pl.lit(None, dtype=pl.Float64).alias("var_interanual_pct"), pl.lit(False).alias("parcial"),
        pl.lit(False).alias("salto"), pl.col("periodo").shift(1).over("codigo", "region").alias("periodo_anterior"),
        pl.lit(None, dtype=pl.Float64).alias("var_salto_pct"), pl.col("tramo").cast(pl.Int32))


def tarifas_que_faltan(cfg: Config, hoy: date | None = None) -> list[str]:
    """D-97: conceptos del índice de regulados con tarifa el mes pasado y sin tarifa este mes. Un concepto
    que falta sale del promedio sin que se note (en diciembre de 2026 faltaron los colectivos), así que
    desde el día 5 la corrida de GitHub lo avisa."""
    hoy = hoy or date.today()
    t = tarifas(cfg, solo_conceptos_manuales=True)
    if t.is_empty() or hoy.day < 5:
        return []
    mes = hoy.strftime("%Y-%m")
    ant = (hoy.replace(day=1) - timedelta(days=1)).strftime("%Y-%m")
    tiene = {}
    for c, a, b in t.select("concepto", "vigente_desde", "vigente_hasta").iter_rows():
        for m in _meses(date.fromisoformat(a), date.fromisoformat(b)):
            tiene.setdefault(m, set()).add(c)
    return sorted(tiene.get(ant, set()) - tiene.get(mes, set()))


def datos_regulados(cfg: Config) -> dict:
    t = tarifas(cfg)
    if t.is_empty():
        return {}
    idx = indice_regulados(cfg)
    return {"tarifas": t.to_dicts(), "indice": [] if idx is None else idx.to_dicts()}


def externos(cfg: Config) -> list[dict]:
    """config/externos.csv (carga a mano) más lo leído de las páginas de las consultoras (D-66). Si un
    mismo dato (consultora, período, medida, rubro) está en los dos, vale el de la página de la
    consultora, que es la fuente primaria."""
    ruta = cfg.dir_config / "externos.csv"
    partes = []
    man = cfg.dir_config / "externos_manual.csv"  # D-69: cargado desde el tablero (issue de GitHub); vale sobre todo lo demás
    if man.exists():
        m = pl.read_csv(man, infer_schema_length=0)
        if m.height:
            partes.append(m.with_columns(pl.lit(-1).alias("_p"), pl.lit(True).alias("manual")))
    if ruta.exists():
        partes.append(pl.read_csv(ruta, infer_schema_length=0).with_columns(pl.lit(1).alias("_p")))
    try:
        from . import consultoras
        w = consultoras.leidos(cfg)
        if w.height:
            # D-74: lo leído de notas de prensa (prensa.csv) es lo de menor prioridad; la página y la
            # cuenta de X de la consultora valen sobre la carga a mano de externos.csv
            prio = pl.when(pl.col("nota").fill_null("").str.contains("lectura automática de prensa")).then(2).otherwise(0)
            partes.append(w.with_columns(prio.alias("_p")))
    except Exception as e:
        log.warning("Consultoras leídas de sus páginas: %s", e)
    if not partes:
        return []
    df = pl.concat(partes, how="diagonal_relaxed").with_columns(
        pl.col("valor").cast(pl.Float64, strict=False), pl.col("region").fill_null(""))
    df = (df.sort(["_p", "publicado"], descending=[False, True], nulls_last=True).unique(["fuente", "periodo", "medida", "rubro", "region"], keep="first", maintain_order=True)
          .drop("_p").with_columns(pl.when(pl.col("region") == "").then(None).otherwise(pl.col("region")).alias("region")))
    if "borrado" in df.columns:  # un dato borrado a mano tapa al de la carga automática y no se muestra
        df = df.filter(pl.col("borrado").fill_null("") != "1").drop("borrado")
    return df.sort("publicado", nulls_last=True).to_dicts()


# D-93: la historia de EcoGo desde 2023 está en externos.csv, pero esta tabla sigue desde junio de 2026: con
# una sola consultora y los meses de inflación de dos dígitos, el error medio dejaría de decir algo del conjunto
ERRORES_DESDE = "2026-06"


def errores_consultoras(cfg: Config) -> list[dict]:
    """Error de cada estimación mensual publicada (config/externos.csv) contra el dato del INDEC del
    mismo mes, rubro y región (D-29). Usa la variación mensual que publica el INDEC (v_m_IPC). Total
    se compara con el nivel general y alimentos con "Alimentos y bebidas no alcohólicas"; sin región
    se toma Nacional. Las regiones que el INDEC no publica (CABA, Bahía Blanca) quedan sin error."""
    import io
    from . import indec
    ext = externos(cfg)
    ruta = indec.directorio(cfg) / "serie_ipc_divisiones.csv"
    if not ext or not ruta.exists():
        return []
    crudo = ruta.read_bytes()
    try:
        texto = crudo.decode("utf-8-sig")
    except UnicodeDecodeError:
        texto = crudo.decode("latin-1")
    df = pl.read_csv(io.StringIO(texto), separator=";", infer_schema=False)
    of = {}
    for cod, reg, per, v in df.select("Codigo", "Region", "Periodo", "v_m_IPC").iter_rows():
        try:
            of[(cod.strip(), reg.strip(), f"{per[:4]}-{per[4:6]}")] = float(v.replace(",", "."))
        except (AttributeError, ValueError):
            continue
    cod = {"total": "0", "alimentos": "01"}
    out, vistos = [], set()
    for x in ext:
        if x.get("medida") not in ("mensual", "proyeccion_mensual") or x.get("valor") is None:
            continue
        if x["periodo"] < ERRORES_DESDE:
            continue
        c = cod.get((x.get("rubro") or "").lower())
        reg = x.get("region") or "Nacional"
        clave = (x["fuente"], x["periodo"], x["medida"], x["rubro"], reg, x["valor"])
        if not c or clave in vistos:
            continue
        vistos.add(clave)
        o = of.get((c, reg, x["periodo"]))
        out.append({"fuente": x["fuente"], "periodo": x["periodo"], "medida": x["medida"], "rubro": x["rubro"],
                    "region": reg, "valor": x["valor"], "indec": o,
                    "error": round(x["valor"] - o, 2) if o is not None else None, "url": x.get("url")})
    return sorted(out, key=lambda r: (r["periodo"], r["rubro"], r["region"], r["fuente"]), reverse=False)


# D-94: las consultoras que publican alimentos todas las semanas y tienen historia para comparar
COMPARADAS = ("EcoGo", "LCG", "Econviews")
# cuántos días puede distar del fin de mes el cierre de las cuatro semanas que se toman como dato del mes
CIERRE_MAX_DIAS = 7


def _decimas(v: float | None) -> int | None:
    """Un decimal, como publican todos, en décimas enteras (así las comparaciones son exactas)."""
    return None if v is None or v != v else math.floor(v * 10 + 0.5 + 1e-9)


def _valor_p(dif: list[int]) -> float | None:
    """Prueba exacta de cambio de signo sobre las diferencias de error de cada mes (en décimas): con qué
    probabilidad saldría una diferencia media igual o mayor si las dos fueran igual de buenas."""
    if not dif:
        return None
    dist = {0: 1.0}
    for d in dif:
        n: dict[int, float] = {}
        for s, p in dist.items():
            n[s + d] = n.get(s + d, 0.0) + p / 2
            n[s - d] = n.get(s - d, 0.0) + p / 2
        dist = n
    return sum(p for s, p in dist.items() if abs(s) >= abs(sum(dif)))


def _mes_anterior(m: str) -> str:
    a, x = int(m[:4]), int(m[5:])
    return f"{a - 1}-12" if x == 1 else f"{a}-{x - 1:02d}"


def _dato_del_mes(filas: list[dict], mes: str, fin_semana: int, cerrado: bool) -> dict | None:
    """El mes de una consultora: su dato mensual o, si no lo publica, el promedio de cuatro semanas que
    cierra más cerca del fin de mes, a no más de CIERRE_MAX_DIAS. En un mes sin dato del INDEC vale, como
    provisorio, el último promedio de cuatro semanas que cerró dentro del mes."""
    m = [x for x in filas if x["medida"] == "mensual" and x["periodo"] == mes]
    if m:
        x = max(m, key=lambda r: r.get("publicado") or "")
        return {"v": x["valor"], "url": x.get("url"), "nota": x.get("nota"), "publicado": x.get("publicado")}
    a, b = int(mes[:4]), int(mes[5:])
    fin = date(a + (b == 12), b % 12 + 1, 1) - timedelta(days=1)
    cierres = []
    for x in filas:
        if x["medida"] == "promedio_4_semanas":
            cierres.append((date.fromisocalendar(int(x["periodo"][:4]), int(x["periodo"][6:]), 1) + timedelta(days=fin_semana), x))
    cerca = [(abs((c - fin).days), -c.toordinal(), c, x) for c, x in cierres if abs((c - fin).days) <= CIERRE_MAX_DIAS]
    if cerca:
        _, _, c, x = min(cerca, key=lambda q: q[:2])
        prov = False
    else:
        dentro = [(c, x) for c, x in cierres if c.isoformat()[:7] == mes]
        if cerrado or not dentro:
            return None
        c, x = max(dentro, key=lambda q: q[0])
        prov = True
    return {"v": x["valor"], "url": x.get("url"), "nota": x.get("nota"), "publicado": x.get("publicado"),
            "cierre": c.isoformat(), **({"provisorio": True} if prov else {})}


def comparacion(cfg: Config, series: dict | None = None) -> dict:
    """D-94. Alimentos mes a mes, redondeado a un decimal como publican todos: el INDEC de GBA, el ipceer de
    GBA y EcoGo, LCG y Econviews. Con eso, el error de cada una en los mismos meses, el ipceer contra cada
    una y la distancia entre estimaciones.

    El ipceer es una reconstrucción hasta noviembre de 2026: el método mensual calculado con el archivo
    público de SEPA (config/ipceer_alimentos_historico.csv, D-92). Desde diciembre de 2026, el dato publicado."""
    import csv
    from .semanas_alt import DEFINICIONES, SEMANA_DE
    ruta = cfg.dir_config / "ipceer_alimentos_historico.csv"
    if not ruta.exists():
        return {}
    nos = {r["mes"]: float(r["var_pct"]) for r in csv.DictReader(open(ruta, encoding="utf-8")) if r["region"] == "GBA"}
    if not nos:
        return {}
    reconstruidos, primero = set(nos), min(nos)
    ind = (indec_variaciones(cfg, desde=_mes_anterior(primero)).get("alimentos") or {}).get("GBA") or {}
    if not ind:
        return {}
    ult = max(ind)
    s = ((series or {}).get("GBA") or {}).get("01") or {}
    for x in s.get("mensual") or []:
        if x.get("var") is not None and not x.get("parcial") and x["mes"] > max(reconstruidos):
            nos[x["mes"]] = x["var"]
    proy = s.get("proyeccion") or {}
    en_curso = proy.get("mes") if proy.get("proyeccion") is not None and proy.get("mes", "") > max(nos) else None
    if en_curso:
        nos[en_curso] = proy["proyeccion"]
    ext = [x for x in externos(cfg) if x["fuente"] in COMPARADAS and (x.get("rubro") or "").lower() == "alimentos"
           and x.get("valor") is not None and x["medida"] in ("mensual", "promedio_4_semanas")]
    por = {f: [x for x in ext if x["fuente"] == f] for f in COMPARADAS}
    fin_sem = {f: DEFINICIONES[SEMANA_DE[f]]["fin"] for f in COMPARADAS}

    meses, m = [], primero
    while m <= max(max(nos), ult):
        meses.append(m)
        m = f"{int(m[:4]) + (m[5:] == '12')}-{int(m[5:]) % 12 + 1:02d}"
    filas, E = [], {k: {} for k in ("ipceer", *COMPARADAS)}
    I = {k: _decimas(v) for k, v in ind.items()}
    for m in meses:
        f = {"mes": m, "indec": ind.get(m), "indec_previo": ind.get(_mes_anterior(m)), "ipceer": None if m not in nos else _decimas(nos[m]) / 10,
             "origen": None if m not in nos else "reconstruido" if m in reconstruidos else "proyeccion" if m == en_curso else "publicado"}
        if m in nos:
            E["ipceer"][m] = _decimas(nos[m])
        for c in COMPARADAS:
            f[c] = _dato_del_mes(por[c], m, fin_sem[c], m <= ult)
            if f[c]:
                E[c][m] = _decimas(f[c]["v"])
        filas.append(f)

    cerrados = [m for m in meses if m in I]
    med = {}   # mediana de las consultoras, en décimas (puede caer en media décima)
    for m in meses:
        v = sorted(E[c][m] for c in COMPARADAS if m in E[c])
        if len(v) > 1:
            med[m] = (v[(len(v) - 1) // 2] + v[len(v) // 2]) / 2

    def metricas(k: str, ms: list[str], todas: tuple[str, ...]) -> dict:
        n = len(ms)
        e = [E[k][m] - I[m] for m in ms]
        p, i = [E[k][m] for m in ms], [I[m] for m in ms]
        mp, mi = sum(p) / n, sum(i) / n
        spi, sp, si = sum((a - mp) * (b - mi) for a, b in zip(p, i)), sum((a - mp) ** 2 for a in p), sum((b - mi) ** 2 for b in i)
        # sube o baja respecto del último dato del INDEC, que se conoce al estimar; los meses sin cambio no cuentan
        dire = [(E[k][m] - I[a]) * (I[m] - I[a]) > 0 for m in ms if (a := _mes_anterior(m)) in I and I[m] != I[a]]
        cerca = 0.0
        for m in ms:
            errs = {c: abs(E[c][m] - I[m]) for c in todas}
            mejor = [c for c, x in errs.items() if x == min(errs.values())]
            cerca += (k in mejor) / len(mejor)
        return {"k": k, "error": sum(map(abs, e)) / n / 10, "rmse": math.sqrt(sum(x * x for x in e) / n) / 10, "sesgo": sum(e) / n / 10,
                "corr": spi / math.sqrt(sp * si) if sp and si else None, "direccion": sum(dire), "direccion_n": len(dire),
                "max": max(map(abs, e)) / 10, "cerca": round(cerca, 2)}

    comun = []
    for cons in (COMPARADAS, tuple(c for c in COMPARADAS if c != "Econviews")):  # Econviews no publicó todos los meses
        todas = ("ipceer", *cons)
        ms = [m for m in cerrados if all(m in E[k] for k in todas)]
        if ms:
            comun.append({"consultoras": list(cons), "n": len(ms), "desde": ms[0], "hasta": ms[-1],
                          "filas": sorted((metricas(k, ms, todas) for k in todas), key=lambda r: r["error"])})
    uno = []
    for nombre, s_ in [*((c, E[c]) for c in COMPARADAS), ("Mediana de las tres", med)]:
        ms = [m for m in cerrados if m in s_ and m in E["ipceer"]]
        if not ms:
            continue
        a, b = [abs(E["ipceer"][m] - I[m]) for m in ms], [abs(s_[m] - I[m]) for m in ms]
        uno.append({"c": nombre, "n": len(ms), "ella": sum(b) / len(ms) / 10, "ipceer": sum(a) / len(ms) / 10,
                    "gana": sum(x < y for x, y in zip(a, b)), "pierde": sum(x > y for x, y in zip(a, b)),
                    "p": _valor_p([round(2 * (x - y)) for x, y in zip(a, b)])})
    claves = ("ipceer", *COMPARADAS)
    dist = [[None if a == b or not (c := [m for m in meses if m in E[a] and m in E[b]]) else sum(abs(E[a][m] - E[b][m]) for m in c) / len(c) / 10
             for b in claves] for a in claves]
    r = [(m, min(E[c][m] for c in COMPARADAS if m in E[c]), max(E[c][m] for c in COMPARADAS if m in E[c])) for m in cerrados if m in med and m in E["ipceer"]]
    return {"region": "GBA", "ultimo_indec": ult, "filas": filas, "comun": comun, "uno": uno, "distancia": {"claves": list(claves), "v": dist},
            "rango": {"n": len(r), "ipceer": sum(a <= E["ipceer"][m] <= b for m, a, b in r), "indec": sum(a <= I[m] <= b for m, a, b in r)}}


def canasta_servicios(cfg: Config) -> dict:
    """Costo mensual de la canasta de servicios (config/regulados/servicios.yaml). Solo usa
    componentes con cantidad y tarifa con fuente; un mes tiene total solo si están todos."""
    import yaml
    ruta = cfg.dir_config / "regulados" / "servicios.yaml"
    if not ruta.exists():
        return {}
    conf = yaml.safe_load(ruta.read_text(encoding="utf-8")) or {}
    comps = conf.get("componentes", [])
    t = tarifas(cfg)
    pm = precio_mensual(t) if not t.is_empty() else pl.DataFrame()
    precios = {}
    if not pm.is_empty():
        for concepto, mes, precio in pm.select("concepto", "mes", "precio").iter_rows():
            precios.setdefault(concepto, {})[mes] = precio
    # Un componente es una tarifa por una cantidad, o varias `partes` que se suman (una factura:
    # cargo fijo x 1 + cargo variable x consumo). Sin todas sus partes con tarifa ese mes, no hay valor.
    def partes(c):
        if c.get("partes"):
            return [(x.get("concepto"), x.get("cantidad")) for x in c["partes"]]
        return [(c.get("concepto"), c.get("cantidad"))]

    def completo(c):
        return all(con and cant for con, cant in partes(c))

    con_tarifa = [c for c in comps if any(con for con, _ in partes(c))]
    activos = [c for c in comps if not c.get("pendiente") and completo(c)]
    meses = sorted({m for c in con_tarifa for con, _ in partes(c) if con for m in precios.get(con, {})})
    filas = []
    for mes in meses:
        costo, valor = {}, {}
        for c in con_tarifa:
            ps = [(precios.get(con, {}).get(mes) if con else None, cant) for con, cant in partes(c)]
            if c.get("partes"):   # factura: se muestra el importe del componente
                costo[c["id"]] = sum(p * q for p, q in ps) if completo(c) and all(p is not None for p, _ in ps) else None
                valor[c["id"]] = costo[c["id"]] if c in activos else None
            else:
                costo[c["id"]] = ps[0][0]
                valor[c["id"]] = ps[0][0] * ps[0][1] if (c in activos and ps[0][0] is not None) else None
        total = (sum(valor[c["id"]] for c in activos)
                 if activos and len(activos) == len(comps) and all(valor.get(c["id"]) is not None for c in activos) else None)
        filas.append({"mes": mes, "precios": costo, "valores": valor, "total": total})
    for a, b in zip(filas, filas[1:]):
        if a["total"] and b["total"]:
            b["var"] = (b["total"] / a["total"] - 1) * 100
    return {"referencia": conf.get("referencia"), "componentes": comps, "meses": filas,
            "completa": bool(activos) and len(activos) == len(comps)}


def tarifas_reales(cfg: Config) -> dict:
    """Tarifas de la canasta de servicios en términos reales (D-43). Para cada componente
    (config/regulados/servicios.yaml): el precio unitario (boletos) o la factura del hogar tipo (luz
    y gas), mes a mes, deflactado por el IPC del INDEC de GBA (nivel general). Solo meses con tarifa
    vigente todo el mes; después del último dato del INDEC queda solo la serie nominal. Por
    componente: la serie (precio, índice nominal y real con base 100 en su primer mes) y las
    variaciones del último mes, del año, interanual y desde el primer dato. Nada se completa: un mes
    sin tarifa corta la serie."""
    from .indec import directorio
    from .validacion import leer_indec
    can = canasta_servicios(cfg)
    if not can.get("meses"):
        return {}
    ind = leer_indec(directorio(cfg)).filter((pl.col("codigo") == "0") & (pl.col("region") == "GBA"))
    ipc = dict(ind.select("mes", "indice").iter_rows())

    def mes_ant(m, n=1):
        a, x = int(m[:4]), int(m[5:]) - n
        while x < 1:
            a, x = a - 1, x + 12
        return f"{a}-{x:02d}"

    def var(a, b, k):
        return round((b[k] / a[k] - 1) * 100, 2) if a and b and a.get(k) and b.get(k) else None

    out = []
    for c in can["componentes"]:
        serie = [(f["mes"], f["precios"].get(c["id"])) for f in can["meses"] if f["precios"].get(c["id"]) is not None]
        base = {"id": c["id"], "nombre": c.get("nombre"),
                "unidad": "factura mensual del hogar tipo" if c.get("partes") else "precio por viaje"}
        if len(serie) < 2:
            out.append({**base, "serie": [], "sin_datos": True})
            continue
        m0, p0 = serie[0]
        filas = []
        for m, p in serie:
            real = (p / ipc[m]) / (p0 / ipc[m0]) * 100 if m in ipc and m0 in ipc else None
            filas.append({"mes": m, "precio": round(p, 2), "nominal": round(p / p0 * 100, 2),
                          "real": round(real, 2) if real is not None else None})
        por_mes = {f["mes"]: f for f in filas}
        ult = filas[-1]
        con_real = [f for f in filas if f["real"] is not None]
        ur = con_real[-1] if con_real else None
        dic = lambda m: f"{int(m[:4]) - 1}-12"
        out.append({**base, "serie": filas, "desde": m0, "ultimo": ult["mes"], "ultimo_real": ur["mes"] if ur else None,
                    "var_mes_nominal": var(por_mes.get(mes_ant(ult["mes"])), ult, "nominal"),
                    "var_mes_real": var(por_mes.get(mes_ant(ur["mes"])), ur, "real") if ur else None,
                    "var_anio_nominal": var(por_mes.get(dic(ult["mes"])), ult, "nominal"),
                    "var_anio_real": var(por_mes.get(dic(ur["mes"])), ur, "real") if ur else None,
                    "var_ia_nominal": var(por_mes.get(mes_ant(ult["mes"], 12)), ult, "nominal"),
                    "var_ia_real": var(por_mes.get(mes_ant(ur["mes"], 12)), ur, "real") if ur else None,
                    "var_total_nominal": round(ult["nominal"] - 100, 2),
                    "var_total_real": round(ur["real"] - 100, 2) if ur else None})
    return {"componentes": out, "deflactor": "IPC del INDEC, nivel general de GBA", "ipc_ultimo": max(ipc) if ipc else None}


def indec_variaciones(cfg: Config, desde: str = "2026-01") -> dict:
    """Variación mensual oficial (v_m_IPC) del nivel general y de alimentos, Nacional y GBA, desde
    `desde`. Es el dato cerrado que se muestra al lado de las consultoras (no se estima nada)."""
    import io
    from . import indec
    ruta = indec.directorio(cfg) / "serie_ipc_divisiones.csv"
    if not ruta.exists():
        return {}
    crudo = ruta.read_bytes()
    try:
        texto = crudo.decode("utf-8-sig")
    except UnicodeDecodeError:
        texto = crudo.decode("latin-1")
    df = pl.read_csv(io.StringIO(texto), separator=";", infer_schema=False)
    out: dict = {}
    nombres = {"0": "total", "01": "alimentos"}
    for cod, reg, per, v in df.select("Codigo", "Region", "Periodo", "v_m_IPC").iter_rows():
        c, r = (cod or "").strip(), (reg or "").strip()
        if c not in nombres or r not in ("Nacional", "GBA") or not per:
            continue
        mes = f"{per[:4]}-{per[4:6]}"
        if mes < desde:
            continue
        try:
            out.setdefault(nombres[c], {}).setdefault(r, {})[mes] = float(v.replace(",", "."))
        except (AttributeError, ValueError):
            continue
    return out
