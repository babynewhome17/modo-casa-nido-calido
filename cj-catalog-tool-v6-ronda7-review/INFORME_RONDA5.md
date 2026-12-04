# Informe de la ronda 5 — v6 (`v6-paqueteA-ronda5`)

> **Actualización posterior (el texto original sigue abajo):** el hallazgo adicional de esta ronda (`OverflowError` en `pointsInfo` y en `_valid_price`) se corrigió en la ronda 6 (`INFORME_RONDA6.md`). El recuento de 253 pruebas corresponde solo a la ronda 5; la versión actual tiene 263.

Copia nueva `cj-catalog-tool-v6-ronda5`, a partir de la ronda 4. v4, su respaldo, v5, el v6 original y la ronda 4: sin cambios (hashes comprobados antes y después). Sin llamadas a CJ, sin autenticación, sin credenciales reales, sin puntos, sin Shopify. Pruebas ejecutadas por mí en **Linux, Python 3.13.18**. La versión de 221 pruebas fue ejecutada por el propietario en **Windows, Python 3.15.2** (`OK (skipped=1)`); **ni la ronda 4 ni esta se han ejecutado en Windows** (queda para después de tu revisión independiente). La herramienta **no está validada contra la API real de CJ** y esta ronda **no la declara lista para un piloto**.

## Estado por hallazgo
| ID | Estado | Confirmado antes del cambio | Qué se hizo | Pruebas | Mutaciones |
|---|---|---|---|---|---|
| H-6 | **Corregido** | Sí (`confirmacion_h6_h7_antes.txt`): el catálogo daba por utilizables `" ABC"`, `"ABC "`, `"A,B"`, `"A;B"`, `"A/B"`, `"A:B"`, `"A+B"`, `"Ä"`, NBSP en el borde, etc. mientras `enrich` los recortaba, los partía por la coma o los rechazaba; `--ids-file` partía una línea con U+2028, U+0085 o un CR suelto en dos IDs sin aviso | Una sola función de política (`id_problem`) para catálogo, `--ids` y `--ids-file`; el catálogo no recorta nunca; la entrada escrita a mano solo recorta espacio/tab/CR/LF ASCII (explícito y documentado) y el valor recortado es el que se valida y usa; archivo partido solo por LF/CRLF; ceros iniciales intactos; los IDs inválidos nunca se envían | `test_r5_h6_*` (9) | H6-a a H6-i: **detectadas** |
| H-7 | **Corregido** | Sí: `10**1000`, `-10**1000` y `10**400` lanzaban `OverflowError` sin control en el cliente y en `validate_config`; `1e308`, `3601`, `10**6` se aceptaban | `validate_min_interval` solo compara (no llama a `math.isfinite` con enteros), rechaza todo fuera de 0–3600 con `ValueError`/`ConfigError`; mismo código en `validate_config()` y en `CJClient`; mínimo de producción 1.1 s intacto | `test_r5_h7_*` (6) | H7-a a H7-h: **detectadas** |

## Qué se probó (todo en Linux / Python 3.13.18)
- Suite completa: **253 pruebas, OK**, con `-W error`, 0 `ResourceWarning` (`resultado_suite_ronda5.txt`). Antes: 239; las 14 nuevas son las de H-6/H-7. Dos pruebas anteriores se ajustaron a propósito (ver `CHANGES_v6_ronda5.md`).
- Escáner de `HTTPError`: 0 respuestas abiertas (`resultado_escaner_httperror.txt`).
- Mutaciones: 21 más 1 repetición (`resultado_mutaciones_ronda5.txt`). Una de ellas (H6-i) salió "no detectada" en la primera pasada porque apuntaba a `_valid_vid`, una función que **no se usa en ningún sitio** (código muerto de la ronda 4; la validación real del `vid` está en otro punto); se corrigió la mutación para apuntar a la comprobación real y se detectó. No toqué esa función.
- Red: `strace` sobre toda la suite; solo conexiones a `127.0.0.1` (`evidencia_red.txt`).
- ZIP: sin `output/`, claves, tokens ni temporales; se extrajo, se comprobó con `sha256sum -c` y se corrió la suite desde el ZIP extraído (`verificacion_zip.txt`).
- Invariantes: v4, su respaldo, v5, el v6 original y la ronda 4, sin cambios (`invariantes_v4_v5_v6_ronda4.txt`).

## No se hizo / no se sabe
- **No** se ejecutó esta versión en Windows. **No** se abrió ningún `.xlsx` en Microsoft Excel. Nada se probó contra la API real de CJ.
- No se conoce el formato real de `pid`/`vid`: la lista de delimitadores prohibidos en un `pid` es una decisión conservadora de la herramienta, no una regla de CJ. El tope de 3600 s de `min_interval_seconds` también es de la herramienta.
- **Hallazgo adicional sin corregir** (fuera del alcance pedido): la misma clase de `OverflowError` con enteros enormes existe al procesar datos **de la respuesta del servidor** en `cj_client.py` (`pointsInfo`) y `cj_extract.py` (`_valid_price`). Está descrito en `CHANGES_v6_ronda5.md`; decide si se corrige en otra ronda.
- Los ZIP `winfix` a `winfix5` de la rama de revisión incluyen una carpeta `output/` con datos de ejecuciones locales (sin claves). Retirarlos es decisión del propietario.
