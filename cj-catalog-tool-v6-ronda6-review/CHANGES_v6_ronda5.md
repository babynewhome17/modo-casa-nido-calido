# v6 — quinta ronda (`TOOL_VERSION = "v6-paqueteA-ronda5"`)

Ronda pequeña de corrección sobre `cj-catalog-tool-v6-ronda4`, pedida tras una revisión independiente (H-6 y H-7). Se trabajó en una **copia nueva** (`cj-catalog-tool-v6-ronda5`); no se modificaron v4, su respaldo, v5, el v6 original ni la ronda 4 (hashes comprobados antes y después). No se hizo ninguna llamada a CJ, ninguna autenticación, no se usó ninguna credencial real y no se consumieron puntos. No se tocó Shopify. Esta ronda **no declara la herramienta lista para un piloto ni recomienda llamadas reales a CJ**.

No cambió: los seis endpoints permitidos, el máximo de tres errores aislados, los techos absolutos (2 páginas por categoría, 3500 puntos), la extracción, el inventario y el flete, el protector de red de las pruebas, el rastreador de `HTTPError` ni `config.example.json`.

Antes de cambiar código se reprodujeron los dos hallazgos contra la ronda 4 (`confirmacion_h6_h7_antes.txt`): **ambos existían**.

| ID | Qué cambió | Dónde | Pruebas |
|---|---|---|---|
| H-6 | **Una sola política de IDs.** (a) `usable_product_id()` ya no valida un valor y envía otro: `id_problem` **no recorta**, así que un ID con espacios en los extremos (también NBSP u otros espacios Unicode) no es utilizable y no se envía. (b) Un `pid` con coma, punto y coma, comillas, barras u otros delimitadores no es utilizable en el catálogo (en `--ids` la coma es el separador). (c) Todo lo que el catálogo marca como utilizable lo acepta `enrich` sin cambios, y lo que `enrich` toma sin cambios es utilizable (misma función `id_problem(strict=True)` en ambos). Entrada escrita a mano: se recortan **solo** espacio, tabulador, CR y LF ASCII en los extremos (normalización explícita; el valor recortado es el que se valida y se usa). `--ids-file` se parte **solo** en LF/CRLF (antes `splitlines()` partía también en U+2028, U+0085, CR suelto, etc., y convertía una entrada en dos IDs sin aviso). Ceros iniciales intactos. Un `vid` con espacios en los extremos ahora deja el inventario desconocido (`inventory_fields_invalid`) en vez de enviarse recortado | `id_problem(value, max_len, strict)`, `ID_FORBIDDEN_CHARS`, `INPUT_TRIM_CHARS`, `_trim_input`, `usable_product_id`, `_check_token` (comparte el veredicto), `read_ids` | `test_r5_h6_*` (9) |
| H-7 | `math.isfinite(10**1000)` lanzaba `OverflowError` sin control (en el cliente y en la validación de la configuración). Ahora `validate_min_interval` solo **compara** (Python compara enteros y flotantes exactamente) y `math.isfinite` ya no se llama con enteros; rechaza con `ValueError` (y `ConfigError` en la configuración) booleanos, `NaN`, `±inf`, negativos, texto, `null`, listas, objetos y todo lo que esté fuera de **0 a 3600** (`MAX_MIN_INTERVAL_SECONDS`, límite de cordura de esta herramienta, **no una regla de CJ**). El mensaje no repite un entero gigante. El mínimo de producción de 1.1 s se mantiene. La misma función valida en `validate_config()` y en el constructor de `CJClient`. Un entero de 5000 dígitos en el JSON de configuración (que `json` ya rechaza) también termina en error controlado | `cj_client.validate_min_interval`, `MAX_MIN_INTERVAL_SECONDS` | `test_r5_h7_*` (6) |

## Cambios de comportamiento a tener en cuenta (todos intencionales)
- Un `id` de producto de la lista con espacios en los extremos (p. ej. `" ABC"`) antes se aceptaba y se guardaba con los espacios; ahora se conserva el producto **marcado** "sin id utilizable" con el motivo, y no se pasa a `enrich`.
- Un `pid` con `,` `;` `/` `:` `+` y otros delimitadores, o con caracteres no ASCII, que antes el catálogo daba por utilizable pero `enrich` rechazaba, ahora el catálogo también lo marca.
- `enrich --ids "A\u00a0"` (espacio no separable en el borde) ya no se recorta en silencio: se rechaza.
- `--ids-file`: una línea con U+2028, U+0085, CR suelto, etc. ya no se divide en dos IDs: se rechaza.
- `min_interval_seconds` mayor de 3600 se rechaza (antes se aceptaba cualquier número finito).

## Cambios en pruebas
- `test_r3_c_identical_repeats_of_a_vid_are_counted_once`: ya no espera que `" 1 "` se lea como `"1"` (ahora es un `vid` ilegible); la prueba comprueba además ese rechazo.
- `test_r4_h4_variant_ids_use_the_200_limit_and_the_reason_is_reported`: un `vid` de solo espacios ahora se informa como "whitespace" (antes "empty", porque se recortaba antes de mirar).
- Las cadenas de versión de las pruebas pasan a `v6-paqueteA-ronda5`.
- 14 pruebas nuevas (239 → 253). El resto no se tocó. El protector de red, `expect_blocked()`, el rastreador de `HTTPError` y `tearDownModule()` no cambian.

## Hallazgo adicional que NO se corrigió en esta ronda (fuera del alcance pedido)
> **Actualización:** corregido en la ronda 6 (`CHANGES_v6_ronda6.md`: H-8 y H-9).

La misma clase de fallo (`math.isfinite` o conversión sobre un entero enorme) existe en otros tres puntos que procesan **datos de la respuesta del servidor**, no de la configuración: `cj_client.py` (validación de `pointsInfo`: un `total` de `10**400` en una respuesta lanzaría `OverflowError`) y `cj_extract.py` (`_valid_price`). `parse_count` y `cj_xlsx.py` no fallan con enteros enormes. No los toqué porque la ronda pedía no cambiar extracción/inventario/flete salvo necesidad estricta para H-6; es una decisión tuya si quieres corregirlos en una ronda aparte.

## Ambigüedades que NO se resolvieron (no se inventaron reglas de negocio)
- **Formato real de `pid`/`vid`**: CJ solo documenta el largo (40 y 200). La lista de delimitadores prohibidos en un `pid` es una decisión **conservadora de esta herramienta** (lo que no puede viajar sin riesgo en un argumento, un archivo o un CSV), no una regla de CJ. Si CJ usara alguno de esos caracteres en un `pid` real, el producto quedaría marcado para revisión (nunca se enviaría); habría que ajustar la lista con evidencia real.
- El tope de 3600 s de `min_interval_seconds` es arbitrario (una hora entre llamadas); no viene de la documentación de CJ.
- Un `vid` no se limita a ASCII porque la herramienta es quien lo envía, no se pasa por argumentos ni archivos.

## Qué sigue dependiendo de CJ / de otros entornos
Formato real de `pid`/`vid`; significado real de `areaId`/`areaEn`; formas reales de las respuestas; origen del flete; cómo muestra Microsoft Excel los `.xlsx` (solo se leyeron con openpyxl y LibreOffice); ejecución de **esta** versión en Windows (la versión de 221 pruebas pasó en Windows / Python 3.15.2: `OK (skipped=1)`; la ronda 4 y la ronda 5 no se han ejecutado allí). Revisión independiente pendiente.
