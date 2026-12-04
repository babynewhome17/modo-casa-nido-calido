"""Mutation checks for round 7: break one fix at a time in a temporary copy and confirm the tests notice.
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
    # ---- parse_count (cj_extract.py)
    ("P-a no bound for integers (10**400 is a quantity)", "cj_extract.py", [(CAP, "        return v if v >= 0 else None\n")]),
    ("P-b integers compared after float() (OverflowError for 10**400)", "cj_extract.py",
     [(CAP, "        return v if 0 <= float(v) <= MAX_INVENTORY_COUNT else None\n")]),
    ("P-c bound raised to 10**500 (400-digit quantities accepted)", "cj_extract.py",
     [("MAX_INVENTORY_COUNT = 10 ** 9 ", "MAX_INVENTORY_COUNT = 10 ** 500 ")]),
    ("P-d text length not checked before int() (ValueError for 5000 digits)", "cj_extract.py", [(TXT_LEN, "")]),
    ("P-e text value not compared with the bound (10-digit text above 10**9 accepted)", "cj_extract.py",
     [(TXT_CAP, "        return n\n")]),
    ("P-f an out-of-range integer becomes 0 instead of unknown", "cj_extract.py",
     [(CAP, "        return v if 0 <= v <= MAX_INVENTORY_COUNT else 0\n")]),
    ("P-g leading zeros are not removed before measuring the text", "cj_extract.py",
     [('digits = v.split(".")[0].lstrip("0")', 'digits = v.split(".")[0]')]),
    ("P-h a real zero text is read as unknown", "cj_extract.py",
     [("        n = int(digits) if digits else 0\n", "        n = int(digits) if digits else None\n        if n is None:\n            return None\n")]),
    ("P-i booleans accepted as counts", "cj_extract.py",
     [("    if isinstance(v, bool) or v is None:\n        return None\n    if isinstance(v, str):\n        v = v.strip()\n        if not _COUNT_TEXT",
       "    if v is None:\n        return None\n    if isinstance(v, str):\n        v = v.strip()\n        if not _COUNT_TEXT")]),
    ("P-j float above the bound accepted (float branch bound and final bound removed)", "cj_extract.py",
     [("            if v > MAX_INVENTORY_COUNT:\n                return None\n", ""), (CAP, "        return v if v >= 0 else None\n")]),
    ("P-k an unreadable US field no longer makes the variant inventory unreadable (listing)", "cj_extract.py",
     [("                       if v is None]\n", "                       if False]\n")]),
    ("P-l an unreadable cjInventoryNum is not counted as unreadable (enrich)", "cj_extract.py",
     [("                        if cj_real is None:\n                            unreadable += 1\n", "                        if cj_real is None:\n                            pass\n")]),
    # ---- earlier rounds must still be protected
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
