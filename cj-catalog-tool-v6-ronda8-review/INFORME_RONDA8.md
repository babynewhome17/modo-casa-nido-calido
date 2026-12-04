# Informe de la ronda 8 — v6 (`v6-paqueteA-ronda8`)

Corrección de **un solo problema**, autorizada por el propietario: `main()` dejaba abierto `run.log` y en Windows eso impedía renombrar la carpeta `run_...` (`PermissionError: [WinError 5]` en `test_r6_h8_...`, 1 error en 272 pruebas con Python 3.15.2, informado por el propietario). Detalle técnico en `CHANGES_v6_ronda8.md`. **No se declara la herramienta lista para piloto, no se recomiendan llamadas a CJ y esta versión no se ha ejecutado en Windows.**

## Resumen
- **Reproducción (antes del parche):** emulando en Linux la regla de Windows (rename de una carpeta con un archivo abierto dentro falla), el mismo test falla en la misma línea y el único handle abierto es `run.log` (`diagnostico_antes.txt`). No pude reproducirlo en Windows real desde esta sesión; incluyo `repro_windows_run_log.py` para que se compruebe allí.
- **Causa:** `setup_logging()` añadía un `FileHandler` al logger `cj` y solo se cerraba en la siguiente llamada a `setup_logging()`.
- **Corrección:** `setup_logging()` devuelve sus handlers; `release_logging()` retira y cierra solo esos; `main()` la llama en un `finally`. Sin cambios en códigos de retorno, excepciones, resultados, contadores ni límites; el test `test_r6_h8_...` no se tocó.
- **Pruebas:** **280 pruebas, OK, con `-W error`** (272 + 8 nuevas) en Linux / Python 3.13.18, tanto en el árbol como desde el ZIP extraído. Sobre la ronda 7 sin parche, 6 de las 8 nuevas fallan y 1 da error; 1 pasa por diseño.
- **Mutaciones:** 15 (8 de esta ronda, 7 de rondas anteriores): **15 detectadas, 0 sin detectar** (`resultado_mutaciones_ronda8.txt`).
- **Handles HTTP:** escáner de `HTTPError`: 280 pruebas, 36 instancias, **0 sin cerrar** (`resultado_escaner_httperror.txt`).
- **Red:** bajo `strace -f` las 280 pruebas pasan; solo hubo conexiones a 127.0.0.1 (más 2 consultas AF_UNIX del sistema a `/var/run/nscd/socket`) (`evidencia_red.txt`).

## Archivos de evidencia (carpeta `entrega/`)
`diagnostico_antes.txt`, `diagnostico_despues.txt`, `diag_emular_windows_test_h8.py`, `diag_handles_tras_main.py`, `repro_windows_run_log.py`, `pruebas_nuevas_contra_ronda7_sin_parche.txt`, `resultado_suite_ronda8.txt`, `resultado_mutaciones_ronda8.txt`, `mutations_r8.py`, `resultado_escaner_httperror.txt`, `leakscan.py`, `evidencia_red.txt`, `strace_suite_r8_out.txt`, `verificacion_zip.txt`, `invariantes_v4_a_ronda7.txt`, `diff_ronda8_solo_cambios.diff`, `SHA256_contenido_del_zip.txt`, `SHA256_entrega_ronda8.txt`, `python_version.txt`.

## Lo que sigue dependiendo de otras comprobaciones
- **Windows / Python 3.15.2:** la emulación demuestra el origen y que ya no quedan handles, no el comportamiento real de Windows. La aprobación de esta corrección depende de repetir la suite allí (`py -3.15 -W error -m unittest discover -s tests -v`). Otras causas de bloqueo propias de Windows (antivirus, indexador) no se pueden descartar desde Linux.
- **CJ:** nada de esta ronda depende de respuestas de CJ; todo lo pendiente de la ronda 7 sigue igual (cotas de cordura, formatos reales, significado de campos, Excel).
- **Revisión independiente** del código y del diff, pendiente.

## Hallazgos adicionales (NO corregidos; esperan autorización)
Caracteres invisibles literales en bloques de pruebas de las rondas 4 y 5; `_valid_vid` muerto; tres funciones casi duplicadas de mensajes seguros; `make_out_dir` usa hora a segundos (dos ejecuciones en el mismo segundo comparten carpeta); `setup_logging()` sigue cerrando todos los handlers previos del logger `cj` al empezar.
