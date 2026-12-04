"""Hipotesis: cerrando los handlers del logger 'cj' tras main() desaparece el ultimo handle (solo en este proceso de diagnostico)."""
import os, sys, logging, unittest
TOOL = os.path.abspath(sys.argv[1])
sys.path.insert(0, os.path.join(TOOL, "tests")); sys.path.insert(0, TOOL)
import test_tool
def fds_in(folder):
    out=[]
    for fd in os.listdir("/proc/self/fd"):
        try: t=os.readlink("/proc/self/fd/"+fd)
        except OSError: continue
        if t.startswith(os.path.abspath(folder)+os.sep): out.append(os.path.basename(t))
    return out
test_tool.setUpModule()
class T(test_tool.ToolTests):
    def runTest(self):
        self.assertEqual(self.run_cli("run"), 0)
        out = self.latest("run")
        print("A) tras main(): handles abiertos dentro de", os.path.basename(out), "=", fds_in(self.tmp))
        print("   handlers del logger 'cj':", [(type(h).__name__, getattr(h,'baseFilename',None) and os.path.basename(h.baseFilename)) for h in logging.getLogger("cj").handlers])
        # lectura con los helpers: no deben dejar handles
        test_tool.read_json(os.path.join(out,"run_meta.json")); test_tool.read_csv(os.path.join(out,"products.csv"))
        print("B) tras read_json/read_csv: handles =", fds_in(self.tmp))
        for h in list(logging.getLogger("cj").handlers): h.close()
        print("C) tras cerrar los handlers del logger: handles =", fds_in(self.tmp))
        try:
            os.rename(out, out + "_ref"); print("   rename de la carpeta: OK")
        except OSError as e: print("   rename:", e)
        print("D) 2a ejecucion:", self.run_cli("run"), "-> handles =", fds_in(self.tmp))
T.setUpClass(); t = T(); t.setUp(); t.runTest(); T.tearDownClass()
test_tool.tearDownModule()
