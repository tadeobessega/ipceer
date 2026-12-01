# Informe de inflación, 1/12/2026

- `informe.html`: el informe completo (los datos van embebidos; se abre con doble clic, sin servidor).
- `datos.json`: datos que usa el informe (INDEC hasta octubre 2026, IPCEER hasta el 30/11/2026).
- `cache/`: salida cruda de `calc_indec.py` y `calc_ipceer.py`, para reconstruir el informe sin recalcular
  (`armar_informe --cache informes/inflacion_2026-11/cache`).

Cómo se generó: ver `CLAUDE.md` (raíz del repo) y `scripts/informe_inflacion/`.
Medida principal del IPCEER: semana 44 contra semana 48 (28 días), porque el panel mensual de octubre tiene 8 días (D-81).
