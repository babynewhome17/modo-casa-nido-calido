"""Reproduces H-8 (pointsInfo with huge integers) and H-9 (_valid_price / freight classification with huge integers)
against the tool folder given as argv[1]. No network: only pure functions and a client that is never asked to connect."""
import sys, os, math
tool = os.path.abspath(sys.argv[1])
sys.path.insert(0, tool)
import cj_client, cj_extract
print("tool_version:", cj_extract.TOOL_VERSION)

def run(label, fn):
    try:
        return f"{label:<34} -> {fn()}"
    except BaseException as e:                       # we want to SEE every kind of exception
        return f"{label:<34} -> UNCONTROLLED {type(e).__name__}: {str(e)[:60]}"

good = {"usedToday": 5, "remaining": 95, "total": 100}
cases = [("10**400 total", dict(good, total=10**400)), ("-10**400 usedToday", dict(good, usedToday=-10**400)),
         ("10**400 remaining", dict(good, remaining=10**400)), ("10**4000 remaining", dict(good, remaining=10**4000)),
         ("1e308 remaining", dict(good, remaining=1e308, total=1e308)), ("nan", dict(good, remaining=float("nan"))),
         ("+inf", dict(good, remaining=float("inf"))), ("-inf", dict(good, usedToday=float("-inf"))),
         ("True", dict(good, remaining=True)), ("'95'", dict(good, remaining="95")), ("null", dict(good, remaining=None)),
         ("list", dict(good, remaining=[95])), ("object", dict(good, remaining={"a": 1})),
         ("valid 5/95/100", good), ("valid zeros", {"usedToday": 0, "remaining": 0, "total": 0}),
         ("valid floats", {"usedToday": 0.5, "remaining": 99.5, "total": 100.0})]
print("\n== H-8: check_points_info(info)")
for label, info in cases:
    print(run(label, lambda info=info: cj_client.check_points_info(info)[0]))

print("\n== H-8: CJClient._record_points_info (what _call runs on EVERY response, before classifying it)")
for label, info in cases:
    def go(info=info):
        c = cj_client.CJClient("dummy", base_url="http://127.0.0.1:1", allow_test_server=True, min_interval=0)
        c._record_points_info({"code": 200, "data": [], "pointsInfo": info})
        return f"valid={c.points_info_valid} invalid={c.points_info_invalid} server_remaining={c.server_remaining!r}"
    print(run(label, go))

print("\n== H-9: _valid_price(v)")
price_cases = [("10**400", 10**400), ("-10**400", -10**400), ("10**4000", 10**4000), ("1e308", 1e308),
               ("-1e308", -1e308), ("nan", float("nan")), ("+inf", float("inf")), ("-inf", float("-inf")),
               ("True", True), ("'9.5'", "9.5"), ("null", None), ("list", [1]), ("object", {"a": 1}),
               ("0", 0), ("0.0", 0.0), ("9.99", 9.99), ("5", 5), ("-0.01", -0.01), ("1000000", 10**6), ("1000001", 10**6 + 1),
               ("10**9", 10**9)]
for label, v in price_cases:
    print(run(label, lambda v=v: cj_extract._valid_price(v)))

print("\n== H-9: classify_freight_response([option with that price])")
for label, v in price_cases:
    print(run(label, lambda v=v: cj_extract.classify_freight_response([{"logisticName": "X", "logisticPrice": v}])[0::2]))
print(run("good option + huge option", lambda: cj_extract.classify_freight_response(
    [{"logisticName": "A", "logisticPrice": 5}, {"logisticName": "B", "logisticPrice": 10**400}])[0::2]))
