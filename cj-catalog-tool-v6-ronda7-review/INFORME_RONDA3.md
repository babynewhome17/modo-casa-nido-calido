# Informe de la ronda 3 — v6 (`v6-paqueteA-ronda3`)

> **Actualización posterior (el texto original sigue abajo):** tras esta ronda se corrigió el límite de magnitud de los decimales en el XLSX, la compatibilidad de la suite con Windows, el cierre de `HTTPError` y la limpieza de `tearDownModule()`. La versión de 221 pruebas se ejecutó en **Windows / Python 3.15.2 (por el propietario)**: `OK (skipped=1)`, sin `ResourceWarning`, sin traceback, sin fallos; la prueba omitida es la lectura opcional con openpyxl. Las cifras de abajo (207 pruebas; "no se ejecutaron en Windows") describen el momento de la ronda 3. La ronda 4 está en `INFORME_RONDA4.md`. La herramienta sigue **sin estar validada contra la API real de CJ**.

Solo v6. v4, su respaldo y v5: hashes idénticos antes y después. Sin llamadas a CJ, sin autenticación, sin credenciales reales, sin puntos, sin Shopify. Pruebas en **Linux, Python 3.13.18**; **no se ejecutaron en Windows ni con Python 3.15.2**. La herramienta **no está validada contra CJ**. No se ejecutó ningún piloto.

## Hallazgos
| ID | Estado | Pruebas | Comprobación de mutación (revertir el arreglo) |
|---|---|---|---|
| A. XLSX con IDs/SKU como texto | Implementado | `test_r3_a_*` (10) | Con formato Texto quitado: 8 pruebas fallan; con IDs como números: falla la prueba de tipos de celda; con límite de 15 dígitos quitado: falla |
| B. `other_country_only` | Corregido (desconocido, conservado, `needs_review`) | `test_r3_b_*` (3) | 2 fallan |
| C. Duplicados de `vid` | Corregido (idénticos 1 vez; contradictorios = desconocido) | `test_r3_c_*` (3) | 3 fallan |
| D. `country_code` con `fullmatch` | Corregido (3 sitios) | `test_r3_d_*` (3) | 2 fallan |
| E. Sobre estricto | Corregido (también en la autenticación) | `test_r3_e_*` (4) | 2 fallan |
| F. Máximos absolutos 2 / 3500 | Corregido (validación y cliente) | `test_r3_f_*` (6) | 2, 4 y 1 fallan según la constante revertida |

Suite completa: **207 pruebas, OK, con `-W error`** (178 anteriores tras sustituir 1 + 29 nuevas). Las 29 nuevas pasan.

## XLSX: qué se comprobó y qué no
- Validador estricto en las pruebas (biblioteca estándar): zip, tipos de contenido, relaciones, estilos, referencias de celda, tipos de celda (solo `inlineStr` y número), sin fórmulas.
- Lectura independiente (experimento e7): **openpyxl** y **LibreOffice** (conversión a CSV) devuelven los IDs de 19 dígitos, `007`, `00123`, `07001` y los textos `=HYPERLINK(...)`, `-1+1`, `+cmd...` exactos y como texto.
- **No se abrió en Microsoft Excel.** No se afirma cómo lo muestra Excel.

## Decisiones/observaciones para tu revisión
- E: no encontré documentación que contradiga la regla estricta, pero es una suposición no probada con respuestas reales; si falla, la herramienta se detiene en la autenticación (0 puntos).
- B sigue `keep_unparsed_inventory`: con `false`, el producto va a `dropped_products.csv` como `unknown`.
- F: las pruebas anteriores elevan las dos constantes solo dentro del proceso de pruebas; las pruebas F usan los valores reales.
- No corregido (fuera de alcance): otras regex con `$` (`_CSV_PLAIN_NUMBER`, `_COUNT_TEXT`, `_GUID36`) aceptan un salto de línea final; efecto comprobado inofensivo. `enrich` mantiene su comportamiento ante una respuesta sin fila del país.

## Pendiente (depende de CJ / otros entornos)
Formato real de `pid`/`vid`; significado de `areaId`/`areaEn`; formas reales de las respuestas; sobre real; origen del flete; Excel real; Windows/Python 3.15.2.
