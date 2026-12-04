"""Reproduccion minima, SIN red, sin CJ, sin credenciales. Ejecutar desde la carpeta de la herramienta:
    py -3.15 -W error repro_windows_run_log.py   (copiar este archivo junto a cj_extract.py)
Hace lo que hace main() al empezar (setup_logging crea run.log en la carpeta de salida), escribe una linea de log
y luego intenta renombrar la carpeta, igual que el test. Windows: PermissionError WinError 5 si run.log sigue abierto.
OJO: llama a setup_logging() pero NO a release_logging(), asi que refleja lo que hacia main() en la ronda 7 y
fallara tambien en la ronda 8; en la ronda 8 es main() quien llama a release_logging() al terminar (lo comprueba la suite)."""
import os, sys, logging, tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cj_extract, cj_client
tmp = tempfile.mkdtemp()
run = os.path.join(tmp, "run_demo")
cj_extract.setup_logging(run, cj_client.Redactor())
logging.getLogger("cj").info("linea de prueba")
print("handlers del logger 'cj':", [(type(h).__name__, getattr(h, "baseFilename", "")) for h in logging.getLogger("cj").handlers])
cur = run
try:
    os.rename(cur, cur + "_a")
    cur += "_a"
    print("RENAME OK: la carpeta no estaba bloqueada (Linux/macOS: es lo esperado)")
except OSError as exc:
    print("RENAME FALLA:", type(exc).__name__, exc)
    print("-> run.log sigue abierto por el FileHandler del logger 'cj'")
for h in list(logging.getLogger("cj").handlers):
    h.close()
try:
    os.rename(cur, cur + "_b")
    print("Tras cerrar los handlers del logger: RENAME OK")
except OSError as exc:
    print("Tras cerrar los handlers: sigue fallando:", type(exc).__name__, exc)
