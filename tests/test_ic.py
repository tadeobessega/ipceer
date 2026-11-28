import numpy as np
import polars as pl

from ipceer import ic
from ipceer.config import REGIONES


def test_replicas_reproduce_puntual_y_dan_dispersion():
    rng = np.random.default_rng(0)
    filas = []
    for reg in REGIONES:
        for cad in range(6):
            for prod in range(40):
                filas.append({"region": reg, "codigo": "01.1.1", "id_comercio": cad, "id_producto": prod,
                              "lr": float(np.log(1.01) + rng.normal(0, 0.01) + 0.002 * cad)})
    pares = pl.DataFrame(filas)
    pond = {("01.1.1", r): 1.0 for r in REGIONES}
    wr = {r: 1.0 for r in REGIONES}
    out = ic._replicas(pares, "id_comercio", pond, wr, 8, 200, np.random.default_rng(1))
    esperado = (np.exp(pares.filter(pl.col("region") == "GBA")["lr"].mean()) - 1) * 100
    assert abs(out["GBA"][0] - esperado) < 1e-9
    assert out["GBA"][1:].std() > 0
    assert "Nacional" in out
