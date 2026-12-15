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
dispersión, comparación con meses anteriores). Última corrida (15/12/2026, INDEC hasta noviembre, IPCEER hasta el 14/12): `informes/inflacion_2026-12/`.
```
python -m scripts.informe_inflacion.bajar_datos --destino DATOS          # >1 GB; INDEC + release + rama datos-base
python -m scripts.informe_inflacion.armar_informe --datos DATOS --salida informes/NUEVO --embebido
# con --cache DIR (indec.json e ipceer.json ya calculados) se saltea el cálculo (~40 s)
```
Contenido (acotado a pedido): Parte 1 INDEC (mapa de calor por división, dispersión entre divisiones, efecto de los outliers sobre el
nivel general, nivel general contra mediana, dispersión por regiones, grupos por región, precios promedio de productos) y Parte 2 IPCEER
(distribución de los precios que cambiaron, valores más frecuentes, cambios de precio semana a semana). Sin comparaciones INDEC contra
IPCEER, sin media podada tipo Fed (el cálculo sigue en `calc_tendencia.py`) y sin aclaraciones largas.
Estética: obligatorio seguir la skill `ceer-estetica` del sistema de marca (artifact https://claude.ai/artifact/91ATn5u7RbfrRyVtYn8yKs,
archivo `project/skill-ceer/SKILL.md`; se baja con la herramienta Artifact, action read). Puntos que ya fallaron: un solo ancho de
contenido (sin max-width en textos), sin volantas obvias, 24 px entre bloques, gráficos en pares del mismo alto (nunca un gráfico
chico al lado de una tarjeta gigante), etiquetas de serie al final de la línea y sin leyenda, tarjetas de indicador con ▲/▼/=,
botones "i" y "PNG" en cada gráfico, un solo ámbar, títulos descriptivos. Tipografías y logo en `scripts/informe_inflacion/assets/`.
Requiere `polars pandas numpy scipy pyarrow xlrd openpyxl`. Las series del INDEC se bajan de indec.gob.ar
(`serie_ipc_divisiones.csv`, `serie_ipc_aperturas.csv`, `sh_ipc_precios_promedio.xls`).

## Entorno de las sesiones en la nube
- `gh` solo anda por REST (`gh api repos/...`); `gh release download` y GraphQL están bloqueados.
- Desarrollar en la rama que indique la sesión; no abrir PR sin que se pida.

## Actualizar el informe
1. INDEC: bajar de nuevo `serie_ipc_divisiones.csv`, `serie_ipc_aperturas.csv` y `sh_ipc_precios_promedio.xls` (salen a mediados de mes).
2. IPCEER: `datos_github.json` del release y los paneles diarios nuevos de la rama `datos-base` (`bajar_datos` hace todo).
3. `armar_informe` toma solo la última semana completa y el último día disponible; no hay fechas fijas en el código ni en la plantilla.
