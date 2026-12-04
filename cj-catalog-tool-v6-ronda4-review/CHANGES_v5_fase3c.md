# CAMBIOS v5 — Fase 3c (política de clasificación de códigos de API)

Base: estado de la fase 3b. Solo se cambió la clasificación de errores de API; ningún otro comportamiento. Sin llamadas reales a CJ, sin puntos consumidos, sin Shopify. La herramienta sigue **sin estar validada contra CJ**.

## Qué evidencia hay sobre `1601000`
La tabla oficial de CJ ("Appendix 1: Global Error Codes", consultada hoy; es la documentación pública, no una llamada a la API) dice: **`1601000` = "User not found"** (revisar correo, clave de API o autorización de la tienda). Es un problema de cuenta, no de una categoría. El "Param error" documentado es **`1600300`**. En la fase 3b mi simulador usaba `1601000` como "Param error": fue un error mío y esa clasificación no tenía fundamento. Corregido.

## Política implementada (`cj_client.py`)
- `REQUEST_SPECIFIC_API_CODES` → `CJRequestRejected`: `1600300` (Param error), `1602000`, `1602001`, `1602002`, `1602003` (variante/producto no encontrado o retirado).
- `DOCUMENTED_SESSION_API_CODES` → `CJGlobalError`: `1600000`, `1600001`–`1600014`, `1600030`, `1600031`, `1600100`, `1600101`, `1600200`, `1600201`, `1600301`, `1601000`, `16900202`–`16900205`, `16900403`, `16900500`.
- **Cualquier otro código** (no está en la tabla, es de un endpoint que no se usa, o es `None`/texto/decimal/booleano/lista) → `CJGlobalError` con la nota "code not classified": detiene todo.
- `classify_api_code()` devuelve `request` / `global` / `unknown` sin convertir tipos.
- **Consecuencia que debes conocer:** el mismo criterio se aplica a HTTP 4xx. Un 400/404 **sin** código documentado de solicitud ya no se aísla (no hay documentación que lo respalde); con un código documentado de la primera lista sí. Esto cambia el comportamiento de 3b para ese caso; lo hice por coherencia con "nunca se aíslan por defecto".
- Se mantiene `ISOLATED_FAILURE_LIMIT = 3`, `UnexpectedResponse` (estructura inválida) aislable como antes y todo lo demás sin cambios.

## Alcance de la clasificación (decisión tuya)
La tabla de CJ no marca qué códigos son "de una solicitud"; la agrupación de arriba es mi lectura de cada mensaje y es mínima a propósito (5 códigos). En la ejecución `run` solo se piden páginas de Product List V2, así que en la práctica **solo `1600300` podría aislar una categoría**; `1602xxx` son de endpoints de producto/variante. Si prefieres máxima cautela, vaciar `REQUEST_SPECIFIC_API_CODES` hace que todo código detenga la ejecución (la prueba de igualdad exigiría actualizarse a propósito).

## Pruebas (122 → 129)
- Tabla de clasificación (documentados, de sesión, 23 desconocidos incl. `None`, `True`, `1600300.0`, `"1600300x"`), igualdad exacta del conjunto, y recorrido de ~24,000 códigos: solo los 5 documentados se aíslan.
- Cliente: 9 códigos desconocidos/de sesión (incl. `1601000`, `None`, `"ABC"`, `0`) → `CJGlobalError`, nunca `CJRequestRejected`, contado y sin reembolso.
- Ejecución completa: códigos desconocidos o de sesión detienen todo (`not_attempted`, 2 peticiones); `1600300` y `1602001` aíslan solo esa categoría.
- HTTP 4xx: aislado solo con código documentado (5 casos).
- El límite de 3 también se aplica a `CJRequestRejected` (4.ª categoría no se pide).
- Pruebas existentes modificadas porque el comportamiento cambió a propósito: `test_http_400_or_404…` (ahora `test_http_4xx_is_isolated_only_with_a_documented_request_code`) y `test_client_error_types`; el simulador usa ahora `1600300` como "Param error".
- Control por mutación: 5 de 5 detectadas (código desconocido aislado por defecto, `1601000` como específico, cualquier 4xx aislado, desconocido→solicitud en `_api_error`, sin límite de tres).

## Resultados
Suite completa: **129 pruebas OK** (con `-W error::ResourceWarning`); `py_compile` sin errores; el protector de red de la fase 3b sigue activo y la suite termina sin bloqueos inesperados.
