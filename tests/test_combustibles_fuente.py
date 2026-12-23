"""D-91: Energía mudó el dataset de precios y volúmenes, y "Precios en surtidor" casi no se actualiza."""
import gzip
import os
import shutil
import time
from datetime import date, timedelta
from pathlib import Path

import polars as pl
import pytest

from ipceer import combustibles as c
from ipceer.config import cargar_config

REPO = Path(__file__).resolve().parents[1]
CAB = ("fecha,periodo,operador,nro_inscripcion,bandera,fecha_de_baja,cuit,tipo_negocio,direccion,localidad,provincia,producto,"
       "canal_de_comercializacion,precio_sin_impuestos,precio_con_impuestos,volumen,precio_surtidor,no_movimientos")


@pytest.fixture()
def cfg(tmp_path):
    shutil.copytree(REPO / "config", tmp_path / "config")
    return cargar_config(tmp_path)


def _fila(mes, est, prod, precio, vol=10.0, canal="Al público"):
    return (f'{mes}-28,{mes.replace("-", "/")},ESTACION {est},{est},PUMA,,30-0-0,"Bocas de expendio (venta por menor), duales",'
            f"Av. Mosconi {est},LOMAS DEL MIRADOR,BUENOS AIRES,{prod},{canal},1.0,1.0,{vol},{precio},NO")


def test_lee_el_formato_nuevo_y_gana_el_archivo_nuevo(cfg):
    """El CSV nuevo trae el precio en `precio_surtidor`; si un mes está en el archivo viejo y en el nuevo,
    vale el nuevo. Solo cuenta la venta al público."""
    dv = c.directorio(cfg) / "volumenes"
    dv.mkdir()
    (dv / "3cbdd364-a12c-46b7-b791-dd8e8bcfb32d.csv").write_text(
        "\n".join([CAB, _fila("2026-10", 1376, "Nafta (súper) entre 92 y 95 Ron", 2000)]) + "\n", encoding="utf-8")
    (dv / "8bce8a6b-ace4-47cc-955e-4e8d449da229.csv").write_text("\n".join([
        CAB, _fila("2026-10", 1376, "Nafta (súper) entre 92 y 95 Ron", 2010),
        _fila("2026-11", 1376, "Nafta (súper) entre 92 y 95 Ron", 2030),
        _fila("2026-11", 1376, "Nafta (súper) entre 92 y 95 Ron", 1500, canal="Mayorista")]) + "\n", encoding="utf-8")
    p = pl.read_parquet(c.procesar(cfg)).sort("mes_id")
    assert p.select("mes_id", "precio", "prod").rows() == [("2026-10", 2010.0, "nafta_super"), ("2026-11", 2030.0, "nafta_super")]


def _catalogo(*rs):
    return [{"id": i, "nombre": n, "url": f"u/{i}", "modificado": m} for i, n, m in rs]


def test_no_vuelve_a_bajar_los_anios_cerrados(cfg, monkeypatch):
    dv = c.directorio(cfg) / "volumenes"
    dv.mkdir()
    viejo = dv / "d6ecf302-viejo.csv"
    viejo.write_text("x")
    t = time.mktime(date(2026, 11, 25).timetuple())
    os.utime(viejo, (t, t))
    bajados = []
    monkeypatch.setattr(c, "_bajar_grande", lambda url, destino: (bajados.append(url), destino.write_text("x")))
    cat = _catalogo(("a", "Precios EESS 2016", "2026-11-06T17:16:21"), ("b", "Precios EESS 2025", "2026-12-21T16:13:51"))
    monkeypatch.setattr(c, "_recursos_volumenes", lambda: cat)
    assert c.descargar(cfg) == [] and bajados == ["u/b"]       # 2016 ya está con el id viejo
    assert c.descargar(cfg) == [] and bajados == ["u/b"]       # nada cambió
    cat[1]["modificado"] = "2027-01-20T10:00:00"
    assert c.descargar(cfg) == [] and bajados == ["u/b", "u/b"]
    monkeypatch.setattr(c, "_recursos_volumenes", lambda: [])  # el dataset desapareció: tiene que avisar
    assert c.descargar(cfg)


def test_bajada_que_se_corta_sigue_donde_quedo(cfg, monkeypatch, tmp_path):
    cuerpo = bytes(range(256)) * 40
    pedidos = []

    class R:
        def __init__(self, desde):
            self.desde, self.status_code = desde, 206 if desde else 200
            self.headers = {"Content-Length": str(len(cuerpo) - desde)}

        def raise_for_status(self):
            pass

        def iter_content(self, n):
            yield cuerpo[self.desde:self.desde + 4000]
            if not self.desde:
                raise c.requests.ConnectionError("se cortó")
            yield cuerpo[self.desde + 4000:]

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    def get(url, headers=None, **kw):
        desde = int((headers or {}).get("Range", "bytes=0-").split("=")[1].rstrip("-"))
        pedidos.append(desde)
        return R(desde)

    monkeypatch.setattr(c.requests, "get", get)
    monkeypatch.setattr(c.time, "sleep", lambda s: None)
    destino = tmp_path / "x.csv"
    c._bajar_grande("u", destino)
    assert pedidos == [0, 4000] and destino.read_bytes() == cuerpo


def _surtidor(cfg, desde, dias, actualiza):
    """Copias diarias con 40 estaciones de CABA; `actualiza(est, dia)` dice si ese día informa un precio nuevo."""
    d = c.directorio(cfg) / "surtidor"
    d.mkdir()
    prods = ["Nafta (súper) entre 92 y 95 Ron", "Nafta (premium) de más de 95 Ron", "Gas Oil Grado 2", "Gas Oil Grado 3", "GNC"]
    estado = {(e, p): [1000.0, desde - timedelta(days=20)] for e in range(40) for p in prods}
    for k in range(dias):
        dia = desde + timedelta(days=k)
        for (e, p), v in estado.items():
            if actualiza(e, dia):
                v[0], v[1] = v[0] * 1.01, dia
        filas = ["idempresa,provincia,producto,tipohorario,precio,fecha_vigencia,latitud,longitud"] + [
            f"{e},CAPITAL FEDERAL,{p},Diurno,{v[0]:.2f},{v[1]} 08:00:00,-34.60,-58.42" for (e, p), v in estado.items()]
        (d / f"{dia}.csv.gz").write_bytes(gzip.compress("\n".join(filas).encode()))


def test_surtidor_sin_actualizar_no_es_variacion_cero(cfg):
    """Semanas 42 a 47: las estaciones informan hasta la 45 (una de cada siete por día) y después dejan de
    hacerlo. Las que nadie actualiza quedan sin dato, no en cero."""
    lunes = date.fromisocalendar(2026, 42, 1)
    corte = date.fromisocalendar(2026, 46, 1)
    _surtidor(cfg, lunes, 6 * 7, lambda e, dia: dia < corte and (dia - lunes).days % 7 == e % 7)
    r = c.surtidor_relativos(cfg, "semanal").filter(pl.col("region") == "GBA").sort("periodo")
    assert r["periodo"].to_list() == ["2026-W43", "2026-W44", "2026-W45"]
    assert all(0.009 < x < 0.011 for x in r["logrel"])
