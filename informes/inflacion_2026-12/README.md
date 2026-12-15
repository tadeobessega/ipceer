# Informe de inflación, 15/12/2026

- `informe.html`: el informe completo (los datos van embebidos; se abre con doble clic, sin servidor).
- `datos.json`: datos que usa el informe (INDEC hasta noviembre 2026, IPCEER hasta el 14/12/2026).
- `cache/`: salida cruda de `calc_indec.py` y `calc_ipceer.py`, para reconstruir el informe sin recalcular
  (`armar_informe --cache informes/inflacion_2026-12/cache`).

Cómo se generó: ver `CLAUDE.md` (raíz del repo) y `scripts/informe_inflacion/`.
Medida principal del IPCEER: la última semana completa contra la de 4 semanas antes (28 días), porque el panel mensual de octubre tiene 8 días (D-81).
