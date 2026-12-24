"""Categorías del INDEC (núcleo, estacionales, regulados) y bienes y servicios, por clase (D-84).

El INDEC define las categorías a nivel de producto: estacionales son frutas, verduras, ropa exterior,
transporte por turismo y alojamiento y excursiones; regulados, combustibles para la vivienda,
electricidad, agua y servicios sanitarios, sistemas de salud, transporte público, combustibles de los
vehículos, correo, teléfono, educación formal y cigarrillos; el núcleo es el resto. Acá se asigna cada
clase del IPC a la categoría de la mayoría de su gasto; es una aproximación (por ejemplo, toda la clase
de prendas de vestir va a estacionales, aunque la ropa interior no lo es). Bienes y servicios siguen la
clasificación de la CCIF: electricidad, gas y agua son bienes. El transporte público entra al índice con
el código del grupo (07.3), así que va entero a regulados, salvo el aéreo (07.3.3, estacional) (D-97).
"""
from __future__ import annotations

ESTACIONALES = ("01.1.6", "01.1.7", "03.1.2", "07.3.3", "09.6", "11.2")
REGULADOS = ("02.2", "04.4", "04.5", "06.4", "07.2.2", "07.3", "08.1.1", "08.3.1", "08.3.2",
              "10.1", "10.2", "10.3")
SERVICIOS = ("03.1.4", "03.2.2", "04.1", "04.3.2", "05.6.2", "06.2", "06.4", "07.2.3", "07.2.4", "07.3",
             "08.1.1", "08.3", "09.4", "09.6", "10", "11", "12.1.1", "12.5", "12.7")
NOMBRES = {"NUC": "Núcleo", "EST": "Estacionales", "REG": "Regulados", "BIE": "Bienes", "SER": "Servicios"}


def _en(codigo: str, lista: tuple) -> bool:
    return any(codigo == p or codigo.startswith(p + ".") for p in lista)


def categoria(codigo: str) -> str:
    return "EST" if _en(codigo, ESTACIONALES) else "REG" if _en(codigo, REGULADOS) else "NUC"


def bien_servicio(codigo: str) -> str:
    return "SER" if _en(codigo, SERVICIOS) else "BIE"
