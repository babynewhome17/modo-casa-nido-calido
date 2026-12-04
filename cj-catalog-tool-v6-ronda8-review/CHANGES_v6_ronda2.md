# v6 — segunda ronda de correcciones (`TOOL_VERSION = "v6-paqueteA-ronda2"`)

Solo se modificó v6. v4, su respaldo y v5 no se tocaron (hashes comprobados antes y después). No se hizo ninguna llamada a CJ, no se usó ninguna credencial real y no se consumieron puntos: todas las pruebas usan un servidor simulado en `127.0.0.1` con datos sintéticos. Las pruebas se ejecutaron en Linux (Python 3.13); **no se ejecutaron en Windows ni con Python 3.15.2**. La herramienta **no está validada contra CJ**.

No cambió: `max_pages_per_category: 2`, `max_points: 3500`, la lista de 6 endpoints, el límite de 3 fallos aislados, ni la estrategia de selección de productos y variantes.

## Hallazgos

| ID | Corrección | Prueba que lo demuestra (`tests/test_tool.py`) |
|---|---|---|
| H-1 | Una etiqueta de área solo se acepta si no es vacía, sin caracteres de control, ni marcador (`null`, `N/A`, `-`…), ni número ≤ 0, ni el propio país. **Ninguna variante se declara "almacén confirmado"**: el estado pasa a `us_area_reported_with_real_stock` y `warehouse_identity_demonstrated = False`. Sin equivalencia entre `areaId`, `areaEn`, `stockId` y `storageId` | `test_r2_h1_*` |
| H-2 | `min_variant_inventory` debe ser entero ≥ 1 (no bool ni texto) y `country_code` dos letras mayúsculas; error antes de crear carpetas o pedir la clave | `test_r2_h2_*` |
| H-3 | `quoted` exige objeto con `logisticName` de texto no vacío y precio numérico finito ≥ 0; si no, `unexpected_shape` con `quote_problem` | `test_r2_h3_*` |
| H-4 | Un objeto JSON sin `code` ni `result` es `InvalidResponse` (`unstructured_body`). `getCategory` con estructura inválida se rechaza antes de pedir productos. `enrich` con respuestas ilegibles termina con código 3 (`uninterpretable_answers`) | `test_r2_h4_*` |
| H-5 | Totales separados: reportado, verificado, que cumple el mínimo, elegible según la regla configurada y de fábrica; vacíos si el inventario es desconocido; `us_eligibility_rule` | `test_r2_h5_*` |
| H-6 | `csv_protect` en **todos** los CSV (un apóstrofo inicial en celdas que empiezan por `= + - @ tab CR LF`, salvo números simples); reversible con `csv_unprotect`; el JSON crudo no cambia; los IDs no se convierten en números | `test_r2_h6_*` |
| H-7 | Un fallo de `queryByVid` o de `freightCalculate` queda en la fila de variante (`request_failed`, `request_error`, `needs_review`) y en la fila de producto | `test_r2_h7_*` |
| H-8 | `authenticate` valida el tipo de `data`; el stock con tipo inesperado ya no produce `AttributeError` y la respuesta original se guarda tal cual | `test_r2_h8_*`, `test_r2_h4_enrich_with_answers…` |
| H-9 | `cj_product_id` queda vacío si el producto no tiene id utilizable; las entradas que no son objetos van a `dropped_products.csv` (`entry_not_an_object`) | `test_r2_h9_*`, `test_r2_identifiers_of_19_digits…` |
| H-10 | Un ID no puede contener delimitadores, símbolos de URL/consulta ni caracteres no ASCII (`--ids` y `--ids-file`). **No se valida ningún formato** (solo hay evidencia real de `category_id`); `id_shapes` y `id_format_note` lo documentan | `test_r2_h10_*` |
| H-11 | `parse_count` solo acepta dígitos ASCII (`1_0`, `1e3`, dígitos Unicode, `+5` → desconocido) | `test_r2_h11_*`, `test_parse_count_*` |
| H-12 | `freight_origin_identified` y las etiquetas tipadas (`areaEn:` / `areaId:`) en `enrich_variant_checks.csv`; los nombres de columna ya no afirman "confirmado" | `test_r2_h12_*`, `test_r2_h1_no_column…` |
| H-13 | Eliminados `patch_enrich.py` y `patch_freight.py` (`CHANGES_v5_fase1_2.md` los menciona como historial) | `test_r2_h13_*` |
| H-14 | `vid` `1` y `"1"` cuentan como una variante; `other_country_only` anota que contradice el filtro de país | `test_r2_h14_*` |

## Renombres y cambios de comportamiento que no pedía el texto literal (para tu decisión)

- Columnas de `products.csv`: se quitan `us_real_stock_total`, `us_virtual_factory_stock_total`, `us_variants_with_real_verified_stock`; entran `us_variants_eligible`, `us_eligibility_rule` y los cinco totales.
- `enrich`: `us_warehouse_confirmed` → `us_area_reported_with_real_stock`; `us_warehouse_status` → `us_area_status`; `confirmed` → `us_area_reported_with_real_stock`; `us_warehouses` → `us_area_labels`.
- Regla de sobre: se exige `code` o `result`. Si la API real no los enviara siempre, la herramienta se detendría en la autenticación (cuesta 0 puntos) en lugar de aceptar respuestas sin estructura.
- `getCategory` es estricto: una categoría sin `categoryId` utilizable, un árbol vacío o tipos incorrectos dan error.
- Las reglas de etiqueta de área son conservadoras: solo pueden retener una etiqueta, nunca inventarla.
- Precio `0` se acepta como cotización válida.

## Qué sigue dependiendo de CJ (no se puede resolver sin respuestas reales)

Formato real de `pid`/`vid`; si `areaId`/`areaEn` identifican un almacén físico; forma real de `variantInventories`, `queryByVid` y `freightCalculate`; si el sobre real siempre trae `code`/`result`; desde qué almacén se calcula el flete; unidades de los plazos; comportamiento en Windows / Python 3.15.2.
