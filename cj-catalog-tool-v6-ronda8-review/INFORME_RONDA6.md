# Informe de la ronda 6 — v6 (`v6-paqueteA-ronda6`)

> **Actualización posterior (el texto original sigue abajo):** el hallazgo `parse_count` sin cota se corrigió en la ronda 7 (`INFORME_RONDA7.md`). El recuento de 263 pruebas corresponde solo a la ronda 6; la versión actual tiene 272.

Copia nueva `cj-catalog-tool-v6-ronda6`, a partir de la ronda 5 entregada. v4, su respaldo, v5, el v6 original, WinFix y las rondas anteriores: sin cambios (hashes comprobados antes y después). Sin llamadas a CJ, sin autenticación, sin credenciales reales, sin puntos, sin Shopify. Pruebas ejecutadas por mí en **Linux, Python 3.13.18**. La versión de 221 pruebas fue ejecutada por el propietario en **Windows, Python 3.15.2** (`OK (skipped=1)`); **las rondas 4, 5 y 6 no se han ejecutado en Windows**. La herramienta **no está validada contra la API real de CJ** y esta ronda **no la declara lista para un piloto**. El alcance se limitó a H-8 y H-9.

## 1. Reproducción antes del parche (ronda 5, sin cambios)
- `confirmacion_h8_h9_antes.txt`: `check_points_info` con `10**400`, `-10**400` y `10**4000` en `usedToday`/`remaining`/`total` → `OverflowError` sin control, también dentro de `CJClient._record_points_info` (que se ejecuta en **cada** respuesta, antes de clasificarla). `_valid_price` y `classify_freight_response` con `10**400`, `-10**400`, `10**4000` → `OverflowError`; una opción buena junto a una con precio gigante también aborta. Además `1e308` se aceptaba como saldo y como precio.
- `pruebas_nuevas_contra_ronda5_sin_parche.txt`: las 10 pruebas nuevas ejecutadas contra la ronda 5 sin parche: **fallan las 10** (93 fallos/errores entre subpruebas, 46 `OverflowError`).

## 2. Correcciones implementadas
| ID | Estado | Resumen |
|---|---|---|
| H-8 | **Corregido** | `check_points_info` solo compara (sin `math.isfinite`): número no booleano de 0 a 10^12 (cota de cordura de la herramienta, no de CJ). Inválido → ignorado por completo, saldo **desconocido** (nunca 0 ni inventado), contado como inválido, con aviso; la respuesta se clasifica con normalidad; puntos consumidos, contadores de solicitudes y reintentos idénticos a una ejecución sin `pointsInfo` (probado) |
| H-9 | **Corregido** | `_valid_price` solo compara: número no booleano de 0 a 1 000 000 (cota de cordura de la herramienta, no de CJ). Precio inválido → `unexpected_shape` con motivo, nunca cotización y nunca 0; se mantiene la separación precio válido (`quoted`, incluido 0) / precio ausente (`unexpected_shape`, "neither … present") / respuesta vacía (`empty_answer`); el resto de variantes y productos se procesa |

Detalle y cambios de comportamiento: `CHANGES_v6_ronda6.md`.

## 3. Pruebas y mutaciones
- Suite completa: **263 pruebas, OK**, con `-W error`, 0 `ResourceWarning` (`resultado_suite_ronda6.txt`). Eran 253; las 10 nuevas son `test_r6_h8_*` (6) y `test_r6_h9_*` (4). Ninguna prueba anterior se modificó. También se ejecutó **desde el ZIP extraído** (`verificacion_zip.txt`).
- Mutaciones: 20, **20 detectadas** (`resultado_mutaciones_ronda6.txt`): 8 de H-8 (volver a `math.isfinite`, quitar la cota, subirla a 10^500, aceptar booleanos, leer un `pointsInfo` inválido como saldo 0, hacer que lance excepción, repetir el valor en el mensaje, contarlo como ausente), 8 de H-9 (ídem; coaccionar texto; rechazar el precio 0; aceptar el inválido como cotización) y 4 de rondas anteriores (H-6, H-7, `--max-points`) para comprobar que siguen protegidas.
- Escáner de `HTTPError`: 0 respuestas abiertas (`resultado_escaner_httperror.txt`).
- Red: `strace` sobre toda la suite: solo conexiones a `127.0.0.1` (`evidencia_red.txt`).
- ZIP: sin `output/`, claves, tokens ni temporales; extraído, `sha256sum -c` con 0 fallos (`verificacion_zip.txt`). Manifiestos: `SHA256_entrega.txt` (dentro del ZIP), `SHA256_contenido_del_zip.txt`, `SHA256_entrega_ronda6.txt`.
- Invariantes: v4, su respaldo, v5, el v6 original y las rondas 4 y 5 sin cambios (`invariantes_v4_v5_v6_ronda4_ronda5.txt`).

## 4. Archivos modificados
`cj_client.py` y `cj_extract.py` (producción), `tests/test_tool.py`, `README.md`, `CHANGES_v6_ronda5.md` e `INFORME_RONDA5.md` (solo una nota de actualización), `SHA256_entrega.txt`; nuevos: `CHANGES_v6_ronda6.md`, `INFORME_RONDA6.md`. `cj_xlsx.py` y las configuraciones no cambiaron. Los hashes están en `SHA256_entrega_ronda6.txt`, y el diff exacto en `diff_ronda6_solo_cambios.diff`.

## 5. Lo que sigue dependiendo de CJ o de decisiones tuyas
- Las cotas de 10^12 (`pointsInfo`) y 1 000 000 (precio) las puse yo; CJ no las documenta. Un valor legítimo mayor quedaría como inválido/desconocido (nunca como un valor falso).
- Tipo y rango reales de `usedToday`/`remaining`/`total` y de `logisticPrice`/`totalPostageFee`: no se han visto respuestas reales.
- Hallazgos adicionales **sin corregir** (esperan tu autorización; ver `CHANGES_v6_ronda6.md`): `parse_count` no tiene cota superior (un stock de `10**400` se lee como cantidad real); `_valid_vid` es código muerto; tres funciones casi iguales para mensajes seguros de enteros enormes.
- No se ejecutó esta versión en Windows ni se abrió ningún `.xlsx` en Microsoft Excel. Nada se probó contra la API real.
