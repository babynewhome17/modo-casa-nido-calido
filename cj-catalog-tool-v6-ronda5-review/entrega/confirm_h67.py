"""Reproduces H-6 and H-7 against a given tool folder (argv[1]). No network."""
import io, json, os, sys, tempfile
sys.dont_write_bytecode = True
root = os.path.abspath(sys.argv[1]); sys.path.insert(0, root)
import cj_client, cj_extract
print("tool_version:", cj_extract.TOOL_VERSION)
tmp = tempfile.mkdtemp()
def ids_file(text):
    p = os.path.join(tmp, "ids.txt"); open(p, "wb").write(text.encode("utf-8")); return p
def via_arg(v):
    try: return cj_extract.read_ids(v, None)
    except cj_extract.InputError as e: return "rejected"
def via_file(v):
    try: return cj_extract.read_ids(None, ids_file(v + "\n"))
    except cj_extract.InputError as e: return "rejected"
print("\n== H-6: the catalog's verdict vs what enrich can take")
cases = [" ABC", "ABC ", " ABC ", "A,B", "A;B", "A\tB", "A\nB", "A\rB", "A B", "A\x0bB", "A\x00B", "A​B",
         "A ", " A", "00123", "007", "A/B", "A:B", "A+B", "Ä", "A\x1fB"]
print(f"  {'candidate':<14}{'catalog (usable_product_id)':<30}{'enrich --ids':<28}{'enrich --ids-file'}")
for c in cases:
    u = cj_extract.usable_product_id(c)
    cat = "usable, kept as %r" % (u,) if u is not None else "unusable (flagged)"
    print(f"  {c!r:<14}{cat:<30}{str(via_arg(c)):<28}{via_file(c)}")
print("\n== H-6b: --ids splits on commas, --ids-file with a Unicode line separator")
print("  --ids 'A,B' ->", via_arg("A,B"))
p = ids_file("PID-1 PID-2\n"); 
try: print("  --ids-file 'PID-1<U+2028>PID-2' ->", cj_extract.read_ids(None, p))
except cj_extract.InputError: print("  --ids-file 'PID-1<U+2028>PID-2' -> rejected")
print("\n== H-7: min_interval")
def vmi(v):
    try: cj_client.validate_min_interval(v); return "accepted"
    except ValueError: return "ValueError (controlled)"
    except Exception as e: return f"UNCONTROLLED {type(e).__name__}: {str(e)[:60]}"
for v in (10**1000, -10**1000, 10**400, 1e308, -1e308, 1.7976931348623157e308, 5e-324, float("nan"), float("inf"), 10**6, 3601, 3600):
    print(f"  {repr(v)[:24]:<26} client: {vmi(v)}")
def vcfg(v):
    cfgp = os.path.join(tmp, "c.json")
    open(cfgp, "w").write(json.dumps({"max_pages_per_category": 2, "max_points": 100, "min_interval_seconds": v,
                                      "category_rules": [{"label": "K", "patterns": ["k"]}]}))
    cfg, src = cj_extract.load_config(cfgp)
    try: cj_extract.validate_config(cfg, src, "run"); return "accepted"
    except cj_extract.ConfigError: return "ConfigError (controlled)"
    except Exception as e: return f"UNCONTROLLED {type(e).__name__}: {str(e)[:60]}"
for v in (10**1000, -10**1000, 1e308, 10**6):
    print(f"  {repr(v)[:24]:<26} config: {vcfg(v)}")
