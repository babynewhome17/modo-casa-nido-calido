"""Mutation checks for round 6: break one fix at a time in a temporary copy and confirm the tests notice.
Each mutation is (name, file, [(old, new), ...]); every `old` must occur exactly once."""
import os, shutil, subprocess, sys, tempfile
sys.path.insert(0, os.path.join(os.path.dirname(__file__)))
from patchlib import Patch
SRC = os.path.abspath(sys.argv[1])
CHK = "        elif not (_is_number(info[key]) and 0 <= info[key] <= POINTS_INFO_MAX_VALUE):\n"
INV = "            self.points_info_invalid += 1\n"
MUTATIONS = [
    # ---- H-8 (cj_client.py, pointsInfo)
    ("H8-a original bug: math.isfinite() on the pointsInfo numbers (OverflowError for huge ints)", "cj_client.py",
     [(CHK, "        elif not (_is_number(info[key]) and math.isfinite(info[key]) and info[key] >= 0):\n")]),
    ("H8-b no upper bound on pointsInfo numbers (huge ints and +inf accepted as a balance)", "cj_client.py",
     [(CHK, "        elif not (_is_number(info[key]) and info[key] >= 0):\n")]),
    ("H8-c bound raised to 10**500 (10**400 accepted as a balance)", "cj_client.py",
     [("POINTS_INFO_MAX_VALUE = 10 ** 12 ", "POINTS_INFO_MAX_VALUE = 10 ** 500 ")]),
    ("H8-d booleans accepted as numbers in pointsInfo", "cj_client.py",
     [("    return isinstance(v, (int, float)) and not isinstance(v, bool)\n", "    return isinstance(v, (int, float))\n")]),
    ("H8-e an invalid pointsInfo is read as a balance of 0 (instead of unknown)", "cj_client.py",
     [(INV, INV + "            self.server_remaining = 0\n")]),
    ("H8-f an invalid pointsInfo interrupts the classification of the response (raises)", "cj_client.py",
     [("            return\n        self.points_info_valid += 1\n",
       "            raise CJError('bad pointsInfo')\n        self.points_info_valid += 1\n")]),
    ("H8-g the invalid-pointsInfo message echoes the value with repr() (huge integer in the message)", "cj_client.py",
     [('f"{_value_text(info[key])}")', 'f"{info[key]!r}")')]),
    ("H8-h an invalid pointsInfo is counted as missing (counters change)", "cj_client.py",
     [(INV, "            self.points_info_missing += 1\n")]),
    # ---- H-9 (cj_extract.py, _valid_price)
    ("H9-a original bug: math.isfinite() on the price (OverflowError for huge ints)", "cj_extract.py",
     [("and 0 <= v <= MAX_FREIGHT_PRICE\n", "and math.isfinite(v) and v >= 0\n")]),
    ("H9-b no upper bound on the price (huge ints, 1e308 and +inf are a quote)", "cj_extract.py",
     [("and 0 <= v <= MAX_FREIGHT_PRICE\n", "and 0 <= v\n")]),
    ("H9-c price bound raised to 10**500 (10**400 is a quote)", "cj_extract.py",
     [("MAX_FREIGHT_PRICE = 10 ** 6 ", "MAX_FREIGHT_PRICE = 10 ** 500 ")]),
    ("H9-d booleans accepted as a price", "cj_extract.py",
     [("isinstance(v, (int, float)) and not isinstance(v, bool) and 0 <= v", "isinstance(v, (int, float)) and 0 <= v")]),
    ("H9-e an invalid price is not rejected (the option is a quote)", "cj_extract.py",
     [("        if not _valid_price(o[k]):\n", "        if False:\n")]),
    ("H9-f the invalid-price message echoes the value with repr()", "cj_extract.py",
     [("({_price_text(o[k])})", "({o[k]!r})")]),
    ("H9-g a price written as text is coerced", "cj_extract.py",
     [("    return isinstance(v, (int, float)) and not isinstance(v, bool) and 0 <= v <= MAX_FREIGHT_PRICE\n",
       "    try:\n        v = float(v)\n    except (TypeError, ValueError):\n        return False\n    return 0 <= v <= MAX_FREIGHT_PRICE\n")]),
    ("H9-h a price of exactly 0 stops being valid (free shipping)", "cj_extract.py",
     [("and 0 <= v <= MAX_FREIGHT_PRICE\n", "and 0 < v <= MAX_FREIGHT_PRICE\n")]),
    # ---- H-6 / H-7 / earlier rounds must still be protected
    ("H7-a min_interval: math.isfinite() on any number", "cj_client.py",
     [("    if isinstance(value, float) and value != value:                 # NaN\n", "    if not math.isfinite(value):\n")]),
    ("H6-b id_problem trims the value again", "cj_extract.py",
     [("    elif isinstance(value, str):\n        text = value\n", "    elif isinstance(value, str):\n        text = value.strip()\n")]),
    ("H6-c --ids-file split with str.splitlines()", "cj_extract.py",
     [('lines = fh.read().replace("\\r\\n", "\\n").split("\\n")', "lines = fh.read().splitlines()")]),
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
