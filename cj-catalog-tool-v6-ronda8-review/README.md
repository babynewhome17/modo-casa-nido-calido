# CJ Catalog Extractor (solo lectura)

Herramienta local e independiente (no forma parte de `site-prototype/` ni del repositorio de CASA NOVA) para extraer de forma repetible el catálogo de CJdropshipping con inventario en EE. UU., y producir archivos que ChatGPT (u otra persona) pueda filtrar.

## Qué hace y qué NO hace

**Hace:** consulta la API oficial de CJ y guarda CSV + JSON: productos, inventario por variante en EE. UU., y (opcional, para una lista corta) inventario por almacén y opciones de envío.

**No hace, y el código lo impide:** importar productos, tocar Shopify, crear o pagar pedidos, cambiar inventario. Solo puede llamar a 6 endpoints de una lista fija (autenticación, categorías, Product List V2, inventario por producto, inventario por variante y almacén, cálculo de flete). Cualquier otro se bloquea (hay una prueba para esto).

**Nunca marca un producto como "apto para 5 días".** `deliveryCycle` y `logisticAging` se guardan tal cual, con una columna `five_day_assessment` que dice `NOT_ASSESSED`. La documentación de CJ no define la unidad de esos campos, ni si son días hábiles o naturales, ni incluye un tiempo de procesamiento. Hace falta confirmación por escrito antes de aprobar nada.

## Requisitos (Windows)

1. **Python 3.10 o superior**, de https://www.python.org/downloads/ (marca "Add python.exe to PATH" al instalar). Comprueba en PowerShell: `py --version`.
2. **No hay que instalar paquetes** (`pip` no se usa): solo biblioteca estándar.
3. Una **API key de CJ**. Según la documentación de CJ, sale de la página de autorización API de tu cuenta de CJ. Los pasos exactos no pude verificarlos: si no la encuentras, mira la guía "How to Get API Key" en developers.cjdropshipping.com.

## Seguridad de la clave y del token

- **Las credenciales solo pueden ir al servidor oficial de CJ** (`https://developers.cjdropshipping.com/api2.0/v1`). No hay opción de línea de comandos ni de configuración para cambiar el servidor, y las **redirecciones HTTP están bloqueadas** (antes, una redirección habría reenviado el token a otro destino: se comprobó y se corrigió). Solo las pruebas automáticas, desde código Python, pueden usar un servidor simulado local (127.0.0.1) por HTTP.
- **Ritmo mínimo de 1.1 s entre llamadas, no configurable**: si `min_interval_seconds` en el config es menor, el código usa 1.1; un valor mayor se respeta. `min_interval_seconds` debe ser un número **entre 0 y 3600**: `NaN`, `+inf`, `-inf`, booleanos, texto, listas, objetos, `null`, negativos, enteros enormes (p. ej. `10**1000`) y números mayores de 3600 se rechazan con un error controlado (en la configuración **y** en el cliente, con la misma función) en lugar de dejar que la espera desaparezca o de que la validación se rompa. El tope de 3600 s (una hora entre llamadas) es un **límite de cordura de esta herramienta, no una regla de CJ**.
- La clave se lee de la variable de entorno `CJ_API_KEY` **o, si no existe, se pide con entrada oculta** al ejecutar. **Recomendado: deja que la herramienta te la pida.** Así no queda en el historial de PowerShell.
- El token de acceso solo vive en memoria. No se guarda en disco, ni en el CSV/JSON, ni en el log. Todo texto que se registra, y **todo archivo que se escribe (CSV y JSON, incluidas las respuestas originales de CJ)**, pasa por un filtro que oculta la clave y el token (hay pruebas que buscan la clave dentro de todos los archivos de salida).
- No pegues tu clave en ningún chat ni la incluyas en un config. `config.json`, `output/` y `*.log` están en `.gitignore` por si algún día esta carpeta se sube a git.

## Uso

Abre PowerShell en la carpeta de la herramienta:

```powershell
cd C:\ruta\a\cj-catalog-tool
```

**1. Ver las categorías de CJ y qué casan tus reglas** (no gasta puntos de producto):

```powershell
py cj_extract.py categories
```

Revisa `output\categories_*\categories_matched.csv`. Las reglas de `config.example.json` son un punto de partida (palabras como "kitchen", "bath", "storage", "lighting", "decor"); **los nombres reales de las categorías de CJ pueden ser distintos**. Copia `config.example.json` a `config.json` y ajusta `category_rules`.

**2. Plan sin gastar puntos de producto:**

```powershell
py cj_extract.py --config config.json run --dry-run
```

Calcula el **peor caso sin reintentos** (categorías × `max_pages_per_category` × 50 puntos) y lo compara con `max_points`. **Ese peor caso NO es el máximo absoluto**: no incluye reintentos, errores, cargos adicionales ni el uso de la misma cuenta por otros procesos (`plan.unquantified_risks`, y el registro dice `NOT QUANTIFIED`). Si lo supera, imprime `WARNING - PLAN NOT SAFE`, dice cuántas categorías quedarían con cuántas páginas, y no lo presenta como seguro. Si cabe, el estado es `WORST_CASE_FITS_LOCAL_COUNTER` y el registro aclara que **no es el máximo absoluto ni una garantía** de lo que CJ cobrará; el margen se llama `headroom_points_in_local_counter` (dentro del contador local). Guarda `dry_run_plan.json` (plan, configuración efectiva, categorías seleccionadas y, si CJ la envía, su medidor `pointsInfo`). No pide productos.

**3. Extracción:**

```powershell
py cj_extract.py --config config.json run
```

Genera `output\run_FECHA\`: `products.csv`, `dropped_products.csv` (cada producto descartado, con motivo), `variants_us.csv`, `products_raw.json` (datos completos sin tocar), `run_meta.json` (parámetros, advertencias, puntos usados) y `run.log`.

**4. Enriquecer una lista corta** (lo que ChatGPT preseleccione). Pon un ID de producto CJ por línea en `shortlist.txt`:

```powershell
py cj_extract.py --config config.json enrich --ids-file shortlist.txt --zips 10001,60601,77001
```

`--zips` son códigos postales de destino de EE. UU. para cotizar (opcional; los plazos de CJ pueden variar según el destino, así que conviene probar varias regiones). Por cada producto, `enrich`:
- consulta el inventario por variante (`getInventoryByPid`) y, para las **variantes elegibles**, el **almacén concreto** donde está (`queryByVid`) y las opciones de flete por código postal;
- **Límite de variantes por defecto: 3, no "todas".** De cada producto solo se consultan las **primeras 3 variantes elegibles, en el orden en que CJ las lista**. Las elegibles que quedan fuera **no se consultan**: se cuentan en `variants_not_queried` y se anotan en `needs_review` ("N eligible variants not queried (--max-variants 3)"). `--max-variants N` cambia ese número (el costo en puntos crece con él). Para revisar todas, usa un N igual o mayor que el número de variantes elegibles. (En versiones anteriores este README decía lo contrario; el código siempre usó 3.);
- genera `enrich_products.csv` (resumen por producto; `request_error` muestra el fallo de petición del producto, si lo hubo), `enrich_variant_checks.csv` (una fila por variante consultada), `enrich_variant_warehouses.csv` (variante ↔ almacén), `enrich_variants_us.csv`, `enrich_freight.csv` (una fila por cotización o por respuesta de flete sin cotización), `enrich_raw.json` (respuestas originales) y `enrich_meta.json`;
- **ninguna variante se declara "almacén confirmado".** `queryByVid` devuelve una fila por almacén con `countryCode`, `areaId`, `areaEn`, inventarios y `stock[]` (con `stockId`), pero **la documentación de CJ no dice que `areaId`/`areaEn` identifiquen un almacén físico ni que equivalgan a `stockId` o `storageId`**, y no se ha visto ninguna respuesta real. Por eso la herramienta solo informa **"CJ reportó un área de EE. UU. con stock real"** (`us_area_reported_with_real_stock`): una fila con `countryCode = US`, stock real de CJ (`cjInventoryNum`, no el de fábrica) y una **etiqueta de área utilizable** (`areaEn` o `areaId`). En todas las filas `warehouse_identity_demonstrated = False` y `enrich_meta.json` lleva `warehouse_identity_note`. `us_area_status` dice exactamente qué pasó:

| `us_area_status` | Significado | ¿Se cotiza flete? |
|---|---|---|
| `us_area_reported_with_real_stock` | fila US con stock real de CJ y una etiqueta de área utilizable (`areaEn:<texto>` o `areaId:<valor>` en `us_area_labels`). **No prueba qué almacén físico es** | sí |
| `us_country_reported_warehouse_not_identified` | **país US reportado con stock real, almacén no identificado**: la fila no trae `areaEn`/`areaId`, o vienen vacíos, o son marcadores sin valor (`null`, `N/A`, `-`, `0`, `-1`…), o repiten el propio país (`US`, `United States`), o tienen caracteres de control, o un tipo inesperado. **Estas reglas solo pueden retener una etiqueta, nunca crear una** | **no** |
| `not_confirmed` | respuesta bien formada, pero sin fila US con stock real de CJ (otro país, o solo inventario de fábrica) | no |
| `us_row_stock_unreadable` | fila US cuyo `cjInventoryNum` no se puede leer (desconocido, no cero) | no |
| `country_format_unexpected` | un `countryCode` que no son dos letras mayúsculas (p. ej. `us`); no se adivina | no |
| `answer_unreadable` | respuesta vacía o con otro formato (`enrich` termina con código 3) | no |
| `us_fields_unreadable` | fila US con campos que no se pueden leer (desconocido, no cero) | no |
| `request_failed` | la petición `queryByVid` falló; la fila lo dice en `request_error` y la ejecución queda `incomplete` | no |

  "País" y "almacén" son cosas distintas: que CJ diga `US` no basta. `areaId` y `stockId` se guardan en columnas propias; **ninguno se trata como equivalente de `storageId`** (la herramienta no usa `storageId` ni `storageIdList`) y `stockId` nunca entra en una etiqueta de área;
- si el formato de inventario no se entiende, el producto aparece con `inventory_parse_ok=False`, `us_inventory_status=unknown_not_interpretable`, la causa en `us_inventory_problem` y la nota "NO conclusion about inventory", nunca como "sin inventario". Los contadores derivados (`us_variant_rows`, `eligible_variants`, `variants_not_queried`) quedan **vacíos** (desconocido); un `0` significa que CJ dijo cero y la herramienta lo leyó bien;
- **flete (`enrich_freight.csv`): qué es y qué no es una cotización.** Cada petición de flete deja una fila con `request_body_json` (el cuerpo exacto enviado), `request_start_country` y `request_end_country`, y `quote_status`: `quoted` (lista no vacía en la que **cada** opción es un objeto con `logisticName` de texto no vacío y `logisticPrice`/`totalPostageFee` numérico finito, ≥ 0 y de **hasta 1 000 000** (límite de cordura de esta herramienta, no una regla de CJ); el precio texto, vacío, negativo, `NaN`/infinito, booleano, enorme (p. ej. `10**400`) o ausente **no** es una cotización y nunca se convierte en 0; `0` sí se acepta), `empty_answer` (nada: `null`, `[]`, `{}`), `unexpected_shape` (cualquier otra cosa) o `request_failed` (la petición se envió y falló; la fila lo registra y la ejecución se detiene y queda `incomplete`). `quote_problem` dice por qué una respuesta no es una cotización. Solo `quoted` rellena `logisticName`, `logisticAging_raw`, `logisticPrice_usd` y `totalPostageFee`; los demás estados las dejan vacías. La respuesta original completa sigue en `enrich_raw.json`.
  **CJ no identifica desde qué almacén se calculó la cotización**: la petición solo envía el país de origen, la documentación no dice qué almacén usa CJ en ese caso y `storageIdList` no está documentado. Por eso toda fila trae `freight_origin_identified = False` en `enrich_variant_checks.csv` y `origin_warehouse_identified = False`, `usable_for_approval_or_final_margin = False` y una nota, y **la fila de flete no lleva ningún nombre de almacén** (el almacén de `enrich_variant_checks.csv` viene de `queryByVid`, no de esta respuesta). **Una cotización sin origen verificable no sirve para aprobar un producto ni para calcular márgenes definitivos** hasta que CJ confirme el origen por escrito;
- si algo falla a mitad (puntos agotados, error de red o de la API), **se conserva todo lo ya obtenido**: `enrich_meta.json` indica `incomplete: true`, el motivo y qué productos no se procesaron. Lo mismo ocurre con `run` (`run_meta.json`). Esto cubre también errores inesperados del propio programa y Ctrl+C. En `run`, si una categoría falla en la página 2 o 3, **se conservan las páginas ya descargadas** y `run_meta.json` marca esa categoría con `complete: false`, `pages_fetched`, `total_pages` y el motivo; si el error es propio de esa categoría, las demás **continúan** (ver "Aislamiento de errores por categoría"). En ambos casos el programa termina con código de salida **3** (0 = completo y verificado, 1 = error antes de obtener datos). **`enrich` también termina con 3 cuando alguna respuesta de inventario o de `queryByVid` es JSON válido pero no se puede interpretar** (`exit_code_reasons: ["uninterpretable_answers"]`, detalle en `uninterpretable_answers`): no se presenta como ejecución limpia. En `run`, el código 3 también significa **paginación sin verificar o respuesta inválida** (ver "Paginación y códigos de salida").

El costo en puntos por producto es de 10 (inventario) + 10 por variante (almacén) + 10 por variante y por código postal (flete). Con varios códigos postales y muchas variantes crece rápido: empieza con listas cortas.

## Identificadores: no son intercambiables

Esta herramienta maneja tres identificadores distintos. **No se asume que sean intercambiables** y la herramienta no convierte uno en otro:

| Identificador | Dónde aparece | Para qué sirve |
|---|---|---|
| `category_id` | `categories_all.csv`, `categories_matched.csv`, columna `category_id` de `products.csv` | solo identifica una **categoría** de CJ en `run`. **`enrich --ids` NO lo acepta.** |
| `cj_product_id` (el campo `id` del producto en CJ; el parámetro `pid` del inventario por producto) | columna `cj_product_id` de `products.csv`, `dropped_products.csv` y `enrich_*.csv` | es lo que va en `enrich --ids` y `--ids-file`: **un ID de producto por entrada** |
| `vid` (variante) | `variants_us.csv`, `enrich_variant_checks.csv`, `enrich_variant_warehouses.csv`, `enrich_freight.csv` | identifica una **variante**; la herramienta lo usa por dentro (`queryByVid`, flete). **`enrich --ids` NO lo acepta.** |

Lo que sé y lo que no: de los **IDs de categoría** he visto datos reales (en tu `categories_all.csv`: unos tienen formato GUID de 36 caracteres y otros son números de 19 dígitos). **No he visto ningún ID de producto ni de variante real** (ninguna ejecución real ha llegado a Product List V2), y la documentación de CJ solo dice que `pid` es texto de hasta 40 caracteres y que `vid` es `bigint` en una de sus tablas. Por eso la herramienta **no valida el formato** de los IDs de producto; solo rechaza lo que no puede ser un identificador y aplica los **largos documentados** (pid: 40, vid: 200; ver más abajo). Un `id` de la lista de CJ que no cumple (más de 40 caracteres, espacios dentro, caracteres de control o invisibles, vacío, booleano…) **no se descarta**: el producto se conserva como "sin id utilizable", sin mezclarlo con otros, con `needs_review` que dice el motivo y contado en `products_with_unusable_id` del `run_meta.json`. Un `vid` inválido en una fila del país configurado deja ese inventario como **desconocido** (`inventory_fields_invalid`, con el motivo), nunca como "sin stock". Los IDs no se convierten a números y los ceros iniciales se conservan.

**Política única de IDs (ronda 5).** El catálogo, `enrich --ids` y `--ids-file` usan **la misma función** (`id_problem`) y por tanto el mismo veredicto: un `pid` es *utilizable* si tiene de 1 a 40 caracteres, es ASCII, no tiene espacios en ninguna posición (ni en los extremos: el catálogo **nunca recorta** un ID; se valida y se guarda exactamente el valor recibido), ni caracteres de control o invisibles, ni ninguno de los delimitadores `, ; " ' ` / \ & ? # = % < > { } [ ] ( ) | * : @ ! ^ ~ $ +`. Un `vid` (lo envía la herramienta, nunca se pasa por argumentos ni archivos) sigue el mismo criterio salvo que admite hasta 200 caracteres y no exige ASCII. **Todo `cj_product_id` que el catálogo escribe llega a `enrich` sin cambios** (hay una prueba que lo recorre con todos los caracteres hasta U+2FFF y rangos superiores seleccionados, por `--ids` y por `--ids-file`), y un ID que no cumple **no se envía nunca a CJ**: en el catálogo queda marcado "sin id utilizable" con el motivo; en `enrich` detiene la ejecución antes de pedir la clave. La coma es el separador de `--ids`, así que un `pid` con coma no es utilizable. **Esto no es un formato de CJ** (no he visto ningún `pid`/`vid` real): si un `pid` real contuviera alguno de esos caracteres, la herramienta lo marcaría para revisión en lugar de enviarlo, y habría que reconsiderar la lista de delimitadores con evidencia.

**Archivo de IDs (`--ids-file`):** texto UTF-8 (el Bloc de notas puede añadir un BOM: se acepta), un ID por línea (solo LF o CRLF terminan una línea; un separador Unicode como U+2028 o un CR suelto dentro de una línea **no** parte el ID en dos: lo rechaza); las líneas en blanco y las que empiezan con `#` se ignoran. Cada ID se recorta **únicamente** de espacios, tabuladores y saltos de línea ASCII en sus extremos (nada más: un espacio no separable u otro espacio Unicode en el borde **no** se recorta y hace que el ID se rechace) y el texto recortado es el que se valida y el que se usa; se valida **antes de contactar a CJ** (antes incluso de pedir la clave): no puede estar vacío, ni tener caracteres de control o invisibles, ni espacios dentro, ni pasar de **40 caracteres** (el largo máximo que CJ documenta para un `pid`; el de un `vid` es 200 y se aplica a los `vid`), ni contener delimitadores o símbolos de URL/consulta (`, ; " ' \` / \ & ? # = % < > { } [ ] ( ) | * : @ ! ^ ~ $ +`), ni caracteres no ASCII (esto evita pegar una URL, una fila de CSV o un número con dígitos de otro alfabeto). **Esto es una lista de lo que no puede ser un identificador, no un formato:** la forma de cada ID aceptado se anota en `enrich_meta.json` (`id_shapes`: `guid36`, `digits` u `other`, solo informativo) y la nota `id_format_note` dice qué hay de evidencia (solo `category_id`) y qué es desconocido (no se ha visto ningún `pid`/`vid` real; no se valida ningún formato). Con `--ids a,b,c` una coma de más (`a,,b`, `a,b,`) también es un error, no se ignora. Un archivo guardado en UTF-16 (PowerShell 5 con `>`) se rechaza con un mensaje claro.

### Riesgo de Excel con identificadores de más de 15 dígitos

Excel conserva solo **15 cifras significativas** de un número. Si un identificador es puramente numérico y tiene más de 15 dígitos (como los 19 dígitos de varios `category_id` reales, y posiblemente algunos IDs de producto o variante), al abrir el CSV Excel lo muestra en notación científica (`1.6972E+18`) y **al guardar lo corrompe de forma irreversible**: los últimos dígitos se pierden o se vuelven ceros. Un ID así, copiado de Excel a `--ids`, apuntaría a otro objeto o a ninguno, y la consulta costaría puntos.

- **No guardes ni reutilices un CSV que hayas abierto y guardado en Excel como fuente de IDs.**
- Abre los CSV con *Datos → Obtener datos → Desde texto/CSV* y marca las columnas de ID como **Texto**, o mira los IDs en un editor de texto o en los JSON (`products_raw.json`, `enrich_raw.json`).
- Señal de corrupción: un ID con `E+` o que termina en varios ceros que antes no tenía.
- La herramienta escribe el CSV correctamente (el ID viaja como texto); el riesgo aparece al abrirlo y guardarlo en Excel. No añade comillas ni prefijos especiales para forzar texto, porque eso cambiaría el valor del ID.
- **Para trabajar en Excel usa los `.xlsx` que la herramienta escribe además de los CSV** (siguiente sección): ahí los IDs y los SKU ya son celdas de texto.

### Libros de Excel (`.xlsx`) además de los CSV

`run` escribe `run_tables.xlsx` (hojas `products`, `dropped_products`, `variants_us`), `categories` y `run` escriben `categories_tables.xlsx` (`categories_all`, `categories_matched`) y `enrich` escribe `enrich_tables.xlsx` (`enrich_products`, `enrich_variant_checks`, `enrich_variant_warehouses`, `enrich_variants_us`, `enrich_freight`). Cada hoja tiene la misma cabecera y las mismas filas que su CSV; **los CSV no cambian** (siguen con su protección de fórmulas). El archivo se genera con la biblioteca estándar de Python (`cj_xlsx.py`, sin instalar nada).

- **Todo texto es una celda de texto real** (`inlineStr`) con formato Texto (`@`) y `quotePrefix`. Los IDs (`cj_product_id`, `category_id`, `vid`, `area_id`, `stock_ids`…), los SKU y los códigos postales **nunca** son números: un ID de 19 dígitos conserva sus 19 dígitos y `007` o `07001` conservan sus ceros. **No se usan apóstrofos**: el texto de la celda es el original, y como es texto no se evalúa como fórmula (`=1+1` se queda como texto).
- Solo son número los valores calculados por la herramienta (conteos, totales de stock) que son enteros/decimales finitos, con menos de 10^15 y fuera de columnas de ID. Un valor desconocido (vacío) no genera celda; `True`/`False` se guardan como texto, igual que en el CSV.
- Los secretos conocidos se eliminan también de los `.xlsx`. Un texto de más de 32,767 caracteres (límite de Excel) se recorta y se cuenta en `xlsx_workbook.truncated_cells` del meta; el CSV y el JSON conservan el texto completo. Los caracteres que XML no admite se guardan con el escape `_xHHHH_` de Excel.
- `run_meta.json` / `enrich_meta.json` llevan `xlsx_workbook` (archivo, hojas, filas, columnas). Si el `.xlsx` no se puede escribir, los CSV ya están completos y el motivo queda en `xlsx_workbook.error` y en `warnings`; no cambia el código de salida.
- **Qué se comprobó y qué no:** las pruebas validan el paquete OOXML con la biblioteca estándar (XML bien formado, tipos de contenido, relaciones, índices de estilo, referencias y tipos de celda) y, donde están instalados, con **openpyxl y LibreOffice** (experimento e7). **No se abrió en Microsoft Excel**: no se afirma cómo lo muestra Excel.

### Protección contra fórmulas en los CSV

Un texto que CJ devuelva (nombre, proveedor, SKU, área, transportista…) y que empiece por `=`, `+`, `-`, `@`, tabulador o salto de línea se ejecutaría como fórmula al abrir el CSV en Excel. **Todos los CSV** (`products`, `dropped_products`, `categories_*`, `variants_us`, `enrich_*`) pasan por `csv_protect`: a esas celdas se les antepone **un** apóstrofo (`'=1+1`). Quedan **sin tocar**: números simples (`-5`, `007`, los IDs de 19 dígitos, que no se convierten en números), los textos que no empiezan por esos caracteres, y todos los JSON (`*_raw.json`), que conservan el valor exacto de CJ. Para recuperar el original de una celda, quita **un** apóstrofo inicial (`cj_extract.csv_unprotect`). Un ID textual que empiece por esos caracteres (por ejemplo `-abc`) aparecerá con apóstrofo en el CSV; el original está en el JSON.

## Filtros que aplica

- `countryCode=US` y `verifiedWarehouse=1` (inventario verificado) en la consulta a CJ.
- `startWarehouseInventory` (por defecto 1).
- Categorías: las que casan tus reglas (una consulta por categoría de tercer nivel).
- Localmente, por variante: se conserva el producto solo si alguna variante tiene **inventario real de CJ en EE. UU. ≥ `min_variant_inventory` y marcado como verificado** (`verifiedWarehouse = 1`; se puede relajar con `require_verified_variant: false`). El inventario "de fábrica" (`factoryInventory`) es virtual según la documentación y **no cuenta** como stock en almacén.
- **Todo producto descartado queda en `dropped_products.csv`** (`cj_product_id`, `products_raw_index` —su posición, 0 es el primero, en `products_raw.json`, que conserva el dato original—, `cj_sku_spu`, `name`, `category_path`, `category_id`, `drop_reason`, `inventory_knowledge`, `countries_seen`, `detail`). `run_meta.json` cuenta los motivos (`dropped_by_reason`). Los motivos son:

| `drop_reason` | `inventory_knowledge` | Qué significa |
|---|---|---|
| `factory_only_us` | known | filas de EE. UU. bien leídas, solo con inventario de fábrica (`cjInventory` = 0); **no se convierte en real** |
| `us_zero_stock_confirmed` | known | filas de EE. UU. bien leídas con 0 real y 0 de fábrica |
| `real_stock_but_not_verified` | known | hay stock real en EE. UU., pero `verifiedWarehouse` no es 1 |
| `real_stock_below_minimum` | known | stock real menor que `min_variant_inventory` |
| `no_inventory_rows` | **unknown** | `variantInventories` ausente, nulo, vacío o `[]`: CJ no dio filas que leer |
| `inventory_fields_invalid` | **unknown** | una fila de EE. UU. sin `cjInventory`, `factoryInventory`, `totalInventory` o `vid` legibles (o sin `verifiedWarehouse` legible teniendo stock) |
| `country_format_unexpected` | **unknown** | un `countryCode` que no son dos letras mayúsculas (`us`, `USA`, vacío…): podría ser el país buscado, no se adivina |
| `inventory_structure_unreadable` | **unknown** | no es JSON o no tiene la forma esperada |
| `other_country_only` | **unknown** | CJ listó inventario solo de otros países y **ninguna fila del país configurado**. La consulta se hizo con `countryCode=US`, así que esto contradice el filtro: no se sabe si el formato real es otro o el stock no existe. **No es una ausencia confirmada** (`countries_seen` dice qué países vio) |
| `duplicate_vid_conflict` | **unknown** | el mismo `vid` aparece más de una vez para el país configurado **con datos distintos** (stock real, de fábrica, total o verificación). No se suma ni se elige ninguno: el producto queda desconocido y para revisión. Las repeticiones **idénticas** se cuentan una sola vez |

  Los repetidos de un `vid` se eliminan **antes** de calcular cantidades (variantes elegibles y todos los totales). Los registros de otros países nunca se usan para cifras. Los motivos **unknown** significan "no se pudo leer", **nunca** "no hay inventario confirmado". Una cantidad de inventario (`cjInventory`, `factoryInventory`, `totalInventory`, `cjInventoryNum`) debe ser un entero de **0 a 10^9** (entero, decimal sin fracción o texto de dígitos ASCII; los ceros iniciales se aceptan: `"007"` es 7); lo que pase de 10^9 (p. ej. `10**400`, `1e308` o un texto de 5000 dígitos) se trata como **ilegible**: el inventario queda **desconocido** (`inventory_fields_invalid` en la lista; `us_row_stock_unreadable` en `enrich`), nunca como existencias confirmadas ni como cero. El cero real sigue siendo cero. **10^9 es una cota de cordura de CASA NOVA, no una regla de CJ.** Por eso, con `keep_unparsed_inventory: true` (el valor por defecto) esos productos **no se descartan**: van a `products.csv` con `us_inventory_parse_ok = False` y `needs_review`. Solo aparecen en `dropped_products.csv` si pones `keep_unparsed_inventory: false`.
- **Un valor ilegible nunca se convierte en 0.** Si el inventario de un producto no se pudo interpretar, `us_variants_eligible`, los cinco totales de stock (abajo) y `us_verified_flag_of_stock` quedan **vacíos** en `products.csv`. Un `0` significa que CJ dijo cero. `run_meta.json` cuenta los productos con inventario desconocido (`products_inventory_unknown`).
- Un producto **sin `id` usable** (ausente, nulo, vacío, booleano, lista…) **nunca se fusiona** con otro: cada uno conserva su fila, lleva una nota en `needs_review`/`detail` y se cuenta en `products_without_id`. Solo se fusionan los que comparten un `id` real (en varias categorías), sumando sus rutas de categoría. Un producto sin `id` no se puede consultar con `enrich`: encuéntralo en `products_raw.json` por su `products_raw_index`.

## Columnas principales de `products.csv`

`cj_product_id`, `cj_sku_spu`, `name`, `category_path`, `image_url`, `sell_price_usd_raw`, `now_price_raw`, `variant_options_raw`, `supplier_name`, `us_inventory_parse_ok`, `us_inventory_status` (`us_real_verified_stock_country_level`, `us_real_stock_country_level_verification_not_required` si `require_verified_variant` es `false`, o `unknown_not_interpretable`), `us_inventory_problem`, `us_variants_eligible`, `us_eligibility_rule`, y **cinco totales que no se mezclan** (todos vacíos si el inventario no se pudo interpretar; un `0` es cero confirmado): `us_real_stock_reported_total` (todo el stock real de CJ que CJ reportó en US, verificado o no), `us_real_stock_verified_total` (solo el marcado como verificado, `verifiedWarehouse = 1`), `us_real_stock_meeting_minimum_total` (variantes cuyo stock llega a `min_variant_inventory`, verificadas o no), `us_real_stock_eligible_total` (variantes que cumplen **la regla configurada**: mínimo y, si se exige, verificación) y `us_factory_stock_reported_total` (inventario de fábrica, nunca real), `us_verified_flag_of_stock` (1 verificado, 2 sin verificar, mixed), `specific_us_warehouse` (la lista **no** indica el almacén exacto: ejecuta `enrich`; aun así `enrich` solo reporta áreas, no demuestra el almacén), `delivery_cycle_raw`, `processing_time` (`NOT_AVAILABLE_IN_API_DOCS`), `five_day_assessment`, `has_ce_certification`, `cj_link`, `cj_lookup_hint`, `needs_review`.

**Enlaces:** no pude verificar el formato de las URL de producto de CJ, así que no lo invento. Cada fila trae `cj_product_id` y SKU para buscarlo en CJ (`cj_lookup_hint`). Si conoces el formato, ponlo en `product_url_template` (usa `{id}` y `{sku}`).

**Precios:** `sell_price_usd_raw` es el valor tal como lo da CJ (puede ser un rango). No es un cálculo de margen.

## Configuración obligatoria de límites

`run` y `enrich` consumen puntos, así que **`max_pages_per_category` y `max_points` deben estar escritos en `config.json`. No tienen valor por defecto a propósito**: si faltan, no son enteros, o están fuera de rango, el programa se detiene con un mensaje claro antes de crear carpetas o llamar a CJ (código de salida 1).

- **Máximos absolutos del código (no son valores por defecto):** **2 páginas por categoría** (`ABSOLUTE_MAX_PAGES_PER_CATEGORY`) y **3,500 puntos** (`ABSOLUTE_MAX_POINTS`, en `cj_client.py`). El archivo de configuración y `--max-points` solo pueden fijar valores **iguales o inferiores**; un valor mayor se rechaza con un mensaje que lo dice ("supera el MAXIMO ABSOLUTO") antes de crear carpetas o contactar a CJ. El propio cliente rechaza un presupuesto local mayor. Subir el tope exige editar el código y revisarlo; no hay opción de línea de comandos, de configuración ni variable de entorno para hacerlo (solo las pruebas automáticas elevan esas dos constantes dentro de su propio proceso para ejercitar paginación con más páginas).
- `max_pages_per_category`: entero de 1 a 2 (y nunca más de ⌈6000 / `page_size`⌉).
- `max_points`: entero de 10 a 3,500. `--max-points N` solo puede **bajarlo**: debe ser ≤ al `max_points` del archivo de configuración (si lo hay) y ≤ 3,500; con `max_points = 100` se aceptan 50 y 100, y se rechazan 101 y 3500. Se valida **antes de cualquier solicitud** (y antes de crear carpetas o pedir la clave); un `max_points` inválido o mayor que el techo en el archivo se rechaza aunque se pase un `--max-points` válido. El límite realmente usado y su origen quedan en `config_effective.effective_limits` (valor, origen `config_file` o `cli`, valor del archivo y techo absoluto) y en la primera línea de `run.log`.
- `page_size`: entero de 1 a 100.
- Una clave desconocida en el config (por ejemplo, un error de ortografía como `max_page_per_category`) también detiene el programa.
- **Tipos y valores estrictos de las opciones de selección** (`ConfigError` claro antes de cualquier llamada a CJ; nada se convierte en silencio: el texto `"false"` **no** es el booleano `false`):
  - `require_verified_variant`, `keep_unparsed_inventory`: booleanos JSON (`true` / `false`).
  - `verified_warehouse`: el entero 1 o 2 (los únicos valores del indicador `verifiedWarehouse` que la herramienta reconoce en las respuestas). `start_warehouse_inventory`: entero ≥ 0. `max_categories`: entero ≥ 1. Los booleanos no valen como enteros.
  - `min_interval_seconds`: número de 0 a 3600 (ver arriba).
  - `order_by`: `null` o texto no vacío. `product_url_template`: texto (puede ser vacío).
  - `match_levels`: lista no vacía con valores de `first`, `second`, `third`.
  - `category_rules`: lista no vacía de objetos con **solo** `label` (texto no vacío) y `patterns` (lista no vacía de expresiones regulares; cada una se compila al validar, así que una expresión inválida se detecta antes de gastar nada).
  - **Semántica ambigua, no resuelta por esta ronda:** la documentación que tengo no define el rango del parámetro de petición `verifiedWarehouse` (por eso se aceptan 1 y 2, los valores que el código ya reconoce en la respuesta), ni un máximo para `startWarehouseInventory`, ni los valores admitidos de `orderBy` (solo se exige texto no vacío); no impuse restricciones de negocio sobre ellos.
- `categories` no gasta puntos, por eso no exige estos límites; si están presentes, se validan.

Primera configuración de CASA NOVA: `"max_pages_per_category": 2` y `"max_points": 3500` (33 categorías × 2 páginas × 50 = 3,300 puntos en el peor caso; 200 de margen, es decir, 4 intentos extra).

## Paginación y códigos de salida

La herramienta **no supone nada** sobre `totalPages`: solo lo da por bueno si CJ lo envía como un **entero ≥ 1** (una cadena como `"3"`, un decimal como `3.0`, un booleano, `null`, 0 o la ausencia del campo **no se convierten ni se interpretan**). Cada categoría queda en uno de estos estados (`status`; el detalle está en `pagination` y `pagination_reason`):

| `status` | `pagination` | Significa |
|---|---|---|
| `complete` | `confirmed_complete` | CJ declaró `totalPages` válido y se llegó a esa página. |
| `truncated_by_max_pages` | `truncated_confirmed` | `totalPages` válido y mayor que `max_pages_per_category`: se paró por el límite, quedan páginas. |
| `empty_confirmed` | `empty_confirmed` | La página 1 vino sin productos **y** `totalRecords` o `totalPages` valen exactamente 0 sin que ningún contador sea positivo. |
| `pagination_unverified` | `unverified` | No se puede saber si hay más páginas: `totalPages` ausente o inválido con productos; página vacía sin contadores que lo confirmen; una página vacía antes del final declarado; o una página que **repite todos los productos** ya recibidos (mismos identificadores estables). Se **conservan** los productos ya recibidos y **no se piden más páginas** de esa categoría. |
| `invalid_response` | `invalid_response` | CJ contestó con una estructura distinta de la documentada (`data` no es objeto, `content` no es lista, `productList` ausente, etc.). Esa categoría termina ahí (se conserva lo ya descargado, no se reintenta) y **las demás continúan**; el freno de seguridad puede detener la ejecución (ver abajo). |
| `failed` | `failed` | CJ rechazó una solicitud de esa categoría con un código **documentado como propio de la solicitud** (ver "Clasificación de códigos de API"). Se conserva lo ya descargado y las demás continúan. |
| `partial_run_stopped` / `not_attempted` | | La ejecución se detuvo (presupuesto, puntos, error global) antes de terminar o de llegar a esa categoría. |

- Una categoría con paginación sin verificar cuesta **una sola página**: si el formato de CJ cambiara en todas, el gasto sería 1 página por categoría (33 × 50 = 1,650 puntos en la configuración actual) antes de que se vea claramente.
- La detección de página repetida **solo** se aplica si todos los productos de las páginas comparadas tienen `id` estable (texto no vacío o entero). Sin identificadores no se compara.
- **Códigos de salida de `run`:** `0` = todo completo y con paginación verificada (el aviso de "truncada por `max_pages_per_category`" no cuenta como fallo: es una decisión tuya); `1` = error de configuración o antes de obtener datos; `3` = ejecución detenida **o** alguna categoría `pagination_unverified` / `invalid_response` / `failed`, **aunque todas las demás se hayan procesado bien**. En `run_meta.json`: `exit_code_reasons` (lista de motivos: `incomplete`, `pagination_unverified`, `invalid_response`, `failed_category`), `pagination_verified`, `pagination_unverified_categories`, `invalid_response_categories`, `failed_categories` e `incomplete` (este último significa solo "la ejecución se detuvo antes de terminar", no "hubo errores").

## Aislamiento de errores por categoría

Un error de una categoría no impide procesar las demás **solo cuando es razonablemente seguro**:

| Situación | Qué pasa |
|---|---|
| `pagination_unverified` | Esa categoría se detiene (una sola página), se conserva lo recibido, las demás continúan. |
| `invalid_response` (estructura distinta de la documentada) | Esa categoría se detiene, se conserva lo anterior, **no se reintenta**, las demás continúan. |
| CJ rechaza la solicitud con un código **documentado como específico de la solicitud** (`1600300` Param error, `1602000`–`1602003` producto/variante no encontrado o retirado), también si llega con HTTP 4xx | Igual: `failed`, `failure_scope: category_only`. |
| **Detienen toda la ejecución:** credenciales rechazadas (401/403, códigos 1600001–1600014, `1601000` "User not found"), **cualquier código de API no clasificado**, HTTP 4xx sin un código documentado de solicitud, límite de solicitudes (429 persistente, código 1600200), cuota o puntos agotados (1600201, 16900500, "Insufficient API points"), presupuesto local (`max_points`) o `remaining` de CJ insuficiente, error de red o de servidor persistente (tras los reintentos), una redirección, un endpoint fuera de la lista permitida, Ctrl+C y **cualquier error inesperado del propio programa** | `incomplete: true`; lo descargado se conserva; las categorías sin tocar quedan `not_attempted`. |
| **Freno de seguridad:** `ISOLATED_FAILURE_LIMIT = 3` categorías terminadas con error propio | Se detiene toda la ejecución (`TooManyIsolatedFailures`): un cambio sistémico en las respuestas de CJ no debe gastar una página en cada categoría. Es una constante en `cj_extract.py`, no un valor de configuración. |

- Cada intento de una categoría que falla sigue contando en el contador local (sin reembolsos), y una categoría que terminó no se vuelve a pedir en rondas posteriores.
### Clasificación de códigos de API

Fuente: tabla "Appendix 1: Global Error Codes" de CJ (consultada el 2026-12-03). La tabla es "global" porque sirve a todos los endpoints; **no indica** qué códigos se quedan en una solicitud, así que la clasificación es mi lectura del mensaje documentado y es deliberadamente mínima:

| Grupo | Códigos | Resultado |
|---|---|---|
| Específicos de una solicitud (el mensaje habla del dato u objeto de esa solicitud) | `1600300` Param error; `1602000` Variant not found; `1602001` Product not found; `1602002` Product has been removed from shelves; `1602003` Variant has been removed from shelves | `CJRequestRejected` (aislable) |
| Documentados como de sesión/cuenta/cuota/disponibilidad/formato de nuestras solicitudes | `1600000`, `1600001`–`1600014`, `1600030`, `1600031`, `1600100`, `1600101`, `1600200`, `1600201`, `1600301`, **`1601000` User not found**, `16900202`–`16900205`, `16900403`, `16900500` | `CJGlobalError` (detiene todo) |
| **Todo lo demás**: códigos que no están en la tabla o que son de endpoints que la herramienta no usa, código ausente o mal formado (`None`, texto, decimal, booleano…) | — | `CJGlobalError` ("code not classified"): **nunca se aísla por defecto** |

- **Respuesta HTTP 2xx cuyo cuerpo no es un objeto JSON** (HTML de mantenimiento o de un portal, cuerpo vacío, no UTF-8, o JSON que es lista, texto o número): `InvalidResponse`. **Nunca se registra como éxito**: cuenta como resultado `invalid_body` en `points.requests.by_outcome`, no se reintenta y su costo se estima igual (sin reembolso). En `run` se aísla a la categoría que la recibió (estado `invalid_response`, cuenta para el límite de tres), igual que antes se aislaba cuando llegaba como `data = null`; en `enrich` y en la autenticación detiene la ejecución. No es una clasificación nueva de códigos de CJ: es el mismo trato de "respuesta con estructura inesperada".
- El mismo criterio vale para un HTTP 4xx: solo se aísla si el cuerpo trae uno de los códigos de la primera fila; un 400 o 404 sin código documentado detiene la ejecución.
- Una prueba exige que el conjunto de códigos específicos de solicitud sea exactamente el de la tabla de arriba y recorre unos 24,000 códigos para comprobar que ninguno se aísla salvo esos cinco.
- Esta política **no** ha sido contrastada con respuestas reales de CJ: si CJ usara otro código para "categoría inexistente", la herramienta se detendría (falla de forma segura). El límite de **tres** errores aislados se mantiene.

- `enrich` **no** tiene este aislamiento: ante un error se detiene y guarda lo hecho (pendiente de decidir).
- **Un `0` no es una validación contra CJ**: el formato real de `totalPages` aún no se ha observado (ver "Qué NO está verificado").

## Qué queda registrado en `run_meta.json`

- `config_effective`: la configuración efectiva usada (todos los valores, con su origen `config_file`, `default` o `cli`), la ruta y el SHA-256 del archivo de configuración y la versión de la herramienta.
- `plan`: el peor caso sin reintentos, calculado antes de pedir nada (con `worst_case_is_absolute_maximum: false` y `unquantified_risks`).
- `categories_selected`, `categories_processed` (con `status` y `pagination`, ver arriba; además `pages_requested`, `pages_fetched`, `total_pages`, `total_pages_raw` y `total_records_raw` tal como los envió CJ) y `categories_not_attempted` (con el motivo). `category_summary` cuenta cada estado.
- `pagination_verified`, `pagination_unverified_categories`, `invalid_response_categories`, `warnings`.
- `points`: contador local, solicitudes por resultado y `pointsInfo` de CJ (ver más abajo). `points_counter_notes`: las limitaciones del contador.

**Orden de las categorías:** las páginas se piden **por rondas** (página 1 de todas las categorías, luego la página 2 de las que tengan más, etc.). Así, si el presupuesto se agota o hay un error global, ninguna categoría se come el presupuesto de las siguientes: las ya alcanzadas conservan sus páginas anteriores y las demás quedan registradas como `not_attempted`. Los errores propios de una categoría se aíslan (ver arriba).

## Límites y puntos de CJ (según su documentación)

- Cuenta gratuita: **1 solicitud por segundo** (la herramienta espera 1.1 s entre llamadas). Máximo 10/s por IP, y hasta 3 cuentas por IP en 24 h.
- Cuota diaria por **puntos**: 50,000 base + 100 puntos por cada USD de tu mayor transacción de los últimos 3 meses. Product List V2 cuesta **50 puntos por página**; inventario y flete, 10 puntos por llamada.
- `max_points` es un freno local para no gastar toda la cuota (ver "Limitaciones del contador de puntos"). Si CJ responde HTTP 429 "Insufficient API points", la herramienta se detiene y guarda lo obtenido (`run_meta.json` indica `incomplete: true`). La cuota base se reinicia a las 00:00 UTC (18:00 en México) y CJ la repone por minuto.
- El token de acceso dura 180 días según CJ; esta herramienta no lo guarda y pide autenticación en cada ejecución.
- CJ limita `totalRecords` a 6,000 por consulta; si se alcanza, queda una advertencia.
- Si una ejecución abarca demasiadas categorías (`max_categories`, por defecto 60) se aborta antes de gastar puntos.

## Limitaciones del contador de puntos

El número `points_used_local_estimate` es una **ESTIMACIÓN local y conservadora, no el medidor de CJ ni una garantía**:

1. Se cuenta cada intento **antes** de enviarlo, reintentos incluidos, a su costo documentado.
2. **Nunca se devuelven puntos** por un intento enviado, tampoco si CJ lo rechaza (HTTP 429, 401/403, otros 4xx, redirección), ni en errores 5xx, errores de red o respuestas HTTP 200 con `result: false`. La documentación de CJ **no dice** si esas llamadas consumen puntos, así que no se supone que sean gratis. (Antes de la fase 3 se devolvían los rechazos HTTP 4xx; ya no.)
3. **Solicitudes intentadas ≠ puntos cobrados.** `points.requests` cuenta solicitudes enviadas (incluida la autenticación y los reintentos) y las separa por resultado: `success`, `http_429`, `http_auth_rejected`, `http_4xx_rejected`, `server_error`, `api_error_http200`, `network_error`, `redirect_blocked`. `points.points_local_estimate` atribuye la estimación a cada resultado. Ninguna de las dos cifras es lo que CJ cobró.
4. Los endpoints que no aparecen en la tabla de puntos de CJ (autenticación, `getCategory`) se cuentan como 0, como indica CJ.
5. El contador empieza en 0 en cada ejecución (`starts at 0`): no conoce otras ejecuciones del mismo día, otras herramientas ni otros usuarios de la cuenta.
6. Reintentos, errores, cargos adicionales y cualquier cobro distinto de la tabla publicada están **no cuantificados**. Los costos (50 por página de Product List V2; 10 por inventario, almacén y flete) son los de la tabla de CJ consultada el 2026-12-03 y pueden cambiar.
7. El límite local `max_points` **siempre** se aplica, con o sin `pointsInfo`.

### `pointsInfo`, el medidor propio de CJ

Según la documentación de CJ, las respuestas incluyen en el nivel superior (junto a `code`, no dentro de `data`) `pointsInfo` con `usedToday`, `remaining` y `total`, también en la respuesta HTTP 429. Cada respuesta se clasifica así:

- **Ausente:** se continúa con presupuesto **solo local** (`budget_verification: local_only_no_pointsinfo`; el registro final dice `LOCAL ESTIMATE only`). No se inventa nada.
- **Inválido** (no es objeto; falta alguno de `usedToday`/`remaining`/`total`; algún valor no es un número de **0 a 10^12** (límite de cordura de esta herramienta, no una regla de CJ) —booleanos, texto, `null`, listas, objetos, NaN, infinito, negativos y enteros enormes como `10**400` se rechazan sin error—; `remaining` > `total`; `usedToday` > `total`): se **ignora por completo**, se registra una advertencia (`invalid pointsInfo`), se guardan hasta 5 muestras tal como llegaron (`points_info_invalid_samples`) y el saldo del servidor queda **desconocido** (`local_only_pointsinfo_invalid` si nunca hubo uno válido).
- **Válido:** se conserva tal como llega (primera y última en `points_info_first` / `points_info_last`) y se cuentan las respuestas válidas, ausentes e inválidas.

Reglas de uso:

- `remaining` se usa **solo** si es válido y proviene de la respuesta **inmediatamente anterior**: se borra antes de cada intento y nunca se reutiliza un valor viejo (ni tras un error de red o una respuesta sin `pointsInfo`). Si es menor que el costo de la siguiente llamada, no se envía y se detiene guardando lo obtenido (`ServerPointsLow`).
- `usedToday` **no es un segundo techo de presupuesto**: solo se usa para comparar. El cambio de `usedToday` entre el primer y el último `pointsInfo` válidos se compara con el cambio del contador local en el mismo intervalo (`difference_server_minus_local`, `discrepancy_direction`: `server_greater` / `local_greater` / `equal`). Si CJ se movió más (`server_greater`), queda una advertencia (`CJ's meter moved more…`): el contador local subestimó **o** otro proceso usó la misma cuenta; la herramienta no puede distinguirlo. Si se movió menos (`local_greater`) es lo esperable si CJ no cobra los intentos rechazados; no prueba nada.
- **Confirmado por CJ** es solo lo que viene en `pointsInfo` y pasa la validación; todo lo demás es estimación (`points.notes`).
- **Pendiente de confirmar con respuestas reales:** que `pointsInfo` aparezca donde dice la documentación; su tipo real (entero o no); si `usedToday` ya incluye la llamada actual; si CJ cobra las llamadas fallidas; y cómo interactúa `remaining` con la reposición por minuto.

## Qué NO está verificado (léelo antes de fiarte de los datos)

- **No se probó contra la API real de CJ**: no tengo una clave y mi entorno no puede llamar a su API. Las pruebas automáticas (280 en esta versión; todas pasan, también tratando las advertencias de archivos sin cerrar como errores) usan un servidor simulado en `127.0.0.1` con datos sintéticos construido a partir de la documentación, y un protector que bloquea cualquier conexión que no sea a la máquina local. Prueban la lógica de la herramienta, no que CJ devuelva exactamente esos formatos. Estado de ejecución: Linux / Python 3.13.18 (ejecutado por mí): **280 pruebas, OK, con `-W error`**, sin `ResourceWarning` y con el escáner de `HTTPError` en cero respuestas abiertas. Windows / Python 3.15.2 (ejecutado por el propietario) sobre la versión **anterior** (`v6-paqueteA-ronda3` con las correcciones de pruebas, **221 pruebas**): `OK (skipped=1)`, sin `ResourceWarning`, sin traceback y sin fallos; la prueba omitida es la lectura opcional con openpyxl (no estaba instalado). **Windows / Python 3.15.2, ronda 7 (272 pruebas), ejecutada por el propietario según me informó: `Ran 272 tests in 141.225s`, `FAILED (errors=1, skipped=1)`.** El único error fue `test_r6_h8_a_whole_run_with_a_huge_points_info_behaves_as_without_it` (`PermissionError: [WinError 5]` al renombrar la carpeta `run_...`); la causa era `run.log` abierto por la herramienta tras `main()`, y la ronda 8 lo corrige. **Esta versión (ronda 8, 280 pruebas) todavía no se ha ejecutado en Windows**: que la corrección funcione allí solo se sabrá al repetir la suite con Python 3.15.2. Nada de esto valida la herramienta contra la API real de CJ.
- **El sobre de las respuestas se exige estricto y no se ha visto uno real:** una respuesta HTTP 2xx solo se acepta si `code` es el **entero** 200 o `result` es el booleano `true`, y ninguno de los dos que estén presentes puede ser `null`, texto, decimal (`200.0`), ni contradecir al otro (`{"code": 200, "result": null}`, `{"code": "200"}`, `{"result": "true"}`, `{"code": null}` no son éxito). La documentación pública de CJ describe `code` como entero y `result` como booleano y no encontré nada que lo contradiga, pero **si la API real los enviara de otra forma, la herramienta se detendría ya en la autenticación (0 puntos)** en lugar de interpretar datos.
- **El formato real de `totalPages` no se ha observado.** Si CJ lo envía como texto o lo omite, la herramienta marcará `pagination_unverified` (fallo seguro) y terminará con código 3 en lugar de adivinar.
- El campo `variantInventories` de Product List V2 está descrito solo como "cadena JSON". El parser espera la misma forma que documenta el endpoint de inventario por producto; si CJ usa otra, verás `needs_review` y podrás leer el dato original en `products_raw.json`.
- La documentación no dice cómo se envía una lista (`lv3categoryList`), así que la herramienta consulta una categoría a la vez con `categoryId`.
- `deliveryCycle` es "días" sin más definición. `logisticAging` es "Shipping time" sin unidad. Ninguno incluye procesamiento documentado. Solo se registran.
- La relación variante ↔ almacén específico sale de `queryByVid`, que según la documentación devuelve una fila por almacén para esa variante; **esa respuesta no incluye la marca de verificado**. La marca de verificado viene de `variantInventories` a nivel de país, no de almacén.
- **Qué almacén usa `freightCalculate` cuando solo recibe el país de origen no está documentado** (y `storageIdList` no tiene descripción). Las cotizaciones se guardan con `origin_warehouse_identified = False` y no deben usarse para aprobar productos ni márgenes definitivos.
- **No se ha visto ninguna respuesta real** de `getInventoryByPid`, `queryByVid` ni `freightCalculate`: los nombres de campo salen de la documentación de CJ (consultada el 2026-12-03) y la lectura estricta de `variantInventories` puede dejar como "desconocido" un producto que CJ sí describe bien con otro formato (falla de forma segura: queda en `products.csv` con `needs_review`).
- No se implementó `freightCalculateTip` (más preciso según CJ, pero requiere peso, volumen y propiedades del producto).
- Que el inventario figure como "verificado" en CJ no sustituye pedir confirmación escrita de plazos, daños, pérdidas y devoluciones.

## Pruebas

```powershell
py -W error -m unittest discover -s tests -v
```

Resultado actual: Linux / Python 3.13.18 (ejecutado por mí): **280 pruebas, OK, con `-W error`**, sin `ResourceWarning` y con el escáner de `HTTPError` en cero respuestas abiertas. Windows / Python 3.15.2 (ejecutado por el propietario) sobre la versión **anterior** (`v6-paqueteA-ronda3` con las correcciones de pruebas, **221 pruebas**): `OK (skipped=1)`, sin `ResourceWarning`, sin traceback y sin fallos; la prueba omitida es la lectura opcional con openpyxl (no estaba instalado). **Windows / Python 3.15.2, ronda 7 (272 pruebas), ejecutada por el propietario según me informó: `Ran 272 tests in 141.225s`, `FAILED (errors=1, skipped=1)`.** El único error fue `test_r6_h8_a_whole_run_with_a_huge_points_info_behaves_as_without_it` (`PermissionError: [WinError 5]` al renombrar la carpeta `run_...`); la causa era `run.log` abierto por la herramienta tras `main()`, y la ronda 8 lo corrige. **Esta versión (ronda 8, 280 pruebas) todavía no se ha ejecutado en Windows**: que la corrección funcione allí solo se sabrá al repetir la suite con Python 3.15.2. Las pruebas no hacen ninguna conexión externa (ver el protector de red más abajo) ni usan credenciales reales. La lectura de los `.xlsx` con openpyxl es opcional (se omite si no está instalado); **no se probó con Microsoft Excel**.

Contenido de la entrega: `cj_client.py`, `cj_extract.py`, `cj_xlsx.py`, `tests/test_tool.py`, `config.example.json`, `.gitignore`, `config.json` (los límites 2 páginas / 3500 puntos, sin claves), `README.md`, los `CHANGES_*.md`, `INFORME_RONDA4.md` y `SHA256_entrega.txt` (hashes de cada archivo que contiene el ZIP). No incluye carpetas `output/` ni registros de ejecuciones anteriores.

### Qué garantiza el protector de red de las pruebas (y qué no)

Las pruebas solo pueden hablar con los **servidores simulados que ellas mismas abren en `127.0.0.1`**. Capas independientes (cada una basta por sí sola):

1. **Proxies:** se quitan las variables `*_proxy` y se reemplaza el descubrimiento de proxies de `urllib` (entorno, **registro de Windows**, macOS) por "ninguno". El cliente en modo prueba además se construye sin proxies, así que ni uno configurado en el sistema puede reenviar su tráfico.
2. **`http.client`:** solo se conecta a una dirección de loopback **en el puerto de un servidor de prueba**. Estar en `127.0.0.1` no basta: un proxy local en otro puerto queda bloqueado.
3. **Sockets y DNS:** `connect`, `connect_ex`, `sendto`, `getaddrinfo`, `gethostbyname(_ex)` aplican la misma regla; IPv6, IP literales y sockets UNIX también se rechazan.

Cada bloqueo se registra y la suite **falla al final** si hubo alguno que ninguna prueba esperaba. Hay pruebas que intentan evadirlo (proxy del sistema, proxy en una sesión HTTP, túnel CONNECT, IP directa, DNS, URL oficial con credenciales falsas) contra un "proxy trampa" local, y comprueban que la trampa recibe **0 conexiones**; otras comprueban que cada capa bloquea aunque falte la otra (con "cables trampa" que fallan si algo llega a una función de red real).

**Límites:** es un guardián a nivel de proceso Python **dentro de las pruebas**; no es un cortafuegos. No detiene código que use sockets de C directamente (`_socket`), `ctypes`, subprocesos externos (p. ej. `curl`) ni conexiones abiertas antes de activarlo. El registro de Windows no se pudo probar en Linux; se simula haciendo que `urllib` reporte un proxy. **No protege la herramienta en uso real**: la herramienta real sí usa el proxy del sistema si lo hay (como cualquier programa con `urllib`) y solo habla con la URL oficial de CJ.

## Uso con ChatGPT

Sube `products.csv` y `variants_us.csv` (no hace falta `products_raw.json`). Pídele que filtre, y que marque como **pendiente** todo lo que dependa de `delivery_cycle_raw`, de `logisticAging_raw` o de campos con `needs_review`. Para los preseleccionados, ejecuta `enrich` y pasa esos CSV.
