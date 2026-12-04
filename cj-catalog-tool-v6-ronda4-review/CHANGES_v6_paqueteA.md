# v6 — Paquete A de la auditoría final

v6 es una copia **independiente** de v5 (fase 3c). v4 original, el respaldo v4 del 2026-12-03 y v5 no se tocaron (hashes comprobados antes y después). Solo se implementó lo que el propietario autorizó.

No cambió: los límites de seguridad (`max_pages_per_category: 2`, `max_points: 3500`, en `config.json` y `config.example.json`), la lista de 6 endpoints, la clasificación de códigos de error de CJ, el límite de 3 errores aislados, la estrategia de selección de productos y de variantes, ni los criterios de confirmación de almacén (solo se añadieron condiciones más estrictas, nunca más laxas). No se introdujo ninguna equivalencia entre `stockId`, `areaId` y `storageId`. El inventario de fábrica sigue sin contar como real. Los JSON originales y los metadatos se conservan.

## Correcciones

| ID | Qué cambió | Dónde |
|---|---|---|
| I-1 | Nuevo `dropped_products.csv`: cada producto descartado con `cj_product_id`, `products_raw_index`, SKU, nombre, categoría, `drop_reason`, `inventory_knowledge` (`known`/`unknown`), `countries_seen` y `detail`. Motivos separados: `other_country_only`, `factory_only_us`, `us_zero_stock_confirmed`, `real_stock_but_not_verified`, `real_stock_below_minimum`, y, como **desconocido**, `no_inventory_rows`, `inventory_fields_invalid`, `country_format_unexpected`, `inventory_structure_unreadable`. Desaparece el motivo comodín `no_real_us_stock`. Lo desconocido nunca se clasifica como ausencia confirmada | `cj_extract.py` (`analyze_variant_inventories`, `summarize_product`, `cmd_run`) |
| I-2 | Si el inventario no se puede interpretar: `us_variants_with_real_verified_stock`, `us_real_stock_total`, `us_virtual_factory_stock_total` y `us_verified_flag_of_stock` quedan **vacíos**; `us_inventory_parse_ok = False`; nuevas columnas `us_inventory_status` y `us_inventory_problem`. `parse_count` ya no convierte lo ilegible en 0. En `enrich_products.csv`, `us_variant_rows`, `eligible_variants` y `variants_not_queried` quedan vacíos si el inventario es desconocido. Meta: `products_inventory_unknown` | `cj_extract.py` |
| I-5 | `enrich_freight.csv`: una fila por petición, con `request_body_json`, `request_start_country`, `request_end_country`, `quote_status` (`quoted` / `empty_answer` / `unexpected_shape`, y `request_failed` si la petición falló), `origin_warehouse_identified = False`, `usable_for_approval_or_final_margin = False` y `origin_note`. La fila de flete no lleva ningún nombre de almacén. `enrich_raw.json` guarda también la petición y el estado. Contadores nuevos: `freight_requests`, `freight_responses_without_quote`; `freight_status` por variante | `cj_extract.py` (`classify_freight_response`, `cmd_enrich`) |
| I-6 | Una respuesta HTTP 2xx cuyo cuerpo no es un objeto JSON (HTML, vacío, no UTF-8, lista, texto, número, `null`) lanza `InvalidResponse`, se cuenta como `invalid_body` (no `success`), no se reintenta y su costo estimado no se reembolsa | `cj_client.py` |
| I-7 | Nuevo estado `us_country_reported_warehouse_not_identified` (país US con stock real pero sin `areaEn` ni `areaId` utilizables): `us_warehouse_confirmed = False`, sin flete. Desaparece el marcador `"?"`. Estados adicionales `us_row_stock_unreadable` y `country_format_unexpected` | `cj_extract.py` |
| I-8 | `--ids-file` se lee como `utf-8-sig`; cada ID se recorta y se valida (no vacío, sin caracteres de control ni invisibles, sin espacios internos, máx. 200 caracteres). `--ids a,,b` es un error. **Todo se valida antes de crear carpetas, pedir la clave o contactar a CJ.** UTF-16 y archivos ilegibles dan un mensaje claro. Los `--zips` se validan igual (los vacíos se siguen ignorando) | `cj_extract.py` (`read_ids`, `read_zips`, `main`) |
| I-9 | README: sección "Identificadores: no son intercambiables" (`category_id` ≠ `cj_product_id` ≠ `vid`; qué acepta `--ids`) y "Riesgo de Excel con identificadores de más de 15 dígitos" | `README.md` |
| M-1 | `TOOL_VERSION = "v6-paqueteA"` (queda en `run_meta.json`, `enrich_meta.json`, `dry_run_plan.json`) | `cj_extract.py` |
| M-2 | `CHANGES_v5_fase3b.md` ya no presenta `1601000` como ejemplo de error aislable (corregido en la 3c); README y docstring documentan `InvalidResponse` | docs, `cj_client.py` |
| M-3 | README, `--max-variants --help`, docstring y `enrich_meta.json` (`max_variants_note`) dicen lo que el código siempre hizo: **por defecto se consultan las primeras 3 variantes elegibles, no todas**; el resto se cuenta en `variants_not_queried` | `README.md`, `cj_extract.py` |
| M-7 | Un producto sin `id` usable (ausente, nulo, vacío, booleano, lista…) nunca se fusiona con otro: conserva su fila, una nota en `needs_review`/`detail` y se cuenta en `products_without_id`. Antes, varios habrían compartido la clave `None`, y un `id` que fuera lista habría provocado un error | `cj_extract.py` (`usable_product_id`, `ingest`) |

## Decisiones que van un poco más allá de lo literal (revísalas)

1. **I-6 también cubre cuerpo vacío y JSON que no es un objeto** (lista, texto, número, `null`), no solo "no JSON": todos terminaban igual como "éxito con `data = None`". No exige que el objeto traiga `code`/`result`.
2. **Dónde cae `InvalidResponse`:** en `run` se aísla a la categoría (igual que antes llegaba como `UnexpectedResponse`, que ahora hereda de `InvalidResponse`; el límite de tres sigue igual); en `enrich` y en la autenticación detiene la ejecución. Es un cambio de comportamiento en `enrich`: antes un cuerpo no JSON seguía su curso con datos `None`.
3. **Lectura más estricta de `variantInventories`:** una fila del país configurado exige `vid`, `cjInventory`, `factoryInventory` y `totalInventory` legibles (y `verifiedWarehouse` en 1 o 2 si tiene stock). Antes, lo ausente se leía como 0. Consecuencia: **más productos quedan como "desconocido"** (visibles en `products.csv` con `needs_review`) y menos se descartan en silencio. Un `countryCode` que no sean dos letras mayúsculas (`us`, `USA`…) también es desconocido y no se normaliza. La documentación de CJ indica "ISO country code, e.g. CN, US, GB".
4. **Nuevo motivo `real_stock_below_minimum`** (antes caía en el comodín). Y `factory_only_us` cubre lo que antes era `no_real_us_stock` en la mayoría de los casos con fábrica.
5. **En `queryByVid`, unidades ilegibles** (`cjInventoryNum` no numérico) ya no se leen como 0: estado `us_row_stock_unreadable`. Sigue sin confirmarse.
6. **`request_failed`** es un cuarto estado de flete (además de los tres pedidos) para una petición que se envió y falló: se registra y la ejecución se detiene como antes.
7. **Máximo de 200 caracteres por ID**: es el largo documentado para `vid`; no impuse 40 (el de `pid`) porque no he visto IDs reales.
8. **Una coma sobrante en `--ids`** (`a,b,`) ahora es un error, no se ignora.
9. **Los IDs se validan antes de pedir la clave**: antes la autenticación ocurría primero.

## Qué NO cambió y sigue pendiente (no autorizado en este paquete)

- I-3: columnas de inventario en otros países, `inventories` por almacén y `stockId` por variante solo viven en los JSON (aunque `dropped_products.csv` ya nombra los países vistos).
- I-4: un producto con error detiene todo `enrich`; los no procesados no tienen fila en el CSV.
- M-4 a M-6, M-8 a M-10 de la auditoría.

## Pruebas

- Suite: **152 pruebas, OK** (129 de v5 + 23 nuevas); se cambiaron **2 expectativas** a propósito: el inventario "solo de fábrica" ya no se llama `no_real_us_stock` sino `factory_only_us`. Se ejecutó también con `python -W error` (advertencias como errores).
- Pruebas nuevas, por corrección (nombres en `tests/test_tool.py`):
  - I-1: `test_dropped_products_csv_lists_every_dropped_product_with_a_separate_reason`, `test_unreadable_inventory_is_never_dropped_as_confirmed_zero`.
  - I-2: `test_parse_count_never_turns_unknown_into_zero`, `test_analyze_inventories_distinguishes_unknown_from_known`, `test_unknown_inventory_leaves_derived_numbers_empty_and_zero_stays_zero`, `test_enrich_unknown_inventory_counts_are_empty_and_known_zero_is_zero`.
  - I-5: `test_freight_quoted_records_the_request_and_never_claims_a_warehouse`, `test_freight_empty_or_unexpected_answers_are_not_quotes`, `test_freight_partial_across_zips_and_failed_request_are_recorded`.
  - I-6: `test_http_200_with_a_body_that_is_not_a_json_object_is_invalid_not_success`, `test_a_valid_json_object_is_still_a_success`, `test_run_isolates_an_invalid_body_to_its_category`, `test_enrich_stops_and_keeps_everything_on_an_invalid_body`.
  - I-7: `test_us_country_without_warehouse_identifier_is_not_a_confirmed_warehouse`.
  - I-8: `test_ids_file_with_bom_is_read_as_utf8_sig_and_trimmed`, `test_ids_with_empty_elements_control_characters_or_spaces_are_rejected`, `test_bad_ids_stop_before_any_request_folder_or_key`, `test_enrich_with_a_bom_ids_file_queries_the_clean_id`.
  - M-1: `test_version_is_the_v6_package_in_every_metadata_file`. M-3: `test_max_variants_default_is_three_and_what_is_not_queried_is_reported`.
  - M-7: `test_products_without_a_usable_id_are_never_merged`, `test_a_dropped_product_without_id_can_be_found_by_its_raw_index`.
  - Condiciones: `test_the_security_limits_and_the_endpoint_list_did_not_change` (límites 2/3500 en los config, 6 endpoints exactos, límite de 3, sin `storageId` en el código).
- Control por mutación sobre una copia temporal: 15 de 15 alteraciones del comportamiento nuevo (desconocido→0, país en minúsculas aceptado, cuerpo no JSON como éxito, almacén sin identificador confirmado, stock de fábrica confirmando almacén, cualquier respuesta tomada como cotización, cuerpo de la petición sin registrar, origen declarado como identificado, IDs sin `utf-8-sig`, IDs validados tras autenticar, productos sin id fusionados, versión vieja, y un código no clasificado aislado) fueron detectadas por al menos una prueba (una mutación de M-7 mal diseñada sobrevivió en el primer intento porque no producía el efecto que pretendía; la rehice y fue detectada).
- El protector de red (`NetworkGuardTests`) sigue en la suite y pasa; un `strace` de la suite completa muestra solo conexiones a `127.0.0.1`.
- `py_compile` sin errores. Probado en Linux con Python 3.13; **no** en Windows ni con Python 3.15.
- **Ninguna llamada real a CJ, ninguna autenticación real, ninguna consulta de inventario ni cotización, y ningún punto consumido.** Todo se ejecutó contra el servidor simulado en `127.0.0.1`.
