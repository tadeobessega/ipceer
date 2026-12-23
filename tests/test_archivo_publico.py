"""D-89: archivo público de SEPA (.tar.zst por día) y su bajada reanudable."""
import hashlib
import io
import shutil
import sys
import tarfile
import zipfile
from datetime import date
from pathlib import Path

import polars as pl
import pytest
import zstandard

sys.path.insert(0, str(Path(__file__).parent))
from sintetico import generar_dia  # noqa: E402

from ipceer import archivo_publico, lectura  # noqa: E402
from ipceer.config import cargar_config  # noqa: E402

REPO = Path(__file__).resolve().parents[1]


@pytest.fixture()
def cfg(tmp_path):
    shutil.copytree(REPO / "config", tmp_path / "config")
    return cargar_config(tmp_path)


def _a_tar_zst(ruta_zip: Path, destino: Path, abrir_internos: bool) -> Path:
    """Reempaqueta un zip diario como el archivo público: los csv sueltos o los zips de cada comercio."""
    crudo = io.BytesIO()
    with zipfile.ZipFile(ruta_zip) as z, tarfile.open(fileobj=crudo, mode="w") as t:
        def poner(nombre, datos):
            info = tarfile.TarInfo(nombre)
            info.size = len(datos)
            t.addfile(info, io.BytesIO(datos))
        for nombre in z.namelist():
            if not abrir_internos:
                poner(f"./{nombre}", z.read(nombre))
                continue
            with zipfile.ZipFile(io.BytesIO(z.read(nombre))) as zi:
                for n in zi.namelist():
                    poner(f"./{nombre.removesuffix('.zip')}/{n}", zi.read(n))
    destino.write_bytes(zstandard.ZstdCompressor().compress(crudo.getvalue()))
    return destino


@pytest.mark.parametrize("abrir_internos", [True, False])
def test_mismo_panel_que_el_zip(cfg, tmp_path, abrir_internos):
    d = date(2026, 10, 7)
    z = generar_dia(d, tmp_path / "z")
    orden = ["id_comercio", "id_bandera", "id_producto", "region"]
    a = pl.read_parquet(lectura.procesar_zip_diario(z, d, cfg, geo=False)).sort(orden)
    t = _a_tar_zst(z, tmp_path / "dia.tar.zst", abrir_internos)
    b = pl.read_parquet(lectura.procesar_zip_diario(t, d, cfg, geo=False)).sort(orden)
    assert a.height > 100 and a.equals(b)


class _Respuesta:
    def __init__(self, cuerpo=b"", datos=None, largo=None):
        self.cuerpo, self.datos = cuerpo, datos
        self.headers = {"Content-Length": str(len(cuerpo) if largo is None else largo)}

    def raise_for_status(self):
        pass

    def json(self):
        return self.datos

    def iter_content(self, chunk_size):
        yield from (self.cuerpo[i:i + 1000] for i in range(0, len(self.cuerpo), 1000))

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def test_bajada_reanudable(cfg, monkeypatch):
    bueno = zstandard.ZstdCompressor().compress(b"x" * 5000)
    copia = lambda dia, link, visto="2026-01-01", aviso="": {"link": link, "firstSeenAt": visto, "warnings": aviso}  # noqa: E731
    indice = {
        "2026-01-01": [copia("01", "b/01")],
        "2026-01-02": [copia("02", "b/02")],                                      # ya está como zip oficial
        "2026-01-03": [copia("03", "b/03-chico", aviso="archivo demasiado chico")],  # no sirve
        "2026-01-04": [copia("04", "b/04-viejo"), copia("04", "b/04-corto", "2026-02-01")],
        "2026-01-05": [copia("05", "b/05")],
    }
    pedidos = []

    def get(url, **kw):
        if url == archivo_publico.INDICE:
            return _Respuesta(datos=indice)
        pedidos.append(url)
        if url == "b/04-corto":
            return _Respuesta(bueno, largo=len(bueno) + 1)  # llega cortado: se usa la otra copia
        if url == "b/01":
            return _Respuesta(b"<html>error</html>")         # no es un zstd
        return _Respuesta(bueno)

    monkeypatch.setattr(archivo_publico.requests, "get", get)
    (cfg.ruta("crudos") / "sepa_2026-01-02.zip").write_bytes(b"zip")
    e = archivo_publico.bajar(cfg, libre_gb=0, pausa=0)
    assert pedidos == ["b/05", "b/04-corto", "b/04-viejo", "b/01"]  # del más nuevo al más viejo
    assert e["bajados_ahora"] == 2 and e["faltan"] == 1 and e["fallas"] == ["2026-01-01"] and e["dias_publicados"] == 4
    h = archivo_publico.carpeta(cfg)
    assert sorted(p.name for p in h.glob("*.tar.zst*")) == ["sepa_2026-01-04.tar.zst", "sepa_2026-01-05.tar.zst"]
    lineas = (h / "manifiesto.csv").read_text().splitlines()
    assert len(lineas) == 3 and hashlib.sha256(bueno).hexdigest() in lineas[1]
    # segunda corrida: solo pide lo que falta; sin lugar en el disco no baja nada
    pedidos.clear()
    assert archivo_publico.bajar(cfg, libre_gb=0, pausa=0)["bajados_ahora"] == 0 and pedidos == ["b/01"]
    pedidos.clear()
    e = archivo_publico.bajar(cfg, libre_gb=10**9, pausa=0)
    assert not pedidos and e["motivo"].startswith("disco")
