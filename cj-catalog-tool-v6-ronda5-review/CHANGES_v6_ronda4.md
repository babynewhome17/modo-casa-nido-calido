# v6 — cuarta ronda (`TOOL_VERSION = "v6-paqueteA-ronda4"`)

> **Actualización posterior (el texto original sigue abajo):** la ronda 5 (`CHANGES_v6_ronda5.md`) cambió dos cosas de esta ronda: los espacios en los extremos de un ID **ya no se toleran** en el catálogo (antes se ignoraban y se enviaba el valor original) y `min_interval_seconds` tiene ahora un tope de 3600 y no se rompe con enteros enormes. Donde abajo se dice que "los espacios en los extremos se siguen tolerando", eso ya no es cierto.

Ronda de correcciones pedida tras una revisión independiente del código publicado (H-1 a H-5). Se trabajó en una **copia nueva** (`cj-catalog-tool-v6-ronda4`); no se modificaron v4, su respaldo, v5 ni las copias anteriores de v6 (hashes comprobados antes y después). No se hizo ninguna llamada a CJ, ninguna autenticación, no se usó ninguna credencial real y no se consumieron puntos. No se tocó Shopify. Esta ronda **no declara la herramienta lista para un piloto ni recomienda llamadas reales a CJ**.

No cambió: los seis endpoints permitidos, el máximo de tres errores aislados, los techos absolutos (2 páginas por categoría, 3500 puntos), la selección de productos y variantes, el protector de red de las pruebas ni `config.example.json`.

Antes de cambiar código se reprodujeron los cuatro hallazgos de código contra la versión anterior (`confirmacion_hallazgos_antes.txt`): **ninguno estaba corregido**.

| ID | Qué cambió | Dónde | Pruebas |
|---|---|---|---|
| H-1 | `--max-points` solo puede **reducir** el presupuesto de la configuración: con `max_points = 100` se aceptan 50 y 100; 101 y 3500 se rechazan **antes** de cualquier solicitud, de crear carpetas o de pedir la clave. Un `max_points` inválido o sobre el techo en el archivo sigue rechazándose aunque el CLI sea válido. `config_effective.effective_limits` y la primera línea de `run.log` muestran el límite real, su origen, el valor del archivo y el techo | `validate_config(..., cli_max_points)`, `effective_limits`, `main` | `test_r4_h1_*` (5) y `test_r3_f_max_points_on_the_command_line_can_lower_but_never_raise` (ajustada) |
| H-2 | `min_interval` debe ser un número finito y no negativo; `NaN`, `±inf`, booleanos, texto, `null`, listas, objetos y negativos se rechazan **en el cliente** (`ValueError`) y **en la configuración** (`ConfigError`). Mínimo de producción 1.1 s intacto; se aceptan 0, 1.1, 3. Antes, `NaN` pasaba y la espera desaparecía | `cj_client.validate_min_interval`, `CJClient.__init__`, `_check_selection_fields` | `test_r4_h2_*` (3) |
| H-3 | Validación estricta de tipos/estructura de `require_verified_variant`, `keep_unparsed_inventory`, `verified_warehouse`, `start_warehouse_inventory`, `max_categories`, `min_interval_seconds`, `order_by`, `product_url_template`, `match_levels` y `category_rules` (incluida la compilación de cada expresión regular). Sin coerciones: `"false"` ya no es `false` | `_check_selection_fields` | `test_r4_h3_*` (4) |
| H-4 | Largos documentados por tipo de ID: **pid 40** (`enrich --ids/--ids-file` y `id` de la lista), **vid 200**. Se mantienen vacío, espacios internos, control/invisibles. Sin conversión numérica; ceros iniciales intactos. Un `id` de lista inválido **no se descarta**: queda como "sin id utilizable" con el motivo en `needs_review` y en el contador `products_with_unusable_id`; un `vid` inválido deja el inventario **desconocido** con el motivo | `MAX_PID_LENGTH`, `MAX_VID_LENGTH`, `id_problem`, `usable_product_id`, `_valid_vid`, `_check_token` | `test_r4_h4_*` (6) |
| H-5 | README, `CHANGES_v6_ronda3.md` e `INFORME_RONDA3.md` actualizados (con el estado real de validación); `SHA256_entrega.txt` regenerado desde los archivos que contiene el ZIP; ZIP sin `output/` | documentación | `verificacion_zip.txt` |

## Cambios de comportamiento a tener en cuenta (todos intencionales)
- `enrich --ids` / `--ids-file`: un ID de más de **40** caracteres ya no se acepta (antes, hasta 200).
- Un `id` de producto de la lista que antes se aceptaba (más de 40 caracteres, espacios o caracteres invisibles dentro) ahora se trata como "sin id utilizable" (se conserva y se marca; no se mezcla con otros).
- Un `vid` con espacios dentro, caracteres de control/invisibles o más de 200 caracteres en una fila del país configurado hace que ese producto quede con inventario desconocido (`inventory_fields_invalid`). Los espacios en los extremos se siguen tolerando, como antes.
- Configuraciones que antes pasaban sin ser válidas (`"false"` como texto, `category_rules` con una expresión regular inválida, `match_levels` con un nivel inexistente, `max_categories` 0…) ahora se detienen con un `ConfigError` antes de cualquier llamada. `config.json` y `config.example.json` siguen siendo válidos (hay una prueba).
- Un `min_interval` inválido pasado a `CJClient` ahora levanta `ValueError` (antes, `TypeError` o, con `NaN`, se aceptaba).

## Cambios en pruebas
- `test_r3_f_max_points_on_the_command_line_can_lower_but_never_raise` fijaba que con `max_points = 100` el CLI podía subir a 3500 (justo lo que H-1 corrige): ahora exige rechazarlo y que 50 funcione.
- Las cadenas de versión de las pruebas pasan a `v6-paqueteA-ronda4`.
- 18 pruebas nuevas (221 → 239). El resto no se tocó. El protector de red, `expect_blocked()`, el rastreador de `HTTPError` y `tearDownModule()` no cambian.

## Ambigüedades que NO se resolvieron (no se inventaron reglas de negocio)
- Valores admitidos por CJ para el parámetro **de petición** `verifiedWarehouse`: se aceptan 1 y 2 porque son los valores que el código ya reconoce en la respuesta; la documentación disponible no los define para la petición.
- Máximo de `startWarehouseInventory` y valores admitidos de `orderBy`: solo se exige un entero ≥ 0 y un texto no vacío, respectivamente.
- Formato real de `pid`/`vid`: solo se aplican los **largos** documentados (40 y 200); no se impone formato alfanumérico.
- `category_rules` y `match_levels`: se exige lista no vacía (una lista vacía hace que la ejecución falle siempre más adelante con "No categories matched"); si prefieres permitirlas, es un cambio de una línea.

## Qué sigue dependiendo de CJ / de otros entornos
Formato real de `pid`/`vid`; significado real de `areaId`/`areaEn`; formas reales de las respuestas; si el sobre real cumple la regla estricta; origen del flete; cómo muestra Microsoft Excel los `.xlsx` (solo se leyeron con openpyxl y LibreOffice); ejecución de **esta** versión en Windows (la versión anterior de 221 pruebas pasó en Windows / Python 3.15.2: `OK (skipped=1)`). Revisión independiente pendiente.
