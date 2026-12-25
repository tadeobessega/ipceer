# IPCEER contra el INDEC y las consultoras, septiembre de 2024 a noviembre de 2026

Prueba del método con 23 meses de SEPA que no se habían usado (D-92). **No cambia el índice publicado.**

## Datos

- **SEPA:** archivo público (D-89) procesado con el código del repo. Se usaron todos los miércoles y sábados: entre 6 y 10 días por mes (4 en marzo de 2026). Faltan en origen abril, mayo y junio de 2026 y la mitad de marzo; julio queda afuera porque se compararía contra marzo. En los 17 días que también están en el archivo oficial, los precios son idénticos.
- **INDEC:** alimentos y bebidas no alcohólicas de GBA, y sus clases.
- **EcoGo:** variación mensual que publica en su sitio (`ecogo_mensual.csv`) y semanas de su cuenta de X (`ecogo_semanal_x.csv`).
- **LCG:** promedio de 4 semanas al cierre de cada mes, leído en la prensa con su enlace (`lcg_mensual.csv`) y semanas sueltas (`lcg_semanal.csv`).
- **Econviews:** acumulado de 4 semanas al cierre del mes, de su cuenta de X (`econviews_mensual.csv`, `econviews_semanal.csv`). No hay dato para 8 de los 27 meses.
- **Mayorista:** variación mensual por especie (`mayorista_especies.csv`), CEPA hasta 2025 y Mercado Central desde 2026. **Precios promedio del INDEC** de los frescos en GBA: `indec_precios_frescos_gba.csv`.

## Resultado

Alimentos GBA contra el INDEC, 23 meses, en puntos porcentuales:

| Serie | Error medio | Error cuadrático (RMSE) | Sesgo | Correlación |
|---|---|---|---|---|
| IPCEER mensual publicado | 1,10 | 1,56 | −0,11 | −0,29 |
| IPCEER semanal publicado | 1,02 | 1,47 | −0,37 | −0,08 |
| Mensual con peso por sucursales | 1,27 | 1,67 | −0,14 | −0,31 |
| Semanal con peso por sucursales | 0,99 | 1,44 | −0,34 | −0,06 |
| Mensual, frescos solo por kilo | 0,91 | 1,25 | −0,12 | 0,37 |
| … y verduras por especie con SEPA | 0,82 | 1,12 | −0,14 | 0,55 |
| … y verduras con el mayorista | 0,88 | 1,16 | −0,15 | 0,52 |
| … y verduras: promedio de las dos | 0,79 | 1,06 | −0,13 | 0,62 |
| Mensual con verduras, frutas y carnes del INDEC (límite) | 0,23 | 0,29 | −0,04 | 0,98 |
| EcoGo | 1,00 | 1,27 | 0,37 | 0,42 |
| LCG | 1,00 | 1,41 | −0,04 | 0,33 |
| Econviews (16 meses) | 0,74 | 1,00 | −0,05 | 0,76 |
| Repetir el dato anterior del INDEC | 1,13 | 1,47 | 0,09 | 0,36 |

- **Los envasados se miden bien.** Si a verduras, frutas y carnes se les pone el dato del INDEC, el error medio baja a 0,23 puntos. Todo el problema está en los frescos.
- **Verduras casi no se mueve en el índice** (desvío de 0,8 puntos, contra 12,4 del INDEC), porque la clase está llena de artículos envasados. Con artículos por kilo y agrupado por especie, SEPA sí acompaña: contra el precio promedio del INDEC de cada producto, la correlación va de 0,72 a 0,95 en las seis verduras, y casi todos los frescos se mueven cerca de uno a uno (las excepciones son la naranja y, en parte, el zapallo).
- **El mayorista anticipa verduras mejor que SEPA**; en frutas no. En los últimos 12 meses con dato, el error cuadrático en la clase fue 7,2 puntos con el método publicado, 4,8 por especie y 3,6 con el mayorista (fuera de muestra).
- **El peso por sucursales no mejora.**
- **El semanal queda bajo en envasados:** 0,3 puntos por mes. Con el filtro del mensual (artículos que están en tres cadenas o más) ese sesgo baja a 0,1 sin sumar ruido.

## Cuidado con

- La combinación de frescos se eligió mirando estos mismos meses: en meses nuevos va a andar algo peor. El traspaso mayorista sí está estimado dejando afuera el mes que se pronostica.
- Con 23 meses, pocas diferencias entre métodos son estadísticamente firmes.
- En los dos saltos grandes del INDEC (marzo de 2025, verduras +39,5%; enero de 2026, +28,0%) quedaron cortos el índice y las tres consultoras. Por especie, SEPA da +11,7% y +19,6%.

## Cómo repetirlo

El panel mensual de alimentos de GBA ya armado y las variantes calculadas están en la rama `datos-base`, carpeta `historico`. Con el panel copiado en `<proy>/data/panel/mensual`, las series del INDEC en `<proy>/data/indec` y la carpeta `config` del repo en `<proy>`:

1. `python variantes.py <proy> mensual variantes_mensual.parquet` calcula las variantes del método (con el panel de GBA da lo mismo que con el completo, salvo centésimas).
2. `python comparar.py --proy <proy> --variantes variantes_mensual.parquet` escribe `resumen.csv`, `alimentos_gba.csv` y `clases_gba.csv`.

Para armar los paneles de cero: `python procesar_historico.py dias <proy>` (usa los archivos de `Documents\SEPA\historico` si ya están en la PC; si no, los baja) y después `python procesar_historico.py periodos <proy>`.

## Propuestas del 25/12/2026 (sin aplicar)

- `tiendas_y_diarios.py`: suma al mensual las clases de las tiendas en línea (contra el mes anterior, porque no tienen octubre) y toma los diarios a precio regular.
- `luz_con_subsidio.py`: lee las tarifas con y sin subsidio de los anexos de Edenor y Edesur, para rehacer la factura de luz.
- `frescos_componentes.py` y `frescos_informe.py` (D-98): cada pieza de Frescos por separado, con mitades, consultoras y diciembre. Se corren desde una carpeta de trabajo con `proy/` (la de arriba), `dic/` (los mismos subdirectorios, con los paneles mensuales y semanales de octubre a diciembre de 2026, solo alimentos de GBA), `salidas/` (`variantes_mensual.parquet`, `alimentos_gba.csv` de `comparar.py`, y `dic_mensual.parquet` y `dic_semanal.parquet`, de `variantes.py` sobre `dic`) y `publicado/datos_github.json` del release. Resultado: `frescos_mes_a_mes.csv`.
- `alquileres_vs_indec.py` (D-99): ICL y Zonaprop contra el 04.1.1.
