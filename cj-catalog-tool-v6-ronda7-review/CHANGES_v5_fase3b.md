# CAMBIOS v5 — Fase 3b (aislamiento de errores por categoría y auditoría del protector de red)

Base de comparación: el estado v5 de la fase 3 (`CHANGES_v5_fase3.md`). Trabajo solo en la copia v5; el respaldo v4 no se tocó.
**La herramienta sigue SIN estar validada contra CJ.** No hubo llamadas reales a CJ ni consumo de puntos.

## 1. Aislamiento de errores por categoría

### Arquitectura encontrada
`fetch_round_robin` re-lanzaba cualquier excepción y `cmd_run` detenía toda la extracción. El cliente lanzaba un `CJError` genérico para todo (credenciales, red, 429, un 4xx de una sola categoría, un código de API), así que el extractor no podía distinguir un error de una categoría de uno de la sesión.

### Cambios
- `cj_client.py`: dos tipos nuevos.
  - `CJGlobalError`: afecta a toda la sesión/conexión (401/403, red tras reintentos, 429 persistente, 5xx persistente, redirección, endpoint fuera de la lista, no autenticado y códigos de API 1600001, 1600200, 1600201, 16900500).
  - `CJRequestRejected` (con `status` y `code`): CJ rechazó *esa* solicitud (HTTP 4xx distinto de 401/403/429, o un código de API que no es de sesión). **[Corregido en la fase 3c y en v6: el ejemplo `1601000` que figuraba aquí era un error mío; según la tabla oficial de CJ es "User not found" (cuenta/clave/autorización) y se trata como error global, no aislable. Solo `1600300`, `1602000`–`1602003` son específicos de solicitud; todo código no clasificado detiene la ejecución. Ver `CHANGES_v5_fase3c.md` y el README.]**
  - `PointsExhausted`, `BudgetReached` y `ServerPointsLow` no cambian. Los mensajes de error tampoco.
- `cj_extract.py`:
  - `is_isolatable()`: **lista cerrada**: solo `CJRequestRejected` y `UnexpectedResponse` pueden terminar una categoría sin detener la ejecución. Todo lo demás (globales, presupuesto, puntos, Ctrl+C y cualquier error inesperado del propio programa) la detiene.
  - Categoría aislada: se conserva lo ya descargado, se registra el error (`failure`, `failure_scope: category_only`), **no se reintenta** y no se vuelve a pedir en rondas posteriores (estados `failed` / `invalid_response`; `pagination_unverified` ya se comportaba así).
  - **Freno de seguridad** `ISOLATED_FAILURE_LIMIT = 3`: si 3 categorías terminan con error propio y aún quedan peticiones por hacer, se detiene todo (`TooManyIsolatedFailures`). Si el tercer error es la última petición pendiente, no se marca la ejecución como detenida.
  - `run_meta.json`: `failed_categories`, `exit_code_reasons` y `failure_scope` por categoría. `incomplete` ahora significa solo "la ejecución se detuvo antes de terminar".
  - **Código de salida 3** se mantiene siempre que haya `pagination_unverified`, `invalid_response`, `failed` o ejecución detenida, aunque las demás categorías se hayan procesado bien.
  - `TOOL_VERSION = "v5-fase3b"`.

### Pruebas (con simulador ampliado: código de API configurable, HTTP por categoría, página desde la que aplica una anomalía)
- Cada tipo de respuesta malformada aislada: las demás categorías completas, 5 peticiones exactas, 235 productos.
- Respuesta inválida en la página 2: se conserva la página 1 de esa categoría.
- `pagination_unverified` aislada; rechazo de API de una categoría; HTTP 400 y 404 de una categoría.
- Detienen todo (siete casos, con `not_attempted` y sin peticiones posteriores): códigos 1600001, 1600200, 1600201, 16900500, HTTP 401, HTTP 403 y "Insufficient API points". También el presupuesto local.
- Freno de seguridad: dispara con límite 2; con el límite exacto y nada pendiente no marca la ejecución como detenida.
- Clasificación unitaria de 9 tipos de excepción (incluidos `RuntimeError` y `KeyboardInterrupt`, que nunca se aíslan) y de cada error del cliente.
- Cuenta de puntos: cada intento de una categoría fallida sigue contado (250 con 5 peticiones), sin reembolsos.

## 2. Auditoría del protector de red

### Problemas encontrados
1. Dependía de quitar variables de entorno: en Windows `urllib` también lee el **registro**, así que esa capa por sí sola no basta.
2. Permitía **cualquier puerto de loopback**: un proxy local habría pasado el protector y reenviado el tráfico.
3. El cliente en modo prueba **sí usaba proxies del sistema**.
4. No cubría `sendto`, `gethostbyname(_ex)`, IPv6, ni sockets UNIX; y no había un registro de qué se bloqueó.
5. Una prueba intencional de bloqueo usaba el mismo registro que las pruebas normales, así que no distinguía un bloqueo esperado de uno accidental.

### Correcciones
- Cliente (`cj_client.py`): en modo prueba se construye con `ProxyHandler({})` (nunca usa proxies). El modo real no cambia: usa el proxy del sistema si existe, como cualquier programa con `urllib`.
- Pruebas (`tests/test_tool.py`), capas independientes: (1) proxies neutralizados (variables y `getproxies*`); (2) `http.client` solo conecta a loopback **en el puerto de un servidor de prueba**; (3) sockets/DNS con la misma regla, incluidos IPv6, IP literal, UDP y UNIX. Todo bloqueo se registra y la suite falla al final si hubo uno que ninguna prueba esperaba (`expect_blocked`).
- Nueva clase `NetworkGuardTests` (13 pruebas) con un "proxy trampa" local: proxy del sistema (simulado por entorno y por `getproxies`), proxy en un `opener` explícito o instalado, túnel CONNECT, IP directa, DNS, la URL oficial con credenciales falsas (también por la CLI), cada capa sin la otra (con cables trampa), el servidor local sigue funcionando, validación de URL del cliente y una comprobación por AST de que ningún `CJClient` de la suite usa la URL oficial salvo en pruebas de bloqueo.

## Resultados verificados
- Suite completa: **122 pruebas, OK** (3 ejecuciones consecutivas, con `-W error::ResourceWarning`). Antes: 97. 25 nuevas; 1 renombrada y reescrita (`test_malformed_answers_are_isolated_as_invalid_response`); 3 con expectativa reescrita por el cambio de comportamiento deseado (`test_run_api_error_midway…`, `test_run_keeps_pages_already_downloaded…`, `test_failure_marks_untouched_categories…`) y `test_run_unexpected_exception…` reescrita para provocar un error del propio programa; la prueba de redirección ganó una aserción.
- `py_compile` de todos los `.py`: sin errores.
- Control por mutación: 13 de 13 cambios deliberados detectados (7 de aislamiento y 6 del protector: proxy del sistema en el cliente de prueba, capa `http.client`, puerto de loopback, descubrimiento de proxies, capa de sockets, capa DNS). Una 14.ª "mutación" que escribí para manipular el registro de bloqueos sobrevivió: es un cambio sin efecto observable en las pruebas y no cuenta como comprobación.
- **Evidencia independiente de red**: la suite completa se ejecutó bajo `strace` (llamadas `connect`/`sendto`/`sendmsg`): de 614 `connect`, 612 son a `127.0.0.1` y 2 al socket local UNIX del servicio de nombres del sistema (`/var/run/nscd/socket`); ninguna conexión a otra IP ni al puerto 53.

## Qué garantiza realmente el protector y qué no
Garantiza, **durante las pruebas y para código Python que use `socket`/`http.client`/`urllib`**, que lo único alcanzable son los servidores simulados de `127.0.0.1` registrados por la propia suite; cualquier otro destino se rechaza antes de enviar nada (DNS incluido) y queda registrado.
No garantiza: tráfico por `_socket` directo, `ctypes`, subprocesos externos (p. ej. `curl`) ni conexiones abiertas antes de activarlo; no sustituye a un cortafuegos o aislamiento de red del sistema. El registro de Windows no se probó en Linux (se simula con `getproxies`). No protege la herramienta en uso real.

## Pendientes / riesgos
- El valor 3 del freno de seguridad es una decisión tuya (constante, no configuración).
- `enrich` no tiene aislamiento por producto: se detiene ante cualquier error (guardando lo hecho).
- Un error de CJ de una categoría clasificado como aislable podría ocultar un problema sistémico hasta llegar al freno (como mucho 3 páginas desperdiciadas, ya contadas en el contador local).
- Sigue sin verificarse nada contra CJ real; tampoco se ha probado en Windows.
- Aviso de la fase 3 que sigue vigente: es posible que ejecuciones anteriores a la corrección del protector (hasta el mensaje anterior) hayan enviado, a través del proxy del entorno, un intento de autenticación con clave falsa hacia CJ; no puedo verificarlo.
