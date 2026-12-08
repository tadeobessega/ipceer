# Modelos de rubros en Julia

Pruebas de modelos más ricos que la regresión lineal para los rubros que entran al índice con un modelo
(restaurantes, educación, alquiler, expensas, hoteles, paquetes y servicios médicos): modelo estructural
con filtro de Kalman, modelo estructural con regresores, red elástica y simulación de 500 escenarios
para la probabilidad de aceleración. Detalle y resultados en la página de rubros sin relevar y en D-83.

## Abrir en VS Code

1. Instalar Julia y la extensión de VS Code: doble clic en `instalar_julia.cmd` (usa winget, prepara el
   proyecto y corre los modelos; deja `instalar_julia.log` y `julia_salida.txt`). En la HP15 ya está
   instalado (Julia 1.13.4, 08/12/2026), con una copia de trabajo en `data\julia`.
2. Abrir la carpeta `scripts/julia` en VS Code. La extensión detecta el proyecto (`Project.toml`).
3. En la terminal de Julia de VS Code (Alt+J Alt+O): `] instantiate` la primera vez, después
   `include("modelos_rubros.jl")`. Tarda un par de minutos.

Entrada: `datos_rubros.csv` (INDEC GBA por rubro, resto del nivel general y regresores). Salida:
`pronosticos_julia.csv` y `metricas_julia.csv`.
