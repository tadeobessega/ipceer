import math
import shutil
import sys
from datetime import date
from pathlib import Path

import polars as pl
import pytest

sys.path.insert(0, str(Path(__file__).parent))
from sintetico import generar_rango, ponderadores_ficticios  # noqa: E402

from ipceer import indice, lectura, panel, resumen  # noqa: E402
from ipceer.clasificador import Clasificador  # noqa: E402
from ipceer.config import cargar_config  # noqa: E402
from ipceer.descarga import fecha_de_zip, zips_sin_procesar  # noqa: E402
from ipceer.regiones import asignar_regiones  # noqa: E402

REPO = Path(__file__).resolve().parents[1]


def _sin_recorte(raiz):
    """Los datos sintéticos son de otras fechas: sin el recorte del tramo publicado del tablero."""
    c = raiz / "config" / "config.yaml"
    c.write_text("".join(l for l in c.read_text(encoding="utf-8").splitlines(True)
                         if "publicado_desde_" not in l and "nivel_general_desde_" not in l), encoding="utf-8")



@pytest.fixture(scope="module")
def cfg(tmp_path_factory):
    raiz = tmp_path_factory.mktemp("repo")
    shutil.copytree(REPO / "config", raiz / "config")
    _sin_recorte(raiz)
    shutil.copytree(REPO / "web", raiz / "web")
    ponderadores_ficticios(raiz / "config" / "ponderadores_clase.csv")
    c = cargar_config(raiz)
    generar_rango(date(2026, 8, 31), date(2026, 10, 14), c.ruta("crudos"), solo_habiles=True)
    for z in zips_sin_procesar(c):
        lectura.procesar_zip_diario(z, fecha_de_zip(z), c)
    for f in ("semanal", "mensual"):
        panel.actualizar_paneles(c, f)
    return c


def test_clasificador_casos_dificiles():
    cl = Clasificador.desde_archivos(REPO / "config" / "clasificador.yaml")
    casos = {
        "Jabon en Polvo Ariel 800 gr": "05.6.1",
        "Jabon de Tocador Dove 90 gr": "12.1.3",
        "Chocolate con Leche Milka 100 gr": "01.1.8",
        "Leche Entera La Serenisima 1 lt": "01.1.4",
        "Dulce de Leche Clasico 400 gr": "01.1.4",
        "Alfajor de Dulce de Leche": "01.1.8",
        "Fideos al Huevo Tallarines 500 gr": "01.1.1",
        "Atun al Natural en Agua 170 gr": "01.1.3",
        "Agua Mineral sin Gas 2 lt": "01.2.2",
        "Cerveza sin Alcohol 473 ml": "01.2.2",
        "Vinagre de Vino 500 ml": "01.1.9",
        "Vino Tinto Malbec 750 ml": "02.1.2",
        "Fernet Branca 750 ml": "02.1.1",
        "Cerveza Rubia Lata 473 ml": "02.1.3",
        "Alimento para Perros Adultos 3 kg": "09.3.4",
        "Aceite de Girasol 1.5 lt": "01.1.5",
        "Crema Dental Colgate 90 gr": "12.1.3",
        "Crema de Leche 200 ml": "01.1.4",
        "Yerba Mate con Palo 1 kg": "01.2.1",
        "Milanesas de Soja 4 un": "01.1.7",
        "Caldo de Gallina 6 cubos": "01.1.9",
        "Papel Higienico Doble Hoja 4 un": "12.1.3",
        "Rollo de Cocina 3 un": "05.6.1",
        # descripciones reales de SEPA (oct-2026), con abreviaturas
        "ARBANIT ALF DDL 50G": "01.1.8",
        "ILOLAY YOG NAT 350GR": "01.1.4",
        "VACALIN DDL LIGH400G": "01.1.4",
        "AXE DEO BS MUSK 150M": "12.1.3",
        "YERBA L.TRANQUERA X1KG.ESPECIAL": "01.2.1",
        "SAL FINA CELUSAL X250G.SALERO": "01.1.9",
        "VINO UVITA X1L.BLANCO": "02.1.2",
        "MAYONESA CADA DIA X2.900ML": "01.1.9",
    }
    errores = {d: (cl.clasificar_texto(d), c) for d, c in casos.items() if cl.clasificar_texto(d) != c}
    assert not errores, errores


def test_propagacion_por_ean():
    cl = Clasificador.desde_archivos(REPO / "config" / "clasificador.yaml")
    df = pl.DataFrame({"id_producto": ["779001", "779001", "779002"], "es_ean": ["1", "1", "0"],
                       "descripcion": ["Galletitas Dulces Vainilla 300 g", "XYZ VAI 300G", "XYZ VAI 300G"]})
    assert cl.clasificar(df)["clase"].to_list() == ["01.1.1", "01.1.1", "sin_clasificar"]


def test_regiones(cfg):
    suc = pl.DataFrame({
        "sucursales_provincia": ["AR-B", "AR-B", "AR-C", "AR-X", "AR-B", "Mendoza"],
        "sucursales_latitud": ["-34.65", "-34.92", "-34.6", "-31.4", None, None],
        "sucursales_longitud": ["-58.62", "-57.95", "-58.4", "-64.2", None, None],
        "sucursales_localidad": ["Moron", "La Plata", "CABA", "Cordoba", "Castelar", "Godoy Cruz"],
    })
    reg = asignar_regiones(suc, cfg)["region"].to_list()
    assert reg == ["GBA", "Pampeana", "GBA", "Pampeana", "GBA", "Cuyo"]


def test_resolver_codigo():
    cods = {"01.1.1", "02.1", "05", "12.1.3"}
    assert indice.resolver_codigo("01.1.1", cods) == "01.1.1"
    assert indice.resolver_codigo("02.1.1", cods) == "02.1"
    assert indice.resolver_codigo("05.6.1", cods) is None  # nunca sube a división
    assert indice.resolver_codigo("09.3.4", cods) is None


def test_paneles(cfg):
    sem = sorted(p.stem for p in cfg.ruta("panel_semanal").glob("*.parquet"))
    men = sorted(p.stem for p in cfg.ruta("panel_mensual").glob("*.parquet"))
    assert men == ["2026-08", "2026-09", "2026-10"]
    assert sem[0] == "2026-W36" and len(sem) == 7
    p = pl.read_parquet(cfg.ruta("panel_semanal") / "2026-W37.parquet")
    assert p["dias_con_datos"][0] == 5 and p["dias_periodo"][0] == 7  # solo días hábiles


def test_indices(cfg):
    m = indice.calcular(cfg, "mensual")["indices"]
    tot = m.filter(pl.col("region") == "Nacional", pl.col("codigo") == "TOTAL").sort("periodo")
    sep = tot.filter(pl.col("periodo") == "2026-09")["var_pct"][0]
    assert 1.0 < sep < 3.5  # tendencias sintéticas entre 1,2% y 4% mensual (precios pegajosos)
    carnes = m.filter(pl.col("region") == "Nacional", pl.col("codigo") == "01.1.2", pl.col("periodo") == "2026-10")
    frutas = m.filter(pl.col("region") == "Nacional", pl.col("codigo") == "01.1.6", pl.col("periodo") == "2026-10")
    assert carnes["var_pct"][0] > frutas["var_pct"][0]
    s = indice.calcular(cfg, "semanal")
    assert s["indices"].filter(pl.col("periodo") == "2026-W42")["parcial"].all()
    assert set(s["cobertura"]["region"]) >= {"Nacional", "GBA"}


def test_mensualizacion_y_proyeccion(cfg):
    assert resumen.mensualizar(1.0, 7) == pytest.approx((1.01 ** (365.25 / 12 / 7) - 1) * 100)
    s = indice.calcular(cfg, "semanal")["indices"]
    serie = resumen.serie_semanal(s.filter(pl.col("region") == "Nacional", pl.col("codigo") == "TOTAL"))
    assert serie[4]["prom4"] is not None and serie[2]["prom4"] is None
    p = resumen.proyeccion_mes(serie, "2026-10")
    # W40 (jueves 1/10), W41 y W42 (en curso) caen en octubre
    assert p["semanas_mes"] == 5 and p["semanas_observadas"] == 3
    assert p["arrastre"] <= p["proyeccion"]


def test_salto_wayback(tmp_path):
    """Una semana suelta de abril de 2025 (como la de la Wayback Machine) y semanas de 2026."""
    raiz = tmp_path / "repo"
    shutil.copytree(REPO / "config", raiz / "config")
    _sin_recorte(raiz)
    shutil.copytree(REPO / "web", raiz / "web")
    ponderadores_ficticios(raiz / "config" / "ponderadores_clase.csv")
    c = cargar_config(raiz)
    generar_rango(date(2017, 3, 6), date(2017, 3, 19), c.ruta("crudos"))
    generar_rango(date(2025, 4, 21), date(2025, 4, 27), c.ruta("crudos"))
    generar_rango(date(2026, 9, 7), date(2026, 9, 20), c.ruta("crudos"))
    for z in zips_sin_procesar(c):
        lectura.procesar_zip_diario(z, fecha_de_zip(z), c)
    panel.actualizar_paneles(c, "semanal")
    s = indice.calcular(c, "semanal")["indices"]
    tot = s.filter(pl.col("region") == "Nacional", pl.col("codigo") == "TOTAL").sort("periodo")
    assert tot["periodo"].to_list() == ["2017-W10", "2017-W11", "2025-W17", "2026-W37", "2026-W38"]
    assert tot["tramo"].to_list() == [0, 0, 1, 1, 1]  # 2017 -> 2025: más de 24 meses, tramo nuevo
    assert tot["indice"][2] == 100  # el tramo nuevo arranca en 100
    assert tot["salto"].to_list() == [False, False, False, True, False]
    assert tot["var_pct"][2] is None and tot["var_pct"][3] is None and tot["var_pct"][4] is not None
    assert 20 < tot["var_salto_pct"][3] < 60  # ~16,5 meses a ~2,3% mensual
    sal = resumen.saltos(tot.filter(pl.col("tramo") == 1), "semanal")
    assert len(sal) == 1 and 1.5 < sal[0]["var_mensual"] < 3.5


def test_historico_zenodo(tmp_path, monkeypatch):
    """Un día con el formato de la base de Zenodo se convierte al panel diario."""
    import gzip
    from ipceer import historico
    raiz = tmp_path / "repo"
    shutil.copytree(REPO / "config", raiz / "config")
    _sin_recorte(raiz)
    c = cargar_config(raiz)
    src = tmp_path / "src"
    src.mkdir()
    def gz(nombre, texto):
        with gzip.open(src / nombre, "wt", encoding="utf-8") as f:
            f.write(texto)
    gz("sucursales.csv.gz", "comercio_id,bandera_id,sucursal_id,sucursal_provincia,sucursal_localidad,sucursal_latitud,sucursal_longitud\r\n"
       "8,1,3,AR-X,CORDOBA,-31.36,-64.16\r\n10,1,1,AR-C,CABA,-34.6,-58.4\r\n")
    gz("productos.csv.gz", "producto_sepa_id,producto_ean,producto_descripcion,producto_cantidad_presentacion,"
       "producto_unidad_medida_presentacion,producto_marca,categoria_secom_id,categoria_rubro_id,categoria_rubro_desc,"
       "categoria_categ_id,categoria_categ_desc,categoria_subcateg_id,categoria_subcateg_desc,categoria_requerido,categoria_ean\r\n"
       '7790480089390,t,"Yerba Mate La Tranquera 1 Kg",1,KG,"LA TRANQUERA",1,2,Almacén,12,"Infusiones",8,"Yerba",t,t\r\n')
    gz("precios.csv.gz", "comercio_id,bandera_id,sucursal_id,producto_sepa_id,precio_lista,precio_unitario_promo1,precio_unitario_promo2,precio_fecha\r\n"
       "8,1,3,7790480089390,40.5,NaN,NaN,736755\r\n10,1,1,7790480089390,42,35.0,NaN,736755\r\n")
    monkeypatch.setattr(historico, "_bajar", lambda url, destino, *a, **k: shutil.copy(src / f"{url}.csv.gz", destino))
    d = date(2017, 3, 1)
    tmp = tmp_path / "tmp"
    tmp.mkdir()
    ruta = historico.procesar_dia(d, {t: t for t in ("sucursales", "productos", "precios")}, c, tmp)
    p = pl.read_parquet(ruta).sort("region")
    assert p["region"].to_list() == ["GBA", "Pampeana"]
    assert p["precio_lista"].to_list() == pytest.approx([42.0, 40.5]) and p["precio_efectivo"][0] == pytest.approx(35.0)
    assert p["es_ean"][0] == "1" and p["cantidad"][0] == "1.0"
    cl = Clasificador.desde_archivos(REPO / "config" / "clasificador.yaml").clasificar(p)
    assert cl["clase"][0] == "01.2.1"


def test_indicadores_y_hilo(cfg):
    from ipceer import hilo, indicadores, resumen
    sem = indice.calcular(cfg, "semanal")
    ind = indicadores.calcular(cfg)
    # rotación: porcentajes coherentes y con precios pegajosos no cambia todo
    rot = [r for r in ind["rotacion"] if r["region"] == "Nacional" and r["codigo"] == "TOTAL"]
    assert rot
    for r in rot:
        assert r["sube"] + r["baja"] + r["igual"] == pytest.approx(100)
        assert 0 < r["cambia"] < 100
    # cadenas: en GBA la más barata es la mayorista sintética (nivel 0,91) y la más cara Express Tres (1,09)
    ult = ind["semanas"][-1]
    gba = sorted([c for c in ind["cadenas"] if c["region"] == "GBA" and c["semana"] == ult], key=lambda c: c["nivel"])
    assert gba[0]["cadena"] == "Mayorista Cinco" and gba[-1]["cadena"] == "Express Tres"
    assert gba[-1]["nivel"] / gba[0]["nivel"] == pytest.approx(1.09 / 0.91, rel=0.03)
    # regiones: Patagonia es la más cara
    reg = sorted([r for r in ind["regiones"] if r["semana"] == ult], key=lambda r: r["nivel"])
    assert reg[-1]["region"] == "Patagonia"
    # CBA: costo positivo, ranking con la mayorista primero
    cba = [c for c in ind["cba"]["cadenas"] if c["region"] == "GBA" and c["semana"] == ult and c["en_ranking"]]
    assert cba and min(cba, key=lambda c: c["costo"])["cadena"] == "Mayorista Cinco"
    # hilo
    datos = resumen.armar_datos(cfg, None, sem["indices"], sem["cobertura"], indicadores=ind)
    # D-84 y D-85: categorías e incidencias; las incidencias suman la variación del agregado
    nac = datos["series"]["Nacional"]
    assert {"NUC", "BIE"} <= set(nac)
    inc = datos["incidencias"]["Nacional"]["TOTAL"]["semanal"][-1]
    tot = next(x for x in nac["TOTAL"]["semanal"] if x["semana"] == inc["periodo"])["var"]
    for ap in ("items", "categorias", "bys"):
        assert sum(i["inc"] for i in inc[ap]) == pytest.approx(tot, abs=0.02)
    assert inc["difusion"]["clases"] >= inc["difusion"]["suben"] + inc["difusion"]["bajan"]
    h = hilo.armar(cfg, datos, sem["indices"], datos["indicadores"])
    assert h["tuits"][0]["texto"].startswith("El ipceer midió una inflación semanal de bienes del ")
    assert "—" not in "".join(t["texto"] for t in h["tuits"])
    assert not any(t["imagen"] == "cadenas" for t in h["tuits"])
    todos = hilo.armar_todos(cfg, datos, sem["indices"], datos["indicadores"])
    assert set(todos["indices"]) <= {"alimentos", "general"} and todos["tuits"]


def test_combustibles(cfg):
    from ipceer import combustibles
    from sintetico_combustibles import csv_precios, geometria
    d = combustibles.directorio(cfg)
    cajas = geometria(d / "geo")
    csv_precios(d / "precios-y-volumenes.csv", cajas)
    combustibles.procesar(cfg)
    datos, idx = combustibles.construir(cfg)
    # índice: 2,5% mensual de tendencia más saltos semestrales del 4%
    nac = idx.filter(pl.col("region") == "Nacional").sort("periodo")
    v = nac.filter(pl.col("periodo") == "2024-03")["var_pct"][0]
    assert 2.0 < v < 3.2
    assert set(idx["region"].unique()) >= {"GBA", "Pampeana", "Cuyo", "Patagonia", "Nacional"}
    # niveles: Chubut más caro que CABA en nafta súper; y se abarata en términos relativos
    pr = datos["provincias"]
    p0 = pr["26"]["nafta_super"]["p"][0] / pr["02"]["nafta_super"]["p"][0]
    p1 = pr["26"]["nafta_super"]["p"][-1] / pr["02"]["nafta_super"]["p"][-1]
    assert p0 > 1.05 and p1 < p0
    # departamentos asignados por coordenadas y geometría para el mapa
    assert len(datos["departamentos"]) == 15 and len(datos["geo"]["departamentos"]) == 15
    assert datos["sin_departamento_pct"] == 0


def test_regulados_no_completa_meses(tmp_path):
    """Un mes sin tarifa registrada corta la serie: no hay variación inventada."""
    from ipceer import externos
    cfg = cargar_config(Path(__file__).resolve().parents[1])
    idx = externos.indice_regulados(cfg)
    nac = idx.filter(pl.col("region") == "Nacional").sort("periodo")
    # agosto 2026 no está registrado: septiembre no tiene variación y empieza un tramo nuevo
    sep = nac.filter(pl.col("periodo") == "2026-09").row(0, named=True)
    assert sep["var_pct"] is None
    assert "2026-08" not in nac["periodo"].to_list()


def test_web_excluir_divisiones(tmp_path):
    """D-52: los precios web se suman al panel salvo las divisiones excluidas (alimentos)."""
    import polars as pl
    from ipceer import indice
    base = {c: ["x"] for c in indice.CLAVE}
    def panel(clase):
        return pl.DataFrame({**base, "clase": [clase], "precio_lista": [10.0], "n_dias": [7], "dias_con_datos": [7], "n_sucursales": [1.0]})
    (tmp_path / "semanal").mkdir(); (tmp_path / "web_semanal").mkdir()
    panel("03.1.2").write_parquet(tmp_path / "semanal" / "2026-W47.parquet")
    pl.concat([panel("03.1.2"), panel("01.1.1")]).write_parquet(tmp_path / "web_semanal" / "2026-W47.parquet")
    mapa = {"03.1.2": "03.1.2", "01.1.1": "01.1.1"}
    r = tmp_path / "semanal" / "2026-W47.parquet"
    assert indice._cargar(r, "precio_lista", mapa, web=True)["clase"].to_list().count("01.1.1") == 1
    d = indice._cargar(r, "precio_lista", mapa, web=True, web_excluir=("01",))
    assert "01.1.1" not in d["clase"].to_list() and d["clase"].to_list().count("03.1.2") == 2


def test_servicios_devengado_semanal():
    """D-53: un aumento del 10% vigente desde el martes 1/12/2026 entra 6/7 en la semana 49 y el
    resto en la 50; la variación de las dos semanas compone el 10%."""
    import math
    import polars as pl
    from ipceer import servicios
    m = pl.DataFrame({"periodo": ["2026-11", "2026-12"], "codigo": ["04.5.1"] * 2, "region": ["GBA"] * 2,
                      "logrel": [0.0, math.log(1.1)], "fuente": ["tarifas"] * 2})
    w = {p: lr for p, lr in servicios._a_semanas(m).select("periodo", "logrel").iter_rows()}
    # D-90: las semanas sin aumento van en cero, no faltan; la 53 termina en enero, que todavía no tiene dato
    assert set(w) == {f"2026-W{k}" for k in range(45, 53)}
    assert {k for k, v in w.items() if v} == {"2026-W49", "2026-W50"}
    assert abs(math.exp(w["2026-W49"]) - (1 + 0.1 * 6 / 7)) < 1e-9
    assert abs(math.exp(sum(w.values())) - 1.1) < 1e-9
    # sin el dato de noviembre no se inventa un cero en sus semanas
    solo_dic = servicios._a_semanas(m.filter(pl.col("periodo") == "2026-12"))
    assert solo_dic["periodo"].sort().to_list() == ["2026-W50", "2026-W51", "2026-W52"]


def test_restaurantes_con_bienes():
    """D-55: restaurantes toma la variación de los bienes del mismo período y región."""
    import math
    import polars as pl
    from ipceer import servicios
    b = pl.DataFrame({"periodo": ["2026-W47"] * 3, "codigo": ["TOTAL", "TOTAL", "01"], "region": ["GBA", "Nacional", "GBA"],
                      "var_pct": [0.5, 0.4, 0.3]})
    r = servicios.restaurantes(b)
    assert r.height == 1 and r["codigo"][0] == "11.1" and abs(math.exp(r["logrel"][0]) - 1.005) < 1e-12


def test_telefonia_parser():
    """D-57: precio de lista (tachado), promo y sin impuestos con su tarjeta."""
    from ipceer import telefonia as t
    html = ('<div><h3>Plan 10 GB</h3><s>$ 46.590</s><span>$ 32.613</span><small>Precio sin impuestos: $ 26.952</small></div>'
            '<div><h3>Fibra 600 megas</h3><del>$83.898</del> $22.000</div>')
    p = t.precios(t.texto(html))
    assert [(x["precio"], x["antes"], x["sin_impuestos"]) for x in p] == [
        (46590, True, False), (32613, False, False), (26952, False, True), (83898, True, False), (22000, False, False)]
    assert p[3]["contexto"] == "Fibra 600 megas" and t._clase("hogar", p[3]["contexto"]) == "08.3.3"


def test_telefonia_promo_que_pierde_el_tachado():
    """D-90: si la página saca el precio de lista y deja el mismo precio promocional, no hay baja."""
    from ipceer.telefonia import precio_comparable
    def serie(*pares):
        g = pl.DataFrame({"clave": ["a"] * len(pares), "fecha": [date(2026, 12, 1 + i) for i in range(len(pares))],
                          "lista": [x[0] for x in pares], "visible": [x[1] for x in pares]},
                         schema={"clave": pl.Utf8, "fecha": pl.Date, "lista": pl.Float64, "visible": pl.Float64})
        return [round(x) for x in precio_comparable(g)["precio"]]
    assert serie((31530, 15765), (None, 15765), (None, 15765)) == [31530] * 3  # sacan el "Antes $31.530"
    assert serie((None, 31530), (31530, 15765), (None, 31530)) == [31530] * 3  # empieza y termina la promo
    assert serie((31530, 15765), (34000, 17000)) == [31530, 34000]             # sube el de lista
    assert serie((31530, 15765), (None, 17342)) == [31530, 34684]              # sin lista, sube 10% el visible


def test_clase_sin_datos_no_contagia(cfg):
    """D-90: un período sin ninguna clase con datos (0/0) es un faltante de ese período, no un NaN que
    vacía todos los siguientes."""
    x = indice.calcular(cfg, "semanal", estratificar=False, populares=None, directo=False)["indices"]
    ps = sorted(x["periodo"].unique().to_list())
    lr = pl.DataFrame({"periodo": ps[2:], "codigo": ["04.5.1"] * len(ps[2:]), "region": ["GBA"] * len(ps[2:]),
                       "logrel": [0.01] * len(ps[2:]), "fuente": ["prueba"] * len(ps[2:])})
    pond = pl.read_csv(cfg.dir_config / "ponderadores_clase.csv", schema_overrides={"codigo": pl.Utf8})
    antes = (cfg.dir_config / "ponderadores_clase.csv").read_text(encoding="utf-8")
    try:
        (cfg.dir_config / "ponderadores_clase.csv").write_text(
            antes + "04.5.1,Electricidad," + ",".join(["2.0"] * (len(pond.columns) - 2)) + "\n", encoding="utf-8")
        y = indice.calcular(cfg, "semanal", estratificar=False, populares=None, directo=False, extra=lr)["indices"]
    finally:
        (cfg.dir_config / "ponderadores_clase.csv").write_text(antes, encoding="utf-8")
    c = y.filter((pl.col("codigo") == "04.5.1") & (pl.col("nivel") == "clase") & (pl.col("region") == "GBA")).sort("periodo")
    assert not c["indice"].is_nan().any() and not c["var_pct"].is_nan().any()
    assert abs(c.filter(pl.col("periodo") == ps[-1])["var_pct"][0] - (math.exp(0.01) - 1) * 100) < 1e-3


def test_modelos_d62_en_el_indice(cfg, monkeypatch):
    """D-62: restaurantes y educación entran al nivel general con los modelos, con los insumos propios."""
    import math
    from ipceer import cli, modelos
    monkeypatch.setitem(cfg["indice"], "modelos", {**cfg["indice"]["modelos"], "desde_mes": "2026-09"})
    monkeypatch.setattr(modelos, "salarios", lambda c: {"gastro": {f"2026-{m:02d}": 3.0 for m in range(1, 11)},
                                                        "paritarias": {f"2026-{m:02d}": 2.0 for m in range(1, 11)},
                                                        "encargados": {"2026-09": 1.5}})
    monkeypatch.setattr(modelos, "_indec", lambda c: {})
    from ipceer import ipcba
    monkeypatch.setattr(ipcba, "variaciones", lambda c, a: {"2026-07": 2.0, "2026-08": 4.0})
    rp = cfg.dir_config / "ponderadores_clase.csv"
    orig = rp.read_text(encoding="utf-8")
    rp.write_text(orig + "".join(f'{c},"{n}",{w},{w},{w},{w},{w},{w}\n' for c, n, w in [
        ("11.1", "Restaurantes y comidas fuera del hogar", 9.0), ("10.1", "Educación primaria", 1.0),
        ("10.2", "Educación secundaria", 0.5), ("10.3", "Postsecundaria", 0.5), ("10.5", "Otra", 0.5),
        ("04.1.3", "Gastos comunes", 2.0), ("09.6", "Paquete turístico", 0.5)]), encoding="utf-8")
    try:
        ext, info = cli._modelos_d62(cfg, {}, {"mensual": None, "semanal": None})
        m = ext["mensual"]
        assert set(m["codigo"]) == {"11.1", "10.1", "10.2", "10.3", "10.5", "04.1.3", "09.6", "11.2",
                                   "06.2.1", "06.2.2", "06.2.3"} and set(m["periodo"]) == {"2026-09", "2026-10"}
        fu = dict(m.filter(pl.col("codigo") == "04.1.3").select("periodo", "fuente").unique().iter_rows())
        assert fu == {"2026-09": "modelo_expensas", "2026-10": "modelo_expensas_sin_paritaria"}  # D-64
        base = indice.calcular(cfg, "mensual")["indices"]
        con = indice.calcular(cfg, "mensual", extra=m)["indices"]
        g = lambda d, c: d.filter((pl.col("region") == "GBA") & (pl.col("codigo") == c) & (pl.col("periodo") == "2026-10"))["var_pct"]
        ng, al = g(base, "TOTAL")[0], g(base, "01.1")[0]
        w = cfg["indice"]["modelos"]["restaurantes"]["con_salario"]
        assert g(con, "11.1")[0] == pytest.approx(w["alim"] * al + w["ngex"] * ng + w["salario"] * 3.0, abs=1e-3)
        assert len(g(con, "10")) == 1
        pe = cfg["indice"]["modelos"]["expensas"]["sin_paritaria"]
        assert g(con, "04.1.3")[0] == pytest.approx(pe["const"] + pe["ngex"] * ng, abs=1e-3)
        pq = cfg["indice"]["modelos"]["paquetes"]
        assert g(con, "09.6")[0] == pytest.approx(pq["const"] + pq["ngex"] * ng + pq["meses"][9], abs=1e-3)
        assert not ext["semanal"].filter(pl.col("codigo") == "04.1.3").is_empty()
        pm = cfg["indice"]["modelos"]["medicos"]   # D-65: IPCBA de agosto para octubre
        md = m.filter((pl.col("codigo") == "06.2.1") & (pl.col("region") == "GBA") & (pl.col("periodo") == "2026-10"))["logrel"][0]
        assert (math.expm1(md) * 100) == pytest.approx(pm["ngex"] * ng + pm["ipcba_t2"] * 4.0, abs=1e-6)
        assert not ext["semanal"].filter(pl.col("codigo") == "11.1").is_empty() and info["detalle"]
    finally:
        rp.write_text(orig, encoding="utf-8")


def test_semana_del_mes_y_rpm_ecogo():
    from ipceer.consultoras import leer_rpm, semana_del_mes
    assert semana_del_mes(2026, 11, 1) == "2026-W45"
    assert semana_del_mes(2026, 11, 2) == "2026-W46"
    assert semana_del_mes(2026, 10, 1) == "2026-W40"
    assert semana_del_mes(2026, 2, 5) is None
    h = ("<title>RPM – 2da semana de noviembre de 2026 – EcoGo</title><div>Relevamiento de Precios Minoristas</div>"
         "<h1>RPM – 2da semana de noviembre de 2026</h1><p>16 noviembre, 2026</p><h2>El RPM subió 0,37% en la segunda semana</h2>"
         "<h2>Noviembre se encamina a 1,9% mensual</h2><p>Con 0,5% semanal para alimentos en las dos semanas que faltan</p>"
         "<p>Accede a tu cuenta</p>")
    f = {(x["medida"], x["periodo"]): x["valor"] for x in leer_rpm(h, "u")}
    # el 0,5% de alimentos es un supuesto de la proyección: no se carga
    assert f == {("semanal", "2026-W46"): 0.37, ("proyeccion_mensual", "2026-11"): 1.9}


def test_semanas_alternativas():
    from datetime import date, timedelta
    from ipceer import semanas_alt
    d0 = date(2026, 11, 1)
    serie = [[(d0 + timedelta(i)).isoformat(), 100 + i * 0.1] for i in range(21)]
    out = semanas_alt.calcular({"series": {"Nacional": {"01": serie}}}, regiones=("Nacional",))
    tipos = {(r["semana_tipo"], r["hasta"]) for r in out}
    assert ("iso", "2026-11-15") in tipos and ("mie", "2026-11-18") in tipos and ("jue", "2026-11-19") in tipos
    r = next(r for r in out if r["semana_tipo"] == "iso" and r["hasta"] == "2026-11-15")
    a = [100 + i * 0.1 for i in range(8, 15)]; b = [100 + i * 0.1 for i in range(1, 8)]
    assert abs(r["var"] - (sum(a) / sum(b) - 1) * 100) < 1e-3
    # sin un día no hay semana
    corta = [x for x in serie if x[0] != "2026-11-10"]
    assert not any(r["hasta"] == "2026-11-15" for r in semanas_alt.calcular({"series": {"Nacional": {"01": corta}}}, regiones=("Nacional",)))


def test_consultoras_auto_tuits_y_prensa():
    """D-74: lectores de tuits de las consultoras y de frases de prensa (solo frases inequívocas)."""
    from datetime import date
    from ipceer.consultoras_auto import frases_prensa, semana, tuit_analytica, tuit_ecogo, tuit_econviews, tuit_inflargy
    assert semana("última", 10, 2026) == "2026-W44" and semana("tercer", 11, 2026) == "2026-W47"
    f = {(x["medida"], x["periodo"], x["rubro"]): x["valor"] for x in tuit_ecogo(
        "💸 Relevamiento de Precios Minoristas Eco Go | 2da semana de noviembre 2026 📌Var. semanal de alimentos: 0,26% "
        "📌Proyección RPM Noviembre: 1,9%", date(2026, 11, 17), "u")}
    assert f == {("semanal", "2026-W46", "alimentos"): 0.26, ("proyeccion_mensual", "2026-11", "total"): 1.9}
    f = {(x["medida"], x["periodo"], x["rubro"]): x["valor"] for x in tuit_ecogo(
        "Relevamiento de Precios Minoristas Eco Go | Octubre 2026 📌Var. promedio octubre de Alimentos y bebidas: 2,5% "
        "📌Var. mensual RPM: 2,1%.", date(2026, 11, 4), "u")}
    assert f == {("mensual", "2026-10", "alimentos"): 2.5, ("mensual", "2026-10", "total"): 2.1}
    f = {(x["medida"], x["periodo"]): x["valor"] for x in tuit_econviews(
        "🛒Nuestro relevamiento de precios arroja caída del 0.1% en la tercer semana de noviembre para una canasta de "
        "alimentos y bebidas en supermercados. Las últimas 4 semanas acumulan 1.4%.", date(2026, 11, 20), "u")}
    assert f == {("semanal", "2026-W47"): -0.1, ("promedio_4_semanas", "2026-W47"): 1.4}
    f = {(x["medida"], x["periodo"]): x["valor"] for x in tuit_econviews(
        "Nuestro relevamiento de precios arroja una suba de 0.3% en la última semana de octubre para una canasta de "
        "alimentos y bebidas en supermercados. Octubre cerró con una suba promedio del 2.2%.", date(2026, 11, 2), "u")}
    assert f == {("semanal", "2026-W44"): 0.3, ("mensual", "2026-10"): 2.2}
    f = {(x["medida"], x["periodo"]): x["valor"] for x in tuit_analytica(
        "Durante la tercera semana de octubre @AnalyticaARG registró una variación de 0,8% en los precios de alimentos "
        "y bebidas. De esta forma, el promedio de cuatro semanas es de 2,6%. Para el nivel general de precios "
        "proyectan una suba mensual del 2,0% durante octubre.", date(2026, 10, 26), "u")}
    assert f == {("semanal", "2026-W42"): 0.8, ("promedio_4_semanas", "2026-W42"): 2.6, ("proyeccion_mensual", "2026-10"): 2.0}
    f = {(x["medida"], x["periodo"]): x["valor"] for x in tuit_inflargy(
        "📊 ALIMENTOS Y BEBIDAS NO ALCOHÓLICAS - Semana 16/11-20/11 ☑️ Variación Semanal: -0,21% ☑️ Últimas 4 semanas: +1,14% "
        "☑️ Proyección para Noviembre: 0,6%-0,7%", date(2026, 11, 20), "u")}
    assert f == {("semanal", "2026-W47"): -0.21, ("promedio_4_semanas", "2026-W47"): 1.14}
    from ipceer.consultoras_auto import LECTORES
    f = {(x["fuente"], x["medida"], x["periodo"]): x["valor"] for x in LECTORES["inflargy"](
        "🥐🧃📈 ALIMENTOS Y BEBIDAS NO ALCOHÓLICAS SUBIÓ 0,64% EN NOVIEMBRE 2026. Esto deja un arrastre de 0,07%", date(2026, 11, 30), "u")}
    assert f == {("Infla Argy", "mensual", "2026-11"): 0.64}
    f = {(x["fuente"], x["region"], x["periodo"]): x["valor"] for x in LECTORES["cyt"](
        "#inflacion Nuestro Relevamiento de precios minoristas para la región GBA presentó un incremento mensual de 1,6% en "
        "noviembre, reduciéndose respecto del 1,9% de octubre", date(2026, 11, 30), "u")}
    assert f == {("C&T", "GBA", "2026-11"): 1.6}
    f = {(x["fuente"], x["periodo"]): x["valor"] for x in LECTORES["ipconline"](
        "IPC Online noviembre 2026\n\nVariación mensual: 1,24%\nVariación interanual: 24,26%", date(2026, 11, 30), "u")}
    assert f == {("IPC Online", "2026-11"): 1.24}
    f = {(x["medida"], x["periodo"]): x["valor"] for x in LECTORES["econviews"](
        "🛒Nuestro relevamiento de precios arroja suba del 0.7% en la cuarta semana de noviembre para una canasta de "
        "alimentos y bebidas en supermercados. En el mes la suba fue del 1.3%.", date(2026, 11, 27), "u")}
    assert f == {("semanal", "2026-W48"): 0.7, ("mensual", "2026-11"): 1.3}
    f = {(x["medida"], x["rubro"], x["periodo"]): x["valor"] for x in LECTORES["blueprices"](
        "📉 La inflación semanal en la cuarta semana de noviembre cerró en 0,11%, según nuestro relevamiento.", date(2026, 11, 30), "u")
        + LECTORES["blueprices"]("📉 Inflación semanal de alimentos y bebidas no alcohólicas: 0,18% en la última semana de noviembre.",
                                 date(2026, 12, 2), "u")
        + LECTORES["blueprices"]("📊 En @Blueprices_ proyectamos una inflación de 1,84% para noviembre de 2026. Nuestro índice de alta "
                                 "frecuencia registró una suba de 1,72%. Alimentos y bebidas no alcohólicas desaceleró del 2,29% en "
                                 "octubre al 1,47% en noviembre.", date(2026, 12, 1), "u")}
    assert f == {("semanal", "total", "2026-W48"): 0.11, ("semanal", "alimentos", "2026-W48"): 0.18,
                 ("proyeccion_mensual", "total", "2026-11"): 1.84, ("mensual", "total", "2026-11"): 1.72,
                 ("mensual", "alimentos", "2026-11"): 1.47}
    assert [x["valor"] for x in LECTORES["equilibra"]("📍INFLACIÓN NOVIEMBRE 2026: 1,9% Según nuestros", date(2026, 12, 1), "u")] == [1.9]
    assert [x["valor"] for x in LECTORES["creebba"]("🔎Inflación noviembre: 1,3% Informe completo", date(2026, 12, 2), "u")] == [1.3]
    nombres = {"LCG": [r"\bLCG\b"], "Analytica": [r"\bAnalytica\b"]}
    t = ("Según LCG, los alimentos subieron 0,3% en la tercera semana de noviembre. "
         "LCG y Analytica midieron 0,3% y 0,5% en la segunda semana de noviembre en alimentos.")
    f = frases_prensa(t, nombres, date(2026, 11, 21), "u")
    assert [(x["fuente"], x["periodo"], x["valor"]) for x in f] == [("LCG", "2026-W47", 0.3)]


def test_rpm_formato_con_nivel_general_y_alimentos():
    """D-93: el RPM que arranca con el nivel general también trae alimentos, a veces en baja."""
    from datetime import date
    from ipceer.consultoras import leer_rpm
    from ipceer.consultoras_auto import tuit_ecogo

    def leer(titulo, cuerpo):
        h = f"<title>RPM – {titulo} – EcoGo</title><div>x</div><h1>RPM – {titulo}</h1><p>14 diciembre, 2026</p><p>{cuerpo}</p>"
        return {(x["medida"], x["periodo"], x["rubro"]): x["valor"] for x in leer_rpm(h, "u")}

    f = leer("2da semana de diciembre 2026", "El RPM subió 0,16% en la segunda semana de diciembre. Información y comunicación subió "
             "0,33% y alimentos bajó 0,22%. Diciembre se encamina a 1,6% mensual. Con 0,3% semanal para alimentos en las dos semanas")
    assert f == {("semanal", "2026-W50", "total"): 0.16, ("semanal", "2026-W50", "alimentos"): -0.22,
                 ("proyeccion_mensual", "2026-12", "total"): 1.6}
    f = leer("3ra semana de diciembre 2026", "El RPM subió 0,44% en la tercera semana de diciembre. El dato lo explicaron "
             "cigarrillos (6,08%) y alimentos (0,68%). Diciembre se encamina a 1,6% mensual")
    assert f[("semanal", "2026-W51", "alimentos")] == 0.68
    # sin el dato de la semana no se toma el supuesto de la proyección
    f = leer("1ra semana de diciembre 2026", "El RPM subió 1,25% en la primera semana de diciembre. Diciembre se encamina a 1,7% "
             "mensual. Con 0,3% semanal para alimentos (0,3%) cerraría en 1,7%")
    assert ("semanal", "2026-W49", "alimentos") not in f
    f = leer("Noviembre 2026", "En noviembre el RPM registró un aumento de 1,7% en el nivel general. Alimentos y bebidas subió 1,9% (2,5% en octubre)")
    assert f == {("mensual", "2026-11", "total"): 1.7, ("mensual", "2026-11", "alimentos"): 1.9}
    f = {(x["medida"], x["rubro"]): x["valor"] for x in tuit_ecogo(
        "Relevamiento de Precios Minoristas Eco Go | 3ra semana de diciembre 2026 📌El RPM subió 0,44% en la tercera semana de diciembre "
        "📌Var. semanal de alimentos: 0,68% 📌Proyección RPM Diciembre: 1,6%", date(2026, 12, 23), "u")}
    assert f == {("semanal", "alimentos"): 0.68, ("semanal", "total"): 0.44, ("proyeccion_mensual", "total"): 1.6}


def test_externos_sin_repetidos():
    """D-93: en externos.csv una fuente tiene un solo dato semanal por período y rubro."""
    import csv
    from collections import Counter
    from pathlib import Path
    filas = list(csv.DictReader(open(Path(__file__).parents[1] / "config" / "externos.csv", encoding="utf-8")))
    c = Counter((r["fuente"], r["periodo"], r["rubro"], r["region"]) for r in filas if r["medida"] == "semanal" and r["fuente"] in ("LCG", "EcoGo"))
    assert not [k for k, n in c.items() if n > 1]
    assert all(r["url"].startswith("http") for r in filas)


def test_comparacion_con_consultoras(cfg, monkeypatch):
    """D-94: el dato del mes de cada consultora, la prueba exacta y el error en los mismos meses."""
    from ipceer import externos

    def x(periodo, v, medida="promedio_4_semanas"):
        return {"periodo": periodo, "medida": medida, "valor": v, "publicado": "", "url": "http://x", "nota": ""}
    # LCG cierra el miércoles: la semana 48 el 25/11 y la 49 el 2/12; vale la más cercana al 30/11
    d = externos._dato_del_mes([x("2026-W48", 0.9), x("2026-W49", 1.1)], "2026-11", 2, True)
    assert (d["v"], d["cierre"], d.get("provisorio")) == (1.1, "2026-12-02", None)
    assert externos._dato_del_mes([x("2026-W49", 1.1), x("2026-11", 0.8, "mensual")], "2026-11", 2, True)["v"] == 0.8
    assert externos._dato_del_mes([x("2026-W47", 1.5)], "2026-11", 2, True) is None           # cierra 12 días antes: sin dato
    assert externos._dato_del_mes([x("2026-W47", 1.5)], "2026-11", 2, False)["provisorio"]   # mes en curso: provisorio
    assert externos._valor_p([1, 1, 1]) == 0.25 and externos._valor_p([0, 0]) == 1.0 and externos._valor_p([]) is None
    assert externos._decimas(0.25) == 3 and externos._decimas(-0.24) == -2

    import csv
    nos = {r["mes"]: float(r["var_pct"]) for r in csv.DictReader(open(cfg.dir_config / "ipceer_alimentos_historico.csv", encoding="utf-8"))}
    meses = [f"{a}-{m:02d}" for a in (2024, 2025, 2026) for m in range(1, 13) if "2024-08" <= f"{a}-{m:02d}" <= "2026-11"]
    monkeypatch.setattr(externos, "indec_variaciones", lambda cfg, desde=None: {"alimentos": {"GBA": {m: round(nos.get(m, 2.0), 1) for m in meses}}})
    c = externos.comparacion(cfg, {"GBA": {"01": {"mensual": [], "proyeccion": {"mes": "2026-12", "proyeccion": 1.2}}}})
    f = {r["mes"]: r for r in c["filas"]}
    assert f["2026-04"]["ipceer"] is None and f["2026-12"]["origen"] == "proyeccion" and f["2026-12"]["indec"] is None
    # con un INDEC igual al ipceer, el error del ipceer es cero y le gana a todas; el mes en curso no entra en las cuentas
    for g in c["comun"]:
        assert g["filas"][0]["k"] == "ipceer" and g["filas"][0]["error"] == 0 and g["hasta"] == "2026-11"
        assert sum(r["cerca"] for r in g["filas"]) == pytest.approx(g["n"], abs=0.05)
    assert all(r["ipceer"] == 0 and r["pierde"] == 0 for r in c["uno"])


def test_transporte_por_modo_y_categoria():
    """D-97: colectivos y riel se promedian por separado y se ponderan con el peso del INDEC."""
    import math
    from ipceer import externos
    from ipceer.categorias import categoria
    cfg = cargar_config(Path(__file__).resolve().parents[1])
    i = externos.indice_regulados(cfg).filter(pl.col("codigo") == "07.3.2", pl.col("region") == "GBA", pl.col("periodo") == "2026-12")
    col = (math.log(996.60 / 956.69) + math.log(1348.71 / 1276) + 0) / 3
    t = externos.tarifas(cfg, solo_conceptos_manuales=True)
    subte = t.filter(pl.col("concepto").str.starts_with("Subte"), pl.col("vigente_desde") == "2026-12-01").height
    if not subte:   # sin lo leído de los boletines, el riel es solo el tren
        assert abs(i["var_pct"][0] - (math.exp(3.32 * col / 3.72) - 1) * 100) < 1e-6
    assert categoria("07.3") == "REG" and categoria("07.3.3") == "EST" and categoria("07.2.2") == "REG"


def test_tarifas_que_faltan():
    from datetime import date
    from ipceer import externos
    cfg = cargar_config(Path(__file__).resolve().parents[1])
    assert any(c.startswith("Tren") for c in externos.tarifas_que_faltan(cfg, date(2027, 1, 6)))
    assert externos.tarifas_que_faltan(cfg, date(2027, 1, 2)) == []
