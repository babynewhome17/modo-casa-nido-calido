# Cambios v5 (Fase 1 y Fase 2) sobre el respaldo v4 del 2026-12-03

Trabajo hecho **solo sobre una copia**. El respaldo original (ZIP) y la carpeta de trabajo principal no se tocaron.
No se hizo ninguna llamada a la API real de CJ, no se consumieron puntos, no se cambiaron credenciales y no se borró ningún resultado anterior (`output/` es idéntica a la del respaldo).

## Archivos modificados

| Archivo | Cambio |
|---|---|
| `config.json` | Se añadieron `"max_pages_per_category": 2` y `"max_points": 3500` al principio. El resto (`match_levels`, `category_rules`) no cambió. |
| `config.example.json` | Mismas dos claves (2 y 3500), colocadas primero. Antes traía 60 y 15000. |
| `cj_extract.py` | Validación de configuración, rondas de páginas, plan de peor caso, registro de categorías y `pointsInfo` en los metadatos (detalle abajo). |
| `cj_client.py` | Conserva `pointsInfo`, no envía llamadas si CJ informa menos puntos que el costo, `_refund()` y `points_summary()`. |
| `tests/test_tool.py` | 29 → 69 pruebas (40 nuevas, 5 existentes con expectativas actualizadas, servidor simulado ampliado). |
| `README.md` | Secciones nuevas: límites obligatorios, registro en `run_meta.json`, limitaciones del contador y `pointsInfo`; texto de `--dry-run` y de `max_points` corregido. |

No se modificaron: `patch_enrich.py`, `patch_freight.py` (parches de una sola vez ya aplicados; se conservan), `.gitignore`, `output/`.
No se tocó: `storageIdList`, relación `stockId`/`storageId`/`areaId`, ni la lógica comercial de aprobación.

## Fase 1: configuración y límites

1. `max_pages_per_category` y `max_points` están escritos en `config.json` (2 y 3500).
2. **Sin valor por defecto**: se quitaron de `DEFAULT_CONFIG`. `validate_config()` corre al cargar la configuración.
3. Si falta uno (en `run`, `enrich` o `run --dry-run`), no es entero (se rechazan decimales, texto, `true`, `null`) o está fuera de rango, el programa **se detiene con un mensaje en español, código de salida 1, sin crear carpeta de salida y sin llamar a CJ**.
   - `max_pages_per_category`: 1 a ⌈6000/`page_size`⌉ (60 con `page_size` 100).
   - `max_points`: 10 a 50,000. `--max-points` puede sustituirlo; se valida y queda registrado como `cli`.
   - `page_size`: 1 a 100 (máximo de CJ).
   - `categories` (0 puntos) no exige los límites, pero valida los que estén presentes.
   - Añadido por mí, no pedido: **las claves desconocidas del config se rechazan** (evita que un error de ortografía se ignore en silencio). Esto cambió una prueba existente (`base_url` en el config ahora detiene el programa en lugar de ignorarse).
   - Añadido: el config se lee con `utf-8-sig` (Notepad de Windows puede añadir BOM) y los errores de archivo o JSON inválido dan mensaje claro.
4. `run_meta.json` guarda `config_effective`: todos los valores efectivos con su origen (`config_file`, `default`, `cli`), ruta y SHA-256 del config, sobrescrituras por CLI y versión de la herramienta (`v5-fase1-2`). También en `enrich_meta.json` y `dry_run_plan.json`.
5. `run_meta.json` registra `categories_selected`, `categories_processed` (con `status`: `complete`, `truncated_by_max_pages`, `partial_run_stopped`, `failed`) y `categories_not_attempted` (con `stopped_reason`), más `category_summary`. **Cambio de nombre:** la lista anterior `categories` pasó a `categories_processed`.
6. **Páginas por rondas** (`fetch_round_robin`): página 1 de todas las categorías, luego página 2, etc. Ninguna categoría puede consumir el presupuesto de las siguientes y lo no alcanzado queda registrado. Consecuencia buscada: si una ejecución se detiene, los productos descargados son la primera(s) página(s) de cada categoría, no las páginas completas de las primeras categorías.
   - **No cambiado a propósito:** un error en una categoría sigue deteniendo toda la extracción (se conserva lo descargado). Continuar con las demás queda como decisión pendiente.

## Fase 2: estimación y control de puntos

1. `--dry-run` calcula el **peor caso**: categorías × `max_pages_per_category` × 50 (sin reintentos) y lo guarda en `dry_run_plan.json`. Ya no dice "at least".
2. Si supera `max_points`: `WARNING - PLAN NOT SAFE`, cuánto se excede, y cuántas páginas tendría cada categoría o cuántas no se intentarían. Si cabe: "Within the local budget", con el margen en puntos e intentos extra, y la aclaración de que es una cota bajo el contador local, **no una garantía**. También informa el extremo teórico si todas las páginas agotaran sus reintentos. Un `run` real con un plan que excede el presupuesto lo advierte y lo registra en `run_meta.json`, pero **no se rechaza** (decisión mía; si prefieres que se rechace, es un cambio pequeño).
3. Limitaciones del contador local documentadas en el README y en `run_meta.json` (`points_counter_notes`). Se corrigió la frase del README "puede sobreestimar, no subestimar": **el reembolso de llamadas rechazadas es una suposición** porque CJ no documenta si las llamadas fallidas consumen puntos.
4. `pointsInfo` (según la documentación de CJ: nivel superior, junto a `code`, con `usedToday`, `remaining`, `total`; también en el 429):
   - Se conserva tal como llega (primera y última), con el número de respuestas que lo traían o no. Si CJ no lo envía, los campos quedan vacíos.
   - Se compara el cambio de `usedToday` con el del contador local en el mismo intervalo; si el de CJ es mayor, se marca (`server_change_exceeds_local_change`) sin atribuir causa.
   - Único uso operativo: si `remaining` es numérico y menor que el costo de la siguiente llamada, **no se envía** (`ServerPointsLow`) y se guarda lo obtenido.
   - No se asume que los errores HTTP no consumen puntos ni que `usedToday` incluya la llamada actual.
5. Pruebas nuevas para cada punto (abajo).

## Pruebas

- **Antes:** 29 pruebas, 29 aprobadas (ejecutadas por mí sobre el respaldo).
- **Ahora:** 69 pruebas, 69 aprobadas, con `python -W error::ResourceWarning -m unittest discover -s tests`.
- **40 nuevas.** Fase 1: límites faltantes/ inválidos/ en los bordes, sin archivo de config, `page_size`, CLI, claves desconocidas, JSON inválido, BOM, `categories` sin límites, el `config.json` real, configuración efectiva, categorías seleccionadas/procesadas/no intentadas, rondas, truncamiento por páginas, fallos a mitad. Fase 2: peor caso dentro y fuera del presupuesto, categorías nunca intentadas, caso CASA NOVA (33 × 2 → 3,300 de 3,500), advertencia en `run` real, notas del contador, errores HTTP 200 y 5xx contados, `pointsInfo` presente/ausente/mal ubicado/mal formado/en el 429, guardia de `remaining`, detección de consumo ajeno, reembolso y capturas.
- **5 existentes con expectativas actualizadas** porque el orden por rondas cambia qué páginas se descargan antes de un fallo: `test_run_api_error_midway_keeps_partial_results`, `test_run_keeps_pages_already_downloaded_when_a_later_page_fails`, `test_run_unexpected_exception_keeps_partial_results`, `test_run_ctrl_c_saves_what_it_has` (ahora parchea `fetch_page`) y `test_no_command_line_or_config_way_to_change_the_server`.
- `setUp` y `write_cfg` ahora incluyen los dos límites (son obligatorios) y el servidor simulado puede emitir `pointsInfo`.
- **Verificación de las pruebas:** introduje 6 defectos a propósito (límite por defecto silencioso, plan de 50 por categoría, orden secuencial, guardia de `remaining` desactivada, reembolso que no ajusta capturas, categorías no intentadas sin registrar); cada uno hizo fallar al menos una prueba.
- Además ejecuté `run --dry-run` con tu `config.json` real contra el servidor **simulado** reconstruido con tus 578 categorías reales: 33 categorías, peor caso 3,300 puntos, margen 200 (4 intentos extra), `WITHIN_LOCAL_BUDGET`. Con 60 páginas y 15,000 puntos el mismo plan da 99,000 y `NOT_SAFE`.

## Lo que NO está verificado

- Nada se probó contra la API real de CJ. Que `pointsInfo` llegue donde dice la documentación, si `usedToday` incluye la llamada en curso, el efecto de la reposición por minuto y si CJ cobra llamadas fallidas son puntos **por confirmar** con la primera respuesta real.
- Windows: las pruebas se ejecutaron en Linux (Python 3.13). No las he corrido en tu Windows.
