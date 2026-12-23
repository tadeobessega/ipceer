"""Compara el IPCEER con el INDEC y con EcoGo, LCG y Econviews en los meses que cubre el SEPA histórico (D-92).

Uso: python comparar.py --proy <carpeta con data/panel/mensual y data/indec> --variantes variantes_mensual.parquet
Lee de esta carpeta las series de consultoras, los precios promedio del INDEC y las variaciones mayoristas; escribe
resumen.csv, alimentos_gba.csv y clases_gba.csv. Los pronósticos con mayorista se estiman dejando afuera el mes que se pronostica."""
import argparse
import math
from pathlib import Path

import numpy as np
import pandas as pd
import polars as pl

AQUI = Path(__file__).resolve().parent
FUERA = {"2024-08", "2026-07"}  # el primero no tiene mes anterior y julio de 2026 se compara contra marzo (faltan abril, mayo y junio)
PUBLICADOS = {"IPCEER mensual publicado": "publicado mensual", "IPCEER semanal publicado (en meses)": "publicado semanal"}
KILO = "mensual, frescos por kilo"
VERDURAS = {"Papa": 38, "Tomate redondo": 13, "Cebolla": 13, "Zapallo anco": 7, "Lechuga": 3, "Batata": 1.3}  # kilos por habitante
FRUTAS = {"Naranja": 18, "Banana": 16, "Manzana deliciosa": 13, "Limón": 8}
CARNES = ["Asado", "Carne picada común", "Cuadril", "Nalga", "Paleta", "Pollo entero"]
ESPECIES = {  # nombre del INDEC: (lo que tiene que decir la descripción, lo que no)
    "Papa": (r"\bpapa", r"batata|frita|pur[eé]|congel|snack|noisette|baston|rejilla|smile|pay|past[aá]|tortilla|bocad|croq|corte|ma[ií]z|mcc|cong|semilla|cascos|cu[nñ]as|gajos|souffl|ensal"),
    "Tomate redondo": (r"\btomate", r"tritur|pur[eé]|cherry|perita|seco|extract|salsa|conserv|cubete|pelad|jugo|lata|relleno|ensal|deshid|mermel|sals"),
    "Cebolla": (r"\bcebolla", r"verdeo|morada|colorada|polvo|deshid|congel|empan|tarta|aros|picada|escabe|pan |queso|prepiz|crocante"),
    "Lechuga": (r"\blechuga", r"mix|ensal|lavada|cortad|hidrop"),
    "Zapallo anco": (r"zapallo.*(anco|anquito|core)|\banco\b|calabaza", r"tarta|sopa|congel|cubete|pur[eé]|sorren|raviol|cortad|bandeja|rellen|semill|milan"),
    "Batata": (r"\bbatata", r"dulce|frita|congel|pur[eé]|snack|chips|confit"),
    "Banana": (r"\bbanana", r"yog|torta|gall|sec|chips|licuad|helad|postre|gelat|leche|desh|past|paso"),
    "Manzana deliciosa": (r"\bmanzana", r"jug|torta|gall|sec|chips|verde|granny|yog|vinag|gelat|agua|sidra|compota|t[eé] |infus|pur[eé]|desh|aguas|barra|rell"),
    "Naranja": (r"\bnaranja", r"jug|gall|dulce|mermel|agua|gaseos|polvo|torta|abrill|gelat|exprim"),
    "Limón": (r"\blim[oó]n", r"jug|gall|agua|gaseos|polvo|torta|merenn|det|gelat|sal|licor|t[eé] |mayon"),
    "Asado": (r"\basado|tira de asado|costillar", r"cerdo|cordero|pollo|sal|congel|falsa|criollo|mortad|carb|napol|precoc|cocid|vac[ií]o de cerdo"),
    "Carne picada común": (r"picada", r"cerdo|pollo|cebolla|queso|especial|premium|magra|madera|tabla|pavo|soja|ajo|aceit|carne picada intermedia|fiamb|salam"),
    "Cuadril": (r"cuadril", r"cerdo|milan|tapa|colita|rellen"),
    "Nalga": (r"\bnalga", r"cerdo|milan|tapa|rellen"),
    "Paleta": (r"\bpaleta", r"cerdo|cocid|sandw|fet|lig|ping|jam|playa|cordero|pavo|fiam|sal|cocc|horn|pint|rebaj"),
    "Pollo entero": (r"\bpollo", r"pata|muslo|pechug|supre|ala|milan|rebo|congel|hamb|men|h[ií]gado|caldo|trozad|cuarto|empan|marin|coraz|carc|medall|nugg|bocad|tarta|jam|sin menu|rell|deshu|salch|past"),
}
OTRAS = r"(?i)rostiz|spiedo|verdeo|pochoc|crujien|tiritas|formados|cocktail|cherri|merluza|patamus|emp |empan|roja|organic|huella|etiqueta negra|tapa de|plancha|vac[ií]o|deshues|coctel|medio pollo|asador|saboriz|provenz|parrill|ahumad|milanes"


def antes(m: str) -> str:
    return str(pd.Period(m, "M") - 1)


def indec(indec_dir: Path, region: str | None) -> pd.DataFrame:
    """Índices del INDEC por código (meses en filas). Sin región: el total nacional."""
    d = pd.read_csv(indec_dir / ("serie_ipc_divisiones.csv" if region is None else "serie_ipc_aperturas.csv"), sep=";", encoding="latin1", dtype=str)
    d.columns = [c.strip() for c in d.columns]
    d = d[d.Region.str.strip() == (region or "Nacional")].copy()
    d["mes"] = d.Periodo.str[:4] + "-" + d.Periodo.str[4:6]
    d["codigo"] = d.Codigo.str.strip()
    d["I"] = pd.to_numeric(d.Indice_IPC.str.replace(",", "."), errors="coerce")
    return d.pivot_table(index="mes", columns="codigo", values="I")


def medir(p: pd.Series, i: pd.Series, meses=None) -> dict:
    z = pd.concat([p.rename("p"), i.rename("i")], axis=1).dropna()
    if meses is not None:
        z = z[z.index.isin(meses)]
    e = z.p - z.i
    s = [k for k in range(1, len(z)) if antes(z.index[k]) == z.index[k - 1]]
    d = sum(np.sign(z.p.iloc[k] - z.p.iloc[k - 1]) == np.sign(z.i.iloc[k] - z.i.iloc[k - 1]) for k in s)
    return dict(meses=len(z), sesgo=round(e.mean(), 2), error_medio=round(e.abs().mean(), 2), rmse=round(float((e ** 2).mean() ** 0.5), 2),
                correlacion=round(float(z.p.corr(z.i)), 2), a_menos_de_medio_punto=int((e.abs() <= 0.5).sum()), acierta_direccion=f"{d}/{len(s)}")


def especies_sepa(paneles: Path) -> pd.DataFrame:
    """Variación mensual de cada fresco en GBA: artículos por kilo con código interno, precio con promoción, cada cadena vale lo mismo."""
    interno = (pl.col("id_producto").str.strip_chars_start("0").str.len_chars() < 8) | pl.col("id_producto").str.contains(r"^0*2\d{12}$")
    low = pl.col("descripcion").str.to_lowercase()
    e = pl.lit(None, dtype=pl.Utf8)
    for n, (si, no) in ESPECIES.items():
        e = pl.when(low.str.contains(si) & ~low.str.contains(no)).then(pl.lit(n)).otherwise(e)
    d = pl.concat([pl.scan_parquet(f).filter((pl.col("region") == "GBA") & pl.col("unidad").str.to_lowercase().str.starts_with("k") & interno & ~pl.col("descripcion").str.contains(OTRAS))
                   .select("id_comercio", "id_bandera", "id_producto", "descripcion", "precio_lista", "precio_efectivo").with_columns(e.alias("esp"), pl.lit(f.stem).alias("mes")).collect()
                   for f in sorted(paneles.glob("*.parquet"))]).drop_nulls("esp")
    k = ["id_comercio", "id_bandera", "id_producto", "esp"]
    sal = []
    for m in sorted(d["mes"].unique().to_list()):
        a = d.filter(pl.col("mes") == antes(m))
        if a.is_empty():
            continue
        j = d.filter(pl.col("mes") == m).join(a, on=k, suffix="_0").filter((pl.col("precio_lista") / pl.col("precio_lista_0")).log().abs() < 1.5)
        sal.append(j.group_by("esp", "id_comercio").agg(l=(pl.col("precio_efectivo") / pl.col("precio_efectivo_0")).log().mean()).group_by("esp").agg(v=pl.col("l").mean()).with_columns(mes=pl.lit(m)))
    return pl.concat(sal).to_pandas().pivot(index="mes", columns="esp", values="v")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--proy", type=Path, required=True)
    ap.add_argument("--variantes", type=Path, required=True)
    ap.add_argument("--salida", type=Path, default=AQUI)
    a = ap.parse_args()
    ig = indec(a.proy / "data/indec", "GBA")
    vg = (ig / ig.shift(1) - 1) * 100
    nac = indec(a.proy / "data/indec", None)["01"]
    nac = (nac / nac.shift(1) - 1) * 100
    v = pl.read_parquet(a.variantes).to_pandas()
    v = v[~v.periodo.isin(FUERA)]
    b = pd.read_csv(AQUI.parents[2] / "config/ponderadores_clase.csv", dtype={"codigo": str}).set_index("codigo")["GBA"]
    clases = [c for c in b.index if c.startswith("01.") and c.count(".") == 2]
    ult = vg["01"].dropna().index.max()

    def nivel(c, m):
        while c not in ig.columns:
            c = c.rsplit(".", 1)[0]
        return ig.loc[m, c] / 100

    def pesos(m):
        w = {c: b[c] * nivel(c, antes(m)) for c in clases}
        return {c: x / sum(w.values()) for c, x in w.items()}

    def total(x):
        o = {}
        for m in x.index:
            w, f = pesos(m), x.loc[m].dropna()
            o[m] = sum(w[c] * f[c] for c in f.index) / sum(w[c] for c in f.index)
        return pd.Series(o)

    def por_clase(metodo):
        x = v[(v.metodo == metodo) & (v.region == "GBA") & (v.nivel == "clase") & v.codigo.isin(clases)]
        return x.pivot_table(index="periodo", columns="codigo", values="var_pct")

    x = {m: por_clase(m) for m in v.metodo.unique()}
    meses = [m for m in x["publicado mensual"].index if m <= ult]

    # frescos por especie, con el gasto de cada uno (kilos por precio promedio del INDEC del mes anterior)
    pr = pd.read_csv(AQUI / "indec_precios_frescos_gba.csv", index_col="mes")
    esp = especies_sepa(a.proy / "data/panel/mensual")
    may = pd.read_csv(AQUI / "mayorista_especies.csv", index_col="mes") / 100

    def gasto(vol, m):
        g = {e: vol[e] * pr.loc[antes(m), e] for e in vol}
        return {e: y / sum(g.values()) for e, y in g.items()}

    def juntar(fila, vol, m):
        e = [k for k in vol if pd.notna(fila.get(k, np.nan))]
        w = gasto(vol, m)
        s = sum(w[k] for k in e)
        return (math.exp(sum(w[k] * fila[k] for k in e) / s) - 1) * 100 if s >= 0.7 else np.nan

    verd = pd.Series({m: juntar(esp.loc[m], VERDURAS, m) for m in esp.index})
    lw, lr = np.log1p(may), np.log(pr / pr.shift(1))
    largo = pd.DataFrame([dict(mes=m, esp=e, w=lw.loc[m, e], w1=lw[e].get(antes(m), np.nan), r=lr[e].get(m, np.nan)) for m in lw.index for e in VERDURAS]).dropna(subset=["w"])
    mayor = {}
    for m, te in largo.groupby("mes"):
        cols = ["w", "w1"] if te.w1.notna().all() else ["w"]
        tr = largo[largo.mes != m].dropna(subset=cols + ["r"])
        c = np.linalg.lstsq(np.column_stack([np.ones(len(tr)), tr[cols]]), tr.r, rcond=None)[0]
        mayor[m] = juntar(dict(zip(te.esp, c[0] + te[cols].to_numpy() @ c[1:])), VERDURAS, m)
    mayor = pd.Series(mayor)

    def con_verduras(s):
        y = x[KILO].copy()
        y["01.1.7"] = s.reindex(y.index).fillna(y["01.1.7"])
        return total(y)

    con_indec = x["publicado mensual"].loc[meses].copy()
    fres = ["01.1.2", "01.1.6", "01.1.7"]
    con_indec[fres] = vg.loc[meses, fres]
    lcg = pd.read_csv(AQUI / "lcg_mensual.csv", index_col="mes")["promedio_4sem"]
    eco = pd.read_csv(AQUI / "ecogo_mensual.csv", index_col="mes")
    eco = eco.alimentos_hogar.fillna(eco.alimentos_total)
    econ = pd.read_csv(AQUI / "econviews_mensual.csv", index_col="mes")["cuatro_semanas_al_cierre"]
    series = {**{n: total(x[m]) for n, m in PUBLICADOS.items()},
              "IPCEER mensual con peso por sucursales": total(x["mensual por sucursales"]), "IPCEER semanal con peso por sucursales": total(x["semanal por sucursales"]),
              "IPCEER mensual, frescos solo por kilo": total(x[KILO]), "… y verduras por especie (SEPA)": con_verduras(verd), "… y verduras del mayorista": con_verduras(mayor),
              "… y verduras: promedio de las dos": con_verduras(pd.concat([verd, mayor], axis=1).mean(axis=1)),
              "IPCEER mensual con verduras, frutas y carnes del INDEC (límite)": total(con_indec),
              "EcoGo": eco, "LCG": lcg, "Econviews": econ, "Repetir el mes anterior": vg["01"].shift(1)}
    comunes = [m for m in meses if all(pd.notna(s.get(m, np.nan)) for s in (eco, lcg, econ))]
    res = []
    for n, s in series.items():
        res += [dict(serie=n, meses_usados=q, **medir(s, vg["01"], ms)) for q, ms in (("todos los del IPCEER", meses), ("comunes a las tres consultoras", comunes))]
    res = pd.DataFrame(res)
    res.to_csv(a.salida / "resumen.csv", index=False)
    tab = pd.DataFrame({"INDEC GBA": vg["01"], "INDEC nacional": nac, **series}).loc["2024-09":]
    tab.round(2).rename_axis("mes").to_csv(a.salida / "alimentos_gba.csv")
    det = []
    for n, m in {**PUBLICADOS, "IPCEER mensual, frescos solo por kilo": KILO}.items():
        det += [dict(serie=n, codigo=c, **medir(x[m][c], vg[c], meses)) for c in clases if c in vg.columns]
    det += [dict(serie=n, codigo="01.1.7", **medir(s, vg["01.1.7"], meses)) for n, s in (("Verduras por especie (SEPA)", verd), ("Verduras del mayorista", mayor))]
    pd.DataFrame(det).to_csv(a.salida / "clases_gba.csv", index=False)
    pd.set_option("display.width", 220, "display.max_colwidth", 70)
    print(len(meses), "meses:", meses[0], "a", meses[-1], "| comunes:", len(comunes))
    print(res.to_string(index=False))
    print("diciembre de 2026, verduras: por especie", round(verd.get("2026-12", np.nan), 1), "| mayorista", round(mayor.get("2026-12", np.nan), 1))
    print(tab.loc["2026-12":].round(2).T.dropna().to_string())


if __name__ == "__main__":
    main()
