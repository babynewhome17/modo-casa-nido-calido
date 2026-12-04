"""Mutation checks for round 8: break one fix at a time in a temporary copy and confirm the tests notice.
Each mutation is (name, file, [(old, new), ...]); every `old` must occur exactly once."""
import os, shutil, subprocess, sys, tempfile
sys.path.insert(0, os.path.join(os.path.dirname(__file__)))
from patchlib import Patch
SRC = os.path.abspath(sys.argv[1])
CHK = "        elif not (_is_number(info[key]) and 0 <= info[key] <= POINTS_INFO_MAX_VALUE):\n"
INV = "            self.points_info_invalid += 1\n"
CAP = "        return v if 0 <= v <= MAX_INVENTORY_COUNT else None\n"
TXT_LEN = "        if len(digits) > len(str(MAX_INVENTORY_COUNT)):\n            return None\n"
TXT_CAP = "        return n if n <= MAX_INVENTORY_COUNT else None\n"
MUTATIONS = [
    # ---- round 8: logging lifecycle (cj_extract.py)
    ("L-a main() never releases the handlers", "cj_extract.py", [("        release_logging(handlers)\n", "        pass\n")]),
    ("L-b handlers released only on the fall-through path (not on return or exception)", "cj_extract.py",
     [("    finally:\n        release_logging(handlers)\n", "    finally:\n        pass\n    release_logging(handlers)\n")]),
    ("L-c handlers closed but still attached to the logger", "cj_extract.py", [("        root.removeHandler(handler)\n", "")]),
    ("L-d handlers detached but never closed (run.log stays open)", "cj_extract.py", [("        handler.close()\n", "")]),
    ("L-e closes every handler of the logger, including foreign ones", "cj_extract.py",
     [("    for handler in handlers:\n        root.removeHandler(handler)", "    for handler in list(root.handlers):\n        root.removeHandler(handler)")]),
    ("L-f uses the global logging.shutdown()", "cj_extract.py", [("        handler.close()\n", "        handler.close()\n    logging.shutdown()\n")]),
    ("L-g setup_logging does not report the console handler (it stays attached)", "cj_extract.py",
     [("        installed.append(handler)\n", "        if isinstance(handler, logging.FileHandler):\n            installed.append(handler)\n")]),
    ("L-h release_logging not idempotent (list.remove of an already detached handler raises)", "cj_extract.py",
     [("        root.removeHandler(handler)\n", "        root.handlers.remove(handler)\n")]),
    # ---- earlier rounds must still be protected
    ("P-a no bound for integers (10**400 is a quantity)", "cj_extract.py", [(CAP, "        return v if v >= 0 else None\n")]),
    ("P-d text length not checked before int() (ValueError for 5000 digits)", "cj_extract.py", [(TXT_LEN, "")]),
    ("H8-a math.isfinite() on pointsInfo numbers", "cj_client.py",
     [("        elif not (_is_number(info[key]) and 0 <= info[key] <= POINTS_INFO_MAX_VALUE):\n",
       "        elif not (_is_number(info[key]) and math.isfinite(info[key]) and info[key] >= 0):\n")]),
    ("H9-a math.isfinite() on the freight price", "cj_extract.py",
     [("and 0 <= v <= MAX_FREIGHT_PRICE\n", "and math.isfinite(v) and v >= 0\n")]),
    ("H7-a min_interval: math.isfinite() on any number", "cj_client.py",
     [("    if isinstance(value, float) and value != value:                 # NaN\n", "    if not math.isfinite(value):\n")]),
    ("H6-b id_problem trims the value again", "cj_extract.py",
     [("    elif isinstance(value, str):\n        text = value\n", "    elif isinstance(value, str):\n        text = value.strip()\n")]),
    ("R4-1 --max-points can raise the configured budget", "cj_extract.py",
     [("        elif cli_max_points > limit:\n", "        elif False:\n")]),
]
if __name__ == "__main__":
    if len(sys.argv) > 2 and sys.argv[2] == "--check":
        from patchlib import load
        bad = 0
        for name, target, pairs in MUTATIONS:
            text = load(os.path.join(SRC, target))[0]
            for old, _ in pairs:
                if text.count(old) != 1:
                    bad += 1; print("MATCH", text.count(old), name)
        print("mutations:", len(MUTATIONS), "bad matches:", bad); sys.exit(0)
    if len(sys.argv) > 2:
        MUTATIONS = [m for m in MUTATIONS if m[0].startswith(tuple(sys.argv[2:]))]
    missed = 0
    for name, target, pairs in MUTATIONS:
        d = tempfile.mkdtemp(); work = os.path.join(d, "t")
        shutil.copytree(SRC, work, ignore=shutil.ignore_patterns("__pycache__", "output"))
        p = Patch(os.path.join(work, target))
        for old, new in pairs:
            p.sub(old, new)
        p.done()
        r = subprocess.run([sys.executable, "-B", "-W", "error", "-m", "unittest", "discover", "-s", "tests"], cwd=work,
                           capture_output=True, text=True, env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1"))
        fails = list(dict.fromkeys(l.split(" (")[0] for l in r.stderr.splitlines() if l.startswith(("FAIL:", "ERROR:"))))
        summary = [l for l in r.stderr.splitlines() if l.startswith(("Ran ", "FAILED", "OK"))]
        hit = bool(r.returncode)
        missed += not hit
        print(f"{name}\n   detected: {'YES' if hit else 'NO  <-- NOT DETECTED'}  ({' / '.join(summary)})", flush=True)
        for f in fails[:5]:
            print("     ", f)
        if len(fails) > 5:
            print(f"      (+{len(fails) - 5} more)")
        shutil.rmtree(d)
    print(f"\nmutations: {len(MUTATIONS)}; not detected: {missed}")
