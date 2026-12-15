# Noviembre de 2026: alimentos GBA contra el INDEC

El INDEC dio 0,2% para alimentos de GBA; el IPCEER, 0,94% (4 semanas encadenadas) o 0,63% (promedio de noviembre contra fin de octubre). La brecha está en verduras (INDEC −7,2%, SEPA −0,3%) y carnes (INDEC 0,0%, SEPA +1,1%).

Pruebas sin adoptar ningún cambio de método:

- `frescos_nov.py`: valida contra el INDEC (GBA, por clase) los precios mayoristas del Mercado Central (verduras y frutas, enero a octubre de 2026) y de Cañuelas (carnes, julio de 2024 a octubre de 2026), con traspaso 1 o estimado dejando afuera el mes evaluado, y con el mes actual, el anterior o mitad y mitad. Resultado: `validacion_proxies.csv`.
- `alimentos_nov.py`: arma alimentos GBA de noviembre combinando SEPA (encadenado o promedio) con esos indicadores, con 0, 25, 50 o 75% de peso para SEPA en carnes, verduras y frutas. Pesos efectivos: ponderador base de GBA por el índice de cada clase a octubre. Resultado: `alimentos_nov_pruebas.csv` (249 combinaciones).

Insumos: series del INDEC (`serie_ipc_aperturas.csv`) y `datos_github.json` del release (incidencias semanales por clase, Mercado Central y Cañuelas). Es un solo mes: sirve para ordenar hipótesis, no para elegir un método.
