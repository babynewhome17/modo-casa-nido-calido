"""Diagnostico (NO modifica la herramienta ni las pruebas). Emula en Linux la regla de Windows:
renombrar una carpeta falla (WinError 5) mientras exista un handle abierto a un archivo dentro de ella.
Reemplaza os.rename SOLO dentro de este proceso de diagnostico y registra que descriptores abiertos
apuntan dentro de la carpeta."""
import os, sys, unittest, errno
TOOL = os.path.abspath(sys.argv[1])          # carpeta de la herramienta (la que contiene cj_extract.py)
sys.path.insert(0, os.path.join(TOOL, "tests"))
sys.path.insert(0, TOOL)
real_rename = os.rename
log = []
def open_inside(folder):
    found = []
    for fd in os.listdir("/proc/self/fd"):
        try: t = os.readlink("/proc/self/fd/" + fd)
        except OSError: continue
        if t.startswith(os.path.abspath(folder) + os.sep) or t == os.path.abspath(folder):
            found.append((fd, t))
    return found
def win_like_rename(src, dst):
    held = open_inside(src)
    log.append((src, held))
    if held:
        raise PermissionError(13, "Windows emulado: carpeta con handles abiertos: %r" % (held,), src)
    return real_rename(src, dst)
os.rename = win_like_rename
import test_tool
suite = unittest.TestSuite()
suite.addTest(test_tool.ToolTests("test_r6_h8_a_whole_run_with_a_huge_points_info_behaves_as_without_it"))
setUpMod = getattr(test_tool, "setUpModule", None); tearMod = getattr(test_tool, "tearDownModule", None)
if setUpMod: setUpMod()
res = unittest.TextTestRunner(verbosity=1, stream=sys.stdout).run(suite)
if tearMod: tearMod()
print("\nRENAMES INTENTADOS:", len(log))
for src, held in log: print(" ", os.path.basename(src), "-> handles abiertos dentro:", [os.path.basename(t) for _, t in held])
print("resultado: errores=%d fallos=%d" % (len(res.errors), len(res.failures)))
