# Noviembre de 2026: alimentos GBA contra el INDEC

El INDEC dio 0,2% para alimentos de GBA; el IPCEER, 0,94% (4 semanas encadenadas) o 0,63% (promedio de noviembre contra fin de octubre). La brecha está en verduras (INDEC −7,2%, SEPA −0,3%) y carnes (INDEC 0,0%, SEPA +1,1%).

Pruebas sin adoptar ningún cambio de método:

- `frescos_nov.py`: valida contra el INDEC (GBA, por clase) los precios mayoristas del Mercado Central (verduras y frutas, enero a octubre de 2026) y de Cañuelas (carnes, julio de 2024 a octubre de 2026), con traspaso 1 o estimado dejando afuera el mes evaluado, y con el mes actual, el anterior o mitad y mitad. Resultado: `validacion_proxies.csv`.
- `alimentos_nov.py`: arma alimentos GBA de noviembre combinando SEPA (encadenado o promedio) con esos indicadores, con 0, 25, 50 o 75% de peso para SEPA en carnes, verduras y frutas. Pesos efectivos: ponderador base de GBA por el índice de cada clase a octubre. Resultado: `alimentos_nov_pruebas.csv` (249 combinaciones).

Insumos: series del INDEC (`serie_ipc_aperturas.csv`) y `datos_github.json` del release (incidencias semanales por clase, Mercado Central y Cañuelas). Es un solo mes: sirve para ordenar hipótesis, no para elegir un método.

## Segunda tanda (15/12): series reconstruidas e inercia

- Hacienda: Mercado Agroganadero (Liniers y Cañuelas) reconstruido mes a mes desde enero de 2017 con su consulta pública (`hacienda_liniers_canuelas_2017_2024.json`) y semanal de octubre a diciembre de 2026.
- Mercado Central: el sitio solo tiene 2026. De octubre de 2024 a diciembre de 2025 se usaron los precios mayoristas por especie de los informes mensuales del Observatorio de Frutas y Verduras de CEPA (`mayoristas_cepa_2024_2026.json`), solo donde la variación calculada coincide con la publicada.
- `inercia.py`: modelos con rezagos de 0 a 3 meses, con y sin inercia propia y constante, fuera de muestra con ventana creciente. `simular_nov.py`: 50.000 simulaciones de noviembre. `grilla.py`: la grilla de pesos. `diciembre.py`: semanas de diciembre.
