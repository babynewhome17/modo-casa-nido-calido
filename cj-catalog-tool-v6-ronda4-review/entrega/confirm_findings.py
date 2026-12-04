"""Reproduces H-1..H-4 against a given tool folder (argv[1]). No network: everything stops before any request."""
import io, json, os, sys, tempfile, contextlib, logging
sys.dont_write_bytecode = True
root = os.path.abspath(sys.argv[1]); sys.path.insert(0, root)
import cj_client, cj_extract
print("tool_version:", cj_extract.TOOL_VERSION)
tmp = tempfile.mkdtemp()

def cfg_file(extra):
    base = {"max_pages_per_category": 2, "max_points": 100,
            "category_rules": [{"label": "Kitchen", "patterns": ["kitchen"]}]}
    base.update(extra)
    p = os.path.join(tmp, "c.json"); open(p, "w").write(json.dumps(base)); return p

def attempt(args):
    """Runs main() with the real network layer replaced by a tripwire: any CJClient construction is a failure."""
    calls = []
    orig = cj_client.CJClient.__init__
    def tripwire(self, *a, **k):
        calls.append("CJClient constructed"); raise SystemExit("tripwire: the run reached the client")
    cj_client.CJClient.__init__ = tripwire
    err = io.StringIO()
    try:
        with contextlib.redirect_stderr(err), contextlib.redirect_stdout(io.StringIO()):
            os.environ["CJ_API_KEY"] = "test-key-not-real"
            try: rc = cj_extract.main(args)
            except SystemExit as e: rc = f"reached client ({e})"
    finally:
        cj_client.CJClient.__init__ = orig
    return rc, err.getvalue().strip().splitlines()[-1][:150] if err.getvalue().strip() else ""

print("\n== H-1: config max_points=100")
for cli in ("50", "100", "101", "3500"):
    rc, msg = attempt(["--out", tmp, "--config", cfg_file({}), "--max-points", cli, "run", "--dry-run"])
    print(f"  --max-points {cli:>5}: {'ACCEPTED (reached the client)' if str(rc).startswith('reached') else 'rejected rc=%s' % rc} {msg}")

print("\n== H-2: min_interval in the client (production mode)")
import time
for v in (float("nan"), float("inf"), float("-inf"), True, "2", None, [1], {"a": 1}, 0, 1.1, 3):
    try:
        c = cj_client.CJClient("k", min_interval=v)
        waits = []; c._sleep = waits.append; c._last_call = time.monotonic(); c._throttle()
        print(f"  {v!r:>8}: accepted; effective min_interval={c.min_interval!r}; throttle waited={'yes' if waits else 'NO'}")
    except Exception as e:
        print(f"  {v!r:>8}: raises {type(e).__name__}: {str(e)[:70]}")

print("\n== H-3: types in config (validate_config)")
def vc(extra):
    cfg, src = cj_extract.load_config(cfg_file(extra))
    try: cj_extract.validate_config(cfg, src, "run"); return "ACCEPTED"
    except cj_extract.ConfigError as e: return "rejected"
for k, v in [("require_verified_variant", "false"), ("keep_unparsed_inventory", "false"), ("verified_warehouse", "1"),
             ("verified_warehouse", True), ("start_warehouse_inventory", -3), ("start_warehouse_inventory", "x"),
             ("max_categories", "60"), ("max_categories", True), ("max_categories", 0), ("min_interval_seconds", float("nan")),
             ("min_interval_seconds", "fast"), ("category_rules", "kitchen"), ("category_rules", [{"label": "A"}]),
             ("category_rules", [{"label": "A", "patterns": ["("]}]), ("match_levels", ["fourth"]), ("match_levels", "third")]:
    print(f"  {k}={v!r}: {vc({k: v})}")

print("\n== H-4: pid length")
for n in (40, 41, 100, 200, 201):
    pid = "P" * n
    try: ok = cj_extract.read_ids(pid, None) == [pid]
    except cj_extract.InputError: ok = False
    print(f"  --ids pid of {n} chars: {'ACCEPTED' if ok else 'rejected'}; usable_product_id -> {'kept' if cj_extract.usable_product_id(pid) else 'None'}")
print("  usable_product_id('A B') ->", repr(cj_extract.usable_product_id("A B")), "; with zero-width ->", repr(cj_extract.usable_product_id("A​B")))
