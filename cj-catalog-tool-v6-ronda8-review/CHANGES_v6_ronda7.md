# v6 — séptima ronda (`TOOL_VERSION = "v6-paqueteA-ronda7"`)

> **Actualización posterior:** la ronda 7 se ejecutó en Windows / Python 3.15.2 (según informó el propietario): 272 pruebas, `FAILED (errors=1, skipped=1)`; el único error (`PermissionError: [WinError 5]` en `test_r6_h8_...`) lo causaba `run.log` abierto tras `main()` y se corrige en la ronda 8 (`CHANGES_v6_ronda8.md`). El texto original sigue abajo y **no** se ha reescrito.

Ronda limitada **exclusivamente** a `parse_count` (la lectura de cantidades de inventario), autorizada por el propietario tras el hallazgo de la ronda 6. Se trabajó en una **copia nueva** (`cj-catalog-tool-v6-ronda7`) a partir de la ronda 6; no se modificaron v4, su respaldo, v5, el v6 original, WinFix ni las rondas anteriores (hashes comprobados antes y después). No se hizo ninguna llamada a CJ, ninguna autenticación, no se usó ninguna credencial real y no se consumieron puntos. No se tocó Shopify. Esta ronda **no declara la herramienta lista para un piloto ni recomienda llamadas reales a CJ**.

No cambió: H-6 a H-9, los límites de 2 páginas y 3500 puntos, los seis endpoints permitidos, la política de IDs, la selección de productos, almacenes y fletes, ni el protector de red y el rastreador de `HTTPError` de las pruebas. Solo se modificó una función de producción: `cj_extract.parse_count` (más la constante `MAX_INVENTORY_COUNT` y el número de versión).

Antes de cambiar código se reprodujo el problema contra la ronda 6 (`confirmacion_parse_count_antes.txt`) y se comprobó que 8 de las 9 pruebas nuevas **fallan** contra la ronda 6 sin parche; la novena fija que lo ya ilegible siga ilegible y, como es de esperar, ya pasaba (`pruebas_nuevas_contra_ronda6_sin_parche.txt`).

## Qué se reprodujo (ronda 6)
- `parse_count(10**400)`, `parse_count(10**4000)`, `parse_count(1e308)`, `parse_count("9"*400)` y `parse_count(10**9 + 1)` devolvían una **cantidad válida**; en el análisis de inventario de variantes ese producto quedaba con existencias "confirmadas" y variante elegible.
- `parse_count("9"*5000)`, `parse_count("9"*4301)` y `parse_count("0"*5000 + "7")` lanzaban un `ValueError` **sin control** (límite de 4300 dígitos de `int()`), que cortaba el análisis.

## Qué cambió
| Qué | Detalle |
|---|---|
| Cota | `MAX_INVENTORY_COUNT = 10**9` por campo de inventario de una variante: **cota de cordura de CASA NOVA, no una regla de CJ**. Un valor mayor devuelve `None` (ilegible), nunca 0 ni una cantidad válida |
| Enteros y decimales | Los enteros solo se **comparan** (no se convierten a `float`); un decimal no finito o con fracción sigue siendo ilegible; un decimal por encima de la cota es ilegible; `-0.0` sigue siendo 0 |
| Textos numéricos | Se quitan los ceros iniciales y se **mide** el texto antes de llamar a `int()` (como máximo 10 dígitos): un texto de miles de dígitos ya no puede lanzar `ValueError`. Los ceros iniciales de un texto válido se conservan en el sentido de antes (`"007"` es 7; `"0"*5000 + "7"` es 7) |
| Sin cambios | `NaN`, infinitos, booleanos, negativos, fracciones, `null`, listas, objetos y formatos no admitidos (`"1e3"`, `"1_0"`, dígitos no ASCII, `"+5"`, `"5,0"`…) siguen siendo ilegibles; el cero real sigue siendo cero; los valores normales devuelven exactamente lo mismo y siempre `int` |

Efecto en el análisis: en el listado, una cantidad fuera de rango en una fila del país configurado produce `inventory_fields_invalid` (inventario **desconocido**; el producto se conserva con `needs_review` y sin cifras derivadas, no se descarta como "cero confirmado"). En `enrich`, una fila con `cjInventoryNum` fuera de rango queda como `us_row_stock_unreadable` (desconocido), nunca como almacén/área con existencias reales. En filas de **otros países** el valor queda desconocido (`None`) y no afecta al país configurado (mecanismo ya existente).

## Cambios de comportamiento a tener en cuenta (todos intencionales)
- Una cantidad mayor de 10^9 (antes se aceptaba cualquier entero) se trata como ilegible. Esto incluye valores como `9007199254740993`, que antes se leían exactos.
- Un texto de más de 4300 dígitos ya no provoca una excepción: es ilegible (o, si son ceros iniciales con un valor pequeño, ese valor).

## Cambios en pruebas
- `test_parse_count_never_turns_unknown_into_zero`: fijaba que `"9007199254740993"` se leyera como ese entero (una prueba de precisión de enteros); con la cota es ahora **ilegible**. Se movió a la lista de ilegibles y se sustituyó por casos dentro de la cota (`"999999999"`, `"1000000000"`). La precisión sin conversión a `float` queda cubierta por las pruebas de `10**400`, `10**4000` y de los textos largos.
- Las cadenas de versión pasan a `v6-paqueteA-ronda7`. 9 pruebas nuevas (263 → 272): 5 unitarias de `parse_count`, 2 del análisis del listado (campo por campo, y otro país), 1 de una ejecución completa (`run`) y 1 de `enrich`.

## Hallazgos adicionales (NO corregidos; fuera del alcance; esperan tu autorización)
- **Caracteres invisibles en el código de pruebas.** En el bloque de pruebas de la ronda 5 (y 27 caracteres anteriores a la ronda 5) los caracteres especiales (espacio no separable, U+200B, U+2028, U+FEFF, U+2060, …) están escritos **literalmente** en `tests/test_tool.py`, no como escapes `\uXXXX`: las pruebas funcionan, pero un revisor no los ve. Convertirlos en escapes no cambia el comportamiento; propongo hacerlo en una ronda aparte, si lo autorizas.
- `cj_extract._valid_vid` es código muerto (desde la ronda 4); hay tres funciones casi iguales para mensajes seguros con enteros enormes (`_describe_number`, `_value_text`, `_price_text`). Solo limpieza.
- Un entero de más de 4300 dígitos **dentro de un JSON** no llega a ninguna validación: el propio `json` lo rechaza antes y la respuesta se trata como JSON no válido (comprobado en `variantInventories`).

## Ambigüedades que NO se resolvieron (dependen de la documentación o de respuestas reales de CJ)
- La cota de 10^9 **no viene de CJ**. Si CJ informara legítimamente más de 10^9 unidades en un campo, quedaría desconocido (para revisión), nunca falso.
- No se han visto respuestas reales: tipo real de `cjInventory`/`factoryInventory`/`totalInventory`/`cjInventoryNum` (entero, texto, decimal), y su significado exacto.
- Cotas de 10^12 (`pointsInfo`) y 1 000 000 (precio de flete) de la ronda 6; formato real de `pid`/`vid`; significado de `areaId`/`areaEn`; origen del flete; Microsoft Excel (nunca probado); ejecución en Windows con Python 3.15.2 (la versión de 221 pruebas pasó allí; las rondas 4 a 7 no se han ejecutado). Revisión independiente pendiente.
