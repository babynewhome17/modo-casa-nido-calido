# Informe de la ronda 7 — v6 (`v6-paqueteA-ronda7`)

> **Actualización posterior:** la ronda 7 se ejecutó en Windows / Python 3.15.2 (según informó el propietario): 272 pruebas, `FAILED (errors=1, skipped=1)`; el único error (`PermissionError: [WinError 5]` en `test_r6_h8_...`) lo causaba `run.log` abierto tras `main()` y se corrige en la ronda 8 (`INFORME_RONDA8.md`). El texto original sigue abajo y **no** se ha reescrito (donde dice que las rondas 4 a 7 no se habían ejecutado en Windows, léase con esta actualización).

Copia nueva `cj-catalog-tool-v6-ronda7`, a partir de la ronda 6 entregada. v4, su respaldo, v5, el v6 original, WinFix y las rondas anteriores: sin cambios (hashes comprobados antes y después). Sin llamadas a CJ, sin autenticación, sin credenciales reales, sin puntos, sin Shopify. Pruebas ejecutadas por mí en **Linux, Python 3.13.18**. La versión de 221 pruebas fue ejecutada por el propietario en **Windows, Python 3.15.2** (`OK (skipped=1)`); **las rondas 4 a 7 no se han ejecutado en Windows**. La herramienta **no está validada contra la API real de CJ** y esta ronda **no la declara lista para un piloto**. El alcance se limitó a `parse_count`, con la cota de 10^9 elegida por el propietario.

## 1. Reproducción antes del parche (ronda 6, sin cambios)
- `confirmacion_parse_count_antes.txt`: `parse_count` devolvía una cantidad válida para `10**400`, `10**4000`, `1e308`, `"9"*400`, `10**9 + 1` y `"1000000001"`; con `10**400` el análisis de inventario daba `ok=True` y la variante como elegible (existencias "confirmadas"). Con `"9"*5000`, `"9"*4301` y `"0"*5000 + "7"` lanzaba un `ValueError` sin control (límite de 4300 dígitos de `int()`), que cortaba `analyze_variant_inventories`.
- `pruebas_nuevas_contra_ronda6_sin_parche.txt`: las 9 pruebas nuevas contra la ronda 6 sin parche: **fallan 8** (36 fallos y 13 errores entre subpruebas); la que pasa es la que fija que lo ya ilegible siga ilegible (no cambia de comportamiento, y debe pasar antes y después).

## 2. Corrección implementada
| Qué | Estado |
|---|---|
| `parse_count`: cota `MAX_INVENTORY_COUNT = 10**9` (cota de cordura de CASA NOVA, no de CJ); lo que la supere es `None` (ilegible), nunca 0 ni una cantidad | **Corregido** |
| Enteros solo comparados (nunca convertidos a `float`) | **Corregido** |
| Textos: ceros iniciales quitados y longitud medida (máx. 10 dígitos) antes de `int()`; sin `ValueError` | **Corregido** |
| `NaN`, infinitos, booleanos, negativos, fracciones y formatos no admitidos: siguen ilegibles; cero real = 0; valores normales idénticos (siempre `int`) | **Sin cambios** (probado) |
| Efecto: un inventario fuera de rango deja el producto en estado **desconocido** (listado: `inventory_fields_invalid`, el producto se conserva marcado y sin cifras; `enrich`: `us_row_stock_unreadable`), no como producto con existencias confirmadas | **Probado de extremo a extremo** |

Detalle y cambios de comportamiento: `CHANGES_v6_ronda7.md`.

## 3. Pruebas y mutaciones
- Suite completa: **272 pruebas, OK**, con `-W error`, 0 `ResourceWarning` (`resultado_suite_ronda7.txt`). Eran 263; 9 nuevas (`test_r7_*`). **Una prueba antigua se ajustó a propósito**: `test_parse_count_never_turns_unknown_into_zero` esperaba que `"9007199254740993"` se leyera exacto; con la cota es ilegible (explicado en `CHANGES_v6_ronda7.md`). También se ejecutó **desde el ZIP extraído** (`verificacion_zip.txt`).
- Mutaciones: 17, **17 detectadas** (`resultado_mutaciones_ronda7.txt`): 12 de `parse_count` y sus consumidores (sin cota para enteros, conversión a `float`, cota subida a 10^500, sin medir el texto antes de `int()`, texto sin comparar con la cota, fuera de rango como 0, ceros iniciales sin quitar, cero real como desconocido, booleanos aceptados, decimales sin cota, el listado y `enrich` ya no tratan lo ilegible como desconocido) y 5 de rondas anteriores (H-8, H-9, H-7, H-6, `--max-points`).
- Escáner de `HTTPError`: 0 respuestas abiertas (`resultado_escaner_httperror.txt`).
- Red: `strace` sobre toda la suite: solo conexiones a `127.0.0.1` (`evidencia_red.txt`).
- ZIP: sin `output/`, claves, tokens ni temporales; extraído, `sha256sum -c` con 0 fallos. Manifiestos: `SHA256_entrega.txt` (dentro del ZIP), `SHA256_contenido_del_zip.txt`, `SHA256_entrega_ronda7.txt`.
- Invariantes: v4, su respaldo, v5, el v6 original, WinFix5 y las rondas 4, 5 y 6 sin cambios (`invariantes_v4_a_ronda6.txt`).

## 4. Archivos modificados
Producción: solo `cj_extract.py` (`parse_count`, `MAX_INVENTORY_COUNT`, versión). `tests/test_tool.py`, `README.md`, `CHANGES_v6_ronda6.md` e `INFORME_RONDA6.md` (solo una nota de actualización), `SHA256_entrega.txt`; nuevos: `CHANGES_v6_ronda7.md`, `INFORME_RONDA7.md`. `cj_client.py`, `cj_xlsx.py` y las configuraciones no cambiaron. Hashes: `SHA256_entrega_ronda7.txt`; diff exacto: `diff_ronda7_solo_cambios.diff`.

## 5. Lo que sigue dependiendo de CJ o de decisiones tuyas
- La cota de 10^9 (como las de 10^12 y 1 000 000 de la ronda 6) la fijó CASA NOVA; CJ no documenta ninguna. Un valor legítimo mayor quedaría desconocido (para revisión), nunca falso.
- No se han visto respuestas reales: tipo y significado de los campos de inventario, `pointsInfo`, precios de flete, formato de `pid`/`vid`, `areaId`/`areaEn`, origen del flete.
- Hallazgos adicionales **sin corregir** (esperan tu autorización; ver `CHANGES_v6_ronda7.md`): caracteres especiales escritos literalmente (invisibles) en el código de pruebas de las rondas 4 y 5; `_valid_vid` es código muerto y hay tres funciones casi iguales para mensajes seguros.
- No se ejecutó esta versión en Windows ni se abrió ningún `.xlsx` en Microsoft Excel. Nada se probó contra la API real.
