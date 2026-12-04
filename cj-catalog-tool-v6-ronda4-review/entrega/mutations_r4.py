"""Mutation checks for round 4: break one fix at a time in a temporary copy and confirm the tests notice."""
import os, shutil, subprocess, sys, tempfile
sys.path.insert(0, os.path.join(os.path.dirname(__file__)))
from patchlib import Patch
SRC = os.path.abspath(sys.argv[1])
MUTATIONS = [
    ("M1 --max-points can raise the configured budget", "cj_extract.py",
     "        elif cli_max_points > limit:\n", "        elif False:\n"),
    ("M2 NaN/inf accepted as pacing interval (client)", "cj_client.py",
     "    if not math.isfinite(value) or value < 0:\n", "    if value < 0:\n"),
    ("M3 invalid boolean type accepted in config (\"false\" etc.)", "cj_extract.py",
     "    if not isinstance(value, bool):\n        problems.append(f\"'{key}' debe ser true o false", "    if False:\n        problems.append(f\"'{key}' debe ser true o false"),
    ("M4 pid limit back to 200 characters", "cj_extract.py",
     "MAX_PID_LENGTH = 40 ", "MAX_PID_LENGTH = 200 "),
    ("M5 listing ids are not checked any more (usable_product_id)", "cj_extract.py",
     "    return pid if id_problem(pid, MAX_PID_LENGTH) is None else None\n",
     "    return pid if (isinstance(pid, int) and not isinstance(pid, bool)) or (isinstance(pid, str) and pid.strip()) else None\n"),
    ("M6 min_interval_seconds not validated in the config", "cj_extract.py",
     "        cj_client.validate_min_interval(cfg.get(\"min_interval_seconds\"))\n", "        pass\n"),
    ("M7 category_rules regex errors not detected", "cj_extract.py",
     "            except re.error as exc:\n", "            except KeyError as exc:\n"),
    ("M8 vid limit lowered to 40", "cj_extract.py", "MAX_VID_LENGTH = 200 ", "MAX_VID_LENGTH = 40 "),
    ("M9 CLI check ignores the configured budget (only the absolute ceiling applies)", "cj_extract.py",
     "        configured = cfg.get(\"max_points\")\n        limit = configured if (_is_int(configured) and MAX_POINTS_MIN <= configured <= absolute) else absolute\n",
     "        configured = cfg.get(\"max_points\")\n        limit = absolute\n"),
]
for name, target, old, new in MUTATIONS:
    d = tempfile.mkdtemp(); work = os.path.join(d, "t"); shutil.copytree(SRC, work, ignore=shutil.ignore_patterns("__pycache__", "output"))
    p = Patch(os.path.join(work, target)); p.sub(old, new); p.done()
    r = subprocess.run([sys.executable, "-B", "-W", "error", "-m", "unittest", "discover", "-s", "tests"], cwd=work,
                       capture_output=True, text=True, env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1"))
    fails = [l.split(" (")[0] for l in r.stderr.splitlines() if l.startswith(("FAIL:", "ERROR:"))]
    summary = [l for l in r.stderr.splitlines() if l.startswith(("Ran ", "FAILED", "OK"))]
    print(f"{name}\n   detected: {'YES' if r.returncode else 'NO  <-- NOT DETECTED'}  ({' / '.join(summary)})")
    for f in fails[:6]: print("     ", f)
    if len(fails) > 6: print(f"      (+{len(fails) - 6} more)")
    shutil.rmtree(d)
