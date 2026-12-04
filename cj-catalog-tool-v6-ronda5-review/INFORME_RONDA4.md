# Informe de la ronda 4 — v6 (`v6-paqueteA-ronda4`)

> **Actualización posterior (el texto original sigue abajo):** la ronda 5 (`INFORME_RONDA5.md`) encontró y corrigió dos fallos que esta ronda dejó: política de IDs inconsistente (H-6) y desbordamiento con enteros enormes en `min_interval_seconds` (H-7). El recuento de 239 pruebas corresponde solo a la ronda 4; la versión actual tiene 253.

Copia nueva `cj-catalog-tool-v6-ronda4`. v4, su respaldo, v5 y las copias anteriores de v6: sin cambios. Sin llamadas a CJ, sin autenticación, sin credenciales reales, sin puntos, sin Shopify. Pruebas ejecutadas por mí en **Linux, Python 3.13.18**. La versión anterior (221 pruebas) fue ejecutada por el propietario en **Windows, Python 3.15.2**: `OK (skipped=1)`; **esta versión no se ha ejecutado en Windows**. La herramienta **no está validada contra la API real de CJ** y esta ronda **no la declara lista para un piloto**.

## Estado por hallazgo
| ID | Estado | Justificación | Pruebas | Mutación (revertir el arreglo → las pruebas deben fallar) |
|---|---|---|---|---|
| H-1 | **Corregido** | Confirmado antes del cambio: con `max_points = 100`, `--max-points 3500` se aceptaba. Ahora 50 y 100 sí; 101 y 3500 no; validado antes de cualquier solicitud; el límite efectivo y su origen quedan registrados | `test_r4_h1_*` (5), `test_r3_f_*` ajustada | M1 y M9: detectadas |
| H-2 | **Corregido** | Confirmado: `NaN` entraba a `max(...)` y `_throttle()` no esperaba; `+inf` también se aceptaba. Ahora el cliente y la configuración rechazan los valores no finitos, los booleanos, el texto, `null`, listas, objetos y negativos | `test_r4_h2_*` (3) | M2 y M6: detectadas |
| H-3 | **Corregido** (con ambigüedades señaladas) | Confirmado: ninguno de esos campos se validaba (`"false"` pasaba). Reglas solo donde el código las justifica; ver ambigüedades en `CHANGES_v6_ronda4.md` | `test_r4_h3_*` (4) | M3 y M7: detectadas |
| H-4 | **Corregido** | Confirmado: un pid de 200 caracteres se aceptaba. pid 40 / vid 200; sin formato inventado; sin conversión; los registros inválidos se conservan y se explican | `test_r4_h4_*` (6) | M4, M5 y M8: detectadas |
| H-5 | **Corregido** | README, CHANGES_v6_ronda3 e INFORME_RONDA3 con el estado real; `SHA256_entrega.txt` regenerado; ZIP verificado | `verificacion_zip.txt` | no aplica |

## Hallazgo adicional sobre la entrega (H-5)
Los ZIP `winfix` a `winfix5` publicados en la rama de revisión incluían una carpeta `output/` (15 archivos: `run.log` y CSV de categorías de ejecuciones locales anteriores a esta ronda) y no estaban pensados para ello. No contienen claves ni tokens (se comprobó), pero **no deben formar parte de la entrega**; el ZIP de esta ronda no la incluye (`verificacion_zip.txt`). Los ZIP antiguos siguen en la rama de revisión: retirarlos es una decisión del propietario.

## Qué se comprobó y qué no
- Suite completa: 239 pruebas, OK con `-W error`, 0 `ResourceWarning`. Escáner de `HTTPError`: 0 respuestas abiertas. Protección de red: las pruebas de `NetworkGuardTests` pasan y `strace` solo muestra conexiones a `127.0.0.1` (`evidencia_red.txt`).
- Mutaciones: `resultado_mutaciones.txt`.
- **No** se abrió ningún `.xlsx` en Microsoft Excel. **No** se ejecutó esta versión en Windows. Nada se probó contra la API real de CJ.

## Pendiente (depende de CJ / otros entornos)
Formato real de `pid`/`vid`; significado de `areaId`/`areaEn`; formas reales de las respuestas; sobre real; origen del flete; Excel real; Windows para esta versión; revisión independiente de esta ronda.
