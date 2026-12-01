# IPCEER · contexto para seguir el trabajo desde cualquier computadora

Índice de precios de alta frecuencia del CEER (SEPA / Precios Claros + otras fuentes), agregado con la canasta del
IPC del INDEC. Qué es y cómo se instala: `README.md`. Todas las decisiones de método (D-1 a D-82) y su evidencia:
`METODOLOGIA.md`. Operación, nodos y redundancia: `docs/OPERACION.md`.

## Reglas del dueño del proyecto (no negociables)
- Textos sin raya larga (—). Español rioplatense. No tocar el logo del ipceer en los gráficos.
- Todo cambio de método tiene que mejorar la dispersión contra el INDEC; si no, se pregunta antes.
- Nunca estimar información oficial ni arrastrar datos viejos como si fueran nuevos; los escenarios se rotulan.
- No se pierde información: todo dato queda en al menos dos lugares (PC + GitHub).
- Cada cambio del tablero se publica también en el artifact de Claude (ver `docs/OPERACION.md`).

## Dónde está cada cosa
- Código del pipeline: `src/ipceer/`. Configuración: `config/`. Tests: `tests/` (`pytest -q`, datos sintéticos).
- Los resultados NO están en `main` (`resultados/` está vacío): viven en el release `sepa-archivo`
  (`datos_github.json` es la base del tablero) y en la rama `datos-base` (paneles diarios/semanales/mensuales
  en parquet). El portal de SEPA devuelve 403 a la nube: solo una PC en Argentina baja los zips.
- Cuidado con el panel de octubre de 2026: tiene 8 de 31 días (D-81). Un "mes" contra esa base mide menos de un mes.

## Informe de distribución y dispersión de la inflación (1/12/2026)
`scripts/informe_inflacion/` arma un informe (INDEC contra IPCEER: distribución de aumentos, números frecuentes,
dispersión, comparación con meses anteriores). Salida de la primera corrida: `informes/inflacion_2026-11/`.
```
python -m scripts.informe_inflacion.bajar_datos --destino DATOS          # >1 GB; INDEC + release + rama datos-base
python -m scripts.informe_inflacion.armar_informe --datos DATOS --salida informes/NUEVO --embebido
# con --cache DIR (indec.json e ipceer.json ya calculados) se saltea el cálculo (~40 s)
```
Contenido: distribución y dispersión del INDEC y del IPCEER, valores más frecuentes, proporción de outliers (Tukey y umbrales
fijos) y media podada / mediana tipo Fed (recortes de Dallas 24/31, Cleveland 8/8 y Boston 19/23), en `calc_tendencia.py`.
La media podada solo tiene sentido entre componentes (divisiones, grupos, clases): precio por precio da 0 porque dos tercios no cambian.
Estética: sistema de marca CEER (azul-600, ámbar, Cascadia Code + Inter, logo `ceer_` copiado del tablero, esquinas rectas,
gráficos firmados con la fuente y el logo). Tipografías y logo en `scripts/informe_inflacion/assets/`; la fuente de verdad del
sistema de diseño es el artifact https://claude.ai/artifact/91ATn5u7RbfrRyVtYn8yKs (tokens, informes, componentes).
Requiere `polars pandas numpy scipy pyarrow xlrd openpyxl`. Las series del INDEC se bajan de indec.gob.ar
(`serie_ipc_divisiones.csv`, `serie_ipc_aperturas.csv`, `sh_ipc_precios_promedio.xls`).

## Entorno de las sesiones en la nube
- `gh` solo anda por REST (`gh api repos/...`); `gh release download` y GraphQL están bloqueados.
- Desarrollar en la rama que indique la sesión; no abrir PR sin que se pida.
