"""Utilidades comunes del informe de inflación (INDEC vs IPCEER)."""

from __future__ import annotations

import math
from pathlib import Path

import numpy as np
import pandas as pd

REGIONES = ["GBA", "Pampeana", "Noreste", "Noroeste", "Cuyo", "Patagonia"]
MESES_ES = ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"]


def etiqueta_mes(p: str) -> str:
    """'2026-10' -> 'oct-26'."""
    a, m = p.split("-")
    return f"{MESES_ES[int(m) - 1]}-{a[2:]}"


def periodo_indec(p: str) -> str:
    """'202610' -> '2026-10'."""
    return f"{p[:4]}-{p[4:6]}"


def redondear(x, n=4):
    """Para JSON: NaN/inf -> None, numpy -> float."""
    if x is None:
        return None
    try:
        x = float(x)
    except (TypeError, ValueError):
        return None
    if math.isnan(x) or math.isinf(x):
        return None
    return round(x, n)


def limpiar(o):
    """Recorre una estructura y deja todo serializable en JSON."""
    if isinstance(o, dict):
        return {str(k): limpiar(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [limpiar(v) for v in o]
    if isinstance(o, (np.integer,)):
        return int(o)
    if isinstance(o, (float, np.floating)):
        return redondear(o, 5)
    if isinstance(o, (np.bool_,)):
        return bool(o)
    if isinstance(o, pd.Timestamp):
        return o.strftime("%Y-%m-%d")
    return o


def resumen_dist(x, ponderadores=None) -> dict:
    """Medidas de posición, dispersión y forma de una muestra (en las mismas unidades que x)."""
    x = np.asarray(x, dtype=float)
    x = x[~np.isnan(x)]
    n = len(x)
    if n == 0:
        return {"n": 0}
    out = {"n": n, "media": x.mean(), "mediana": float(np.median(x)), "min": x.min(), "max": x.max()}
    q = np.percentile(x, [5, 10, 25, 75, 90, 95])
    out.update({"p5": q[0], "p10": q[1], "p25": q[2], "p75": q[3], "p90": q[4], "p95": q[5]})
    out["iqr"] = q[3] - q[2]
    out["desvio"] = x.std(ddof=1) if n > 1 else float("nan")
    out["rango"] = x.max() - x.min()
    out["mad"] = float(np.median(np.abs(x - np.median(x))))
    if n >= 10:
        lo, hi = np.percentile(x, [10, 90])
        out["media_podada_10"] = x[(x >= lo) & (x <= hi)].mean()
    if n >= 3 and x.std() > 0:
        z = (x - x.mean()) / x.std()
        out["asimetria"] = (z**3).mean()
    if n >= 4 and x.std() > 0:
        z = (x - x.mean()) / x.std()
        out["curtosis_exceso"] = (z**4).mean() - 3
    out["cv"] = out["desvio"] / abs(out["media"]) if out["media"] not in (0, 0.0) and n > 1 else float("nan")
    if ponderadores is not None:
        w = np.asarray(ponderadores, dtype=float)
        w = w / w.sum()
        m = float((w * x).sum())
        out["media_ponderada"] = m
        out["desvio_ponderado"] = math.sqrt(float((w * (x - m) ** 2).sum()))
    return out


def moda_por_bins(x, ancho: float, desde: float | None = None) -> dict:
    """Moda aproximada: centro del intervalo (de ancho dado) con más observaciones."""
    x = np.asarray(x, dtype=float)
    x = x[~np.isnan(x)]
    if len(x) == 0:
        return {}
    d = np.floor(x.min() / ancho) * ancho if desde is None else desde
    b = np.floor((x - d) / ancho).astype(int)
    cnt = np.bincount(b)
    i = int(cnt.argmax())
    return {"moda": d + (i + 0.5) * ancho, "intervalo": [d + i * ancho, d + (i + 1) * ancho], "frecuencia": int(cnt[i]), "n": len(x)}


def frecuentes(x, decimales: int = 1, tope: int = 12) -> list[dict]:
    """Valores (redondeados) más repetidos y su participación."""
    x = np.asarray(x, dtype=float)
    x = x[~np.isnan(x)]
    if len(x) == 0:
        return []
    s = pd.Series(np.round(x, decimales)).value_counts().head(tope)
    return [{"valor": float(v) + 0.0, "n": int(c), "pct": 100 * c / len(x)} for v, c in s.items()]


def histograma(x, ancho: float, minimo: float, maximo: float) -> dict:
    """Histograma con cubetas de ancho fijo; los extremos se acumulan en la primera y la última."""
    x = np.asarray(x, dtype=float)
    x = x[~np.isnan(x)]
    bordes = np.arange(minimo, maximo + ancho / 2, ancho)
    xc = np.clip(x, minimo + 1e-9, maximo - 1e-9)
    cnt, _ = np.histogram(xc, bins=bordes)
    return {"bordes": bordes[:-1].round(6).tolist(), "ancho": ancho, "n": int(len(x)),
            "pct": (100 * cnt / max(len(x), 1)).round(4).tolist(), "cuenta": cnt.tolist(),
            "fuera_inf": int((x < minimo).sum()), "fuera_sup": int((x >= maximo).sum())}


def raiz(p: str | Path | None = None) -> Path:
    return Path(p) if p else Path(__file__).resolve().parents[2]
