"""Reproduces the parse_count finding (round 7) against the tool folder given as argv[1]. Pure functions only: no network."""
import sys, os, json
tool = os.path.abspath(sys.argv[1]); sys.path.insert(0, tool)
import cj_extract
print("tool_version:", cj_extract.TOOL_VERSION)

def run(label, fn):
    try:
        return f"{label:<30} -> {fn()}"
    except BaseException as e:
        return f"{label:<30} -> UNCONTROLLED {type(e).__name__}: {str(e)[:50]}"

def show(r):
    if r is None: return "None (unreadable)"
    s = str(r) if len(str(r)) < 20 else f"a number of {len(str(r))} digits"
    return f"{s}  ({type(r).__name__})"

cases = [("10**400", 10**400), ("-10**400", -10**400), ("10**4000", 10**4000), ("1e308", 1e308), ("-1e308", -1e308),
         ("nan", float("nan")), ("+inf", float("inf")), ("-inf", float("-inf")), ("True", True), ("False", False),
         ("None", None), ("list", [5]), ("object", {"a": 1}), ("1.5 (fraction)", 1.5), ("-1", -1), ("-0.0", -0.0),
         ("text 400 digits", "9" * 400), ("text 400 digits '.0'", "9" * 400 + ".0"), ("text 4300 digits", "9" * 4300),
         ("text 4301 digits", "9" * 4301), ("text 5000 digits", "9" * 5000), ("text 5000 digits '.0'", "9" * 5000 + ".0"),
         ("text 1e3", "1e3"), ("text '1_0'", "1_0"), ("text ' 7 '", " 7 "), ("text '007'", "007"), ("text '7.00'", "7.00"),
         ("text '7.5'", "7.5"), ("text ''", ""), ("text 'nan'", "nan"), ("text '-1'", "-1"),
         ("0", 0), ("0.0", 0.0), ("text '0'", "0"), ("5", 5), ("5.0", 5.0), ("text '5'", "5"), ("999999999", 999999999),
         ("10**9", 10**9), ("10**9 + 1", 10**9 + 1), ("1e9", 1e9), ("1000000001.0", 1000000001.0), ("text '1000000000'", "1000000000"),
         ("text '1000000001'", "1000000001"), ("text '1000000000.0'", "1000000000.0"), ("text '1000000001.0'", "1000000001.0"),
         ("text '0001000000000'", "0001000000000"), ("text '0'*5000+'7'", "0" * 5000 + "7")]
print("\n== parse_count(v)")
for label, v in cases:
    print(run(label, lambda v=v: show(cj_extract.parse_count(v))))

def inv(cj, fac=0, tot=None, vid="V1"):
    tot = (cj + fac) if tot is None and isinstance(cj, int) else (0 if tot is None else tot)
    return json.dumps([{"vid": vid, "inventory": [{"countryCode": "US", "totalInventory": tot, "cjInventory": cj,
                                                    "factoryInventory": fac, "verifiedWarehouse": 1}]}])

print("\n== analyze_variant_inventories (US row with the stated cjInventory): ok / problem / eligible variant?")
cfg = dict(cj_extract.DEFAULT_CONFIG) if hasattr(cj_extract, "DEFAULT_CONFIG") else {"min_variant_inventory": 1, "require_verified_variant": True}
for label, v in (("normal 5", 5), ("10**400", 10**400), ("1e308", 1e308), ("text 400 digits", "9" * 400),
                 ("text 5000 digits", "9" * 5000), ("10**9 + 1", 10**9 + 1), ("10**9", 10**9)):
    def go(v=v):
        res = cj_extract.analyze_variant_inventories(inv(v, 0, v if isinstance(v, int) else 0), "US")
        elig = [r["vid"] for r in res["rows"] if cj_extract.is_eligible_variant_row(r, cfg)] if res["ok"] else None
        return f"ok={res['ok']} problem={res['problem']!r} eligible_variants={elig}"
    print(run(label, go))
