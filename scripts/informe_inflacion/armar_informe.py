"""Une los cálculos INDEC e IPCEER y arma el informe (datos.json + informe.html).

Uso:
    python -m scripts.informe_inflacion.armar_informe --datos DIR_DATOS --salida DIR_SALIDA [--embebido]

Con --embebido el HTML lleva los datos adentro (se abre con doble clic). Sin eso, el HTML lee datos.json
de la misma carpeta (es lo que se publica como artifact).
"""

from __future__ import annotations

import argparse
import collections
import datetime as dt
import json
import statistics
from pathlib import Path

import numpy as np

from . import calc_indec, calc_ipceer
from .comun import limpiar, resumen_dist


def _err(x):
    x = np.asarray([v for v in x if v is not None], dtype=float)
    if len(x) == 0:
        return {"n": 0}
    return {"n": int(len(x)), "sesgo": float(x.mean()), "mae": float(np.abs(x).mean()),
            "rmse": float(np.sqrt((x**2).mean())), "desvio": float(x.std(ddof=1)) if len(x) > 1 else None,
            "min": float(x.min()), "max": float(x.max())}


def extras(ip: dict) -> dict:
    p = ip["publicado"]
    out = {}
    # consultoras contra el INDEC
    por = collections.defaultdict(list)
    for x in p["consultoras_error"]:
        if x.get("error") is not None:
            por[x["fuente"]].append(x["error"])
    todos = [e for v in por.values() for e in v]
    out["consultoras"] = {"por_fuente": sorted([{"fuente": k, **_err(v)} for k, v in por.items()], key=lambda r: -r["n"]),
                          "todas": _err(todos), "hist": calc_hist(todos)}
    # acumulado abril 2025 a octubre 2026: propio contra INDEC
    ac = p["acumulado_vs_indec"]
    dif = collections.defaultdict(list)
    for a in ac:
        if a["codigo_indec"] == "REPLICA":
            continue
        dif[a["nivel"]].append(a["propio"] - a["indec"])
    out["acumulado"] = {"por_nivel": {k: _err(v) for k, v in dif.items()},
                        "clases": [a for a in ac if a["nivel"] == "clase"], "total": [a for a in ac if a["nivel"] == "total"],
                        "divisiones": [a for a in ac if a["nivel"] == "division"], "grupos": [a for a in ac if a["nivel"] == "grupo"],
                        "hist_clases": calc_hist([a["propio"] - a["indec"] for a in ac if a["nivel"] == "clase"], 5.0, -30.0, 30.0)}
    # backtest mensual 2017-2018 (nacional, total): errores propio - INDEC
    bt = []
    for s in p["backtest_pares"]:
        if s["codigo"] == "TOTAL" and s["region"] == "Nacional":
            pass
    out["backtest"] = {"variantes": p["carrera_variantes"][:1]}
    base = next((v for v in p["carrera_variantes"] if v["id"] == "base"), None)
    out["backtest"]["base"] = {"hist_general": base["hist_general"], "hist_replica": base["hist_replica"]} if base else None
    hist = [h for h in (p["historico_backtest"] or {}).get("meses", [])]
    out["backtest"]["meses"] = hist
    if hist:
        out["backtest"]["err_general"] = _err([h["propio"] - h["general"] for h in hist if h["propio"] is not None and h["general"] is not None])
        out["backtest"]["err_replica"] = _err([h["propio"] - h["replica"] for h in hist if h["propio"] is not None and h["replica"] is not None])
        out["backtest"]["dispersion_propio"] = resumen_dist([h["propio"] for h in hist])
        out["backtest"]["dispersion_general"] = resumen_dist([h["general"] for h in hist])
    return out


def calc_hist(x, ancho=0.1, minimo=-0.6, maximo=0.6):
    from .comun import histograma
    return histograma(np.asarray(x, dtype=float), ancho, minimo, maximo)


def recortar(ip: dict) -> dict:
    """Saca del cálculo lo que el informe no usa, para que datos.json pese menos."""
    p = ip["publicado"]
    p["rubros_nov"] = [{k: r.get(k) for k in ("region", "codigo", "nombre", "var", "var_mes", "n")}
                       for r in p["rubros_nov"] if r["region"] == "Nacional"]
    for k in ("ponderadores_clase", "proyeccion_dic", "backtest_pares", "inflacion_cadenas"):
        p.pop(k, None)
    p["rotacion"] = [r for r in p["rotacion"] if r["codigo"] == "TOTAL" or (r["codigo"] == "01" and r["region"] in ("Nacional", "GBA"))]
    p["ic"] = [r for r in p["ic"] if r["codigo"] == "01" and r["semana"] >= "2026-W44"]
    p["carrera_variantes"] = [{k: v for k, v in x.items() if k != "meses"} for x in p["carrera_variantes"]]
    return ip


ASSETS = Path(__file__).parent / "assets"


def fuentes_css() -> str:
    """Cascadia Code (sistema de marca CEER) embebida: el visor solo admite fuentes de Google o data URI."""
    import base64
    css = []
    for peso in (400, 600, 700):
        b64 = base64.b64encode((ASSETS / "fonts" / f"cascadia-code-latin-{peso}-normal.woff2").read_bytes()).decode()
        css.append(f'@font-face{{font-family:"Cascadia Code";font-weight:{peso};font-style:normal;font-display:swap;src:url(data:font/woff2;base64,{b64}) format("woff2")}}')
    return "\n".join(css)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--datos", required=True, help="carpeta con los datos bajados (ver bajar_datos.py)")
    ap.add_argument("--salida", required=True)
    ap.add_argument("--embebido", action="store_true")
    ap.add_argument("--cache", help="carpeta con indec.json e ipceer.json ya calculados (saltea el cálculo)")
    a = ap.parse_args()
    datos, salida = Path(a.datos), Path(a.salida)
    salida.mkdir(parents=True, exist_ok=True)
    tablero = datos / "datos_github.json"
    if a.cache and (Path(a.cache) / "indec.json").exists():
        ind = json.loads((Path(a.cache) / "indec.json").read_text(encoding="utf-8"))
        ip = json.loads((Path(a.cache) / "ipceer.json").read_text(encoding="utf-8"))
    else:
        ind = calc_indec.calcular(datos, tablero)
        ip = calc_ipceer.calcular(datos / "panel", tablero)
    ex = extras(ip)
    ip = recortar(ip)
    D = limpiar({"generado": dt.date.today().isoformat(), "tablero_generado": ip["publicado"]["generado"],
                 "indec": ind, "ipceer": ip, "extra": ex})
    texto = json.dumps(D, ensure_ascii=False, separators=(",", ":"))
    (salida / "datos.json").write_text(texto, encoding="utf-8")
    plantilla = (Path(__file__).parent / "plantilla.html").read_text(encoding="utf-8")
    html = plantilla.replace("/*EMBED*/null", texto if a.embebido else "null")
    html = html.replace("{{FONTS}}", fuentes_css()).replace("{{LOGO}}", (ASSETS / "logo_ceer.svg").read_text(encoding="utf-8"))
    html = html.replace("{{FAVICON}}", (ASSETS / "favicon.txt").read_text(encoding="utf-8").strip())
    (salida / "informe.html").write_text(html, encoding="utf-8")
    print(f"informe.html ({len(html) // 1024} KB) y datos.json ({len(texto) // 1024} KB) en {salida}")


if __name__ == "__main__":
    main()
