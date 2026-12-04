import sys, unittest, urllib.error, traceback
sys.dont_write_bytecode = True
sys.path[:0] = ["tests", "."]
records, current = [], [None]
orig_init = urllib.error.HTTPError.__init__
def init(self, *a, **k):
    orig_init(self, *a, **k)
    records.append((self, current[0], "".join(traceback.format_stack(limit=8)[:-1])))
urllib.error.HTTPError.__init__ = init
orig_run = unittest.TestCase.run
def run(self, result=None):
    current[0] = self.id().split(".")[-1]
    return orig_run(self, result)
unittest.TestCase.run = run
suite = unittest.defaultTestLoader.discover("tests")
res = unittest.TextTestRunner(stream=open("/dev/null", "w")).run(suite)
print("tests", res.testsRun, "ok", res.wasSuccessful(), "HTTPError instances", len(records))
leaks = [(e, t, s) for e, t, s in records if not e.closed]
print("NOT CLOSED:", len(leaks))
from collections import Counter
for t, n in Counter(t for _, t, _ in leaks).items(): print(n, t)
if leaks: print(leaks[0][2])
