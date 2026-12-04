# v6 — tercera ronda (`TOOL_VERSION = "v6-paqueteA-ronda3"`)

> **Estado posterior a este documento (se conserva el texto original de la ronda 3 más abajo).** Después de esta ronda hubo correcciones **solo de pruebas** (compatibilidad con Windows: guarda de `AF_UNIX`, limpieza de `expect_blocked()` y de `tearDownModule()`, simulación sin `AF_UNIX`; y un rastreador de `HTTPError` sin cerrar) y **una de producción** (`cj_client.py`: cada `HTTPError` se cierra explícitamente tras leer su cuerpo). Validación en **Windows / Python 3.15.2, ejecutada por el propietario**: 221 pruebas, `OK (skipped=1)`, sin `ResourceWarning`, sin traceback, sin fallos; la omitida es la lectura opcional con openpyxl (no instalado). Lo que dice más abajo sobre 207/208 pruebas y sobre "no se ejecutó en Windows" describe el estado en el momento de la ronda 3. La ronda 4 (`v6-paqueteA-ronda4`, 239 pruebas) está en `CHANGES_v6_ronda4.md` y todavía no se ha ejecutado en Windows. Nada de esto valida la herramienta contra la API real de CJ.

Ronda corta pedida tras la revisión independiente de la ronda 2. Solo se modificó v6; v4, su respaldo y v5 no se tocaron (hashes comprobados antes y después). No se hizo ninguna llamada a CJ, ninguna autenticación, no se usó ninguna credencial real y no se consumieron puntos. Pruebas en Linux (Python 3.13); **no se ejecutaron en Windows ni con Python 3.15.2**. La herramienta **no está validada contra CJ** y **esta ronda no autoriza un piloto**.

No cambió: los seis endpoints permitidos, el máximo de tres errores aislados, la estrategia de selección de productos y variantes, `config.json` / `config.example.json` (2 páginas, 3500 puntos) ni los CSV (salvo lo que B y C cambian en su contenido).

| ID | Qué cambió | Dónde | Pruebas (`tests/test_tool.py`) |
|---|---|---|---|
| A | Libros `.xlsx` **adicionales**: `run_tables.xlsx`, `categories_tables.xlsx`, `enrich_tables.xlsx`. Todo texto (IDs, SKU, ZIP, `vid`, `area_id`, `stock_ids`…) es celda de texto con formato `@` y `quotePrefix`; 19 dígitos y ceros iniciales exactos; sin apóstrofos; los CSV no cambian. Paquete OOXML generado con la biblioteca estándar y validado por las pruebas | nuevo `cj_xlsx.py`; `write_tables` en `cj_extract.py` | `test_r3_a_*` (11) |
| B | `other_country_only` pasa de "conocido, descartado" a **desconocido**: se conserva en `products.csv` (`us_inventory_parse_ok = False`, totales vacíos, `needs_review`); con `keep_unparsed_inventory: false` va a `dropped_products.csv` como `unknown` | `summarize_product` | `test_r3_b_*` (3) |
| C | Los repetidos de `vid` se deduplican **antes** de calcular cantidades; idénticos cuentan una vez; con datos distintos el producto queda desconocido (`duplicate_vid_conflict`) y no se suma ni se elige. También aplica a `enrich` | `analyze_variant_inventories` | `test_r3_c_*` (3) |
| D | `country_code` se valida con `fullmatch` (`"US\n"` ya no pasa) en la configuración, en el inventario de la lista y en `queryByVid` | `COUNTRY_CODE_RE.fullmatch` (3 sitios) | `test_r3_d_*` (3) |
| E | Sobre estricto: éxito solo si `code` es el entero 200 **o** `result` es `true`, y lo presente no puede ser `null`/texto/decimal ni contradecirse. Aplica también a la autenticación (0 puntos) | `_envelope_problem` en `cj_client.py` | `test_r3_e_*` (4) |
| F | **Máximos absolutos del código**: 2 páginas por categoría y 3500 puntos; configuración y `--max-points` solo pueden bajarlos; rechazo explícito antes de crear carpetas o contactar a CJ; el cliente también rechaza un presupuesto mayor | `ABSOLUTE_MAX_PAGES_PER_CATEGORY`, `cj_client.ABSOLUTE_MAX_POINTS`, `validate_config` | `test_r3_f_*` (6) |

## Sobre E: ¿contradice algún formato documentado?
No encontré nada en la documentación pública consultada que lo contradiga: describe `code` como entero (200 = éxito) y `result` como booleano. **Es una suposición no comprobada con una respuesta real.** Si CJ enviara `code` como texto, la herramienta se detendría en la autenticación sin gastar puntos. Los códigos de error siguen clasificándose como antes (`result: false`, o `code` distinto de 200, es un error de API, no una respuesta inválida).

## Cambios de prueba por decisión de esta ronda (no por azar)
- Las pruebas de rondas anteriores usan presupuestos y páginas por encima de los nuevos máximos para ejercitar la paginación; `ToolTests.setUp` eleva las dos constantes **solo dentro del proceso de pruebas** (`ceilings()`), y las pruebas `test_r3_f_*` usan los valores reales (`real_ceilings()`). No hay ninguna vía por línea de comandos, configuración o entorno para hacerlo.
- Las pruebas que usaban productos "solo de otro país" como ejemplo de producto descartado cambiaron a "EE. UU. con stock 0" (siguen descartados) o a la nueva expectativa (B). La prueba `test_r2_h14_other_country_only…` de la ronda 2, que fijaba el comportamiento anterior, se sustituyó por `test_r3_b_*`.

## Observaciones que NO se corrigieron (fuera del alcance pedido)
- Otras expresiones con `$` y `.match()` (`_CSV_PLAIN_NUMBER`, `_COUNT_TEXT`, `_GUID36`) también aceptan un salto de línea final. Efecto comprobado: `csv_protect("-5\n")` deja la celda sin apóstrofo (es un número con salto de línea, inofensivo); `parse_count` ya recorta espacios a propósito; `_GUID36` solo es informativo. No se tocaron sin tu aprobación.
- `enrich` conserva el comportamiento anterior para una respuesta de `getInventoryByPid` sin fila del país (el cambio B es solo para la lista de `run`).

## Qué sigue dependiendo de CJ / de otros entornos
Formato real de `pid`/`vid`; significado real de `areaId`/`areaEn`; formas reales de las respuestas; si el sobre real cumple la regla estricta de E; origen del flete; **cómo muestra Microsoft Excel los `.xlsx`** (leídos con openpyxl y LibreOffice, no con Excel); comportamiento en Windows / Python 3.15.2.

## Corrección posterior (revisión independiente): magnitud de los decimales en el XLSX
`cj_xlsx._cell` aplicaba el límite de 10^15 solo a los enteros; ahora también a los decimales (`abs(valor) < 10**15`), de modo que `1e20`, `1e15` o `1.79e308` se guardan como **texto**, no como número. Prueba: `test_r3_a_floats_of_extreme_magnitude_are_text_like_large_integers` (falla si se revierte el arreglo). Suite: 208 pruebas. Sin otros cambios.
