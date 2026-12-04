"""Mutation check (outside v6): revert each round-3 fix in a TEMPORARY COPY of v6 and confirm its tests fail."""
import os, re, shutil, subprocess, sys
SRC = "/tmp/claude-0/-home-claude/3b72d2a5-e4c6-5c1e-a7e1-149390e0b4ea/scratchpad/v6build/cj-catalog-tool-v6"
def mutate(name, edits, keyword):
    d = f"/tmp/mut/{name}"
    shutil.copytree(SRC, d, ignore=shutil.ignore_patterns("__pycache__", "output"))
    for fname, old, new in edits:
        p = os.path.join(d, fname)
        raw = open(p, "rb").read().decode("utf-8")
        assert raw.count(old) >= 1, (name, fname, old[:60])
        open(p, "wb").write(raw.replace(old, new).encode("utf-8"))
    r = subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", "tests", "-k", keyword], cwd=d,
                       capture_output=True, text=True, env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1"), timeout=280)
    tail = [l for l in r.stderr.splitlines() if l.startswith(("Ran ", "FAILED", "OK"))]
    failed = sorted({re.sub(r" \(.*", "", l.split(": ", 1)[1]) for l in r.stderr.splitlines() if l.startswith(("FAIL: ", "ERROR: "))})
    print(f"{name:34s} {' | '.join(tail)}  -> {len(failed)} test(s) fail")
    for f in failed[:6]: print("      ", f)
    return bool(failed)
ok = True
ok &= mutate("F_no_absolute_pages", [("cj_extract.py", "ABSOLUTE_MAX_PAGES_PER_CATEGORY = 2\r\n", "ABSOLUTE_MAX_PAGES_PER_CATEGORY = 600\r\n")], "test_r3_f")
ok &= mutate("F_no_absolute_points", [("cj_client.py", "ABSOLUTE_MAX_POINTS = 3500 ", "ABSOLUTE_MAX_POINTS = 50000 ")], "test_r3_f")
ok &= mutate("F_client_accepts_any_budget", [("cj_client.py", "or max_points > ABSOLUTE_MAX_POINTS):", "or False):")], "test_r3_f")
ok &= mutate("D_regex_match_not_fullmatch", [("cj_extract.py", "COUNTRY_CODE_RE.fullmatch(cc)", "COUNTRY_CODE_RE.match(cc)")], "test_r3_d")
ok &= mutate("E_old_envelope_rule", [("cj_client.py", "problem = _envelope_problem(payload)", 'problem = "" if ("code" in payload or "result" in payload) else "x"')], "test_r3_e")
ok &= mutate("B_other_country_known", [("cj_extract.py", "if ok and not any(r[\"country\"] == country for r in inv_rows):", "if False:")], "test_r3_b")
ok &= mutate("C_no_dedupe", [("cj_extract.py", "rows, conflicts = _dedupe_rows_by_vid(rows, country)", "conflicts = []")], "test_r3_c")
ok &= mutate("A_ids_as_numbers", [("cj_xlsx.py", "return n in ID_COLUMN_NAMES or n.endswith(\"_id\") or n.endswith(\"_ids\")", "return False")], "test_r3_a")
ok &= mutate("A_text_format_removed", [("cj_xlsx.py", 'numFmtId="49" fontId="0" fillId="0" borderId="0" xfId="0" applyNumberFormat="1" quotePrefix="1"', 'numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0" applyNumberFormat="1" quotePrefix="1"')], "test_r3_a")
ok &= mutate("A_ids_cut_to_15_digits_as_number", [("cj_xlsx.py", "NUMBER_PRECISION_LIMIT = 10 ** 15", "NUMBER_PRECISION_LIMIT = 10 ** 30")], "test_r3_a")
print("\nTODAS LAS MUTACIONES SON DETECTADAS" if ok else "\nALGUNA MUTACION NO FUE DETECTADA")
