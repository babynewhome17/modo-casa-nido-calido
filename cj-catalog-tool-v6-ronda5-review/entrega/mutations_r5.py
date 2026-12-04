"""Mutation checks for round 5: break one fix at a time in a temporary copy and confirm the tests notice.
Each mutation is (name, file, [(old, new), ...]); every `old` must occur exactly once."""
import os, shutil, subprocess, sys, tempfile
sys.path.insert(0, os.path.join(os.path.dirname(__file__)))
from patchlib import Patch
SRC = os.path.abspath(sys.argv[1])
NAN_LINE = "    if isinstance(value, float) and value != value:                 # NaN\n"
RANGE_LINE = "    if not 0 <= value <= MAX_MIN_INTERVAL_SECONDS:                  # also False for +/-inf and for huge integers\n"
MUTATIONS = [
    # ---- H-7
    ("H7-a original bug: math.isfinite() on any number (OverflowError for huge ints)", "cj_client.py",
     [(NAN_LINE, "    if not math.isfinite(value):\n")]),
    ("H7-b no upper bound (3601 s .. 10**9 accepted)", "cj_client.py",
     [("MAX_MIN_INTERVAL_SECONDS = 3600 ", "MAX_MIN_INTERVAL_SECONDS = 10 ** 9 ")]),
    ("H7-c bound removed and NaN check removed (NaN accepted)", "cj_client.py",
     [(NAN_LINE, "    if False:\n"), (RANGE_LINE, "    if value < 0:\n")]),
    ("H7-d no bound at all (only negatives refused; inf accepted)", "cj_client.py",
     [(RANGE_LINE, "    if value < 0:\n")]),
    ("H7-e booleans accepted", "cj_client.py",
     [("    if isinstance(value, bool) or not isinstance(value, (int, float)):\n",
       "    if not isinstance(value, (int, float)):\n")]),
    ("H7-f the config does not validate min_interval_seconds", "cj_extract.py",
     [("        cj_client.validate_min_interval(cfg.get(\"min_interval_seconds\"))\n", "        pass\n")]),
    ("H7-g the CJClient constructor does not validate min_interval", "cj_client.py",
     [("        min_interval = validate_min_interval(min_interval)\n", "        pass\n")]),
    ("H7-h production floor of 1.1 s removed", "cj_client.py",
     [("else max(min_interval, MIN_INTERVAL_PRODUCTION)", "else min_interval")]),
    # ---- H-6
    ("H6-a the catalog uses the non-strict pid rule (accepts ',', ';', '/', non-ASCII ...)", "cj_extract.py",
     [("    return pid if id_problem(pid, MAX_PID_LENGTH, strict=True) is None else None\n",
       "    return pid if id_problem(pid, MAX_PID_LENGTH) is None else None\n")]),
    ("H6-b id_problem trims the value again (outer spaces tolerated, one value validated, another sent)", "cj_extract.py",
     [("    elif isinstance(value, str):\n        text = value\n", "    elif isinstance(value, str):\n        text = value.strip()\n")]),
    ("H6-c --ids-file split with str.splitlines() (U+2028, lone CR, ... split silently)", "cj_extract.py",
     [('lines = fh.read().replace("\\r\\n", "\\n").split("\\n")', "lines = fh.read().splitlines()")]),
    ("H6-d --ids-file opened with universal newlines (a lone CR becomes a line break)", "cj_extract.py",
     [('encoding="utf-8-sig", newline="")', 'encoding="utf-8-sig")')]),
    ("H6-e typed input trimmed of ALL Unicode whitespace (NBSP etc. silently removed)", "cj_extract.py",
     [("    return text.strip(INPUT_TRIM_CHARS)\n", "    return text.strip()\n")]),
    ("H6-f comma allowed inside a pid in the catalog", "cj_extract.py",
     [('ID_FORBIDDEN_CHARS = frozenset(",;', 'ID_FORBIDDEN_CHARS = frozenset(";')]),
    ("H6-g non-ASCII allowed in a catalog pid (enrich would refuse it)", "cj_extract.py",
     [("bad = sorted({c for c in text if c in ID_FORBIDDEN_CHARS or not c.isascii()})",
       "bad = sorted({c for c in text if c in ID_FORBIDDEN_CHARS})")]),
    ("H6-h leading zeros dropped from a usable pid", "cj_extract.py",
     [("    return pid if id_problem(pid, MAX_PID_LENGTH, strict=True) is None else None\n",
       "    return ((pid.lstrip('0') or '0') if isinstance(pid, str) else pid) if id_problem(pid, MAX_PID_LENGTH, strict=True) is None else None\n")]),
    ("H6-i variant ids tolerate outer whitespace (the real vid check strips)", "cj_extract.py",
     [("                vid_why = id_problem(vid, MAX_VID_LENGTH)\n",
       "                vid_why = id_problem(vid.strip() if isinstance(vid, str) else vid, MAX_VID_LENGTH)\n")]),
    # ---- earlier rounds (still protected)
    ("R4-1 --max-points can raise the configured budget", "cj_extract.py",
     [("        elif cli_max_points > limit:\n", "        elif False:\n")]),
    ("R4-3 invalid boolean type accepted in config", "cj_extract.py",
     [("    if not isinstance(value, bool):\n        problems.append(f\"'{key}' debe ser true o false", "    if False:\n        problems.append(f\"'{key}' debe ser true o false")]),
    ("R4-4 pid limit back to 200 characters", "cj_extract.py", [("MAX_PID_LENGTH = 40 ", "MAX_PID_LENGTH = 200 ")]),
    ("R4-8 vid limit lowered to 40", "cj_extract.py", [("MAX_VID_LENGTH = 200 ", "MAX_VID_LENGTH = 40 ")]),
]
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
    fails = [l.split(" (")[0] for l in r.stderr.splitlines() if l.startswith(("FAIL:", "ERROR:"))]
    summary = [l for l in r.stderr.splitlines() if l.startswith(("Ran ", "FAILED", "OK"))]
    hit = bool(r.returncode)
    missed += not hit
    print(f"{name}\n   detected: {'YES' if hit else 'NO  <-- NOT DETECTED'}  ({' / '.join(summary)})")
    for f in dict.fromkeys(fails).keys().__iter__().__class__ and list(dict.fromkeys(fails))[:6]:
        print("     ", f)
    if len(set(fails)) > 6:
        print(f"      (+{len(set(fails)) - 6} more)")
    shutil.rmtree(d)
print(f"\nmutations: {len(MUTATIONS)}; not detected: {missed}")
