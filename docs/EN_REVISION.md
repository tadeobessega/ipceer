# IPCEER: qué está en revisión y cómo se corrige contra el INDEC

Lista única de lo que espera un dato para decidirse. Lo que no está acá está vigente en `METODOLOGIA.md`. Actualizado el 25/12/2026.

## Qué hacer cada vez que sale el INDEC

Próximas fechas: **14/1/2027** (IPC de diciembre) y **12/2/2027** (IPC de enero).

1. Bajar las series (`ipceer indec --forzar`) y confirmar que esté el mes nuevo en `serie_ipc_aperturas.csv`.
2. Calcular cada fila de la tabla con el mes **cerrado**. No usar el parcial ni completar lo que falte.
3. Comparar vigente y propuesto en los mismos meses, diciendo cuántos son: error medio, sesgo, RMSE, MAPE (también sin los meses cercanos a cero) y aciertos de signo contra el dato anterior del INDEC. Sumar a EcoGo, LCG y Econviews donde haya dato.
4. Aplicar el criterio de la fila. Un cambio se adopta si baja el error contra el INDEC en el período largo y en el reciente. Si empeora el último mes, se dice arriba.
5. Mostrarle el resultado a Tadeo y **esperar su OK**. Nada de esta lista entra solo al índice.
6. Con el OK: decisión nueva en `METODOLOGIA.md`, tests, push y republicar el tablero. Sin cambio: anotar el resultado acá y la próxima fecha.

Los coeficientes de los modelos no se vuelven a estimar con el mes nuevo: solo se mide el error (D-62). En las PC, `IPCEER_ARCHIVO` apunta al archivo real de SEPA: hay que borrar esa variable de la sesión antes de correr tests o simulaciones.

## Esperan el INDEC de diciembre (14/1/2027)

| Tema | Hoy en el índice | Qué se prueba | Contra qué | Criterio | Dónde |
|---|---|---|---|---|---|
| **Frescos SEPA** (candidata) | Método mensual de D-15 | Carnes y frutas por kilo, verduras por especie | 01, GBA | Diciembre lo acierta mejor el vigente si el INDEC queda por encima del punto medio entre los dos, y Frescos SEPA si queda por debajo. Con SEPA al 23/12 ese punto es 0,1%; recalcularlo con el mes cerrado | D-98 |
| **Autos usados** (CCA) | **Ya entra desde diciembre, sin prueba** (D-60) | Guía de noviembre a diciembre: −2,2% | 07.1, GBA | Si el error supera al de no medirlo, proponer sacarlo. Un solo mes no alcanza para confirmarlo | D-99 |
| **Ropa y medicamentos** (tiendas) | No entran al mensual de diciembre; sí al semanal y a la proyección | Diciembre contra noviembre, que arranca el 11/11 | 03 y 06.1, GBA | Error menor que el de repartir el peso | D-99 |
| **Tiendas en el mensual** | Compara contra octubre y quedan afuera | Comparar esas clases contra el mes anterior | Nivel general y sus clases, GBA | Ídem | `tiendas_y_diarios.py` |
| **Diarios a precio regular** | La promoción se lee como baja y suba | Precio regular | 09.5, GBA | Ídem | `tiendas_y_diarios.py` |
| **Alimentos con tiendas en línea** | Alternativa sin publicar | Sumar los frescos por kilo de las tiendas | 01, GBA | Ídem | D-54 |

## Se miden todos los meses

| Tema | Vigente | Último resultado (noviembre de 2026, GBA) | Regla |
|---|---|---|---|
| **Alquiler** | ICL, promedio de 6 meses con uno de rezago | 2,62% contra 1,91% del INDEC. El ICL del mes anterior viene mejor en los últimos 12 meses y peor en los 23 | Queda. Cambiarlo solo si le gana en los dos períodos (D-99) |
| **Restaurantes** | Modelo de D-62 | 1,3% contra 2,1% | Coeficientes congelados |
| **Educación** | Modelo de D-62 | 2,4% contra 1,9% | Coeficientes congelados |
| **Luz y gas** | Factura sin subsidio | 3,0% contra 4,7% | Es lo que peor se predice (D-97). Probar rezago de facturación, consumo por estación y peso de los subsidiados |
| **Transporte público** | Tarifas por jurisdicción | 2,6% contra 4,4% | D-97, aplicado. Falta que Tadeo confirme si queda |
| **Prepagas** | Aumento declarado | 2,4% contra 2,3% | D-97, aplicado. Falta que Tadeo confirme si queda |

## Esperan otro dato

- **Cigarrillos (02.2):** falta confirmar la lista de BAT. Massalin subió 7,1% el 12/12.
- **Tarifas de diciembre:** faltan los cargos de Edenor, Edesur y Metrogas (issue 71). El precio de YPF se revisa al cierre del mes.
- **Fuera de GBA:** luz, gas, agua y transporte público no tienen fuente propia.
- **Zonaprop:** falta el informe de noviembre. Oeste y Sur tienen meses sin dato.
- **Semanal con filtro de tres cadenas:** en simulación, sin resultado todavía.

## Cerrado

- **Recordatorio del 11/12/2026 (autos y alquileres con el IPC de noviembre):** venció sin resultado. Se hizo el 25/12 y está en D-99.
- **Frescos con mayorista y Carnes por kilo sola:** no se proponen (D-98).
- **Zonaprop en lugar del ICL:** no se adopta (D-99).
