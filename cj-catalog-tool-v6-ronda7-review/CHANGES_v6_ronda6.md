# v6 — sexta ronda (`TOOL_VERSION = "v6-paqueteA-ronda6"`)

Ronda limitada a los dos `OverflowError` que quedaron pendientes en la revisión independiente de la ronda 5 (H-8 y H-9). Se trabajó en una **copia nueva** (`cj-catalog-tool-v6-ronda6`) a partir de la ronda 5; no se modificaron v4, su respaldo, v5, el v6 original, WinFix ni las rondas anteriores (hashes comprobados antes y después). No se hizo ninguna llamada a CJ, ninguna autenticación, no se usó ninguna credencial real y no se consumieron puntos. No se tocó Shopify. Esta ronda **no declara la herramienta lista para un piloto ni recomienda llamadas reales a CJ**.

No cambió: H-6 (política de IDs) ni H-7 (`min_interval_seconds`), los seis endpoints permitidos, el máximo de tres errores aislados, los techos absolutos (2 páginas por categoría, 3500 puntos), el registro de puntos consumidos, los contadores de solicitudes, la política de reintentos, la extracción, el inventario, los almacenes, el protector de red de las pruebas ni el rastreador de `HTTPError`.

Antes de cambiar código se reprodujeron ambos fallos contra la ronda 5 (`confirmacion_h8_h9_antes.txt`) y se comprobó que las 10 pruebas nuevas **fallan** contra la ronda 5 sin parche (`pruebas_nuevas_contra_ronda5_sin_parche.txt`).

| ID | Qué cambió | Dónde | Pruebas |
|---|---|---|---|
| H-8 | `check_points_info()` llamaba a `math.isfinite()` sobre los números de `pointsInfo` que envía el servidor: con `10**400` (o `-10**400`) lanzaba `OverflowError`, y como se ejecuta en **cada** respuesta (`_record_points_info`, antes de clasificarla), la excepción salía del cliente y cortaba el procesamiento de una respuesta válida. Ahora solo **compara**: cada campo debe ser un entero o decimal (no booleano) de **0 a 10^12** (`POINTS_INFO_MAX_VALUE`, límite de cordura de esta herramienta, **no una regla de CJ**); NaN falla toda comparación, `±inf` queda fuera del rango, los enteros enormes se comparan sin convertirlos a decimal. Un `pointsInfo` inválido sigue siendo **ignorado por completo**: el saldo del servidor queda **desconocido** (no 0, no inventado), se cuenta como inválido, se avisa y la respuesta se clasifica con normalidad. Los mensajes ya no repiten un entero gigante | `cj_client.check_points_info`, `POINTS_INFO_MAX_VALUE`, `_value_text` | `test_r6_h8_*` (6) |
| H-9 | `_valid_price()` llamaba a `math.isfinite()` sobre el precio de cada opción de flete: con `10**400` lanzaba `OverflowError` y detenía todo el procesamiento de esa respuesta (y del resto). Ahora solo **compara** y exige un número (no booleano) de **0 a 1 000 000** (`MAX_FREIGHT_PRICE`, límite de cordura, **no una regla de CJ**). Un precio inválido hace que la respuesta sea `unexpected_shape` (con el motivo en `quote_problem`), **nunca** una cotización utilizable y **nunca** se convierte en 0. Se mantiene la separación: precio válido (incluido `0`) → `quoted`; precio ausente (`null` en ambos campos) → `unexpected_shape` con "neither logisticPrice nor totalPostageFee is present"; respuesta vacía → `empty_answer`; precio presente pero inválido → `unexpected_shape` con "is not a finite, non-negative number". Un precio inválido de una variante o de un producto no impide procesar las demás | `cj_extract._valid_price`, `MAX_FREIGHT_PRICE`, `_price_text`, `_freight_option_problem` | `test_r6_h9_*` (4) |

## Cambios de comportamiento a tener en cuenta (todos intencionales)
- Un `pointsInfo` con algún número mayor de 10^12 (antes se aceptaba cualquier número finito, p. ej. `1e308`) ahora se trata como **inválido**: el saldo del servidor queda desconocido en lugar de "conocido y enorme". El límite local `max_points` siempre se aplicó y sigue igual.
- Un precio de flete mayor de 1 000 000 (antes se aceptaba cualquier número finito) ahora hace que esa respuesta sea `unexpected_shape` (se conserva tal como llegó en `enrich_raw.json`, se marca para revisión).
- Un entero enorme en esos dos campos ya no produce una excepción no controlada.

## Cambios en pruebas
- Las cadenas de versión de las pruebas pasan a `v6-paqueteA-ronda6`. 10 pruebas nuevas (253 → 263). Ninguna prueba anterior se modificó. El protector de red, `expect_blocked()`, el rastreador de `HTTPError` y `tearDownModule()` no cambian.

## Hallazgos adicionales (NO corregidos; fuera del alcance; esperan tu autorización)
> **Actualización:** el de `parse_count` sin cota superior se corrigió en la ronda 7 (`CHANGES_v6_ronda7.md`); el resto sigue sin corregir.

- `cj_client._describe_number` y `_value_text` / `cj_extract._price_text` son tres pequeñas funciones casi iguales (mensajes seguros para enteros enormes); podrían unificarse. Es solo limpieza, sin efecto en el comportamiento.
- `cj_extract._valid_vid` no se usa en ningún sitio (código muerto desde la ronda 4; la validación real de `vid` está en `analyze_variant_inventories`).
- `cj_extract.id_problem` y `parse_count` convierten con `str()`/comparan enteros; un entero de más de 4300 dígitos como `id` no puede llegar desde JSON (el propio `json` lo rechaza antes), así que no hay un caso alcanzable.
- Ninguna otra llamada a `math.isfinite()` en `cj_client.py`, `cj_extract.py` o `cj_xlsx.py` recibe enteros: la de `parse_count` (`cj_extract`) y la de `cj_xlsx` se ejecutan solo sobre `float` (comprobado con `10**400`, `-10**400`, `10**4000`, `1e308`, `NaN` e `inf`: sin excepción).
- `parse_count` (cantidades de inventario) **no tiene cota superior**: un entero enorme (p. ej. `10**400`) o `1e308` en un campo de stock se lee como una cantidad real y se escribe tal cual. No es un `OverflowError` (no se corrigió ni se tocó) pero es el mismo tipo de dato absurdo; si quieres una cota de cordura para los conteos de stock, es una decisión aparte.

## Ambigüedades que NO se resolvieron (dependen de la documentación o de respuestas reales de CJ)
- Los límites de 10^12 (`pointsInfo`) y de 1 000 000 (precio de flete) **no vienen de CJ**: son cotas de cordura de la herramienta. Si CJ devolviera legítimamente un valor mayor, quedaría tratado como inválido/desconocido (nunca como un valor falso), y habría que ajustar la cota con evidencia real.
- Tipo y rango reales de `usedToday`/`remaining`/`total`, y moneda y rango reales de `logisticPrice`/`totalPostageFee`: no se han visto respuestas reales.
- Formato real de `pid`/`vid`; significado de `areaId`/`areaEn`; origen del flete; cómo muestra Microsoft Excel los `.xlsx`; ejecución de **esta** versión en Windows con Python 3.15.2 (la versión de 221 pruebas pasó allí; las rondas 4, 5 y 6 no se han ejecutado). Revisión independiente pendiente.
