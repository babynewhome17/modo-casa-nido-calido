# CAMBIOS v5 — Fase 3 (paginación, contador de puntos y textos)

Base de comparación: el estado v5 de las fases 1 y 2 (`CHANGES_v5_fase1_2.md`). El respaldo v4 original no se tocó.
**Esta herramienta NO está validada contra CJ**: no se hizo ninguna llamada real, no se consumieron puntos, no se tocó Shopify y no se marcó ningún producto como aprobado.

## Decisiones aprobadas que se implementaron

1. **Sin reembolsos de puntos.** Todo intento enviado queda contado a su costo documentado (HTTP 429, 401/403, otros 4xx, redirección, 5xx, error de red y HTTP 200 con `result: false`). Se separa *solicitudes intentadas* de *puntos cobrados*; ninguna de las dos cifras es lo que CJ cobró.
2. **`pointsInfo`:** ausente → `local_only_no_pointsinfo`; inválido → se ignora, advertencia y saldo del servidor desconocido (`local_only_pointsinfo_invalid`); nunca se reutiliza un `remaining` anterior; el límite local sigue siempre activo.
3. **Código de salida 3** cuando hay paginación sin verificar o respuestas inválidas; estado de cada categoría en `run_meta.json`.
4. `usedToday` **no** es un segundo techo de presupuesto (solo se compara).
5. Parar la paginación si una página repite todos los productos ya recibidos, comparando identificadores estables y registrando el motivo.
6. `totalPages` estricto: sin conversión de cadenas/decimales/booleanos; si no se puede verificar → `pagination_unverified`.

## Archivos modificados

### `cj_client.py`
- Eliminado `_refund` y todas sus llamadas.
- `_note(outcome, cost)` en cada rama → `points.requests.by_outcome` y `points.points_local_estimate.by_outcome` (`success`, `http_429`, `http_auth_rejected`, `http_4xx_rejected`, `server_error`, `api_error_http200`, `network_error`, `redirect_blocked`).
- `check_points_info()`: exige `usedToday`, `remaining` y `total` numéricos finitos ≥ 0 (sin bool/NaN/texto), `remaining ≤ total` y `usedToday ≤ total`. Cada respuesta se clasifica como válida, ausente o inválida; se guardan hasta 5 muestras inválidas tal como llegaron y se avisa en el registro (las 3 primeras).
- `server_remaining` se pone a `None` antes de **cada** intento y solo lo fija la respuesta válida a ese intento (no queda un valor viejo tras un error de red o una respuesta sin `pointsInfo`).
- `points_summary()` rehecho: `requests`, `points_local_estimate` (con la palabra ESTIMATE), `budget_verification`, conteos de respuestas, `points_info_first/last` (solo válidas), `difference_server_minus_local`, `discrepancy_direction` (`server_greater` / `local_greater` / `equal`), `server_change_exceeds_local_change` y `notes` (qué confirma CJ y qué es estimación). Se eliminó la clave `note` (singular) anterior.

### `cj_extract.py`
- `fetch_page` reescrita: `parse_list_response` valida la estructura (si no, `UnexpectedResponse` → categoría `invalid_response`, la ejecución se detiene). Antes `data.get("totalPages") or 0` trataba un campo ausente como 0 y marcaba la categoría como completa.
- Tabla de decisión: `totalPages` entero ≥ 1 → `confirmed_complete` / `truncated_confirmed` / sigue; con productos y `totalPages` ausente o inválido → `unverified`; página 1 vacía → `empty_confirmed` solo si `totalRecords` o `totalPages` vale exactamente 0 y ninguno es positivo; página vacía posterior → `unverified`; página con todos los ids ya vistos → `unverified` ("repeated"), sin guardar de nuevo; `_stable_ids` devuelve `None` si algún producto carece de id estable (entonces no se compara).
- Estados nuevos en `category_record`: `pagination_unverified`, `empty_confirmed`, `invalid_response`; campos nuevos `pagination`, `pagination_reason`, `pages_requested`, `pages_fetched`, `total_pages_raw`, `total_records_raw`.
- `fetch_round_robin` solo vuelve a pedir categorías en estado `in_progress`.
- `run_meta.json`: `pagination_verified`, `pagination_unverified_categories`, `invalid_response_categories`; `cmd_run` devuelve "requiere atención" (→ código 3) si `incomplete` o la paginación no está verificada. Aviso adicional si `totalRecords` y `totalPages` son incoherentes (no cambia el estado).
- `report_points`: registro final `LOCAL ESTIMATE only` / último `pointsInfo`; advertencia `CJ's meter moved more…` cuando `server_greater`; también en `enrich_meta.json` (que ahora tiene `warnings`).
- Textos del plan: estado `WORST_CASE_FITS_LOCAL_COUNTER` (antes `WITHIN_LOCAL_BUDGET`), `worst_case_is_absolute_maximum: false`, `unquantified_risks`, claves `headroom_points_in_local_counter` / `headroom_attempts_in_local_counter`; se eliminó la cifra `worst_case_if_every_page_retried`; el registro dice `NOT QUANTIFIED` y `NOT the absolute maximum`.
- `POINTS_COUNTER_NOTES` reescritas (ESTIMATE, NEVER refunded, not quantified, starts at 0). `TOOL_VERSION = "v5-fase3"`.

### `tests/test_tool.py` (69 → 97 pruebas)
- Protector de red: bloquea todo lo que no sea loopback, registra los intentos y falla al final si hubo algún destino distinto del host de CJ. **Quita las variables de proxy** mientras corre (ver "Hallazgo" abajo).
- Simulador ampliado con 9 formas de `totalPages`, respuestas vacías, estructuras malformadas, página repetida y `pointsInfo` ausente/inválido/en 429.
- 30 pruebas nuevas, 2 eliminadas (`test_definite_rejections_are_not_counted` → renombrada a `test_rejected_attempts_are_counted_never_refunded`; `test_refund_adjusts_the_pointsinfo_snapshots_it_belongs_to` ya no tiene sentido).
- Pruebas antiguas cuya expectativa cambió a propósito: `test_run_unexpected_exception_keeps_partial_results` (ahora `UnexpectedResponse` en lugar de `AttributeError`) y las de `note` → `notes`.

### `README.md`
Secciones nuevas/actualizadas: plan (peor caso sin reintentos, no máximo absoluto), "Paginación y códigos de salida", `run_meta.json`, "Limitaciones del contador de puntos", `pointsInfo`, "Qué NO está verificado" y pruebas.

## Resultados verificados
- `python -W error::ResourceWarning -m unittest discover -s tests` → **Ran 97 tests … OK**.
- `py_compile` de todos los `.py` → sin errores.
- Control por mutación (8 cambios deliberados al código): 7 detectados por las pruebas; el octavo era equivalente. Una mutación (aceptar "vacío confirmado" con un contador positivo) sobrevivía y por eso se añadió la prueba `empty_conflicting_counters`; con ella se detecta.
- Ninguna llamada real a CJ: el cliente de las pruebas apunta a un servidor local y el protector de red lo comprueba (ver el hallazgo).

## Hallazgo sobre mis propias pruebas (corregido)
Este entorno tiene un proxy HTTPS en `127.0.0.1`. La prueba nueva `test_the_network_guard_blocks_the_real_cj_host` crea un cliente con la URL oficial; mientras el protector no quitaba las variables de proxy, ese intento se veía como "loopback" y **pudo salir por el proxy hacia CJ** con la clave falsa de las pruebas (`authenticate`, 0 puntos documentados, ninguna clave real). Esa prueba se ejecutó al menos 5 veces (suite completa y ejecuciones sueltas) antes de la corrección. No puedo comprobar si el proxy llegó a reenviarlo. Ya corregido (las pruebas quitan los proxies y ahora el intento se bloquea y se registra). El resto de las pruebas siempre usó `127.0.0.1`.

## Riesgos y pendientes sin resolver
- El tipo real de `totalPages` no se ha visto: el criterio estricto puede marcar `pagination_unverified` respuestas legítimas (falla de forma segura, código 3). Si el formato cambiara en todas las categorías se gastaría 1 página por categoría antes de verlo (33 × 50 = 1,650 puntos en la configuración actual).
- No se sabe si CJ cobra las llamadas fallidas, si `usedToday` incluye la llamada actual, ni cómo interactúa `remaining` con la reposición por minuto; tampoco si `pointsInfo` aparece donde lo documenta. Solo un piloto real lo aclara.
- El contador local sigue siendo una estimación; reintentos, errores y cargos adicionales no están cuantificados.
- La relación `stockId` ↔ `storageId` sigue sin suponerse ni implementarse.
- Pruebas ejecutadas en Linux / Python 3.13, no en Windows.
- Un error en una categoría sigue deteniendo toda la ejecución (se conserva lo descargado); continuar con las demás queda como decisión pendiente.
