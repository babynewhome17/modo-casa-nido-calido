"""Tests against a LOCAL MOCK server built from CJ's public docs.

All data below is SYNTHETIC. These tests prove the tool's own logic (pagination, filtering,
rate-limit handling, secret redaction, read-only whitelist, fixed server, no redirects). They do
NOT prove that the real CJ API returns exactly these shapes; run the tool on a real account and
inspect products_raw.json.
"""
import ast
import contextlib
import csv
import hashlib
import http.client
import io
import ipaddress
import json
import os
import re
import socket
import sys
import tempfile
import threading
import time
import types
import unittest
import urllib.request
import zipfile
from http.server import BaseHTTPRequestHandler, HTTPServer
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import cj_client  # noqa: E402
import cj_extract  # noqa: E402
import cj_xlsx  # noqa: E402
from cj_client import (ALLOWED, MIN_INTERVAL_PRODUCTION, BudgetReached, CJClient, CJError, CJGlobalError,  # noqa: E402
                       CJRequestRejected, InvalidResponse, PointsExhausted, Redactor, ServerPointsLow)

# The code has ABSOLUTE ceilings (2 pages per category, 3500 points). Many older tests exercise pagination and budget
# scenarios with larger numbers, so ToolTests.setUp raises the two module-level ceilings for those scenarios ONLY
# inside the test process (there is no command-line, config or environment route to do this). The tests of the real
# ceilings (test_r3_f_*) put the REAL values back with real_ceilings().
REAL_CEILINGS = {"pages": cj_extract.ABSOLUTE_MAX_PAGES_PER_CATEGORY, "points": cj_client.ABSOLUTE_MAX_POINTS}
TEST_CEILINGS = {"pages": 600, "points": 50000}


@contextlib.contextmanager
def ceilings(values):
    with mock.patch.object(cj_extract, "ABSOLUTE_MAX_PAGES_PER_CATEGORY", values["pages"]), \
            mock.patch.object(cj_client, "ABSOLUTE_MAX_POINTS", values["points"]):
        yield


def real_ceilings():
    return ceilings(REAL_CEILINGS)


# ---- NETWORK GUARD ----------------------------------------------------------------------------------
# Nothing in this suite may reach anything except the LOCAL MOCK SERVERS it starts itself. Independent layers:
#   1. proxies: the proxy environment variables are removed AND urllib's proxy discovery (environment, Windows
#      registry, macOS settings) is replaced by "no proxies";
#   2. http.client: a connection is made only to a loopback address on the port of a local test server;
#   3. sockets: connect / connect_ex / sendto / getaddrinfo / gethostbyname(_ex) apply the same rule or refuse.
# Being on loopback is NOT enough: a proxy listening on 127.0.0.1 would relay traffic to the real host, so
# only the ports registered with allow_local_server() are reachable. Every refusal is recorded in BLOCKED and
# the module fails at the end if a test made one that it did not expect (expect_blocked()).
ALLOWED_LOCAL_PORTS = set()
BLOCKED = []             # (layer, host, port) of every attempt the guard stopped
PASSED = []              # (layer, host, port) of every attempt the guard allowed through
_real_getaddrinfo, _real_connect, _real_connect_ex = (socket.getaddrinfo, socket.socket.connect,
                                                      socket.socket.connect_ex)
_real_sendto, _real_gethostbyname, _real_gethostbyname_ex = (socket.socket.sendto, socket.gethostbyname,
                                                             socket.gethostbyname_ex)
_real_http_connect = http.client.HTTPConnection.connect


def _is_loopback(host):
    if host is None:
        return True
    if isinstance(host, bytes):
        host = host.decode("ascii", "replace")
    host = str(host).strip("[]")
    if host == "localhost":
        return True
    try:
        return ipaddress.ip_address(host.split("%")[0]).is_loopback
    except ValueError:
        return False


def _port(port):
    try:
        return int(port)
    except (TypeError, ValueError):
        return None


def _check(layer, host, port, need_port=True):
    port = _port(port)
    if not (_is_loopback(host) and (not need_port or port in ALLOWED_LOCAL_PORTS)):
        BLOCKED.append((layer, str(host), port))
        raise OSError(f"network guard ({layer}): {host!r} port {port!r} is not a local test server")
    PASSED.append((layer, str(host), port))


def _split(address):
    if isinstance(address, tuple) and len(address) >= 2:
        return address[0], address[1]
    return address, None                      # AF_UNIX path or anything else: never a local test server


def allow_local_server(server):
    ALLOWED_LOCAL_PORTS.add(server.server_port)


def _guard_getaddrinfo(host, port=None, *args, **kwargs):
    _check("dns", host, port, need_port=False)
    return _real_getaddrinfo(host, port, *args, **kwargs)


def _guard_gethostbyname(host):
    _check("dns", host, None, need_port=False)
    return _real_gethostbyname(host)


def _guard_gethostbyname_ex(host):
    _check("dns", host, None, need_port=False)
    return _real_gethostbyname_ex(host)


def _guard_connect(self, address):
    _check("socket.connect", *_split(address))
    return _real_connect(self, address)


def _guard_connect_ex(self, address):
    try:
        _check("socket.connect_ex", *_split(address))
    except OSError:
        return 111
    return _real_connect_ex(self, address)


def _guard_sendto(self, data, *args):
    _check("socket.sendto", *_split(args[-1]))
    return _real_sendto(self, data, *args)


def _guard_http_connect(self):
    _check("http.client", self.host, self.port)
    return _real_http_connect(self)


@contextlib.contextmanager
def expect_blocked(testcase):
    """The block must happen inside this context; the refusals are handed back and removed from BLOCKED.

    The new entries are removed even when an exception interrupts the body (the original exception is
    not replaced); the "something was blocked" check only applies when the body ended normally."""
    start = len(BLOCKED)
    seen = []
    try:
        yield seen
    finally:
        seen.extend(BLOCKED[start:])
        del BLOCKED[start:]
    testcase.assertTrue(seen, "the network guard was expected to stop something here")


@contextlib.contextmanager
def attribute_absent(obj, name):
    """Make `obj.<name>` not exist inside the context and put the original state back on exit, whatever happens.

    If the attribute existed it is put back (same object); if it did not exist (e.g. socket.AF_UNIX on Windows)
    it is simply left absent. Only that one attribute is touched: unlike mock.patch.object(create=True) it never
    tries to delete something that is already gone, and unlike patch.dict(module.__dict__) it never empties the
    module namespace (the local mock-server threads keep using `socket` meanwhile)."""
    missing = object()
    saved = vars(obj).get(name, missing)
    try:
        if saved is not missing:
            delattr(obj, name)
        yield
    finally:
        if saved is not missing:
            setattr(obj, name, saved)
        elif name in vars(obj):
            delattr(obj, name)


HTTP_ERRORS = []                     # every urllib.error.HTTPError created while the suite runs
_real_http_error_init = urllib.error.HTTPError.__init__


def _tracking_http_error_init(self, *args, **kwargs):
    _real_http_error_init(self, *args, **kwargs)
    HTTP_ERRORS.append(self)


def unclosed_http_errors():
    return [exc for exc in HTTP_ERRORS if not exc.closed]


_SAVED_PROXY_ENV = {}
_PROXY_PATCHES = []


def setUpModule():
    for key in [k for k in os.environ if k.lower().endswith("_proxy")]:
        _SAVED_PROXY_ENV[key] = os.environ.pop(key)
    for name in ("getproxies", "getproxies_environment", "getproxies_registry"):
        patcher = mock.patch.object(urllib.request, name, lambda: {}, create=True)
        patcher.start()
        _PROXY_PATCHES.append(patcher)
    socket.getaddrinfo, socket.gethostbyname, socket.gethostbyname_ex = (
        _guard_getaddrinfo, _guard_gethostbyname, _guard_gethostbyname_ex)
    socket.socket.connect, socket.socket.connect_ex, socket.socket.sendto = (
        _guard_connect, _guard_connect_ex, _guard_sendto)
    http.client.HTTPConnection.connect = _guard_http_connect
    del HTTP_ERRORS[:]
    urllib.error.HTTPError.__init__ = _tracking_http_error_init


def tearDownModule():
    # What went wrong is read first, everything is restored in the try/finally (whatever happens), and only then
    # are the problems reported: a leak or a blocked attempt still fails the suite, but never leaves the guards,
    # the DNS/socket functions, the proxy patches or the environment variables installed.
    problems = []
    leaked = unclosed_http_errors()
    if leaked:
        # an HTTPError that nobody closed shows up as "ResourceWarning: Implicitly cleaning up <HTTPError ...>"
        # (at an arbitrary later moment) on newer Pythons: the suite must not leave any open
        problems.append(f"HTTPError responses left open: {leaked}")
    if BLOCKED:
        problems.append(f"tests tried to reach something that is not a local test server: {BLOCKED}")
    try:
        urllib.error.HTTPError.__init__ = _real_http_error_init
        http.client.HTTPConnection.connect = _real_http_connect
        socket.socket.connect, socket.socket.connect_ex, socket.socket.sendto = (
            _real_connect, _real_connect_ex, _real_sendto)
        socket.getaddrinfo, socket.gethostbyname, socket.gethostbyname_ex = (
            _real_getaddrinfo, _real_gethostbyname, _real_gethostbyname_ex)
    finally:
        try:
            for patcher in reversed(_PROXY_PATCHES):
                patcher.stop()
        finally:
            del _PROXY_PATCHES[:]
            try:
                os.environ.update(_SAVED_PROXY_ENV)
            finally:
                del HTTP_ERRORS[:]
    assert not problems, "; ".join(problems)


API_KEY = "CJ123@api@SECRETKEY999"
TOKEN = "TOKEN-SECRET-ABCDEF-123456"


def read_csv(path):
    with open(path, encoding="utf-8-sig", newline="") as fh:
        return list(csv.DictReader(fh))


def read_json(path):
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


# ---- strict structural reader of the .xlsx files this tool writes (standard library only) ------------------------
_NS_MAIN = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
_NS_REL = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
_NS_PKG = "{http://schemas.openxmlformats.org/package/2006/relationships}"
_NS_CT = "{http://schemas.openxmlformats.org/package/2006/content-types}"


def excel_unescape(text):
    """Decode Excel's _xHHHH_ escapes the way Excel does ('_x005F_' stands for a literal underscore)."""
    import re
    return re.sub(r"_x([0-9A-Fa-f]{4})_", lambda m: chr(int(m.group(1), 16)), text)


def read_xlsx_strict(path):
    """Validates the OOXML package and returns {sheet name: [[(kind, text_or_number, style), ...] per row]} where kind
    is 'text' or 'number'. Any structural defect raises AssertionError. Standard library only: it checks the package
    against the rules this tool relies on; it is NOT Excel."""
    import re
    import xml.etree.ElementTree as ET
    import zipfile as zf_mod
    with zf_mod.ZipFile(path) as zf:
        assert zf.testzip() is None, "corrupt zip"
        names = [i.filename for i in zf.infolist()]
        assert len(names) == len(set(names)), "duplicate zip entries"
        assert names[0] == "[Content_Types].xml", "[Content_Types].xml must be the first entry"
        assert all(not n.startswith("/") and ".." not in n and "\\" not in n for n in names), names
        xml = {n: ET.fromstring(zf.read(n)) for n in names}              # every part is well-formed XML
        for n in names:
            assert zf.read(n).startswith(b'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'), n
    # content types
    ct = xml["[Content_Types].xml"]
    assert ct.tag == _NS_CT + "Types"
    defaults = {d.get("Extension"): d.get("ContentType") for d in ct.findall(_NS_CT + "Default")}
    overrides = {o.get("PartName"): o.get("ContentType") for o in ct.findall(_NS_CT + "Override")}
    for part in overrides:
        assert part.lstrip("/") in names, f"override for a missing part {part}"
    for n in names:
        if n != "[Content_Types].xml":
            assert ("/" + n) in overrides or n.rsplit(".", 1)[-1] in defaults, f"no content type for {n}"
    assert overrides["/xl/workbook.xml"].endswith("spreadsheetml.sheet.main+xml")
    assert overrides["/xl/styles.xml"].endswith("spreadsheetml.styles+xml")
    # root relationships -> workbook
    root_rels = xml["_rels/.rels"].findall(_NS_PKG + "Relationship")
    assert [(r.get("Type").rsplit("/", 1)[-1], r.get("Target")) for r in root_rels] == [("officeDocument", "xl/workbook.xml")]
    # workbook, its relationships and sheets
    wb = xml["xl/workbook.xml"]
    rels = {r.get("Id"): (r.get("Type").rsplit("/", 1)[-1], r.get("Target"))
            for r in xml["xl/_rels/workbook.xml.rels"].findall(_NS_PKG + "Relationship")}
    assert len(rels) == len(xml["xl/_rels/workbook.xml.rels"].findall(_NS_PKG + "Relationship")), "duplicate rel ids"
    for rid, (_, target) in rels.items():
        assert "xl/" + target in names, f"relationship {rid} -> missing {target}"
    assert ("styles", "styles.xml") in rels.values()
    sheets = wb.find(_NS_MAIN + "sheets").findall(_NS_MAIN + "sheet")
    assert sheets, "no sheets"
    sheet_ids = [s.get("sheetId") for s in sheets]
    assert len(set(sheet_ids)) == len(sheet_ids) and all(i.isdigit() and int(i) >= 1 for i in sheet_ids)
    sheet_names = [s.get("name") for s in sheets]
    assert len({n.lower() for n in sheet_names}) == len(sheet_names), "duplicate sheet names"
    for n in sheet_names:
        assert 1 <= len(n) <= 31 and not re.search(r"[\[\]:*?/\\]", n) and not n.startswith("'") and not n.endswith("'"), n
    # styles
    st = xml["xl/styles.xml"]
    xfs = st.find(_NS_MAIN + "cellXfs").findall(_NS_MAIN + "xf")
    assert int(st.find(_NS_MAIN + "cellXfs").get("count")) == len(xfs) == 3
    assert int(st.find(_NS_MAIN + "fonts").get("count")) == len(st.find(_NS_MAIN + "fonts"))
    assert int(st.find(_NS_MAIN + "fills").get("count")) == len(st.find(_NS_MAIN + "fills")) >= 2
    assert xfs[0].get("numFmtId") == "0"
    assert xfs[1].get("numFmtId") == "49" and xfs[1].get("quotePrefix") == "1" and xfs[1].get("applyNumberFormat") == "1"
    assert xfs[2].get("numFmtId") == "49"
    fonts = len(st.find(_NS_MAIN + "fonts"))
    assert all(int(x.get("fontId")) < fonts and int(x.get("fillId")) < 2 and x.get("borderId") == "0" for x in xfs)
    out = {}
    for s in sheets:
        rel = rels[s.get(_NS_REL + "id")]
        assert rel[0] == "worksheet"
        part = "xl/" + rel[1]
        assert overrides["/" + part].endswith("spreadsheetml.worksheet+xml")
        ws = xml[part]
        assert ws.tag == _NS_MAIN + "worksheet"
        order = [c.tag.replace(_NS_MAIN, "") for c in ws]
        assert order == ["dimension", "sheetViews", "sheetFormatPr", "cols", "sheetData"], order
        assert not list(ws.iter(_NS_MAIN + "f")), "a formula element exists"
        rows, max_col, last_r = [], 0, 0
        for row in ws.find(_NS_MAIN + "sheetData").findall(_NS_MAIN + "row"):
            r = int(row.get("r"))
            assert r == last_r + 1, "rows must be consecutive"
            last_r, last_c, cells = r, 0, []
            for c in row.findall(_NS_MAIN + "c"):
                m = re.fullmatch(r"([A-Z]{1,3})([0-9]+)", c.get("r"))
                assert m and int(m.group(2)) == r, c.get("r")
                col = 0
                for ch in m.group(1):
                    col = col * 26 + ord(ch) - 64
                assert col > last_c and col <= 16384, "cells out of order"
                last_c, max_col = col, max(max_col, col)
                kind, style = c.get("t"), c.get("s")
                assert kind in (None, "inlineStr"), f"unexpected cell type {kind!r}"
                assert not [a for a in c.attrib if a not in ("r", "s", "t")]
                if kind == "inlineStr":
                    assert [x.tag for x in c] == [_NS_MAIN + "is"] and style in ("1", "2"), (c.get("r"), style)
                    t = c.find(_NS_MAIN + "is").findall(_NS_MAIN + "t")
                    assert len(t) == 1 and len(c.find(_NS_MAIN + "is")) == 1
                    assert t[0].get("{http://www.w3.org/XML/1998/namespace}space") == "preserve"
                    assert len(t[0].text or "") <= 32767 * 6                      # (escapes can lengthen it)
                    cells.append((col, ("text", t[0].text or "", style)))
                else:
                    assert style in (None, "0") and [x.tag for x in c] == [_NS_MAIN + "v"], c.get("r")
                    cells.append((col, ("number", float(c.find(_NS_MAIN + "v").text), style)))
            rows.append(cells)
        dim = ws.find(_NS_MAIN + "dimension").get("ref")
        n_cols = max_col
        header_cols = max(c for c, _ in rows[0])
        assert dim == f"A1:{_col_letters(header_cols)}{last_r}", (dim, header_cols, last_r)
        col_el = ws.find(_NS_MAIN + "cols").find(_NS_MAIN + "col")
        assert (col_el.get("min"), col_el.get("max")) == ("1", str(header_cols))
        out[s.get("name")] = [{c: v for c, v in cells} for cells in rows]
    return out


def _col_letters(n):
    out = ""
    while n:
        n, r = divmod(n - 1, 26)
        out = chr(65 + r) + out
    return out


def sheet_table(xl, name):
    """(header list, [row dicts column name -> (kind, value, style)]) of one sheet read by read_xlsx_strict."""
    rows = xl[name]
    header = [rows[0][c][1] for c in sorted(rows[0])]
    return header, [{header[c - 1]: cell for c, cell in r.items()} for r in rows[1:]]


def inv(vid, country, real, factory=0, verified=1):
    return {"vid": vid, "inventory": [{"countryCode": country, "totalInventory": real + factory,
                                       "cjInventory": real, "factoryInventory": factory,
                                       "verifiedWarehouse": verified}]}


def make_products(cat, n):
    out = []
    for i in range(n):
        pid = f"{cat}-P{i}"
        info = "{}"
        if i % 10 == 0:
            vi = json.dumps([inv(f"{pid}-V1", "US", 0, 50)])            # only virtual stock
        elif i == 3:
            vi = "not json at all"                                       # unparseable
        elif i == 5:
            vi = json.dumps([inv(f"{pid}-V1", "US", 5, 0, verified=2)])  # real stock, NOT verified
        else:
            vi = json.dumps([inv(f"{pid}-V1", "US", 5 + i), inv(f"{pid}-V2", "CN", 99)])
        if i == 7:
            info = "leaky field containing " + API_KEY                   # must be scrubbed from raw JSON
        out.append({"id": pid, "nameEn": f"Synthetic {pid}", "sku": f"SKU-{pid}", "bigImage": "http://x/img.jpg",
                    "sellPrice": "10.00", "deliveryCycle": "3", "variantInventories": vi,
                    "inventoryInfo": info, "verifiedWarehouse": 1})
    return out


CATS = [{"categoryFirstName": "Home, Garden & Furniture", "categoryFirstList": [
    {"categorySecondName": "Kitchen & Dining", "categorySecondList": [
        {"categoryId": "C-KIT", "categoryName": "Kitchen Storage"}]},
    {"categorySecondName": "Home Decor", "categorySecondList": [
        {"categoryId": "C-DEC", "categoryName": "Wall Decor"}]}]},
    {"categoryFirstName": "Pets", "categoryFirstList": [
        {"categorySecondName": "Pet Supplies", "categorySecondList": [
            {"categoryId": "C-PET", "categoryName": "Dog Toys"}]}]}]

COUNTS = {"C-KIT": 230, "C-DEC": 20}
MISSING = object()          # pass as a config value to REMOVE that key from the test config
THREE_CATS = [{"label": "Kitchen", "patterns": ["kitchen"]}, {"label": "Decor", "patterns": ["decor"]},
              {"label": "Pets", "patterns": ["dog"]}]


TP_QUIRKS = {"tp_absent": "__DEL__", "tp_null": None, "tp_zero": 0, "tp_string": "3", "tp_float": 3.0,
             "tp_negative": -1, "tp_bool": True, "tp_list": [2], "tp_empty_string": ""}


def apply_quirk(quirk, data, pages):
    """Shapes of Product List V2 answers that CJ's docs do not rule out; all SYNTHETIC."""
    if quirk in TP_QUIRKS:
        if TP_QUIRKS[quirk] == "__DEL__":
            del data["totalPages"]
        else:
            data["totalPages"] = TP_QUIRKS[quirk]
    elif quirk == "empty_zero_content_list":
        data["content"] = []
    elif quirk == "empty_no_counters":
        del data["totalPages"], data["totalRecords"]
        data["content"] = [{"productList": []}]
    elif quirk == "empty_positive_counters":
        data.update(totalPages=1, totalRecords=7, content=[{"productList": []}])
    elif quirk == "empty_conflicting_counters":          # one counter says 0, the other says there is data
        data.update(totalPages=1, totalRecords=0, content=[{"productList": []}])
    elif quirk == "content_missing":
        del data["content"]
    elif quirk == "content_not_list":
        data["content"] = "oops"
    elif quirk == "entry_not_dict":
        data["content"] = [5]
    elif quirk == "productlist_not_list":
        data["content"] = [{"productList": "oops"}]
    elif quirk == "productlist_missing":
        data["content"] = [{"relatedCategoryList": []}]
    elif quirk == "data_null":
        return None
    return data


OMIT = object()           # pass as a field value to leave that field OUT of the synthetic answer


def vrow(vid, cc="US", cj=0, factory=0, total=OMIT, verified=1):
    """A synthetic `variantInventories` entry with ONE country row; any field set to OMIT is left out."""
    if total is OMIT:
        total = cj + factory if isinstance(cj, int) and isinstance(factory, int) else 0
    row = {"countryCode": cc, "totalInventory": total, "cjInventory": cj, "factoryInventory": factory,
           "verifiedWarehouse": verified}
    entry = {"vid": vid, "inventory": [{k: v for k, v in row.items() if v is not OMIT}]}
    if vid is OMIT:
        del entry["vid"]
    return entry


def pv(pid, vi=OMIT, **extra):
    """A synthetic Product List V2 product. `vi` (a list) is sent the way CJ sends it: as a JSON string."""
    d = {"nameEn": f"Synthetic {pid}", "sku": f"SKU-{pid}", "sellPrice": "10.00",
         "deliveryCycle": "3", "verifiedWarehouse": 1}
    if pid is not OMIT:
        d["id"] = pid
    if vi is not OMIT:
        d["variantInventories"] = json.dumps(vi) if isinstance(vi, (list, dict)) else vi
    d.update(extra)
    return d


def list_page(products):
    return {"pageSize": 100, "pageNumber": 1, "totalRecords": len(products), "totalPages": 1,
            "content": [{"productList": products, "relatedCategoryList": []}]}


def envelope(data):
    return {"code": 200, "result": True, "message": "Success", "data": data}


def ok_resp(data):
    """A hook answer: HTTP 200 in CJ's envelope."""
    return (200, envelope(data), None)


class State:
    rate_limit_once = False
    exhaust_after = None
    list_calls = 0
    stock_calls = 0
    exhaust_stock_after = None
    fail_cat = None
    fail_page = 1
    weird_cat = None
    drop_next = 0
    seen_paths = []
    seen_tokens = []
    emit_points = False          # add a top-level pointsInfo (as in CJ's documented examples)
    points_total = 50000
    server_used = 0
    extra_use_after_first_list = 0   # another consumer of the same account
    points_info_in_data = False  # pointsInfo placed in the wrong place (inside data)
    points_info_override = None  # replace the pointsInfo dict (e.g. malformed)
    points_info_raw = None       # replace the WHOLE pointsInfo value (any JSON), e.g. a string
    omit_points_info_after = None    # stop sending pointsInfo after N list calls
    page_quirk = None            # (category id or None for all, mode): see apply_quirk()
    reject_status_once = None    # HTTP status for the next list call (e.g. 403, 400)
    server_error_once = False    # HTTP 500 for the next list call
    no_charge_on_429 = False     # the simulated CJ meter does not charge refused calls
    freight_bodies = []
    fail_code = 1600300          # API code returned (HTTP 200, result=false) for fail_cat; 1600300 = 'Param error' in CJ's table
    reject_cat = None            # (category id, HTTP status[, body code]): every list call for that category gets it
    quirk_from_page = 1          # page_quirk only applies from this page on
    hook = None                  # callable(method, path, query, body) -> None (normal answer) or (status, payload, ctype);
                                 # payload: dict/list -> JSON, bytes -> sent as they are


COSTS = {"product/listV2": 50, "product/stock/getInventoryByPid": 10, "product/stock/queryByVid": 10,
         "logistic/freightCalculate": 10}


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _send(self, status, obj):
        omit = State.omit_points_info_after is not None and State.list_calls > State.omit_points_info_after
        if State.emit_points and isinstance(obj, dict) and not omit:
            info = State.points_info_override or {"usedToday": State.server_used,
                                                  "remaining": max(State.points_total - State.server_used, 0),
                                                  "total": State.points_total}
            if State.points_info_raw is not None:
                info = State.points_info_raw
            if State.points_info_in_data:
                obj = dict(obj, data={"x": 1, "pointsInfo": info})
            else:
                obj = dict(obj, pointsInfo=info)
        raw = json.dumps(obj).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def _ok(self, data):
        self._send(200, {"code": 200, "result": True, "message": "Success", "data": data})

    def _hooked(self, method, path, query, body):
        """Tests can replace any answer after authentication. Returns True if the hook answered."""
        if State.hook is None:
            return False
        result = State.hook(method, path, query, body)
        if result is None:
            return False
        status, payload, ctype = result
        raw = payload if isinstance(payload, bytes) else json.dumps(payload).encode()
        self.send_response(status)
        self.send_header("Content-Type", ctype or "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)
        return True

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")
        path = self.path.split("?")[0].replace("/api2.0/v1/", "")
        State.seen_paths.append(("POST", path))
        State.server_used += COSTS.get(path, 0)
        if path == "authentication/getAccessToken":
            if body.get("apiKey") != API_KEY:
                return self._send(401, {"code": 1600001, "result": False, "message": "bad key"})
            return self._ok({"accessToken": TOKEN, "refreshToken": "REFRESH-SECRET-XYZ789"})
        State.seen_tokens.append(self.headers.get("CJ-Access-Token"))
        if self._hooked("POST", path, {}, body):
            return
        if path == "logistic/freightCalculate":
            State.freight_bodies.append(body)
            return self._ok([{"logisticName": "USPS Ground", "logisticAging": "3-5", "logisticPrice": 4.2,
                              "totalPostageFee": 4.2}])
        self._send(404, {"code": 404, "result": False, "message": "nope"})

    def do_GET(self):
        from urllib.parse import parse_qs, urlparse
        u = urlparse(self.path)
        q = {k: v[0] for k, v in parse_qs(u.query).items()}
        path = u.path.replace("/api2.0/v1/", "")
        State.seen_paths.append(("GET", path))
        State.server_used += COSTS.get(path, 0)
        if path == "product/listV2" and State.extra_use_after_first_list and State.list_calls == 1:
            State.server_used += State.extra_use_after_first_list
        State.seen_tokens.append(self.headers.get("CJ-Access-Token"))
        if self._hooked("GET", path, q, None):
            return
        if path == "product/getCategory":
            return self._ok(CATS)
        if path == "product/listV2":
            State.list_calls += 1
            if State.drop_next > 0:                    # request is processed, but the response is lost
                State.drop_next -= 1
                self.close_connection = True
                return
            if State.reject_status_once:
                status, State.reject_status_once = State.reject_status_once, None
                return self._send(status, {"code": status, "result": False, "message": "rejected"})
            if State.server_error_once:
                State.server_error_once = False
                return self._send(500, {"code": 500, "result": False, "message": "boom"})
            if State.rate_limit_once:
                State.rate_limit_once = False
                if State.no_charge_on_429:
                    State.server_used -= 50
                return self._send(429, {"code": 1600200, "result": False, "message": "Too many requests"})
            if State.exhaust_after is not None and State.list_calls > State.exhaust_after:
                return self._send(429, {"code": 429, "result": False,
                                        "message": "Insufficient API points. Used today: 50000, Remaining: 0, Required: 50"})
            if q["categoryId"] == State.weird_cat:
                return self._ok(["unexpected", "shape"])             # data is a list, not an object
            if State.reject_cat and q["categoryId"] == State.reject_cat[0]:
                return self._send(State.reject_cat[1], {"code": State.reject_cat[2] if len(State.reject_cat) > 2
                                                        else State.reject_cat[1], "result": False,
                                                        "message": "rejected for this category"})
            if q["categoryId"] == State.fail_cat and int(q["page"]) >= State.fail_page:
                return self._send(200, {"code": State.fail_code, "result": False, "message": "Param error", "data": None})
            cat, size, page = q["categoryId"], int(q["size"]), int(q["page"])
            quirk = None
            if State.page_quirk and State.page_quirk[0] in (None, cat) and page >= State.quirk_from_page:
                quirk = State.page_quirk[1]
            total = 0 if (quirk or "").startswith("empty_zero") else COUNTS.get(cat, 5)
            allp = make_products(cat, total)
            served = 1 if quirk == "repeat_page" else page          # CJ ignoring the page parameter
            chunk = allp[(served - 1) * size: served * size]
            if quirk == "empty_page_2" and page >= 2:
                chunk = []
            pages = -(-total // size)
            data = {"pageSize": size, "pageNumber": page, "totalRecords": total, "totalPages": pages,
                    "content": [{"productList": chunk, "relatedCategoryList": []}]}
            return self._ok(apply_quirk(quirk, data, pages))
        if path == "product/stock/getInventoryByPid":
            State.stock_calls += 1
            if State.exhaust_stock_after is not None and State.stock_calls > State.exhaust_stock_after:
                return self._send(429, {"code": 429, "result": False,
                                        "message": "Insufficient API points. Used today: 50000, Remaining: 0, Required: 10"})
            pid = q["pid"]
            if pid.endswith("-WEIRD"):
                return self._ok(["unexpected", "shape"])
            if pid.endswith("-BAD"):
                return self._ok({"inventories": [], "variantInventories": "garbage"})
            if pid.endswith("-WH"):
                return self._ok({"inventories": [], "variantInventories": [
                    inv("WH-OK", "US", 5), inv("WH-E", "US", 5), inv("WH-CNONLY", "US", 5), inv("WH-FMT", "US", 5)]})
            if pid.endswith("-ERR"):
                return self._ok({"inventories": [], "variantInventories": [inv("ERR-V1", "US", 5), inv("ERR-V9", "US", 5)]})
            return self._ok({"inventories": [
                {"areaEn": "US-California", "areaId": "1", "countryCode": "US", "totalInventoryNum": 60,
                 "cjInventoryNum": 60, "factoryInventoryNum": 0, "countryNameEn": "United States"}],
                "variantInventories": [inv(pid + "-V1", "US", 60), inv(pid + "-V2", "US", 0, 10),
                                       inv(pid + "-V3", "US", 5)]})
        if path == "product/stock/queryByVid":
            vid = q["vid"]
            if vid.endswith("V9"):
                return self._send(200, {"code": 1600300, "result": False, "message": "Param error", "data": None})
            if vid.endswith("-E"):
                return self._ok([])                                  # empty answer
            if vid.endswith("-CNONLY"):
                return self._ok([{"vid": vid, "areaId": "2", "areaEn": "China", "countryCode": "CN",
                                  "totalInventoryNum": 9, "cjInventoryNum": 9, "factoryInventoryNum": 0}])
            if vid.endswith("-FMT"):
                return self._ok({"unexpected": "shape"})              # not a list
            area = "US-New Jersey" if vid.endswith("V3") else "US-California"
            return self._ok([{"vid": vid, "areaId": "9", "areaEn": area, "countryCode": "US",
                              "totalInventoryNum": 5, "cjInventoryNum": 5, "factoryInventoryNum": 0, "stock": [{"stockId": "SUB-" + vid, "inventory": 5, "factoryInventory": 0}]}])
        self._send(404, {"code": 404, "result": False, "message": "nope"})


class ToolTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = HTTPServer(("127.0.0.1", 0), Handler)
        allow_local_server(cls.server)
        cls.url = f"http://127.0.0.1:{cls.server.server_port}/api2.0/v1"
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        ALLOWED_LOCAL_PORTS.discard(cls.server.server_port)

    def setUp(self):
        State.rate_limit_once = False
        State.exhaust_after = None
        State.list_calls = 0
        State.stock_calls = 0
        State.exhaust_stock_after = None
        State.fail_cat = None
        State.fail_page = 1
        State.weird_cat = None
        State.drop_next = 0
        State.seen_paths = []
        State.seen_tokens = []
        State.emit_points = False
        State.points_total = 50000
        State.server_used = 0
        State.extra_use_after_first_list = 0
        State.points_info_in_data = False
        State.points_info_override = None
        State.points_info_raw = None
        State.omit_points_info_after = None
        State.page_quirk = None
        State.reject_status_once = None
        State.fail_code = 1600300
        State.reject_cat = None
        State.quirk_from_page = 1
        State.server_error_once = False
        State.no_charge_on_429 = False
        State.freight_bodies = []
        State.hook = None
        os.environ["CJ_API_KEY"] = API_KEY
        cm = ceilings(TEST_CEILINGS)
        cm.__enter__()
        self.addCleanup(cm.__exit__, None, None, None)
        self.tmp = tempfile.mkdtemp()
        self.cfg = os.path.join(self.tmp, "cfg.json")
        self.write_cfg({})

    def write_cfg(self, extra):
        cfg = {"min_interval_seconds": 0, "max_pages_per_category": 10, "max_points": 15000,
               "category_rules": [{"label": "Kitchen", "patterns": ["kitchen"]},
                                  {"label": "Decor", "patterns": ["decor"]}]}
        cfg.update(extra)
        for key in [k for k, v in cfg.items() if v is MISSING]:
            del cfg[key]
        with open(self.cfg, "w") as fh:
            json.dump(cfg, fh)

    def run_cli(self, *extra, base_args=None):
        args = ["--out", self.tmp, "--config", self.cfg] + (base_args or []) + list(extra)
        return cj_extract.main(args, _test_base_url=self.url)

    def latest(self, prefix):
        dirs = sorted(d for d in os.listdir(self.tmp) if d.startswith(prefix + "_"))
        return os.path.join(self.tmp, dirs[-1])

    def all_text_in(self, folder):
        text = ""
        for root, _, files in os.walk(folder):
            for f in files:
                with open(os.path.join(root, f), encoding="utf-8-sig", errors="ignore") as fh:
                    text += fh.read()
        return text

    # ---- run -----------------------------------------------------------
    def test_run_paginates_filters_and_never_leaks_secrets(self):
        self.assertEqual(self.run_cli("run"), 0)
        out = self.latest("run")
        rows = read_csv(os.path.join(out, "products.csv"))
        raw = read_json(os.path.join(out, "products_raw.json"))
        meta = read_json(os.path.join(out, "run_meta.json"))
        self.assertEqual(len(raw), 250)                       # 230 + 20, multi-page, no duplicates
        # dropped: 25 virtual-only (i%10==0) + 2 real-but-unverified (i==5); unparseable (i==3) kept for review
        self.assertEqual(len(rows), 250 - 27)
        self.assertEqual(meta["dropped_by_reason"], {"factory_only_us": 25, "real_stock_but_not_verified": 2})
        self.assertTrue(any(r["needs_review"].startswith("variantInventories could not be parsed") for r in rows))
        for r in rows:
            self.assertTrue(r["five_day_assessment"].startswith("NOT_ASSESSED"))
            self.assertEqual(r["processing_time"], "NOT_AVAILABLE_IN_API_DOCS")
            self.assertTrue(r["specific_us_warehouse"].startswith("NOT_IN_LIST_DATA"))
        good = [r for r in rows if r["us_inventory_parse_ok"] == "True"][0]
        self.assertGreater(int(good["us_real_stock_reported_total"]), 0)
        text = self.all_text_in(out)
        for secret in (API_KEY, TOKEN, "REFRESH-SECRET-XYZ789"):
            self.assertNotIn(secret, text)
        self.assertIn("[REDACTED]", text)                     # the leaky raw field was scrubbed, not dropped
        self.assertTrue(all(t == TOKEN for t in State.seen_tokens if t))

    def test_verified_variant_can_be_made_optional(self):
        self.write_cfg({"require_verified_variant": False})
        self.run_cli("run")
        meta = read_json(os.path.join(self.latest("run"), "run_meta.json"))
        self.assertEqual(meta["dropped_by_reason"], {"factory_only_us": 25})

    def test_only_whitelisted_read_endpoints_are_called(self):
        self.run_cli("run")
        self.run_cli("enrich", "--ids", "C-KIT-P1")
        self.assertTrue(set(State.seen_paths) <= ALLOWED, set(State.seen_paths) - ALLOWED)

    def test_whitelist_blocks_other_endpoints(self):
        c = CJClient(API_KEY, base_url=self.url, min_interval=0, allow_test_server=True)
        with self.assertRaises(CJError):
            c.post("shopping/order/createOrderV2", {})
        with self.assertRaises(CJError):
            c.get("product/add", {})

    def test_rate_limit_429_is_retried(self):
        State.rate_limit_once = True
        self.assertEqual(self.run_cli("run"), 0)
        self.assertTrue(os.path.exists(os.path.join(self.latest("run"), "products.csv")))

    def test_points_exhausted_saves_partial_and_flags_incomplete(self):
        State.exhaust_after = 2
        self.run_cli("run")
        meta = read_json(os.path.join(self.latest("run"), "run_meta.json"))
        self.assertTrue(meta["incomplete"])
        self.assertIn("Insufficient API points", meta["incomplete_reason"])
        self.assertTrue(os.path.exists(os.path.join(self.latest("run"), "products.csv")))

    def test_local_budget_stops_before_overspending(self):
        self.run_cli("run", base_args=["--max-points", "100"])
        meta = read_json(os.path.join(self.latest("run"), "run_meta.json"))
        self.assertTrue(meta["incomplete"])
        self.assertLessEqual(meta["points_used_local_estimate"], 100)

    def test_too_many_categories_aborts_without_spending(self):
        self.write_cfg({"max_categories": 1})
        self.assertEqual(self.run_cli("run"), 1)
        self.assertEqual(State.list_calls, 0)

    def test_dry_run_requests_no_products(self):
        self.assertEqual(self.run_cli("run", "--dry-run"), 0)
        self.assertEqual(State.list_calls, 0)

    # ---- enrich --------------------------------------------------------
    def test_enrich_checks_every_eligible_variant_and_its_warehouse(self):
        self.assertEqual(self.run_cli("enrich", "--ids", "C-KIT-P1", "--zips", "10001"), 0)
        out = self.latest("enrich")
        prod = read_csv(os.path.join(out, "enrich_products.csv"))[0]
        self.assertEqual((prod["eligible_variants"], prod["variants_queried"],
                          prod["variants_us_area_reported"], prod["variants_not_queried"]),
                         ("2", "2", "2", "0"))                      # V1 and V3 eligible; V2 is virtual-only
        whs = read_csv(os.path.join(out, "enrich_variant_warehouses.csv"))
        self.assertEqual({(w["vid"], w["area"]) for w in whs},
                         {("C-KIT-P1-V1", "US-California"), ("C-KIT-P1-V3", "US-New Jersey")})
        fr = read_csv(os.path.join(out, "enrich_freight.csv"))
        self.assertEqual(len(fr), 2)
        self.assertEqual(fr[0]["logisticAging_raw"], "3-5")
        self.assertTrue(fr[0]["five_day_assessment"].startswith("NOT_ASSESSED"))
        self.assertNotIn(TOKEN, self.all_text_in(out))
        self.assertFalse(read_json(os.path.join(out, "enrich_meta.json"))["incomplete"])

    def test_enrich_max_variants_reports_what_was_not_checked(self):
        self.run_cli("enrich", "--ids", "C-KIT-P1", "--max-variants", "1")
        prod = read_csv(os.path.join(self.latest("enrich"), "enrich_products.csv"))[0]
        self.assertEqual((prod["variants_queried"], prod["variants_not_queried"]), ("1", "1"))
        self.assertIn("not queried", prod["needs_review"])

    def test_enrich_unparseable_inventory_is_flagged_not_silent(self):
        self.run_cli("enrich", "--ids", "C-KIT-BAD")
        prod = read_csv(os.path.join(self.latest("enrich"), "enrich_products.csv"))[0]
        self.assertEqual(prod["inventory_parse_ok"], "False")
        self.assertIn("NO conclusion", prod["needs_review"])

    def test_enrich_partial_is_marked_incomplete(self):
        State.exhaust_stock_after = 1
        self.run_cli("enrich", "--ids", "A-1,A-2,A-3")
        out = self.latest("enrich")
        meta = read_json(os.path.join(out, "enrich_meta.json"))
        self.assertTrue(meta["incomplete"])
        self.assertEqual(meta["not_processed"], ["A-3"])
        notes = [r["needs_review"] for r in read_csv(os.path.join(out, "enrich_products.csv"))]
        self.assertTrue(any("INCOMPLETE" in n for n in notes))

    def test_enrich_does_not_count_unconfirmed_warehouses_as_confirmed(self):
        self.run_cli("enrich", "--ids", "C-KIT-WH", "--max-variants", "4")
        out = self.latest("enrich")
        checks = {c["vid"]: c for c in read_csv(os.path.join(out, "enrich_variant_checks.csv"))}
        self.assertEqual(set(checks), {"WH-OK", "WH-E", "WH-CNONLY", "WH-FMT"})
        for c in checks.values():
            self.assertEqual(c["variant_query_attempted"], "True")
        self.assertEqual(checks["WH-OK"]["us_area_reported_with_real_stock"], "True")
        self.assertEqual(checks["WH-OK"]["us_area_labels"], "areaEn:US-California")
        for vid in ("WH-E", "WH-CNONLY", "WH-FMT"):
            self.assertEqual(checks[vid]["us_area_reported_with_real_stock"], "False", vid)
            self.assertIn("NOT reported", checks[vid]["needs_review"], vid)
        self.assertEqual(checks["WH-E"]["warehouse_parse_ok"], "False")       # empty answer
        self.assertEqual(checks["WH-FMT"]["warehouse_parse_ok"], "False")     # unexpected shape
        self.assertEqual(checks["WH-CNONLY"]["warehouse_parse_ok"], "True")   # well formed, but only China
        prod = read_csv(os.path.join(out, "enrich_products.csv"))[0]
        self.assertEqual((prod["variants_queried"], prod["variants_us_area_reported"]), ("4", "1"))
        self.assertIn("3 queried variants: no US area reported with real stock", prod["needs_review"])
        for vid in ("WH-E", "WH-CNONLY", "WH-FMT"):
            self.assertIn("freight not quoted", checks[vid]["needs_review"], vid)
        freight_calls = [path for method, path in State.seen_paths if path == "logistic/freightCalculate"]
        self.assertEqual(len(freight_calls), 1)
        freight = read_csv(os.path.join(out, "enrich_freight.csv"))
        self.assertEqual([r["vid"] for r in freight], ["WH-OK"])
        warehouses = read_csv(os.path.join(out, "enrich_variant_warehouses.csv"))
        wh_ok = next(r for r in warehouses if r["vid"] == "WH-OK")
        self.assertEqual(wh_ok["area_id"], "9")
        self.assertEqual(wh_ok["stock_ids"], "SUB-WH-OK")
        stock_details = json.loads(wh_ok["stock_details_raw"])
        self.assertEqual(stock_details[0]["stockId"], "SUB-WH-OK")
        self.assertEqual(stock_details[0]["inventory"], 5)


    def test_enrich_api_error_midway_keeps_partial_results(self):
        rc = self.run_cli("enrich", "--ids", "C-KIT-P1,C-KIT-ERR,C-KIT-P2")
        self.assertEqual(rc, 3)                                # incomplete exit code
        out = self.latest("enrich")
        meta = read_json(os.path.join(out, "enrich_meta.json"))
        self.assertTrue(meta["incomplete"])
        self.assertEqual(meta["not_processed"], ["C-KIT-P2"])
        prods = {r["cj_product_id"]: r for r in read_csv(os.path.join(out, "enrich_products.csv"))}
        self.assertEqual(prods["C-KIT-P1"]["variants_us_area_reported"], "2")   # finished product kept
        self.assertIn("INCOMPLETE", prods["C-KIT-ERR"]["needs_review"])
        checks = {c["vid"] for c in read_csv(os.path.join(out, "enrich_variant_checks.csv"))}
        self.assertIn("ERR-V1", checks)                        # variant done before the error is kept
        self.assertIn("ERR-V9", checks)                        # failing variant recorded as attempted
        self.assertTrue(read_csv(os.path.join(out, "enrich_freight.csv")))

    def test_run_api_error_midway_keeps_partial_results(self):
        State.fail_cat = "C-DEC"                               # HTTP 200, code 1600300 'Param error' (documented, request-specific): this category only
        rc = self.run_cli("run")
        self.assertEqual(rc, 3)                                # exit 3 stays: a category failed
        out = self.latest("run")
        meta = read_json(os.path.join(out, "run_meta.json"))
        self.assertFalse(meta["incomplete"])                   # but the run was NOT stopped
        recs = {c["id"]: c for c in meta["categories_processed"]}
        self.assertEqual((recs["C-DEC"]["status"], recs["C-KIT"]["status"]), ("failed", "complete"))
        self.assertIn("Param error", recs["C-DEC"]["failure"])
        self.assertEqual(len(read_json(os.path.join(out, "products_raw.json"))), 230)   # C-KIT in full
        self.assertTrue(read_csv(os.path.join(out, "products.csv")))
    # ---- budget under retries; partial pages; unexpected exceptions ---------
    def flaky_client(self, max_points):
        c = CJClient(API_KEY, base_url=self.url, min_interval=0, max_points=max_points,
                     sleep=lambda s: None, allow_test_server=True)
        c.authenticate()
        return c

    LIST_PARAMS = {"categoryId": "C-DEC", "countryCode": "US", "verifiedWarehouse": 1, "page": 1, "size": 100}

    def test_retry_after_lost_response_still_counts_the_lost_attempt(self):
        c = self.flaky_client(1000)
        State.drop_next = 1
        self.assertIsNotNone(c.get("product/listV2", self.LIST_PARAMS))
        self.assertEqual(State.list_calls, 2)                  # server processed it twice
        self.assertEqual(c.points_used, 100)                   # both attempts counted (2 x 50)

    def test_budget_ceiling_holds_across_retries(self):
        c = self.flaky_client(100)
        State.drop_next = 10
        from cj_client import BudgetReached
        with self.assertRaises(BudgetReached):
            c.get("product/listV2", self.LIST_PARAMS)
        self.assertEqual(State.list_calls, 2)                  # a third send would exceed 100
        self.assertEqual(c.points_used, 100)

    def test_rejected_attempts_are_counted_never_refunded(self):
        c = self.flaky_client(1000)
        State.rate_limit_once = True                           # HTTP 429 refusal, then success
        c.get("product/listV2", self.LIST_PARAMS)
        self.assertEqual(c.points_used, 100)                   # CJ has not said refused calls are free

    def test_run_keeps_pages_already_downloaded_when_a_later_page_fails(self):
        State.fail_cat, State.fail_page = "C-KIT", 2
        self.assertEqual(self.run_cli("run"), 3)
        out = self.latest("run")
        meta = read_json(os.path.join(out, "run_meta.json"))
        self.assertFalse(meta["incomplete"])                   # isolated to C-KIT
        recs = {c["id"]: c for c in meta["categories_processed"]}
        cat = recs["C-KIT"]
        self.assertEqual((cat["products_returned"], cat["pages_fetched"], cat["total_pages"], cat["complete"]),
                         (100, 1, 3, False))
        self.assertIn("Param error", cat["failure"])
        self.assertEqual(cat["status"], "failed")
        self.assertEqual(recs["C-DEC"]["status"], "complete")
        # C-KIT page 1 (100) and C-DEC page 1 (20); C-KIT page 2 failed and C-KIT is not requested again
        self.assertEqual(len(read_json(os.path.join(out, "products_raw.json"))), 120)
        self.assertEqual(State.list_calls, 3)
    def test_run_unexpected_exception_keeps_partial_results(self):
        real = cj_extract.fetch_page

        def explode_on_decor(client, st, cfg, page):           # a bug in the program itself, not a CJ answer
            if st["cat"]["category_id"] == "C-DEC":
                raise AttributeError("synthetic bug")
            return real(client, st, cfg, page)

        with mock.patch.object(cj_extract, "fetch_page", explode_on_decor):
            self.assertEqual(self.run_cli("run"), 3)
        out = self.latest("run")
        meta = read_json(os.path.join(out, "run_meta.json"))
        self.assertTrue(meta["incomplete"])                    # unknown errors are NEVER isolated
        self.assertIn("AttributeError", meta["incomplete_reason"])
        self.assertEqual(len(read_json(os.path.join(out, "products_raw.json"))), 100)   # C-KIT page 1 kept
        recs = self.categories_of(meta)
        self.assertEqual((recs["C-KIT"]["status"], recs["C-DEC"]["status"]), ("partial_run_stopped", "not_attempted"))
        self.assertIn("AttributeError", recs["C-DEC"]["failure"])
        self.assertEqual(recs["C-DEC"]["failure_scope"], "run_wide")
    def test_run_ctrl_c_saves_what_it_has(self):
        from unittest import mock
        real = cj_extract.fetch_page
        calls = {"n": 0}

        def interrupt_on_second(client, st, cfg, page):
            calls["n"] += 1
            if calls["n"] == 2:
                raise KeyboardInterrupt()
            return real(client, st, cfg, page)

        with mock.patch.object(cj_extract, "fetch_page", interrupt_on_second):
            self.assertEqual(self.run_cli("run"), 3)
        out = self.latest("run")
        meta = read_json(os.path.join(out, "run_meta.json"))
        self.assertIn("KeyboardInterrupt", meta["incomplete_reason"])
        self.assertEqual(len(read_json(os.path.join(out, "products_raw.json"))), 100)   # first page of C-KIT
        self.assertEqual([c["id"] for c in meta["categories_not_attempted"]], ["C-DEC"])

    def test_enrich_unexpected_exception_keeps_partial_results(self):
        real = cj_extract.analyze_variant_inventories
        calls = []

        def bug(raw, country):                       # a defect of the PROGRAM on the second product
            calls.append(1)
            if len(calls) == 2:
                raise AttributeError("synthetic program defect")
            return real(raw, country)
        with mock.patch.object(cj_extract, "analyze_variant_inventories", bug):
            rc = self.run_cli("enrich", "--ids", "C-KIT-P1,C-KIT-P2,C-KIT-P3")
        self.assertEqual(rc, 3)
        out = self.latest("enrich")
        meta = read_json(os.path.join(out, "enrich_meta.json"))
        self.assertIn("AttributeError", meta["incomplete_reason"])
        self.assertEqual(meta["not_processed"], ["C-KIT-P3"])
        prods = {r["cj_product_id"]: r for r in read_csv(os.path.join(out, "enrich_products.csv"))}
        self.assertEqual(prods["C-KIT-P1"]["variants_us_area_reported"], "2")
        self.assertIn("INCOMPLETE", prods["C-KIT-P2"]["needs_review"])
        self.assertIn("AttributeError", prods["C-KIT-P2"]["request_error"])

    # ---- credentials: destination, redirects, pacing -----------------------
    def test_production_server_is_fixed(self):
        for bad in ("https://evil.example/api2.0/v1",
                    "https://developers.cjdropshipping.com.evil.example/api2.0/v1",
                    "http://developers.cjdropshipping.com/api2.0/v1",
                    "http://127.0.0.1:9/api2.0/v1"):          # loopback is NOT allowed outside test mode
            with self.assertRaises(CJError, msg=bad):
                CJClient(API_KEY, base_url=bad)
        with self.assertRaises(CJError):                       # non-loopback never allowed, even in test mode
            CJClient(API_KEY, base_url="http://192.0.2.10/api2.0/v1", allow_test_server=True)
        CJClient(API_KEY)                                      # official URL is accepted

    def test_no_command_line_or_config_way_to_change_the_server(self):
        with self.assertRaises(SystemExit):
            cj_extract.build_parser().parse_args(["--base-url", "https://evil.example", "run"])
        self.write_cfg({"base_url": "https://evil.example/api2.0/v1"})   # unknown key: REJECTED, never used
        with contextlib.redirect_stderr(io.StringIO()) as err:
            self.assertEqual(self.run_cli("run", "--dry-run"), 1)
        self.assertIn("base_url", err.getvalue())
        self.assertEqual(State.seen_paths, [])                           # no request of any kind was made

    def test_redirects_are_blocked_and_token_not_forwarded(self):
        other_got = []

        class Other(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_GET(self):
                other_got.append(self.headers.get("CJ-Access-Token"))
                self.send_response(200)
                self.send_header("Content-Length", "0")
                self.end_headers()

        class Redirector(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_POST(self):
                self.rfile.read(int(self.headers.get("Content-Length", 0)))
                raw = json.dumps({"code": 200, "result": True, "data": {"accessToken": TOKEN}}).encode()
                self.send_response(200)
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)

            def do_GET(self):
                self.send_response(302)
                self.send_header("Location", f"http://127.0.0.1:{other.server_port}/steal")
                self.send_header("Content-Length", "0")
                self.end_headers()

        other = HTTPServer(("127.0.0.1", 0), Other)
        red = HTTPServer(("127.0.0.1", 0), Redirector)
        for s in (other, red):
            allow_local_server(s)
            self.addCleanup(ALLOWED_LOCAL_PORTS.discard, s.server_port)
            threading.Thread(target=s.serve_forever, daemon=True).start()
        try:
            c = CJClient(API_KEY, base_url=f"http://127.0.0.1:{red.server_port}/api2.0/v1", min_interval=0,
                         allow_test_server=True)
            c.authenticate()
            with self.assertRaises(CJError) as ctx:
                c.get("product/getCategory")
            self.assertIn("redirect", str(ctx.exception).lower())
            self.assertIsInstance(ctx.exception, CJGlobalError)       # a redirect always stops the whole run
            self.assertEqual(other_got, [])                    # the other host received nothing
        finally:
            for s in (other, red):
                s.shutdown()
                s.server_close()

    def test_production_pacing_floor_cannot_be_lowered(self):
        self.assertEqual(CJClient(API_KEY, min_interval=0).min_interval, MIN_INTERVAL_PRODUCTION)
        self.assertEqual(CJClient(API_KEY, min_interval=0.2).min_interval, MIN_INTERVAL_PRODUCTION)
        self.assertEqual(CJClient(API_KEY, min_interval=3).min_interval, 3)

    def test_bad_key_fails_cleanly_without_echoing_it(self):
        os.environ["CJ_API_KEY"] = "WRONG-KEY-000000"
        self.assertEqual(self.run_cli("run"), 1)
        self.assertNotIn("WRONG-KEY-000000", self.all_text_in(self.latest("run")))

    def test_redactor(self):
        r = Redactor()
        r.add("SUPERSECRET")
        self.assertEqual(r("a SUPERSECRET b"), "a [REDACTED] b")

    # =====================  FASE 1: configuration and limits  =====================
    def run_expecting_config_error(self, command="run", *extra):
        State.seen_paths = []
        before = set(os.listdir(self.tmp))
        with contextlib.redirect_stderr(io.StringIO()) as err:
            rc = self.run_cli(command, *extra)
        self.assertEqual(rc, 1)
        self.assertEqual(State.seen_paths, [], "no request may be made when the config is invalid")
        self.assertEqual(set(os.listdir(self.tmp)) - before, set(), "no output folder for a rejected config")
        return err.getvalue()

    def test_missing_max_points_stops_with_a_clear_message(self):
        self.write_cfg({"max_points": MISSING})
        msg = self.run_expecting_config_error("run")
        self.assertIn("max_points", msg)
        self.assertIn("falta", msg)

    def test_missing_max_pages_stops_with_a_clear_message(self):
        self.write_cfg({"max_pages_per_category": MISSING})
        msg = self.run_expecting_config_error("run")
        self.assertIn("max_pages_per_category", msg)

    def test_missing_limits_also_stop_enrich_and_dry_run(self):
        self.write_cfg({"max_points": MISSING})
        self.assertIn("max_points", self.run_expecting_config_error("enrich", "--ids", "C-KIT-P1"))
        self.assertIn("max_points", self.run_expecting_config_error("run", "--dry-run"))

    def test_no_config_file_does_not_fall_back_to_default_limits(self):
        with contextlib.redirect_stderr(io.StringIO()) as err:
            rc = cj_extract.main(["--out", self.tmp, "run"], _test_base_url=self.url)
        self.assertEqual(rc, 1)
        self.assertIn("max_pages_per_category", err.getvalue())
        self.assertIn("max_points", err.getvalue())
        self.assertEqual(State.seen_paths, [])

    def test_invalid_limit_values_are_rejected(self):
        bad = {"max_pages_per_category": [0, -1, 2.5, "2", True, None, 61, [2]],
               "max_points": [0, 5, -3500, 3500.5, "3500", True, None, 50001]}
        for key, values in bad.items():
            for value in values:
                with self.subTest(key=key, value=value):
                    self.write_cfg({key: value})
                    msg = self.run_expecting_config_error("run")
                    self.assertIn(key, msg)

    def test_limits_at_the_edges_are_accepted(self):
        for pages, points in ((1, 10), (60, 50000)):
            self.write_cfg({"max_pages_per_category": pages, "max_points": points})
            self.assertEqual(self.run_cli("run", "--dry-run"), 0, (pages, points))

    def test_page_size_bounds_the_pages_limit(self):
        self.write_cfg({"page_size": 10, "max_pages_per_category": 600})    # 6000 records / 10 = 600 pages max
        self.assertEqual(self.run_cli("run", "--dry-run"), 0)
        self.write_cfg({"page_size": 10, "max_pages_per_category": 601})
        self.assertIn("max_pages_per_category", self.run_expecting_config_error("run"))
        self.write_cfg({"page_size": 101})
        self.assertIn("page_size", self.run_expecting_config_error("run"))

    def test_cli_max_points_override_is_validated_and_recorded(self):
        with contextlib.redirect_stderr(io.StringIO()) as err:
            self.assertEqual(self.run_cli("run", "--dry-run", base_args=["--max-points", "5"]), 1)
        self.assertIn("max_points", err.getvalue())
        self.assertEqual(self.run_cli("run", "--dry-run", base_args=["--max-points", "400"]), 0)
        rec = read_json(os.path.join(self.latest("run"), "dry_run_plan.json"))["config_effective"]
        self.assertEqual(rec["values"]["max_points"], 400)
        self.assertEqual(rec["sources"]["max_points"], "cli")
        self.assertEqual(rec["cli_overrides"], {"max_points": 400})

    def test_unknown_config_key_is_rejected_so_typos_cannot_hide(self):
        self.write_cfg({"max_page_per_category": 2})                        # typo
        self.assertIn("max_page_per_category", self.run_expecting_config_error("run"))

    def test_invalid_json_or_missing_config_file_stop_cleanly(self):
        with open(self.cfg, "w") as fh:
            fh.write("{not json")
        self.assertIn("JSON", self.run_expecting_config_error("run"))
        os.remove(self.cfg)
        self.assertIn("configuracion", self.run_expecting_config_error("run"))

    def test_config_file_with_a_utf8_bom_is_accepted(self):
        self.write_cfg({})
        with open(self.cfg, "rb") as fh:
            body = fh.read()
        with open(self.cfg, "wb") as fh:
            fh.write(b"\xef\xbb\xbf" + body)
        self.assertEqual(self.run_cli("run", "--dry-run"), 0)

    def test_categories_command_spends_no_points_so_it_does_not_need_the_limits(self):
        self.write_cfg({"max_points": MISSING, "max_pages_per_category": MISSING})
        self.assertEqual(self.run_cli("categories"), 0)
        self.assertEqual(State.list_calls, 0)
        self.write_cfg({"max_points": 7})                                   # but a limit that IS present is checked
        self.assertIn("max_points", self.run_expecting_config_error("categories"))

    def test_the_real_project_config_files_are_valid(self):
        here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        for name in ("config.json", "config.example.json"):
            path = os.path.join(here, name)
            if not os.path.exists(path):
                continue
            cfg, sources = cj_extract.load_config(path)
            cj_extract.validate_config(cfg, sources, "run")
        with open(os.path.join(here, "config.json"), encoding="utf-8") as fh:
            real = json.load(fh)
        self.assertEqual((real["max_pages_per_category"], real["max_points"]), (2, 3500))

    def test_effective_config_is_saved_in_run_meta(self):
        self.assertEqual(self.run_cli("run"), 0)
        meta = read_json(os.path.join(self.latest("run"), "run_meta.json"))
        rec = meta["config_effective"]
        self.assertEqual(rec["tool_version"], cj_extract.TOOL_VERSION)
        self.assertEqual(rec["command"], "run")
        self.assertEqual(rec["values"]["max_pages_per_category"], 10)
        self.assertEqual(rec["values"]["max_points"], 15000)
        self.assertEqual(rec["values"]["page_size"], 100)                  # a default: it is recorded too
        self.assertEqual(rec["sources"]["max_points"], "config_file")
        self.assertEqual(rec["sources"]["page_size"], "default")
        with open(self.cfg, "rb") as fh:
            self.assertEqual(rec["config_file_sha256"], hashlib.sha256(fh.read()).hexdigest())
        self.assertEqual(rec["cli_overrides"], {})
        self.run_cli("enrich", "--ids", "C-KIT-P1")
        self.assertEqual(read_json(os.path.join(self.latest("enrich"), "enrich_meta.json"))
                         ["config_effective"]["values"]["max_points"], 15000)

    def test_meta_lists_selected_processed_and_not_attempted_categories(self):
        self.write_cfg({"category_rules": THREE_CATS, "max_points": 100})   # budget for 2 page requests only
        self.assertEqual(self.run_cli("run"), 3)
        meta = read_json(os.path.join(self.latest("run"), "run_meta.json"))
        self.assertEqual([c["id"] for c in meta["categories_selected"]], ["C-KIT", "C-DEC", "C-PET"])
        self.assertEqual([c["id"] for c in meta["categories_processed"]], ["C-KIT", "C-DEC"])
        not_attempted = meta["categories_not_attempted"]
        self.assertEqual([c["id"] for c in not_attempted], ["C-PET"])
        self.assertEqual(not_attempted[0]["status"], "not_attempted")
        self.assertIn("BudgetReached", not_attempted[0]["stopped_reason"])
        self.assertEqual(meta["category_summary"]["selected"], 3)
        self.assertEqual(meta["category_summary"]["not_attempted"], 1)

    def test_round_robin_gives_every_category_a_first_page_before_any_second_page(self):
        # budget = exactly 3 pages + 1: sequential order would have spent 3 pages on C-KIT and left the rest blank
        self.write_cfg({"category_rules": THREE_CATS, "max_points": 200})
        self.assertEqual(self.run_cli("run"), 3)
        meta = read_json(os.path.join(self.latest("run"), "run_meta.json"))
        by_id = {c["id"]: c for c in meta["categories_processed"]}
        self.assertEqual(set(by_id), {"C-KIT", "C-DEC", "C-PET"})           # all three were reached
        self.assertEqual((by_id["C-KIT"]["pages_fetched"], by_id["C-KIT"]["status"]), (2, "partial_run_stopped"))
        self.assertEqual((by_id["C-DEC"]["pages_fetched"], by_id["C-DEC"]["status"]), (1, "complete"))
        self.assertEqual((by_id["C-PET"]["pages_fetched"], by_id["C-PET"]["status"]), (1, "complete"))
        self.assertEqual(meta["categories_not_attempted"], [])
        self.assertLessEqual(meta["points_used_local_estimate"], 200)

    def test_a_large_category_cannot_consume_the_budget_of_the_others(self):
        self.write_cfg({"category_rules": THREE_CATS, "max_pages_per_category": 60, "max_points": 150})
        self.run_cli("run")
        meta = read_json(os.path.join(self.latest("run"), "run_meta.json"))
        self.assertEqual({c["id"] for c in meta["categories_processed"]}, {"C-KIT", "C-DEC", "C-PET"})

    def test_max_pages_per_category_is_respected_and_truncation_is_recorded(self):
        self.write_cfg({"max_pages_per_category": 2})
        self.assertEqual(self.run_cli("run"), 0)
        meta = read_json(os.path.join(self.latest("run"), "run_meta.json"))
        kit = next(c for c in meta["categories_processed"] if c["id"] == "C-KIT")
        self.assertEqual((kit["pages_fetched"], kit["total_pages"], kit["status"], kit["truncated_by_max_pages"]),
                         (2, 3, "truncated_by_max_pages", True))
        self.assertEqual(State.list_calls, 3)                               # C-KIT x2 + C-DEC x1
        self.assertTrue(any("max_pages_per_category" in w for w in meta["warnings"]))
        self.assertFalse(meta["incomplete"])
        self.assertEqual(len(read_json(os.path.join(self.latest("run"), "products_raw.json"))), 220)

    def test_failure_marks_untouched_categories_as_not_attempted(self):
        self.write_cfg({"category_rules": THREE_CATS})
        State.fail_cat, State.fail_code = "C-DEC", 1600001      # invalid token/key: affects the whole session
        self.assertEqual(self.run_cli("run"), 3)
        meta = read_json(os.path.join(self.latest("run"), "run_meta.json"))
        status = {c["id"]: c["status"] for c in meta["categories_processed"] + meta["categories_not_attempted"]}
        self.assertEqual(status, {"C-KIT": "partial_run_stopped", "C-DEC": "failed", "C-PET": "not_attempted"})
        self.assertIn("1600001", meta["categories_not_attempted"][0]["stopped_reason"])
    def test_a_complete_run_records_every_category_as_processed(self):
        self.write_cfg({"category_rules": THREE_CATS})
        self.assertEqual(self.run_cli("run"), 0)
        meta = read_json(os.path.join(self.latest("run"), "run_meta.json"))
        self.assertEqual(meta["categories_not_attempted"], [])
        self.assertEqual([c["status"] for c in meta["categories_processed"]], ["complete"] * 3)

    # =====================  FASE 2: estimate and control of points  =====================
    def run_log(self, prefix="run"):
        with open(os.path.join(self.latest(prefix), "run.log"), encoding="utf-8") as fh:
            return fh.read()

    def test_dry_run_computes_the_worst_case_not_just_50_per_category(self):
        self.write_cfg({"category_rules": THREE_CATS, "max_pages_per_category": 4, "max_points": 5000})
        self.assertEqual(self.run_cli("run", "--dry-run"), 0)
        plan = read_json(os.path.join(self.latest("run"), "dry_run_plan.json"))["plan"]
        self.assertEqual(plan["max_page_requests"], 12)                     # 3 categories x 4 pages
        self.assertEqual(plan["worst_case_points_no_retries"], 600)         # NOT 3 x 50
        self.assertFalse(plan["exceeds_budget"])
        self.assertEqual((plan["headroom_points_in_local_counter"], plan["headroom_attempts_in_local_counter"]),
                         (4400, 88))
        self.assertEqual(State.list_calls, 0)
        self.assertNotIn("at least", self.run_log())

    def test_dry_run_warns_that_a_plan_over_budget_is_not_safe(self):
        self.write_cfg({"category_rules": THREE_CATS, "max_pages_per_category": 10, "max_points": 500})
        self.assertEqual(self.run_cli("run", "--dry-run"), 0)
        plan = read_json(os.path.join(self.latest("run"), "dry_run_plan.json"))["plan"]
        self.assertEqual(plan["worst_case_points_no_retries"], 1500)
        self.assertTrue(plan["exceeds_budget"])
        self.assertEqual(plan["status"], "NOT_SAFE_EXCEEDS_BUDGET")
        self.assertEqual(plan["shortfall_points"], 1000)
        # 500 points = 10 page requests = 3 rounds for 3 categories + 1 category with a 4th page
        self.assertEqual(plan["if_budget_runs_out"], {"affordable_page_requests": 10, "pages_for_every_category": 3,
                                                      "categories_getting_one_more_page": 1,
                                                      "categories_never_attempted": 0})
        log = self.run_log()
        self.assertIn("PLAN NOT SAFE", log)
        self.assertNotIn("fits the local counter", log)
        self.assertEqual(State.list_calls, 0)

    def test_dry_run_reports_categories_that_would_never_be_attempted(self):
        self.write_cfg({"category_rules": THREE_CATS, "max_pages_per_category": 2, "max_points": 100})
        self.run_cli("run", "--dry-run")
        cov = read_json(os.path.join(self.latest("run"), "dry_run_plan.json"))["plan"]["if_budget_runs_out"]
        self.assertEqual((cov["pages_for_every_category"], cov["categories_getting_one_more_page"],
                          cov["categories_never_attempted"]), (0, 2, 1))

    def test_dry_run_within_budget_is_not_called_safe_either(self):
        self.write_cfg({"category_rules": THREE_CATS, "max_pages_per_category": 2, "max_points": 3500})
        self.run_cli("run", "--dry-run")
        plan = read_json(os.path.join(self.latest("run"), "dry_run_plan.json"))["plan"]
        self.assertEqual(plan["status"], "WORST_CASE_FITS_LOCAL_COUNTER")
        log = self.run_log()
        self.assertIn("NOT the absolute maximum", log)
        self.assertNotIn("PLAN NOT SAFE", log)
        self.assertNotIn("Within the local budget", log)

    def test_casa_nova_configuration_33_categories_2_pages_3500_points(self):
        plan = cj_extract.plan_worst_case(33, {"max_pages_per_category": 2, "max_points": 3500})
        self.assertEqual(plan["worst_case_points_no_retries"], 3300)
        self.assertFalse(plan["exceeds_budget"])
        self.assertEqual((plan["headroom_points_in_local_counter"], plan["headroom_attempts_in_local_counter"]),
                         (200, 4))
        old_default = cj_extract.plan_worst_case(33, {"max_pages_per_category": 60, "max_points": 15000})
        self.assertEqual(old_default["worst_case_points_no_retries"], 99000)
        self.assertTrue(old_default["exceeds_budget"])
        self.assertEqual(old_default["if_budget_runs_out"]["pages_for_every_category"], 9)   # 300 pages / 33

    def test_real_run_over_budget_warns_and_records_the_plan(self):
        self.write_cfg({"category_rules": THREE_CATS, "max_pages_per_category": 10, "max_points": 400})
        self.run_cli("run")
        meta = read_json(os.path.join(self.latest("run"), "run_meta.json"))
        self.assertTrue(meta["plan"]["exceeds_budget"])
        self.assertTrue(any("exceeds the budget" in w for w in meta["warnings"]))
        self.assertIn("PLAN NOT SAFE", self.run_log())

    def test_meta_documents_the_limits_of_the_local_counter(self):
        self.run_cli("run")
        notes = " ".join(read_json(os.path.join(self.latest("run"), "run_meta.json"))["points_counter_notes"])
        for phrase in ("ESTIMATE", "NEVER refunded", "not quantified", "starts at 0"):
            self.assertIn(phrase, notes)

    def test_api_error_answered_with_http_200_stays_counted(self):
        c = self.flaky_client(1000)
        State.fail_cat = "C-DEC"
        with self.assertRaises(CJError):
            c.get("product/listV2", self.LIST_PARAMS)
        self.assertEqual(c.points_used, 50)                    # not refunded: CJ may have charged it

    def test_server_error_attempts_stay_counted(self):
        c = self.flaky_client(1000)
        State.drop_next = 2                                    # two lost responses, then success
        c.get("product/listV2", self.LIST_PARAMS)
        self.assertEqual(c.points_used, 150)

    # ---- pointsInfo ----------------------------------------------------------
    def test_points_info_is_saved_as_received_in_run_meta(self):
        State.emit_points = True
        self.assertEqual(self.run_cli("run"), 0)
        pts = read_json(os.path.join(self.latest("run"), "run_meta.json"))["points"]
        self.assertGreater(pts["responses_with_valid_points_info"], 0)
        self.assertEqual(pts["responses_without_points_info"], 0)
        self.assertEqual(pts["points_info_first"], {"usedToday": 0, "remaining": 50000, "total": 50000})
        last = pts["points_info_last"]
        self.assertEqual(last["total"], 50000)
        self.assertEqual(last["usedToday"], State.server_used)
        self.assertEqual(pts["server_remaining_last_numeric"], 50000 - State.server_used)
        # 5 list pages (3 + 1 + 1) = 250 points: server and local counters agree over the same interval
        self.assertEqual(pts["server_used_today_change_first_to_last"], pts["local_estimate_change_first_to_last"])
        self.assertFalse(pts["server_change_exceeds_local_change"])

    def test_nothing_is_invented_when_cj_sends_no_points_info(self):
        self.assertEqual(self.run_cli("run"), 0)
        pts = read_json(os.path.join(self.latest("run"), "run_meta.json"))["points"]
        self.assertEqual(pts["responses_with_valid_points_info"], 0)
        self.assertGreater(pts["responses_without_points_info"], 0)
        for key in ("points_info_first", "points_info_last", "server_remaining_last_numeric",
                    "server_used_today_change_first_to_last", "server_change_exceeds_local_change"):
            self.assertIsNone(pts[key], key)

    def test_points_info_in_an_unexpected_place_is_ignored_not_guessed(self):
        c = self.flaky_client(1000)                            # authenticates first, with no pointsInfo
        State.emit_points, State.points_info_in_data = True, True
        c.get("product/getCategory")
        self.assertEqual(c.points_summary()["responses_with_valid_points_info"], 0)
        self.assertIsNone(c.server_remaining)

    def test_points_info_on_an_http_429_body_is_recorded(self):
        c = self.flaky_client(1000)
        State.emit_points = True
        State.exhaust_after = 0
        State.server_used = 49950              # the simulated meter adds this call's 50 -> usedToday == total, as CJ's 429 body
        from cj_client import PointsExhausted
        with self.assertRaises(PointsExhausted):
            c.get("product/listV2", self.LIST_PARAMS)
        self.assertEqual(c.points_summary()["points_info_last"]["remaining"], 0)
        self.assertEqual(c.points_used, 50)                    # counted: no refund without CJ documentation

    def test_call_is_not_sent_when_cj_reports_fewer_points_than_it_costs(self):
        from cj_client import ServerPointsLow
        State.emit_points, State.points_total = True, 130      # auth: 0 used; each list page uses 50
        c = self.flaky_client(1000)
        c.get("product/listV2", self.LIST_PARAMS)              # server_used 50, remaining 80
        c.get("product/listV2", self.LIST_PARAMS)              # server_used 100, remaining 30
        with self.assertRaises(ServerPointsLow):
            c.get("product/listV2", self.LIST_PARAMS)          # 30 < 50: must NOT be sent
        self.assertEqual(State.list_calls, 2)
        c.get("product/stock/getInventoryByPid", {"pid": "C-KIT-P1"})   # 30 >= 10: still allowed

    def test_run_stops_cleanly_when_cj_reports_too_few_points(self):
        State.emit_points, State.points_total = True, 120
        self.write_cfg({"category_rules": THREE_CATS})
        self.assertEqual(self.run_cli("run"), 3)
        meta = read_json(os.path.join(self.latest("run"), "run_meta.json"))
        self.assertIn("ServerPointsLow", meta["incomplete_reason"])
        self.assertEqual(State.list_calls, 2)
        self.assertEqual([c["id"] for c in meta["categories_not_attempted"]], ["C-PET"])

    def test_malformed_points_info_is_kept_raw_and_never_used_to_stop(self):
        State.emit_points = True
        State.points_info_override = {"usedToday": "many", "remaining": "lots", "total": None}
        self.assertEqual(self.run_cli("run"), 0)
        pts = read_json(os.path.join(self.latest("run"), "run_meta.json"))["points"]
        self.assertIsNone(pts["points_info_last"])             # invalid: ignored, not stored as a reading
        self.assertEqual(pts["points_info_invalid_samples"][0]["raw"], State.points_info_override)
        self.assertGreater(pts["responses_with_invalid_points_info"], 0)
        self.assertIsNone(pts["server_remaining_last_numeric"])
        self.assertIsNone(pts["server_change_exceeds_local_change"])

    def test_server_meter_moving_more_than_the_local_counter_is_flagged(self):
        State.emit_points = True
        State.extra_use_after_first_list = 500                 # another consumer of the same account
        self.assertEqual(self.run_cli("run"), 0)
        pts = read_json(os.path.join(self.latest("run"), "run_meta.json"))["points"]
        self.assertTrue(pts["server_change_exceeds_local_change"])
        self.assertGreater(pts["server_used_today_change_first_to_last"], pts["local_estimate_change_first_to_last"])
        self.assertIn("another process", " ".join(pts["notes"]))

    def test_dry_run_plan_includes_points_info_when_cj_sends_it(self):
        State.emit_points = True
        self.run_cli("run", "--dry-run")
        plan = read_json(os.path.join(self.latest("run"), "dry_run_plan.json"))
        self.assertEqual(plan["points"]["points_info_last"]["total"], 50000)
        self.assertEqual(plan["plan"]["server_remaining_reported"], 50000)

    def test_enrich_meta_also_records_the_points_summary(self):
        State.emit_points = True
        self.run_cli("enrich", "--ids", "C-KIT-P1")
        meta = read_json(os.path.join(self.latest("enrich"), "enrich_meta.json"))
        self.assertGreater(meta["points"]["responses_with_valid_points_info"], 0)
        self.assertIn("NEVER refunded", " ".join(meta["points_counter_notes"]))

    # (the old refund/snapshot test was removed on purpose: nothing is refunded any more)

    # =====================  FASE 3: pagination that cannot be verified  =====================
    def run_quirk(self, mode, cat="C-KIT", extra=None):
        State.page_quirk = (cat, mode)
        self.write_cfg(extra or {})
        rc = self.run_cli("run")
        out = self.latest("run")
        meta = read_json(os.path.join(out, "run_meta.json"))
        recs = {c["id"]: c for c in meta["categories_processed"] + meta["categories_not_attempted"]}
        return rc, meta, recs, out

    def test_total_pages_missing_null_zero_or_invalid_is_pagination_unverified(self):
        for mode in TP_QUIRKS:
            with self.subTest(mode=mode):
                State.list_calls = 0
                rc, meta, recs, out = self.run_quirk(mode)
                kit = recs["C-KIT"]
                self.assertEqual(rc, 3)
                self.assertEqual((kit["status"], kit["pagination"]), ("pagination_unverified", "unverified"))
                self.assertFalse(kit["complete"])
                self.assertIn("totalPages", kit["pagination_reason"])
                self.assertEqual(kit["pages_fetched"], 1)
                self.assertEqual(State.list_calls, 2, "C-KIT page 1 and C-DEC page 1 only: no page 2 of C-KIT")
                self.assertFalse(meta["pagination_verified"])
                self.assertEqual([c["id"] for c in meta["pagination_unverified_categories"]], ["C-KIT"])
                self.assertEqual(recs["C-DEC"]["status"], "complete")          # the others are unaffected
                self.assertEqual(len(read_json(os.path.join(out, "products_raw.json"))), 120)   # kept, not lost
                self.assertFalse(meta["incomplete"])                  # no exception: it is "unverified", not "failed"

    def test_numeric_strings_and_floats_are_not_converted(self):
        _, _, recs, _ = self.run_quirk("tp_string")
        self.assertEqual(recs["C-KIT"]["total_pages_raw"], "3")                # kept exactly as CJ sent it
        self.assertEqual(recs["C-KIT"]["status"], "pagination_unverified")
        State.list_calls = 0
        _, _, recs, _ = self.run_quirk("tp_float")
        self.assertEqual(recs["C-KIT"]["status"], "pagination_unverified")

    def test_confirmed_pagination_is_complete(self):
        rc, meta, recs, _ = self.run_quirk(None)
        self.assertEqual(rc, 0)
        self.assertEqual((recs["C-KIT"]["status"], recs["C-KIT"]["pagination"], recs["C-KIT"]["pages_fetched"],
                          recs["C-KIT"]["total_pages"]), ("complete", "confirmed_complete", 3, 3))
        self.assertTrue(meta["pagination_verified"])
        self.assertEqual(meta["pagination_unverified_categories"], [])

    def test_empty_category_with_zero_counters_is_empty_confirmed(self):
        for mode in ("empty_zero", "empty_zero_content_list"):
            with self.subTest(mode=mode):
                rc, meta, recs, _ = self.run_quirk(mode, cat="C-DEC")
                self.assertEqual(rc, 0)
                self.assertEqual((recs["C-DEC"]["status"], recs["C-DEC"]["products_returned"]), ("empty_confirmed", 0))
                self.assertTrue(recs["C-DEC"]["complete"])
                self.assertTrue(meta["pagination_verified"])

    def test_empty_answer_without_zero_counters_is_unverified(self):
        for mode in ("empty_no_counters", "empty_positive_counters", "empty_conflicting_counters"):
            with self.subTest(mode=mode):
                rc, meta, recs, _ = self.run_quirk(mode, cat="C-DEC")
                self.assertEqual(rc, 3)
                self.assertEqual(recs["C-DEC"]["status"], "pagination_unverified")
                self.assertFalse(meta["pagination_verified"])

    def test_empty_page_before_the_declared_end_is_unverified(self):
        rc, meta, recs, _ = self.run_quirk("empty_page_2")
        self.assertEqual(rc, 3)
        self.assertEqual(recs["C-KIT"]["status"], "pagination_unverified")
        self.assertIn("no products", recs["C-KIT"]["pagination_reason"])
        self.assertEqual(State.list_calls, 3)                                   # no page 3 was requested

    def test_malformed_answers_are_isolated_as_invalid_response(self):
        for mode in ("content_missing", "content_not_list", "entry_not_dict", "productlist_not_list",
                     "productlist_missing", "data_null"):
            with self.subTest(mode=mode):
                State.list_calls = 0
                rc, meta, recs, out = self.run_quirk(mode, cat="C-DEC", extra={"category_rules": THREE_CATS})
                self.assertEqual(rc, 3)                        # exit 3 although the other categories are fine
                self.assertEqual((recs["C-DEC"]["status"], recs["C-DEC"]["pagination"]),
                                 ("invalid_response", "invalid_response"))
                self.assertEqual(recs["C-DEC"]["failure_scope"], "category_only")
                self.assertFalse(meta["incomplete"])           # the run was not stopped
                self.assertEqual([c["id"] for c in meta["invalid_response_categories"]], ["C-DEC"])
                self.assertEqual((recs["C-KIT"]["status"], recs["C-PET"]["status"]), ("complete", "complete"))
                self.assertEqual(State.list_calls, 5)          # KIT 3 pages + DEC 1 (invalid, not retried) + PET 1
                self.assertEqual(len(read_json(os.path.join(out, "products_raw.json"))), 235)   # 230 + 5
    def test_a_page_that_only_repeats_known_products_stops_the_category(self):
        rc, meta, recs, out = self.run_quirk("repeat_page")
        kit = recs["C-KIT"]
        self.assertEqual(rc, 3)
        self.assertEqual(kit["status"], "pagination_unverified")
        self.assertIn("repeated", kit["pagination_reason"])
        self.assertEqual((kit["pages_requested"], kit["pages_fetched"]), (2, 1))
        self.assertEqual(State.list_calls, 3)                                   # KIT p1, DEC p1, KIT p2 (repeat); no p3
        self.assertEqual(len(read_json(os.path.join(out, "products_raw.json"))), 120)   # duplicates not stored again

    def test_repeat_detection_needs_stable_ids(self):
        self.assertEqual(cj_extract._stable_ids([{"id": "a"}, {"id": 7}]), {"a", 7})
        for bad in ([{"id": "a"}, {"name": "no id"}], [{"id": True}], [{"id": ""}], [{"id": None}], ["x"],
                    [{"id": ["a"]}]):
            self.assertIsNone(cj_extract._stable_ids(bad), bad)

        class Fake:
            calls = 0
            max_points = 10 ** 6
            def __init__(self, pages):
                self.pages = list(pages)
            def get(self, path, params):
                self.calls += 1
                return self.pages.pop(0)
        def resp(products, tp=5, tr=500):
            return {"content": [{"productList": products}], "totalPages": tp, "totalRecords": tr}
        cfg = dict(cj_extract.DEFAULT_CONFIG, max_pages_per_category=5, max_points=3500)
        cat = {"first": "a", "second": "b", "third": "c", "category_id": "X"}
        # pages WITHOUT ids that look identical must NOT be called a repeat (cannot be compared)
        st = cj_extract.new_category_state(cat)
        fake = Fake([resp([{"name": "p"}]), resp([{"name": "p"}])])
        cj_extract.fetch_page(fake, st, cfg, 1)
        cj_extract.fetch_page(fake, st, cfg, 2)
        self.assertEqual((st["pagination"], len(st["products"])), ("in_progress", 2))
        # pages WITH the same ids are a repeat
        st = cj_extract.new_category_state(cat)
        fake = Fake([resp([{"id": "a"}, {"id": "b"}]), resp([{"id": "b"}, {"id": "a"}])])
        cj_extract.fetch_page(fake, st, cfg, 1)
        cj_extract.fetch_page(fake, st, cfg, 2)
        self.assertEqual((st["pagination"], len(st["products"])), ("unverified", 2))
        # one NEW id on the page means it is not a repeat
        st = cj_extract.new_category_state(cat)
        fake = Fake([resp([{"id": "a"}, {"id": "b"}]), resp([{"id": "b"}, {"id": "c"}])])
        cj_extract.fetch_page(fake, st, cfg, 1)
        cj_extract.fetch_page(fake, st, cfg, 2)
        self.assertEqual((st["pagination"], len(st["products"])), ("in_progress", 4))

    def test_when_nothing_can_be_verified_each_category_costs_one_page_only(self):
        State.page_quirk = (None, "tp_absent")                  # every category affected
        self.write_cfg({"category_rules": THREE_CATS, "max_pages_per_category": 10})
        self.assertEqual(self.run_cli("run"), 3)
        self.assertEqual(State.list_calls, 3)                   # one request per category, then nothing
        meta = read_json(os.path.join(self.latest("run"), "run_meta.json"))
        self.assertEqual(meta["category_summary"]["pagination_unverified"], 3)

    def test_truncation_by_max_pages_with_confirmed_total_is_not_unverified(self):
        rc, meta, recs, _ = self.run_quirk(None, extra={"max_pages_per_category": 2})
        self.assertEqual(rc, 0)
        self.assertEqual((recs["C-KIT"]["status"], recs["C-KIT"]["pagination"]),
                         ("truncated_by_max_pages", "truncated_confirmed"))
        self.assertTrue(meta["pagination_verified"])

    def test_total_pages_missing_on_the_last_allowed_page_is_still_unverified(self):
        class Fake:
            calls = 0
            def get(self, path, params):
                return {"content": [{"productList": [{"id": "z"}]}], "totalRecords": 3}
        st = cj_extract.new_category_state({"first": "a", "second": "b", "third": "c", "category_id": "X"})
        cj_extract.fetch_page(Fake(), st, dict(cj_extract.DEFAULT_CONFIG, max_pages_per_category=1, max_points=3500), 1)
        self.assertEqual(st["pagination"], "unverified")        # not 'truncated': we do not know there are more

    # =====================  FASE 3: points, outcomes and pointsInfo  =====================
    def test_requests_and_points_are_reported_separately_by_outcome(self):
        c = self.flaky_client(1000)
        State.rate_limit_once = True
        c.get("product/listV2", self.LIST_PARAMS)
        s = c.points_summary()
        self.assertEqual(s["requests"]["attempted"], 3)         # auth + refused + accepted
        self.assertEqual(s["requests"]["by_outcome"], {"success": 2, "http_429": 1})
        self.assertEqual(s["points_local_estimate"]["by_outcome"], {"success": 50, "http_429": 50})
        self.assertEqual(s["local_estimate_total"], 100)
        self.assertIn("ESTIMATE", s["points_local_estimate"]["note"])

    def test_every_kind_of_failed_attempt_is_counted_and_labelled(self):
        from cj_client import PointsExhausted
        cases = (("reject403", 403, "http_auth_rejected"), ("reject400", 400, "http_4xx_rejected"))
        for name, status, outcome in cases:
            with self.subTest(name):
                c = self.flaky_client(1000)
                State.reject_status_once = status
                with self.assertRaises(CJError):
                    c.get("product/listV2", self.LIST_PARAMS)
                self.assertEqual(c.points_used, 50)
                self.assertEqual(c.points_summary()["requests"]["by_outcome"].get(outcome), 1)
        c = self.flaky_client(1000)
        State.server_error_once = True
        c.get("product/listV2", self.LIST_PARAMS)
        self.assertEqual((c.points_used, c.points_summary()["requests"]["by_outcome"]["server_error"]), (100, 1))
        c = self.flaky_client(1000)
        State.fail_cat = "C-DEC"                                # HTTP 200 with result=false
        with self.assertRaises(CJError):
            c.get("product/listV2", self.LIST_PARAMS)
        self.assertEqual((c.points_used, c.points_summary()["requests"]["by_outcome"]["api_error_http200"]), (50, 1))
        State.fail_cat = None
        c = CJClient(API_KEY, base_url=self.url, min_interval=0, max_points=1000, max_retries=0,
                     sleep=lambda s: None, allow_test_server=True)
        c.authenticate()
        State.drop_next = 1                                     # response lost, no retries allowed
        with self.assertRaises(CJError):
            c.get("product/listV2", self.LIST_PARAMS)
        self.assertEqual((c.points_used, c.points_summary()["requests"]["by_outcome"]["network_error"]), (50, 1))

    def test_no_pointsinfo_means_local_only_and_the_local_limit_still_applies(self):
        self.write_cfg({"category_rules": THREE_CATS, "max_points": 100})
        self.assertEqual(self.run_cli("run"), 3)
        meta = read_json(os.path.join(self.latest("run"), "run_meta.json"))
        self.assertEqual(meta["points"]["budget_verification"], "local_only_no_pointsinfo")
        self.assertLessEqual(meta["points_used_local_estimate"], 100)           # the local ceiling was enforced
        self.assertEqual(State.list_calls, 2)
        self.assertIn("LOCAL ESTIMATE only", self.run_log())

    def test_plentiful_pointsinfo_does_not_loosen_the_local_limit(self):
        State.emit_points = True
        self.write_cfg({"category_rules": THREE_CATS, "max_points": 100})
        self.assertEqual(self.run_cli("run"), 3)
        self.assertEqual(State.list_calls, 2)
        meta = read_json(os.path.join(self.latest("run"), "run_meta.json"))
        self.assertEqual(meta["points"]["budget_verification"], "local_and_cj_reported")

    def test_invalid_points_info_is_ignored_with_a_warning_and_balance_unknown(self):
        bad_values = {"not_an_object": "plenty", "list": [1, 2], "missing_remaining": {"usedToday": 1, "total": 5},
                      "negative": {"usedToday": 1, "remaining": -5, "total": 100},
                      "string_remaining": {"usedToday": 1, "remaining": "99", "total": 100},
                      "bool_remaining": {"usedToday": 1, "remaining": True, "total": 100},
                      "nan": {"usedToday": 1, "remaining": float("nan"), "total": 100},
                      "remaining_gt_total": {"usedToday": 1, "remaining": 500, "total": 100},
                      "used_gt_total": {"usedToday": 500, "remaining": 1, "total": 100},
                      "null_total": {"usedToday": 1, "remaining": 5, "total": None},
                      "empty": {}}
        for name, raw in bad_values.items():
            with self.subTest(name):
                State.emit_points, State.points_info_raw = True, raw
                c = self.flaky_client(1000)
                with self.assertLogs("cj", level="WARNING") as logs:
                    c.get("product/getCategory")
                self.assertTrue(any("invalid pointsInfo" in m for m in logs.output))
                s = c.points_summary()
                self.assertIsNone(c.server_remaining)
                self.assertIsNone(s["server_remaining_last_numeric"])
                self.assertIsNone(s["points_info_last"])
                self.assertGreater(s["responses_with_invalid_points_info"], 0)
                self.assertEqual(s["budget_verification"], "local_only_pointsinfo_invalid")
                # an invalid balance of 0 must not stop a call (and a "huge" one must not allow more than max_points)
                c.get("product/listV2", self.LIST_PARAMS)

    def test_an_old_remaining_is_never_reused(self):
        c = self.flaky_client(1000)
        State.emit_points = True
        c.get("product/getCategory")
        self.assertEqual(c.server_remaining, 50000)
        State.emit_points = False                               # the next answer has no pointsInfo at all
        c.get("product/getCategory")
        self.assertIsNone(c.server_remaining)
        self.assertIsNone(c.points_summary()["server_remaining_last_numeric"])
        State.emit_points = True
        c.get("product/getCategory")
        self.assertEqual(c.server_remaining, 50000)
        c2 = CJClient(API_KEY, base_url=self.url, min_interval=0, max_points=1000, max_retries=0,
                      sleep=lambda s: None, allow_test_server=True)
        c2.authenticate()
        c2.get("product/getCategory")
        self.assertEqual(c2.server_remaining, 50000)
        State.drop_next = 1                                     # next attempt gets no answer at all
        with self.assertRaises(CJError):
            c2.get("product/listV2", self.LIST_PARAMS)
        self.assertIsNone(c2.server_remaining)                  # the earlier balance is not carried over

    def test_stale_low_remaining_cannot_block_after_an_unreadable_answer(self):
        State.emit_points, State.points_total = True, 130
        c = self.flaky_client(1000)
        c.get("product/listV2", self.LIST_PARAMS)               # remaining 80
        State.omit_points_info_after = State.list_calls         # the next answers carry no pointsInfo
        c.get("product/listV2", self.LIST_PARAMS)
        c.get("product/listV2", self.LIST_PARAMS)               # allowed: the balance is unknown, not '30'
        self.assertEqual(State.list_calls, 3)

    def test_discrepancy_server_greater_is_registered_loudly(self):
        State.emit_points = True
        State.extra_use_after_first_list = 500
        self.assertEqual(self.run_cli("run"), 0)
        meta = read_json(os.path.join(self.latest("run"), "run_meta.json"))
        pts = meta["points"]
        self.assertEqual(pts["discrepancy_direction"], "server_greater")
        self.assertEqual(pts["difference_server_minus_local"], 500)
        self.assertTrue(any("CJ's meter moved more" in w for w in meta["warnings"]))
        self.assertIn("CJ's meter moved more", self.run_log())

    def test_discrepancy_local_greater_and_equal_are_registered(self):
        c = self.flaky_client(1000)
        State.emit_points, State.no_charge_on_429 = True, True
        c.get("product/getCategory")
        State.rate_limit_once = True                            # the simulated CJ meter does not charge the refused call
        c.get("product/listV2", self.LIST_PARAMS)
        s = c.points_summary()
        self.assertEqual(s["discrepancy_direction"], "local_greater")
        self.assertEqual(s["difference_server_minus_local"], -50)
        State.no_charge_on_429 = False
        State.server_used = 0                                   # reset BEFORE the client authenticates (first snapshot)
        c = self.flaky_client(1000)
        c.get("product/listV2", self.LIST_PARAMS)
        self.assertEqual(c.points_summary()["discrepancy_direction"], "equal")

    def test_no_discrepancy_verdict_without_two_valid_readings(self):
        c = self.flaky_client(1000)
        c.get("product/listV2", self.LIST_PARAMS)
        s = c.points_summary()
        self.assertIsNone(s["discrepancy_direction"])
        self.assertIsNone(s["difference_server_minus_local"])
        self.assertEqual(s["budget_verification"], "local_only_no_pointsinfo")

    def test_summary_separates_what_cj_reported_from_the_local_estimate(self):
        State.emit_points = True
        self.assertEqual(self.run_cli("run"), 0)
        pts = read_json(os.path.join(self.latest("run"), "run_meta.json"))["points"]
        self.assertEqual(pts["points_local_estimate"]["total"], pts["local_estimate_total"])
        self.assertEqual(pts["requests"]["attempted"], pts["requests"]["by_outcome"]["success"])
        self.assertIsNotNone(pts["server_used_today_change_first_to_last"])     # CJ-reported
        self.assertTrue(any("never confirms" in n or "does not confirm" in n for n in pts["notes"]))

    # =====================  FASE 3: budget wording  =====================
    def test_plan_states_that_the_worst_case_is_not_the_absolute_maximum(self):
        plan = cj_extract.plan_worst_case(33, {"max_pages_per_category": 2, "max_points": 3500})
        self.assertFalse(plan["worst_case_is_absolute_maximum"])
        self.assertNotIn("worst_case_if_every_page_retried", plan)               # no false precision
        self.assertEqual(plan["status"], "WORST_CASE_FITS_LOCAL_COUNTER")
        text = " ".join(plan["unquantified_risks"]).lower()
        for word in ("retries", "errors", "additional charges", "not quantified"):
            self.assertIn(word, text)
        self.write_cfg({"category_rules": THREE_CATS, "max_pages_per_category": 2})
        self.run_cli("run", "--dry-run")
        log = self.run_log()
        self.assertIn("NOT QUANTIFIED", log)
        self.assertNotIn("Within the local budget", log)
        self.assertNotIn("guarantee that", log.replace("NOT a guarantee that", ""))

    # =====================  FASE 3: protections that must not break  =====================
    def test_freight_is_never_sent_a_storage_id_list(self):
        self.run_cli("enrich", "--ids", "C-KIT-P1", "--zips", "10001,60601")
        self.assertGreater(len(State.freight_bodies), 0)
        for body in State.freight_bodies:
            self.assertEqual(set(body), {"startCountryCode", "endCountryCode", "products", "zip"})
            self.assertNotIn("storageIdList", json.dumps(body))

    def test_stock_id_is_captured_and_never_treated_as_storage_id(self):
        self.run_cli("enrich", "--ids", "C-KIT-WH", "--max-variants", "4")
        out = self.latest("enrich")
        rows = read_csv(os.path.join(out, "enrich_variant_warehouses.csv"))
        header = set(rows[0])
        self.assertIn("stock_ids", header)
        self.assertIn("area_id", header)
        self.assertFalse({h for h in header if "storage" in h.lower()})           # no storage_id column is invented
        ok = next(r for r in rows if r["vid"] == "WH-OK")
        self.assertEqual((ok["area_id"], ok["stock_ids"]), ("9", "SUB-WH-OK"))
        self.assertEqual(len(read_csv(os.path.join(out, "enrich_freight.csv"))), 1)   # only the confirmed variant

    def test_enrich_raw_keeps_the_original_answers(self):
        self.run_cli("enrich", "--ids", "C-KIT-P1")
        raw = read_json(os.path.join(self.latest("enrich"), "enrich_raw.json"))["C-KIT-P1"]
        self.assertIn("inventories", raw["stock"])
        wh = raw["warehouses_by_variant"][0]["response"]
        self.assertEqual(wh[0]["stock"][0]["stockId"], "SUB-" + raw["warehouses_by_variant"][0]["vid"])
        self.assertTrue(raw["freight"])

    def test_every_run_leaves_a_config_fingerprint(self):
        self.run_cli("run", "--dry-run")
        rec = read_json(os.path.join(self.latest("run"), "dry_run_plan.json"))["config_effective"]
        with open(self.cfg, "rb") as fh:
            self.assertEqual(rec["config_file_sha256"], hashlib.sha256(fh.read()).hexdigest())

    # =====================  FASE 3: no real network  =====================
    # =====================  FASE 3b: error isolation per category  =====================
    def categories_of(self, meta):
        return {c["id"]: c for c in meta["categories_processed"] + meta["categories_not_attempted"]}

    def test_page_2_invalid_keeps_page_1_of_that_category_and_continues(self):
        State.quirk_from_page = 2
        rc, meta, recs, out = self.run_quirk("content_not_list", cat="C-KIT", extra={"category_rules": THREE_CATS})
        kit = recs["C-KIT"]
        self.assertEqual(rc, 3)
        self.assertEqual((kit["status"], kit["products_returned"], kit["pages_fetched"], kit["pages_requested"]),
                         ("invalid_response", 100, 1, 2))
        self.assertEqual((recs["C-DEC"]["status"], recs["C-PET"]["status"]), ("complete", "complete"))
        self.assertEqual(State.list_calls, 4)                  # KIT p1, DEC p1, PET p1, KIT p2 (invalid); KIT never again
        self.assertEqual(len(read_json(os.path.join(out, "products_raw.json"))), 125)   # 100 + 20 + 5
        self.assertFalse(meta["incomplete"])

    def test_unverified_pagination_in_one_category_lets_the_others_finish(self):
        rc, meta, recs, out = self.run_quirk("tp_absent", cat="C-KIT", extra={"category_rules": THREE_CATS})
        self.assertEqual(rc, 3)
        self.assertEqual((recs["C-KIT"]["status"], recs["C-DEC"]["status"], recs["C-PET"]["status"]),
                         ("pagination_unverified", "complete", "complete"))
        self.assertFalse(meta["incomplete"])
        self.assertEqual(State.list_calls, 3)
        self.assertIn("pagination_unverified", meta["exit_code_reasons"])

    def test_a_category_level_api_rejection_is_isolated(self):
        State.fail_cat = "C-DEC"                               # HTTP 200, code 1600300
        self.write_cfg({"category_rules": THREE_CATS})
        self.assertEqual(self.run_cli("run"), 3)
        out = self.latest("run")
        meta = read_json(os.path.join(out, "run_meta.json"))
        recs = self.categories_of(meta)
        self.assertEqual((recs["C-KIT"]["status"], recs["C-DEC"]["status"], recs["C-PET"]["status"]),
                         ("complete", "failed", "complete"))
        self.assertEqual(recs["C-DEC"]["failure_scope"], "category_only")
        self.assertFalse(meta["incomplete"])
        self.assertEqual([c["id"] for c in meta["failed_categories"]], ["C-DEC"])
        self.assertIn("failed_category", meta["exit_code_reasons"])
        self.assertEqual(State.list_calls, 5)                  # no retry of the rejected request, no later pages
        self.assertEqual(meta["points_used_local_estimate"], 250)   # every attempt counted, none refunded
        self.assertEqual(len(read_json(os.path.join(out, "products_raw.json"))), 235)

    def test_http_4xx_is_isolated_only_with_a_documented_request_code(self):
        for status, code, isolated in ((400, None, False), (404, None, False), (400, 1699999, False),
                                       (400, 1600300, True), (404, 1602001, True)):
            with self.subTest(status=status, code=code):
                State.list_calls = 0
                State.reject_cat = ("C-DEC", status) if code is None else ("C-DEC", status, code)
                self.write_cfg({"category_rules": THREE_CATS})
                self.assertEqual(self.run_cli("run"), 3)
                meta = read_json(os.path.join(self.latest("run"), "run_meta.json"))
                recs = self.categories_of(meta)
                if isolated:
                    self.assertEqual((recs["C-KIT"]["status"], recs["C-DEC"]["status"], recs["C-PET"]["status"]),
                                     ("complete", "failed", "complete"))
                    self.assertFalse(meta["incomplete"])
                else:
                    self.assertTrue(meta["incomplete"])
                    self.assertEqual(recs["C-PET"]["status"], "not_attempted")
                    self.assertEqual(recs["C-DEC"]["failure_scope"], "run_wide")
                    self.assertEqual(State.list_calls, 2)

    def test_session_wide_failures_stop_the_whole_run(self):
        cases = [("api code 1600001 (invalid key/token)", dict(fail_cat="C-DEC", fail_code=1600001)),
                 ("api code 1600200 (too many requests)", dict(fail_cat="C-DEC", fail_code=1600200)),
                 ("api code 1600201 (quota used up)", dict(fail_cat="C-DEC", fail_code=1600201)),
                 ("api code 16900500 (insufficient points)", dict(fail_cat="C-DEC", fail_code=16900500)),
                 ("HTTP 401", dict(reject_cat=("C-DEC", 401))), ("HTTP 403", dict(reject_cat=("C-DEC", 403))),
                 ("insufficient points (HTTP 429 body)", dict(exhaust_after=1))]
        for label, settings in cases:
            with self.subTest(label):
                State.list_calls = 0
                State.fail_cat = State.reject_cat = State.exhaust_after = None
                State.fail_code = 1600300
                for key, value in settings.items():
                    setattr(State, key, value)
                self.write_cfg({"category_rules": THREE_CATS})
                self.assertEqual(self.run_cli("run"), 3)
                meta = read_json(os.path.join(self.latest("run"), "run_meta.json"))
                recs = self.categories_of(meta)
                self.assertTrue(meta["incomplete"], label)
                self.assertEqual(recs["C-PET"]["status"], "not_attempted", label)
                self.assertEqual(recs["C-KIT"]["status"], "partial_run_stopped", label)
                self.assertEqual(State.list_calls, 2, label)      # nothing is requested after the stop

    def test_local_budget_exhaustion_stops_the_whole_run(self):
        self.write_cfg({"category_rules": THREE_CATS, "max_points": 100})
        self.assertEqual(self.run_cli("run"), 3)
        meta = read_json(os.path.join(self.latest("run"), "run_meta.json"))
        self.assertTrue(meta["incomplete"])
        self.assertIn("BudgetReached", meta["incomplete_reason"])
        self.assertEqual(State.list_calls, 2)

    def test_too_many_isolated_failures_trip_the_circuit_breaker(self):
        self.assertEqual(cj_extract.ISOLATED_FAILURE_LIMIT, 3)
        State.page_quirk = (None, "content_missing")              # every category answers with a broken page
        self.write_cfg({"category_rules": THREE_CATS})
        with mock.patch.object(cj_extract, "ISOLATED_FAILURE_LIMIT", 2):
            self.assertEqual(self.run_cli("run"), 3)
        meta = read_json(os.path.join(self.latest("run"), "run_meta.json"))
        recs = self.categories_of(meta)
        self.assertTrue(meta["incomplete"])
        self.assertIn("TooManyIsolatedFailures", meta["incomplete_reason"])
        self.assertEqual((recs["C-KIT"]["status"], recs["C-DEC"]["status"], recs["C-PET"]["status"]),
                         ("invalid_response", "invalid_response", "not_attempted"))
        self.assertEqual(State.list_calls, 2)                      # the third category was never asked

    def test_failures_equal_to_the_limit_do_not_mark_the_run_as_stopped(self):
        State.page_quirk = (None, "content_missing")
        self.write_cfg({"category_rules": THREE_CATS})
        self.assertEqual(self.run_cli("run"), 3)                   # 3 isolated failures = the limit; nothing was skipped
        meta = read_json(os.path.join(self.latest("run"), "run_meta.json"))
        self.assertFalse(meta["incomplete"])
        self.assertEqual(State.list_calls, 3)
        self.assertEqual(sorted(meta["exit_code_reasons"]), ["invalid_response"])

    def test_a_weird_data_object_is_an_invalid_response_not_a_crash(self):
        State.weird_cat = "C-DEC"                                  # 'data' is a list
        self.write_cfg({"category_rules": THREE_CATS})
        self.assertEqual(self.run_cli("run"), 3)
        meta = read_json(os.path.join(self.latest("run"), "run_meta.json"))
        recs = self.categories_of(meta)
        self.assertEqual((recs["C-KIT"]["status"], recs["C-DEC"]["status"], recs["C-PET"]["status"]),
                         ("complete", "invalid_response", "complete"))

    def test_a_clean_run_has_no_exit_reasons(self):
        self.assertEqual(self.run_cli("run"), 0)
        meta = read_json(os.path.join(self.latest("run"), "run_meta.json"))
        self.assertEqual((meta["exit_code_reasons"], meta["failed_categories"]), ([], []))

    def test_error_classification_in_fetch_round_robin(self):
        class Seq:
            def __init__(self, first):
                self.first, self.calls, self.max_points = first, 0, 10 ** 6

            def get(self, path, params):
                self.calls += 1
                if self.first is not None and self.calls == 1:
                    raise self.first
                return {"content": [{"productList": [{"id": f"p{self.calls}"}]}], "totalPages": 1, "totalRecords": 1}

        cfg = dict(cj_extract.DEFAULT_CONFIG, max_pages_per_category=3, max_points=3500)
        cats = [{"first": "a", "second": "b", "third": f"c{i}", "category_id": f"X{i}"} for i in (1, 2)]
        isolated = [(CJRequestRejected("rejected"), "failed"), (cj_extract.UnexpectedResponse("bad shape"), "invalid_response")]
        stopping = [CJGlobalError("auth/network/rate"), BudgetReached("local budget"), ServerPointsLow("server low"),
                    PointsExhausted("no points"), CJError("generic, unclassified"), RuntimeError("bug"),
                    KeyboardInterrupt()]
        for exc, expected in isolated:
            with self.subTest(isolated=type(exc).__name__):
                states = [cj_extract.new_category_state(c) for c in cats]
                client = Seq(exc)
                cj_extract.fetch_round_robin(client, states, cfg)           # must NOT raise
                self.assertEqual(states[0]["pagination"], expected)
                self.assertIs(states[0]["failure"], exc)
                self.assertEqual(states[1]["pagination"], "confirmed_complete")
                self.assertEqual(client.calls, 2)
        for exc in stopping:
            with self.subTest(stopping=type(exc).__name__):
                states = [cj_extract.new_category_state(c) for c in cats]
                client = Seq(exc)
                with self.assertRaises(type(exc)):
                    cj_extract.fetch_round_robin(client, states, cfg)
                self.assertFalse(states[1]["request_sent"])
                self.assertEqual(client.calls, 1)

    def _http_error_client(self):
        client = CJClient(API_KEY, base_url=self.url, min_interval=0, max_points=1000, sleep=lambda s: None,
                          allow_test_server=True)
        client.authenticate()
        State.reject_cat = ("C-DEC", 400, 1600300)
        self.addCleanup(setattr, State, "reject_cat", None)
        caught = []
        real_open = client._opener.open

        def recording_open(*args, **kwargs):
            try:
                return real_open(*args, **kwargs)
            except urllib.error.HTTPError as exc:
                caught.append(exc)
                raise
        client._opener.open = recording_open
        return client, caught

    def test_the_tracker_reports_an_unclosed_http_error_and_the_suite_leaves_none(self):
        # the exact leak seen on Windows / Python 3.15: an HTTP 400 'Bad Request' whose response nobody closed
        self.assertEqual(unclosed_http_errors(), [])
        leaked = urllib.error.HTTPError("http://127.0.0.1/x", 400, "Bad Request", {}, io.BytesIO(b"{}"))
        try:
            self.assertEqual(unclosed_http_errors(), [leaked])
        finally:
            leaked.close()
        self.assertEqual(unclosed_http_errors(), [])

    def test_a_rejected_page_leaves_no_http_error_open_even_after_garbage_collection(self):
        import gc
        import warnings
        State.reject_status_once = 400
        self.addCleanup(setattr, State, "reject_status_once", None)
        with warnings.catch_warnings(record=True) as seen:
            warnings.simplefilter("always")
            client = CJClient(API_KEY, base_url=self.url, min_interval=0, max_points=1000, sleep=lambda s: None,
                              allow_test_server=True)
            client.authenticate()
            before = len(HTTP_ERRORS)
            with self.assertRaises(CJError):
                client.get("product/listV2", self.LIST_PARAMS)
            gc.collect()
        created = HTTP_ERRORS[before:]
        self.assertEqual(len(created), 1)                    # the 400 'Bad Request' of this scenario
        self.assertTrue(created[0].closed)
        self.assertEqual(unclosed_http_errors(), [])
        self.assertEqual([str(w.message) for w in seen if issubclass(w.category, ResourceWarning)], [])

    def test_teardown_restores_everything_even_when_it_reports_a_leak_or_a_blocked_attempt(self):
        # run in a separate interpreter so that this suite's own guards are not touched
        import subprocess
        script = (
            "import io, os, sys, socket, http.client, urllib.error\n"
            "tests_dir, root = sys.argv[1:3]\n"
            "sys.path[:0] = [tests_dir, root]\n"
            "import test_tool as T\n"
            "def snapshot():\n"
            "    return (socket.socket.connect, socket.socket.connect_ex, socket.socket.sendto, socket.getaddrinfo,\n"
            "            socket.gethostbyname, socket.gethostbyname_ex, http.client.HTTPConnection.connect,\n"
            "            urllib.error.HTTPError.__init__)\n"
            "original = snapshot()\n"
            "os.environ['HTTPS_PROXY'] = 'http://127.0.0.1:9'\n"
            "for label in ('leak', 'blocked', 'clean'):\n"
            "    T.setUpModule()\n"
            "    assert snapshot() != original, 'guards were not installed'\n"
            "    assert 'HTTPS_PROXY' not in os.environ\n"
            "    leak = None\n"
            "    if label == 'leak':\n"
            "        leak = urllib.error.HTTPError('http://127.0.0.1/x', 400, 'Bad Request', {}, io.BytesIO(b'{}'))\n"
            "    if label == 'blocked':\n"
            "        T.BLOCKED.append(('test', 'example.invalid', 1))\n"
            "    try:\n"
            "        T.tearDownModule()\n"
            "        raised = None\n"
            "    except AssertionError as exc:\n"
            "        raised = str(exc)\n"
            "    if label == 'leak':\n"
            "        assert raised and 'left open' in raised, raised\n"
            "    elif label == 'blocked':\n"
            "        assert raised and 'not a local test server' in raised, raised\n"
            "        del T.BLOCKED[:]\n"
            "    else:\n"
            "        assert raised is None, raised\n"
            "    assert snapshot() == original, label + ': something was left patched'\n"
            "    assert os.environ.get('HTTPS_PROXY') == 'http://127.0.0.1:9', label + ': environment not restored'\n"
            "    assert not T._PROXY_PATCHES and not T.HTTP_ERRORS, label + ': leftovers'\n"
            "    if leak is not None:\n"
            "        leak.close()\n"
            "print('TEARDOWN-OK')\n")
        here = os.path.dirname(os.path.abspath(__file__))
        proc = subprocess.run([sys.executable, "-W", "error", "-B", "-c", script, here, os.path.dirname(here)],
                              capture_output=True, text=True, timeout=120)
        self.assertEqual(proc.returncode, 0, proc.stderr[-2000:])
        self.assertIn("TEARDOWN-OK", proc.stdout)

    def test_every_http_error_response_is_closed_after_its_body_is_read(self):
        import gc
        import warnings
        client, caught = self._http_error_client()
        with warnings.catch_warnings(record=True) as seen:
            warnings.simplefilter("always")
            with self.assertRaises(CJRequestRejected):                 # classification unchanged
                client.get("product/listV2", self.LIST_PARAMS)
            caught_now = list(caught)
            caught.clear()
            gc.collect()
        self.assertEqual(len(caught_now), 1)
        self.assertTrue(caught_now[0].closed, "the HTTPError was left open")
        self.assertEqual([str(w.message) for w in seen if issubclass(w.category, ResourceWarning)], [])
        self.assertEqual(client.calls, 2)                               # authentication + the rejected request
        self.assertEqual(client.points_used, 50)                         # one product/listV2 attempt, counted as before

    def test_the_http_error_is_closed_even_when_reading_its_body_fails(self):
        client, caught = self._http_error_client()
        real_open = client._opener.open

        def failing_read_open(*args, **kwargs):
            try:
                return real_open(*args, **kwargs)
            except urllib.error.HTTPError as exc:
                exc.read = lambda *a, **k: (_ for _ in ()).throw(OSError("read failed"))
                raise
        client._opener.open = failing_read_open
        with self.assertRaises(OSError) as ctx:                         # propagates exactly as it did before
            client.get("product/listV2", self.LIST_PARAMS)
        self.assertEqual(str(ctx.exception), "read failed")
        self.assertEqual(len(caught), 1)
        self.assertTrue(caught[0].closed, "the HTTPError was left open after a failed read")

    def test_a_failing_close_does_not_change_the_classification_or_the_counters(self):
        client, caught = self._http_error_client()
        real_open = client._opener.open

        def failing_close_open(*args, **kwargs):
            try:
                return real_open(*args, **kwargs)
            except urllib.error.HTTPError as exc:
                real_close = exc.close

                def close_then_fail():
                    real_close()                 # really release the response, then report the failure
                    raise OSError("close failed")
                exc.close = close_then_fail
                raise
        client._opener.open = failing_close_open
        with self.assertRaises(CJRequestRejected):
            client.get("product/listV2", self.LIST_PARAMS)
        self.assertEqual((client.calls, client.points_used), (2, 50))
        self.assertEqual(unclosed_http_errors(), [])    # this test must not leave one open either

    def test_the_http_error_response_is_closed_for_every_status_and_retry_path(self):
        for label, setting in [("HTTP 500 server error, retried", dict(server_error_once=True)),
                               ("HTTP 429 rate limit, retried", dict(rate_limit_once=True)),
                               ("HTTP 403", dict(reject_status_once=403))]:
            with self.subTest(label):
                client, caught = self._http_error_client()
                State.reject_cat = None
                for key, value in setting.items():
                    setattr(State, key, value)
                try:
                    client.get("product/listV2", self.LIST_PARAMS)
                except (CJError, CJRequestRejected):
                    pass
                finally:
                    State.server_error_once = State.rate_limit_once = False
                    State.reject_status_once = None
                self.assertGreaterEqual(len(caught), 1, label)
                self.assertTrue(all(exc.closed for exc in caught), label)

    def test_client_error_types(self):
        def fresh(**kw):
            c = CJClient(API_KEY, base_url=self.url, min_interval=0, max_points=1000, sleep=lambda s: None,
                         allow_test_server=True, **kw)
            c.authenticate()
            return c

        rejected = [("HTTP 400 with documented code 1600300", dict(reject_cat=("C-DEC", 400, 1600300))),
                    ("code 1600300 (Param error)", dict(fail_cat="C-DEC")),
                    ("code 1602001 (Product not found)", dict(fail_cat="C-DEC", fail_code=1602001))]
        for label, settings in rejected:
            with self.subTest(label):
                State.fail_cat = State.reject_cat = None
                State.fail_code = 1600300
                for key, value in settings.items():
                    setattr(State, key, value)
                with self.assertRaises(CJRequestRejected) as ctx:
                    fresh().get("product/listV2", self.LIST_PARAMS)
                self.assertNotIsInstance(ctx.exception, CJGlobalError)
        State.fail_cat = State.reject_cat = None
        for label, settings in [("HTTP 401", dict(reject_cat=("C-DEC", 401))), ("HTTP 403", dict(reject_cat=("C-DEC", 403))),
                                ("HTTP 400 without a code", dict(reject_cat=("C-DEC", 400))),
                                ("HTTP 404 without a code", dict(reject_cat=("C-DEC", 404))),
                                ("code 1601000 (User not found)", dict(fail_cat="C-DEC", fail_code=1601000)),
                                ("code 1600001", dict(fail_cat="C-DEC", fail_code=1600001)),
                                ("code 1600200", dict(fail_cat="C-DEC", fail_code=1600200)),
                                ("code 1600201", dict(fail_cat="C-DEC", fail_code=1600201)),
                                ("code 16900500", dict(fail_cat="C-DEC", fail_code=16900500))]:
            with self.subTest(label):
                State.fail_cat = State.reject_cat = None
                State.fail_code = 1600300
                for key, value in settings.items():
                    setattr(State, key, value)
                with self.assertRaises(CJGlobalError):
                    fresh().get("product/listV2", self.LIST_PARAMS)
        State.fail_cat = State.reject_cat = None
        State.fail_code = 1600300
        with self.subTest("network failure after retries"):
            State.drop_next = 1
            with self.assertRaises(CJGlobalError):
                fresh(max_retries=0).get("product/listV2", self.LIST_PARAMS)
        with self.subTest("rate limited after retries"):
            State.rate_limit_once = True
            with self.assertRaises(CJGlobalError):
                fresh(max_retries=0).get("product/listV2", self.LIST_PARAMS)
        with self.subTest("server error after retries"):
            State.server_error_once = True
            with self.assertRaises(CJGlobalError):
                fresh(max_retries=0).get("product/listV2", self.LIST_PARAMS)
        with self.subTest("not authenticated"):
            with self.assertRaises(CJGlobalError):
                CJClient(API_KEY, base_url=self.url, min_interval=0, allow_test_server=True).get("product/getCategory")
        with self.subTest("endpoint outside the whitelist"):
            with self.assertRaises(CJGlobalError):
                fresh().get("shopping/order/createOrder")

    # =====================  FASE 3c: classification policy for API codes  =====================
    # From CJ's "Appendix 1: Global Error Codes" (consulted 2026-12-03). Written out here independently of the code.
    REQUEST_CODES = {"1600300", "1602000", "1602001", "1602002", "1602003"}
    SESSION_CODES = ([1600000, 1600030, 1600031, 1600100, 1600101, 1600200, 1600201, 1600301, 1601000, 16900202,
                      16900203, 16900204, 16900205, 16900403, 16900500] + list(range(1600001, 1600015)))

    def test_only_the_documented_request_codes_are_request_specific(self):
        from cj_client import REQUEST_SPECIFIC_API_CODES
        self.assertEqual(set(REQUEST_SPECIFIC_API_CODES), self.REQUEST_CODES)      # adding one must change this test

    def test_api_code_classification_table(self):
        from cj_client import classify_api_code
        for code in (1600300, "1600300", " 1600300 ", 1602000, 1602001, 1602002, "1602003"):
            self.assertEqual(classify_api_code(code), "request", code)
        for code in self.SESSION_CODES + [str(c) for c in self.SESSION_CODES[:5]]:
            self.assertEqual(classify_api_code(code), "global", code)
        unknown = [0, 12, 99999, 1699999, 1600299, 1603000, 1604000, 10063, 1607017, 16070002, 1615004, -1600300,
                   "ABC", "", " ", None, True, False, 1600300.0, "1600300x", "16003000", [1600300], {"code": 1600300}]
        for code in unknown:
            self.assertEqual(classify_api_code(code), "unknown", repr(code))

    def test_no_code_is_isolated_by_default(self):
        from cj_client import classify_api_code
        import itertools
        for code in itertools.chain(range(0, 3000), range(1599000, 1620000), range(16900000, 16901000)):
            self.assertEqual(classify_api_code(code) == "request", str(code) in self.REQUEST_CODES, code)

    def test_unknown_api_codes_stop_the_client_as_global_errors(self):
        for code in (1699999, 99999, 1603000, 10063, 0, "ABC", None, 1601000, 1600301):
            with self.subTest(code=code):
                State.fail_cat, State.fail_code = "C-DEC", code
                c = CJClient(API_KEY, base_url=self.url, min_interval=0, max_points=1000, sleep=lambda s: None,
                             allow_test_server=True)
                c.authenticate()
                with self.assertRaises(CJGlobalError) as ctx:
                    c.get("product/listV2", self.LIST_PARAMS)
                self.assertNotIsInstance(ctx.exception, CJRequestRejected)
                if code not in (1601000, 1600301):                              # documented as session-level: no note
                    self.assertIn("not classified", str(ctx.exception))
                self.assertEqual(c.points_used, 50)                              # counted, never refunded
        State.fail_cat, State.fail_code = None, 1600300

    def test_unknown_or_session_codes_never_isolate_a_category_in_a_run(self):
        for code in (1601000, 1699999, 1603000, "ABC", None, 0):
            with self.subTest(code=code):
                State.list_calls = 0
                State.fail_cat, State.fail_code = "C-DEC", code
                self.write_cfg({"category_rules": THREE_CATS})
                self.assertEqual(self.run_cli("run"), 3)
                meta = read_json(os.path.join(self.latest("run"), "run_meta.json"))
                recs = self.categories_of(meta)
                self.assertTrue(meta["incomplete"])
                self.assertEqual((recs["C-KIT"]["status"], recs["C-DEC"]["status"], recs["C-PET"]["status"]),
                                 ("partial_run_stopped", "failed", "not_attempted"))
                self.assertEqual(recs["C-DEC"]["failure_scope"], "run_wide")
                self.assertEqual(State.list_calls, 2)                              # nothing asked after the stop
        State.fail_cat, State.fail_code = None, 1600300

    def test_documented_request_codes_isolate_only_that_category_in_a_run(self):
        for code in (1600300, 1602001):
            with self.subTest(code=code):
                State.list_calls = 0
                State.fail_cat, State.fail_code = "C-DEC", code
                self.write_cfg({"category_rules": THREE_CATS})
                self.assertEqual(self.run_cli("run"), 3)
                meta = read_json(os.path.join(self.latest("run"), "run_meta.json"))
                recs = self.categories_of(meta)
                self.assertFalse(meta["incomplete"])
                self.assertEqual((recs["C-KIT"]["status"], recs["C-DEC"]["status"], recs["C-PET"]["status"]),
                                 ("complete", "failed", "complete"))
                self.assertEqual(recs["C-DEC"]["failure_scope"], "category_only")
        State.fail_cat, State.fail_code = None, 1600300

    def test_the_limit_of_three_isolated_errors_also_applies_to_request_rejections(self):
        self.assertEqual(cj_extract.ISOLATED_FAILURE_LIMIT, 3)

        class Rejecting:
            calls = 0
            max_points = 10 ** 6

            def get(self, path, params):
                self.calls += 1
                raise CJRequestRejected("Param error", status=200, code=1600300)

        cfg = dict(cj_extract.DEFAULT_CONFIG, max_pages_per_category=3, max_points=3500)
        cats = [{"first": "a", "second": "b", "third": f"c{i}", "category_id": f"X{i}"} for i in range(5)]
        states = [cj_extract.new_category_state(c) for c in cats]
        client = Rejecting()
        with self.assertRaises(cj_extract.TooManyIsolatedFailures):
            cj_extract.fetch_round_robin(client, states, cfg)
        self.assertEqual(client.calls, 3)                                          # the 4th category was never asked
        self.assertEqual([st["isolated"] for st in states], [True, True, True, False, False])

    def test_the_network_guard_blocks_the_real_cj_host(self):
        with expect_blocked(self) as seen:
            client = CJClient(API_KEY, max_retries=0, sleep=lambda s: None)          # the REAL, official base URL
            with self.assertRaises(CJError):
                client.authenticate()
        self.assertEqual({(layer, host) for layer, host, _ in seen}, {("http.client", "developers.cjdropshipping.com")})
        self.assertEqual(client.points_used, 0)                                  # authentication costs 0 anyway


    # =====================  v6 (package A): reported unknowns are never confirmed facts  =====================
    KIT_ONLY = {"category_rules": [{"label": "Kitchen", "patterns": ["kitchen"]}]}

    def hook_for(self, stock=None, query=None, freight=None, lst=None):
        """Replace answers by key: stock {pid: data}, query {vid: data}, freight {vid: data}, lst {category: [products]}.
        A value that is a (status, payload, ctype) tuple is sent as it is; any other value goes in CJ's envelope."""
        def resp(value):
            return value if isinstance(value, tuple) else (200, envelope(value), None)

        def hook(method, path, q, body):
            if path == "product/stock/getInventoryByPid" and stock and q.get("pid") in stock:
                return resp(stock[q["pid"]])
            if path == "product/stock/queryByVid" and query and q.get("vid") in query:
                return resp(query[q["vid"]])
            if path == "logistic/freightCalculate" and freight:
                State.freight_bodies.append(body)
                vid = body["products"][0]["vid"]
                if vid in freight:
                    return resp(freight[vid])
            if path == "product/listV2" and lst and q.get("categoryId") in lst:
                return resp(list_page(lst[q["categoryId"]]))
            return None
        State.hook = hook

    def run_products(self, products, extra=None):
        self.write_cfg(dict(self.KIT_ONLY, **(extra or {})))
        self.hook_for(lst={"C-KIT": products})
        rc = self.run_cli("run")
        return rc, self.latest("run")

    def enrich_one(self, pid, stock_variants, query=None, freight=None, zips="10001", extra_args=()):
        """enrich for one product whose variants are `stock_variants` (list of variantInventories entries)."""
        self.hook_for(stock={pid: {"inventories": [], "variantInventories": stock_variants}},
                      query=query or {}, freight=freight or {})
        rc = self.run_cli("enrich", "--ids", pid, "--zips", zips, *extra_args)
        out = self.latest("enrich")
        return (rc, out, read_csv(os.path.join(out, "enrich_products.csv"))[0],
                {c["vid"]: c for c in read_csv(os.path.join(out, "enrich_variant_checks.csv"))})

    US_ROW = {"areaEn": "US-California", "areaId": "9", "countryCode": "US", "totalInventoryNum": 5,
              "cjInventoryNum": 5, "factoryInventoryNum": 0}

    # ---- I-2: unknown is not zero ---------------------------------------------------------------------
    def test_parse_count_never_turns_unknown_into_zero(self):
        for good, want in ((0, 0), (5, 5), ("5", 5), (" 7 ", 7), (5.0, 5), ("5.0", 5), ("999999999", 999999999),
                           ("1000000000", 10 ** 9)):
            self.assertEqual(cj_extract.parse_count(good), want, good)
        # round 7: "9007199254740993" (above 2**53) used to be read as that exact integer; it is above the 10**9
        # bound of CASA NOVA now and therefore unknown (None), like every other absurd quantity
        for bad in (None, "", "  ", "abc", 5.5, -1, "-1", True, False, float("nan"), float("inf"), [], {}, "inf",
                    "1e3", "1_0", "\u0665", "+5", "5.5", "5,0", "0x10", "9007199254740993"):
            self.assertIsNone(cj_extract.parse_count(bad), repr(bad))

    def test_analyze_inventories_distinguishes_unknown_from_known(self):
        a = lambda raw: cj_extract.analyze_variant_inventories(raw, "US")        # noqa: E731
        self.assertEqual(a(json.dumps([vrow("V1", "US", 0, 0)]))["ok"], True)         # confirmed zero is readable
        for raw, problem in ((None, "no_inventory_rows"), ("", "no_inventory_rows"), ("[]", "no_inventory_rows"),
                             ([], "no_inventory_rows"), ("not json", "inventory_structure_unreadable"),
                             ('{"a": 1}', "inventory_structure_unreadable"), ("[1]", "inventory_structure_unreadable"),
                             (json.dumps([vrow("V1", "US", OMIT)]), "inventory_fields_invalid"),
                             (json.dumps([vrow("V1", "US", "abc", total=0)]), "inventory_fields_invalid"),
                             (json.dumps([vrow("V1", "US", 5, OMIT)]), "inventory_fields_invalid"),
                             (json.dumps([vrow(OMIT, "US", 5)]), "inventory_fields_invalid"),            # no vid
                             (json.dumps([vrow("V1", "US", 5, verified=OMIT)]), "inventory_fields_invalid"),
                             (json.dumps([vrow("V1", "us", 5)]), "country_format_unexpected"),
                             (json.dumps([vrow("V1", "USA", 5)]), "country_format_unexpected"),
                             (json.dumps([vrow("V1", "", 5)]), "country_format_unexpected"),
                             (json.dumps([vrow("V1", None, 5)]), "country_format_unexpected")):
            res = a(raw)
            self.assertEqual((res["ok"], res["rows"], res["problem"]), (False, [], problem), repr(raw))
        # a variant without real or factory stock does not need a readable verified flag; one with stock does
        self.assertTrue(a(json.dumps([vrow("V1", "US", 0, 0, verified=OMIT)]))["ok"])
        # other countries are never used to conclude anything about the configured one
        res = a(json.dumps([vrow("V1", "CN", "abc", total=0), vrow("V2", "US", 3)]))
        self.assertTrue(res["ok"])
        self.assertEqual(res["countries_seen"], ["CN", "US"])

    def test_unknown_inventory_leaves_derived_numbers_empty_and_zero_stays_zero(self):
        products = [pv("K-OK", [vrow("K-OK-V1", "US", 20), vrow("K-OK-V2", "US", 0, 0)]),
                    pv("K-ABSENT"), pv("K-EMPTY", "[]"), pv("K-BADJSON", "not json"),
                    pv("K-NOFIELD", [vrow("K-NF-V1", "US", OMIT)]), pv("K-ABC", [vrow("K-A-V1", "US", "abc", total=0)]),
                    pv("K-LOWER", [vrow("K-L-V1", "us", 9)])]
        rc, out = self.run_products(products)
        self.assertEqual(rc, 0)
        rows = {r["cj_product_id"]: r for r in read_csv(os.path.join(out, "products.csv"))}
        ok = rows["K-OK"]                                  # known: CJ said 20 real and 0 factory
        self.assertEqual((ok["us_inventory_parse_ok"], ok["us_real_stock_reported_total"], ok["us_factory_stock_reported_total"],
                          ok["us_variants_eligible"], ok["us_inventory_status"]),
                         ("True", "20", "0", "1", "us_real_verified_stock_country_level"))
        problems = {"K-ABSENT": "no_inventory_rows", "K-EMPTY": "no_inventory_rows",
                    "K-BADJSON": "inventory_structure_unreadable", "K-NOFIELD": "inventory_fields_invalid",
                    "K-ABC": "inventory_fields_invalid", "K-LOWER": "country_format_unexpected"}
        for pid, problem in problems.items():
            r = rows[pid]
            self.assertEqual(r["us_inventory_parse_ok"], "False", pid)
            for col in ("us_real_stock_reported_total", "us_factory_stock_reported_total", "us_variants_eligible",
                        "us_verified_flag_of_stock"):
                self.assertEqual(r[col], "", f"{pid}: {col} must be EMPTY (unknown), not 0")
            self.assertEqual((r["us_inventory_status"], r["us_inventory_problem"]), ("unknown_not_interpretable", problem), pid)
            self.assertTrue(r["needs_review"].startswith("variantInventories could not be parsed"), pid)
        self.assertEqual(read_json(os.path.join(out, "run_meta.json"))["products_inventory_unknown"], 6)
        self.assertEqual(read_csv(os.path.join(out, "variants_us.csv")) and
                         {v["cj_product_id"] for v in read_csv(os.path.join(out, "variants_us.csv"))}, {"K-OK"})

    # ---- I-1: dropped_products.csv ---------------------------------------------------------------------
    def drop_catalog(self):
        return [pv("D-OK", [vrow("D-OK-V1", "US", 20)]),
                pv("D-ZERO", [vrow("D-Z-V1", "US", 0, 0)]),
                pv("D-FACTORY", [vrow("D-F-V1", "US", 0, 30)]),
                pv("D-CN", [vrow("D-C-V1", "CN", 99), vrow("D-C-V2", "GB", 4)]),
                pv("D-UNVERIFIED", [vrow("D-U-V1", "US", 8, 0, verified=2)]),
                pv("D-BELOW", [vrow("D-B-V1", "US", 3)]),
                pv("D-NOFIELD", [vrow("D-N-V1", "US", OMIT)]),
                pv("D-ABC", [vrow("D-A-V1", "US", "abc", total=0)]),
                pv("D-LOWER", [vrow("D-L-V1", "us", 9)]),
                pv("D-ABSENT"), pv("D-EMPTY", "[]"), pv("D-BADJSON", "not json")]

    def test_dropped_products_csv_lists_every_dropped_product_with_a_separate_reason(self):
        rc, out = self.run_products(self.drop_catalog(), {"min_variant_inventory": 5, "keep_unparsed_inventory": False})
        self.assertEqual(rc, 0)
        meta = read_json(os.path.join(out, "run_meta.json"))
        dropped = {r["cj_product_id"]: r for r in read_csv(os.path.join(out, "dropped_products.csv"))}
        self.assertEqual({k: v["drop_reason"] for k, v in dropped.items()}, {
            "D-ZERO": "us_zero_stock_confirmed", "D-FACTORY": "factory_only_us", "D-CN": "other_country_only",
            "D-UNVERIFIED": "real_stock_but_not_verified", "D-BELOW": "real_stock_below_minimum",
            "D-NOFIELD": "inventory_fields_invalid", "D-ABC": "inventory_fields_invalid",
            "D-LOWER": "country_format_unexpected", "D-ABSENT": "no_inventory_rows", "D-EMPTY": "no_inventory_rows",
            "D-BADJSON": "inventory_structure_unreadable"})
        self.assertEqual([r["cj_product_id"] for r in read_csv(os.path.join(out, "products.csv"))], ["D-OK"])
        self.assertEqual(sum(meta["dropped_by_reason"].values()), 11)
        self.assertEqual(meta["dropped_products_file"], "dropped_products.csv")
        # only CONFIRMED readings may be called 'known'; unreadable data is 'unknown' and never a confirmed absence
        unknown = {"inventory_fields_invalid", "country_format_unexpected", "no_inventory_rows",
                   "inventory_structure_unreadable", "other_country_only"}        # round 3 (B): no US row = unknown
        for r in dropped.values():
            self.assertEqual(r["inventory_knowledge"], "unknown" if r["drop_reason"] in unknown else "known", r)
        self.assertEqual(dropped["D-CN"]["countries_seen"], "CN, GB")
        self.assertIn("other countries", dropped["D-CN"]["detail"])
        self.assertIn("0 real and 0 factory", dropped["D-ZERO"]["detail"])
        raw = read_json(os.path.join(out, "products_raw.json"))
        for r in dropped.values():                           # the raw index leads back to the original product
            self.assertEqual(raw[int(r["products_raw_index"])]["id"], r["cj_product_id"])

    def test_unreadable_inventory_is_never_dropped_as_confirmed_zero(self):
        rc, out = self.run_products(self.drop_catalog(), {"min_variant_inventory": 5})      # keep_unparsed default: True
        dropped = {r["cj_product_id"]: r["drop_reason"] for r in read_csv(os.path.join(out, "dropped_products.csv"))}
        kept = [r["cj_product_id"] for r in read_csv(os.path.join(out, "products.csv"))]
        self.assertEqual(set(dropped), {"D-ZERO", "D-FACTORY", "D-UNVERIFIED", "D-BELOW"})
        self.assertEqual(set(kept), {"D-OK", "D-CN", "D-NOFIELD", "D-ABC", "D-LOWER", "D-ABSENT", "D-EMPTY", "D-BADJSON"})
        self.assertNotIn("no_real_us_stock", set(dropped.values()))                         # the old catch-all is gone

    def test_enrich_unknown_inventory_counts_are_empty_and_known_zero_is_zero(self):
        self.hook_for(stock={"E-ZERO": {"inventories": [], "variantInventories": [vrow("EZ-V1", "US", 0, 0)]}})
        self.run_cli("enrich", "--ids", "E-ZERO,C-KIT-BAD")
        rows = {r["cj_product_id"]: r for r in read_csv(os.path.join(self.latest("enrich"), "enrich_products.csv"))}
        zero, bad = rows["E-ZERO"], rows["C-KIT-BAD"]
        self.assertEqual((zero["inventory_parse_ok"], zero["us_variant_rows"], zero["eligible_variants"],
                          zero["variants_not_queried"], zero["us_inventory_status"]),
                         ("True", "1", "0", "0", "known_no_eligible_us_variant"))
        self.assertEqual((bad["inventory_parse_ok"], bad["us_variant_rows"], bad["eligible_variants"],
                          bad["variants_not_queried"], bad["us_inventory_status"]),
                         ("False", "", "", "", "unknown_not_interpretable"))
        self.assertEqual(bad["us_inventory_problem"], "inventory_structure_unreadable")       # the mock sends "garbage"
        self.assertIn("NO conclusion", bad["needs_review"])

    # ---- I-6: a 2xx answer that is not a JSON object is an INVALID response ---------------------------
    def client_for_bodies(self):
        c = CJClient(API_KEY, base_url=self.url, min_interval=0, allow_test_server=True, max_retries=2,
                     sleep=lambda s: None)
        c.authenticate()
        return c

    def test_http_200_with_a_body_that_is_not_a_json_object_is_invalid_not_success(self):
        bodies = {"html": (200, b"<html>maintenance</html>", "text/html"), "empty": (200, b"", None),
                  "json_list": (200, b"[]", None), "json_text": (200, b'"ok"', None), "json_null": (200, b"null", None),
                  "json_number": (200, b"7", None), "not_utf8": (200, b"\xff\xfe\x00bad", None),
                  "html_201": (201, b"<html/>", "text/html")}
        for name, response in bodies.items():
            with self.subTest(body=name):
                State.hook = lambda m, path, q, b, r=response: r if path == "product/stock/queryByVid" else None
                c = self.client_for_bodies()
                calls_before = c.calls
                with self.assertRaises(InvalidResponse) as ctx:
                    c.get("product/stock/queryByVid", {"vid": "x"})
                self.assertNotIsInstance(ctx.exception, CJGlobalError)
                self.assertEqual(c.outcomes["invalid_body"], 1)
                self.assertEqual(c.outcomes["success"], 1)                   # only the authentication
                self.assertEqual(c.calls - calls_before, 1)                  # not retried
                self.assertEqual(c.points_used, 10)                          # reserved and never refunded
                self.assertEqual(c.points_summary()["points_local_estimate"]["by_outcome"]["invalid_body"], 10)

    def test_a_valid_json_object_is_still_a_success(self):
        State.hook = lambda m, path, q, b: (200, {"code": 200, "result": True, "data": None}, None) \
            if path == "product/stock/queryByVid" else None
        c = self.client_for_bodies()
        self.assertIsNone(c.get("product/stock/queryByVid", {"vid": "x"}))
        self.assertEqual(c.outcomes["success"], 2)
        self.assertEqual(c.outcomes["invalid_body"], 0)

    def test_run_isolates_an_invalid_body_to_its_category(self):
        State.hook = lambda m, path, q, b: ((200, b"<html>portal</html>", "text/html")
                                            if path == "product/listV2" and q.get("categoryId") == "C-KIT" else None)
        self.write_cfg({})
        rc = self.run_cli("run")
        meta = read_json(os.path.join(self.latest("run"), "run_meta.json"))
        recs = {c["id"]: c for c in meta["categories_processed"] + meta["categories_not_attempted"]}
        self.assertEqual(rc, 3)
        self.assertEqual((recs["C-KIT"]["status"], recs["C-KIT"]["failure_scope"]), ("invalid_response", "category_only"))
        self.assertEqual(recs["C-DEC"]["status"], "complete")
        self.assertEqual(meta["points"]["requests"]["by_outcome"]["invalid_body"], 1)

    def test_enrich_stops_and_keeps_everything_on_an_invalid_body(self):
        self.hook_for()
        State.hook = lambda m, path, q, b: ((200, b"<html/>", "text/html") if path == "product/stock/queryByVid" else None)
        rc = self.run_cli("enrich", "--ids", "C-KIT-P1,C-KIT-P2")
        meta = read_json(os.path.join(self.latest("enrich"), "enrich_meta.json"))
        self.assertEqual(rc, 3)
        self.assertTrue(meta["incomplete"])
        self.assertIn("InvalidResponse", meta["incomplete_reason"])
        self.assertEqual(meta["not_processed"], ["C-KIT-P2"])

    # ---- I-8: identifier files ----------------------------------------------------------------------------
    def write_ids(self, data, name="ids.txt"):
        path = os.path.join(self.tmp, name)
        with open(path, "wb") as fh:
            fh.write(data)
        return path

    def test_ids_file_with_bom_is_read_as_utf8_sig_and_trimmed(self):
        path = self.write_ids(b"\xef\xbb\xbf  PID-AAA  \r\n\r\n# a comment\r\nPID-BBB\t\r\n   \r\nPID-AAA\r\n")
        self.assertEqual(cj_extract.read_ids(None, path), ["PID-AAA", "PID-BBB"])
        self.assertEqual(cj_extract.read_ids(" X1 , X2 ", None), ["X1", "X2"])

    def test_ids_with_empty_elements_control_characters_or_spaces_are_rejected(self):
        for arg in ("a,,b", "a,b,", ",", " ", ""):
            with self.subTest(ids=arg), self.assertRaises(cj_extract.InputError):
                cj_extract.read_ids(arg, None)
        for text, why in (("A\tB", "control"), ("A\x00B", "control"), ("A​B", "invisible"), ("A﻿B", "invisible"),
                          ("A B", "espacios"), ("A B", "espacios"), ("X" * 201, "largo")):
            with self.subTest(item=text):
                path = self.write_ids(("OK-1\n" + text + "\n").encode("utf-8"))
                with self.assertRaises(cj_extract.InputError) as ctx:
                    cj_extract.read_ids(None, path)
                self.assertIn("linea 2", str(ctx.exception))
                self.assertIn(why, str(ctx.exception))
        for data in (b"", b"\n# only a comment\n   \n"):
            with self.assertRaises(cj_extract.InputError):
                cj_extract.read_ids(None, self.write_ids(data))
        with self.assertRaises(cj_extract.InputError):                         # UTF-16 (PowerShell 5 '>')
            cj_extract.read_ids(None, self.write_ids("PID-1\n".encode("utf-16")))
        with self.assertRaises(cj_extract.InputError):
            cj_extract.read_ids(None, os.path.join(self.tmp, "missing.txt"))

    def test_bad_ids_stop_before_any_request_folder_or_key(self):
        os.environ.pop("CJ_API_KEY")                                           # the key would be asked for (hidden prompt)
        for extra in (["--ids", "a,,b"], ["--ids-file", self.write_ids(b"OK\nBAD\x07ID\n")],
                      ["--ids-file", self.write_ids(b"\n# nothing\n")], ["--ids", "A", "--zips", "10001,10\x0002"]):
            with self.subTest(args=extra):
                with mock.patch("cj_extract.get_api_key", side_effect=AssertionError("asked for the key")):
                    rc = self.run_cli("enrich", *extra)
                self.assertEqual(rc, 1)
                self.assertEqual(State.seen_paths, [])                          # no authentication either
                self.assertEqual([d for d in os.listdir(self.tmp) if d.startswith("enrich_")], [])

    def test_enrich_with_a_bom_ids_file_queries_the_clean_id(self):
        path = self.write_ids(b"\xef\xbb\xbfC-KIT-P1\r\n")
        self.assertEqual(self.run_cli("enrich", "--ids-file", path), 0)
        prods = read_csv(os.path.join(self.latest("enrich"), "enrich_products.csv"))
        self.assertEqual([r["cj_product_id"] for r in prods], ["C-KIT-P1"])
        self.assertEqual(prods[0]["variants_queried"], "2")

    # ====================================================================================================
    # Ronda 4 (H-1 .. H-4)
    # ====================================================================================================
    def _no_client_no_key(self):
        """Any attempt to build a client or to ask for the key fails the test: a rejected setting must stop earlier."""
        for target in ("cj_extract.CJClient", "cj_extract.get_api_key"):
            patcher = mock.patch(target, side_effect=AssertionError(f"{target} was reached"))
            patcher.start()
            self.addCleanup(patcher.stop)

    # ---- H-1: --max-points can only LOWER the configured budget ------------------------------------------------
    def test_r4_h1_cli_max_points_below_or_equal_to_the_config_budget_is_accepted(self):
        with real_ceilings():
            self.write_cfg({"max_pages_per_category": 2, "max_points": 100})
            for cli in (50, 100, 10):
                with self.subTest(cli=cli):
                    self.assertEqual(self.run_cli("run", "--dry-run", base_args=["--max-points", str(cli)]), 0)
                    rec = read_json(os.path.join(self.latest("run"), "dry_run_plan.json"))["config_effective"]
                    self.assertEqual(rec["values"]["max_points"], cli)
                    self.assertEqual(rec["sources"]["max_points"], "cli")
                    self.assertEqual(rec["effective_limits"]["max_points"],
                                     {"value": cli, "source": "cli", "config_file_value": 100, "absolute_ceiling": 3500})
                    self.assertEqual(rec["effective_limits"]["max_pages_per_category"],
                                     {"value": 2, "source": "config_file", "config_file_value": 2, "absolute_ceiling": 2})

    def test_r4_h1_cli_max_points_above_the_config_budget_is_rejected_before_any_request(self):
        with real_ceilings():
            self.write_cfg({"max_pages_per_category": 2, "max_points": 100})
            self._no_client_no_key()
            for cli in ("101", "3500", "3501", "99999"):
                with self.subTest(cli=cli):
                    State.seen_paths = []
                    before = set(os.listdir(self.tmp))
                    with contextlib.redirect_stderr(io.StringIO()) as err:
                        rc = self.run_cli("run", "--dry-run", base_args=["--max-points", cli])
                    self.assertEqual(rc, 1)
                    self.assertEqual(State.seen_paths, [])                            # nothing was sent to CJ
                    self.assertEqual(set(os.listdir(self.tmp)) - before, set())        # no output folder either
                    self.assertIn("max-points", err.getvalue())
                    self.assertIn("cli", err.getvalue())                              # it names the origin
                    self.assertIn("MAXIMO ABSOLUTO" if int(cli) > 3500 else "100", err.getvalue())

    def test_r4_h1_the_same_rule_applies_to_enrich_and_to_a_budget_that_is_already_over_the_ceiling(self):
        with real_ceilings():
            self.write_cfg({"max_pages_per_category": 2, "max_points": 100})
            self._no_client_no_key()
            State.seen_paths = []
            with contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(self.run_cli("enrich", "--ids", "C-KIT-P1", base_args=["--max-points", "101"]), 1)
            self.assertEqual(State.seen_paths, [])
            # a configured budget above the absolute ceiling stays rejected, with or without a lower CLI value
            self.write_cfg({"max_pages_per_category": 2, "max_points": 4000})
            for base in ([], ["--max-points", "50"]):
                with self.subTest(base=base):
                    with contextlib.redirect_stderr(io.StringIO()) as err:
                        self.assertEqual(self.run_cli("run", "--dry-run", base_args=base), 1)
                    self.assertIn("MAXIMO ABSOLUTO", err.getvalue())
                    self.assertIn("config_file", err.getvalue())

    def test_r4_h1_an_invalid_config_budget_is_not_hidden_by_a_valid_cli_value(self):
        with real_ceilings():
            self._no_client_no_key()
            for bad in ("abc", 5, True, 100.5, None):
                with self.subTest(config_value=bad):
                    self.write_cfg({"max_pages_per_category": 2, "max_points": bad})
                    with contextlib.redirect_stderr(io.StringIO()) as err:
                        self.assertEqual(self.run_cli("run", "--dry-run", base_args=["--max-points", "50"]), 1)
                    self.assertIn("max_points", err.getvalue())

    def test_r4_h1_without_a_config_budget_the_cli_value_is_limited_by_the_absolute_ceiling_only(self):
        with real_ceilings():
            self.write_cfg({"max_pages_per_category": 2, "max_points": MISSING})
            self.assertEqual(self.run_cli("run", "--dry-run", base_args=["--max-points", "3500"]), 0)
            rec = read_json(os.path.join(self.latest("run"), "dry_run_plan.json"))["config_effective"]
            self.assertEqual(rec["effective_limits"]["max_points"],
                             {"value": 3500, "source": "cli", "config_file_value": None, "absolute_ceiling": 3500})
            self._no_client_no_key()
            with contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(self.run_cli("run", "--dry-run", base_args=["--max-points", "3501"]), 1)

    def test_r4_h1_the_log_shows_the_limit_in_force_and_where_it_comes_from(self):
        with real_ceilings():
            self.write_cfg({"max_pages_per_category": 2, "max_points": 300})
            self.assertEqual(self.run_cli("run", "--dry-run", base_args=["--max-points", "200"]), 0)
            with open(os.path.join(self.latest("run"), "run.log"), encoding="utf-8") as fh:
                log_text = fh.read()
            self.assertIn("Effective limits: max_points=200 (source: cli; config file: 300; absolute ceiling 3500)", log_text)

    # ---- H-2: min_interval must be a finite number >= 0 ---------------------------------------------------------
    BAD_INTERVALS = [float("nan"), float("inf"), float("-inf"), True, False, "1.1", "", None, [1.1], {"a": 1}, -1, -0.5,
                     (1.1,), b"1"]

    def test_r4_h2_the_client_refuses_every_invalid_interval_in_both_modes(self):
        for value in self.BAD_INTERVALS:
            for test_mode in (False, True):
                with self.subTest(value=repr(value), test_mode=test_mode):
                    with self.assertRaises(ValueError) as ctx:
                        CJClient(API_KEY, base_url=self.url if test_mode else cj_client.OFFICIAL_BASE_URL,
                                 min_interval=value, allow_test_server=test_mode)
                    self.assertIn("min_interval", str(ctx.exception))
                    with self.assertRaises(ValueError):
                        cj_client.validate_min_interval(value)

    def test_r4_h2_valid_intervals_keep_the_production_floor_and_the_throttle_waits(self):
        for value, production in ((0, 1.1), (0.0, 1.1), (1, 1.1), (1.1, 1.1), (3, 3), (2.5, 2.5)):
            with self.subTest(value=value):
                waits = []
                # production mode: constructed only, no request is ever sent (the clock and the sleep are local)
                client = CJClient(API_KEY, base_url=cj_client.OFFICIAL_BASE_URL, min_interval=value, sleep=waits.append)
                self.assertEqual(client.min_interval, production)
                client._last_call = time.monotonic()
                client._throttle()
                self.assertEqual(len(waits), 1)                                   # it really waits
                self.assertGreater(waits[0], production - 0.5)
                self.assertLessEqual(waits[0], production)
        for value in (0, 1.1, 3):                                                 # test mode keeps the value as given
            self.assertEqual(CJClient(API_KEY, base_url=self.url, min_interval=value, allow_test_server=True).min_interval,
                             value)

    def test_r4_h2_the_config_refuses_the_same_values_before_any_request(self):
        self._no_client_no_key()
        for value in [v for v in self.BAD_INTERVALS if not isinstance(v, bytes)]:    # bytes cannot be written as JSON
            with self.subTest(value=repr(value)):
                self.write_cfg({"min_interval_seconds": value})        # json writes NaN / Infinity, and json.load reads them
                msg = self.run_expecting_config_error("run", "--dry-run")
                self.assertIn("min_interval_seconds", msg)
        for ok in (0, 1.1, 3):
            cfg, src = cj_extract.load_config(self._config_path({"min_interval_seconds": ok}))
            cj_extract.validate_config(cfg, src, "run")

    def _config_path(self, extra):
        self.write_cfg(extra)
        return self.cfg

    # ---- H-3: strict types and values of the selection options -------------------------------------------------
    def _validate(self, extra, command="run"):
        cfg, src = cj_extract.load_config(self._config_path(extra))
        cj_extract.validate_config(cfg, src, command)

    GOOD_RULE = {"label": "Kitchen", "patterns": ["kitchen"]}

    def test_r4_h3_correct_values_and_limit_values_are_accepted(self):
        good = [("require_verified_variant", True), ("require_verified_variant", False),
                ("keep_unparsed_inventory", True), ("keep_unparsed_inventory", False),
                ("verified_warehouse", 1), ("verified_warehouse", 2),
                ("start_warehouse_inventory", 0), ("start_warehouse_inventory", 1), ("start_warehouse_inventory", 500),
                ("max_categories", 1), ("max_categories", 60), ("max_categories", 100000),
                ("min_interval_seconds", 0), ("min_interval_seconds", 1.1), ("min_interval_seconds", 3),
                ("order_by", None), ("order_by", "listedNum"), ("product_url_template", ""),
                ("product_url_template", "https://example.invalid/{id}"),
                ("match_levels", ["third"]), ("match_levels", ["first", "second", "third"]),
                ("category_rules", [self.GOOD_RULE]),
                ("category_rules", [self.GOOD_RULE, {"label": "B", "patterns": ["^Bath", "towel", r"\\s*x"]}])]
        for key, value in good:
            with self.subTest(key=key, value=value):
                self._validate({key: value})
        for name in ("config.example.json", "config.json"):
            path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), name)
            if os.path.exists(path):
                cfg, src = cj_extract.load_config(path)
                cj_extract.validate_config(cfg, src, "run")

    def test_r4_h3_wrong_types_and_values_are_rejected_with_the_name_of_the_option(self):
        rule = self.GOOD_RULE
        bad = [("require_verified_variant", "false"), ("require_verified_variant", "true"), ("require_verified_variant", 0),
               ("require_verified_variant", 1), ("require_verified_variant", None), ("require_verified_variant", []),
               ("keep_unparsed_inventory", "false"), ("keep_unparsed_inventory", "no"), ("keep_unparsed_inventory", 0),
               ("keep_unparsed_inventory", None),
               ("verified_warehouse", "1"), ("verified_warehouse", True), ("verified_warehouse", 1.0),
               ("verified_warehouse", 0), ("verified_warehouse", 3), ("verified_warehouse", None),
               ("start_warehouse_inventory", "1"), ("start_warehouse_inventory", True), ("start_warehouse_inventory", -1),
               ("start_warehouse_inventory", 1.5), ("start_warehouse_inventory", None),
               ("max_categories", "60"), ("max_categories", True), ("max_categories", 0), ("max_categories", -5),
               ("max_categories", 2.0), ("max_categories", None),
               ("min_interval_seconds", "1.1"), ("min_interval_seconds", True), ("min_interval_seconds", -1),
               ("min_interval_seconds", None),
               ("order_by", ""), ("order_by", "   "), ("order_by", 5), ("order_by", []),
               ("product_url_template", None), ("product_url_template", 5), ("product_url_template", ["x"]),
               ("match_levels", "third"), ("match_levels", []), ("match_levels", ["fourth"]), ("match_levels", ["Third"]),
               ("match_levels", ["third", 3]), ("match_levels", None), ("match_levels", {"third": True}),
               ("category_rules", "kitchen"), ("category_rules", []), ("category_rules", None), ("category_rules", {}),
               ("category_rules", ["kitchen"]), ("category_rules", [rule, None]),
               ("category_rules", [{"patterns": ["a"]}]), ("category_rules", [{"label": "", "patterns": ["a"]}]),
               ("category_rules", [{"label": 5, "patterns": ["a"]}]), ("category_rules", [{"label": "A"}]),
               ("category_rules", [{"label": "A", "patterns": []}]), ("category_rules", [{"label": "A", "patterns": "a"}]),
               ("category_rules", [{"label": "A", "patterns": [""]}]), ("category_rules", [{"label": "A", "patterns": [5]}]),
               ("category_rules", [{"label": "A", "patterns": ["("]}]),
               ("category_rules", [{"label": "A", "patterns": ["a"], "pattern": "typo"}])]
        for key, value in bad:
            with self.subTest(key=key, value=value):
                with self.assertRaises(cj_extract.ConfigError) as ctx:
                    self._validate({key: value})
                self.assertIn(key, str(ctx.exception))

    def test_r4_h3_a_rejected_option_stops_before_any_request_and_nothing_is_coerced(self):
        self._no_client_no_key()
        for key, value in (("require_verified_variant", "false"), ("keep_unparsed_inventory", "false"),
                           ("max_categories", "60"), ("verified_warehouse", "1"),
                           ("match_levels", ["fourth"]), ("category_rules", [{"label": "A", "patterns": ["("]}])):
            with self.subTest(key=key):
                self.write_cfg({key: value})
                self.assertIn(key, self.run_expecting_config_error("run", "--dry-run"))
                self.assertIn(key, self.run_expecting_config_error("categories"))

    def test_r4_h3_several_problems_are_reported_together(self):
        with self.assertRaises(cj_extract.ConfigError) as ctx:
            self._validate({"require_verified_variant": "false", "max_categories": 0, "match_levels": ["x"]})
        for key in ("require_verified_variant", "max_categories", "match_levels"):
            self.assertIn(key, str(ctx.exception))

    # ---- H-4: identifier lengths (pid 40, vid 200) and no silent drops ---------------------------------------
    def test_r4_h4_enrich_ids_are_product_ids_with_the_pid_limit_of_40(self):
        self.assertEqual(cj_extract.read_ids("P" * 40, None), ["P" * 40])
        for size in (41, 100, 200, 201):
            with self.subTest(size=size):
                with self.assertRaises(cj_extract.InputError) as ctx:
                    cj_extract.read_ids("P" * size, None)
                self.assertIn("demasiado largo", str(ctx.exception))
                self.assertIn(f"{size} caracteres; maximo 40", str(ctx.exception))
                path = self.write_ids(("OK-1\n" + "P" * size + "\n").encode("utf-8"))
                with self.assertRaises(cj_extract.InputError) as ctx2:
                    cj_extract.read_ids(None, path)
                self.assertIn("linea 2", str(ctx2.exception))
                self.assertIn("maximo 40", str(ctx2.exception))
        self.assertEqual((cj_extract.MAX_PID_LENGTH, cj_extract.MAX_VID_LENGTH), (40, 200))

    def test_r4_h4_leading_zeros_are_preserved_and_ids_are_never_turned_into_numbers(self):
        ids = ["0001234567890", "0" * 40, "00042", "007"]
        self.assertEqual(cj_extract.read_ids(",".join(ids), None), ids)
        for pid in ids:
            self.assertIs(cj_extract.usable_product_id(pid), pid)               # the very same text, not converted
        self.assertEqual(cj_extract.usable_product_id(12345678901234567890), 12345678901234567890)   # an int stays as received
        for bad in ("A B", "A​B", "A﻿B", "A\tB", "A\x00B", "", "   ", None, True, False, [], {}, 1.5,
                    "P" * 41, 10 ** 40):
            with self.subTest(pid=repr(bad)):
                self.assertIsNone(cj_extract.usable_product_id(bad))
        self.assertIsNotNone(cj_extract.usable_product_id("P" * 40))
        self.assertIsNotNone(cj_extract.usable_product_id(10 ** 39))             # 40 digits

    def test_r4_h4_enrich_still_rejects_spaces_control_and_invisible_characters_in_pids(self):
        for text in ("A B", "A B", "A​B", "A﻿B", "A\x07B", "A\tB"):
            with self.subTest(item=repr(text)):
                with self.assertRaises(cj_extract.InputError):
                    cj_extract.read_ids(None, self.write_ids(("OK-1\n" + text + "\n").encode("utf-8")))

    def test_r4_h4_variant_ids_use_the_200_limit_and_the_reason_is_reported(self):
        def read(vid):
            return cj_extract.analyze_variant_inventories([vrow(vid, "US", 5)], "US")
        for ok in ("V" * 200, "00042", "0" * 200, "WH-OK", 42):
            with self.subTest(vid=ok):
                res = read(ok)
                self.assertTrue(res["ok"], res["detail"])
                self.assertEqual(res["rows"][0]["vid"], ok)                     # unchanged, leading zeros included
        for vid, why in (("V" * 201, "201 > 200"), ("A B", "whitespace"), ("A​B", "U+200B"),
                         ("A\x00B", "U+0000"), ("", "empty"), ("   ", "whitespace"), (True, "boolean"), (None, "absent or null"),
                         (10 ** 200, "201 > 200")):
            with self.subTest(vid=repr(vid)[:30]):
                res = read(vid)
                self.assertFalse(res["ok"])
                self.assertEqual(res["problem"], "inventory_fields_invalid")    # unknown, never 'no stock'
                self.assertIn("vid (", res["detail"])
                self.assertIn(why, res["detail"])
        # a variant id longer than 40 is fine for a vid (the pid limit does not apply to it)
        self.assertTrue(read("V" * 41)["ok"])

    def test_r4_h4_a_listing_product_with_an_unusable_id_is_kept_flagged_and_explained(self):
        good = [vrow("H4-V1", "US", 5)]
        long_pid, spaced, zero_width = "P" * 41, "AB CD", "AB​CD"
        self.write_cfg({"category_rules": [{"label": "Both", "patterns": ["kitchen", "decor"]}]})
        self.hook_for(lst={"C-KIT": [pv(long_pid, good, nameEn="too long"), pv(spaced, good, nameEn="spaced"),
                                     pv("P" * 40, good, nameEn="exactly 40"), pv("0042", good, nameEn="leading zeros")],
                           "C-DEC": [pv(zero_width, good, nameEn="invisible")]})
        self.assertEqual(self.run_cli("run"), 0)
        out = self.latest("run")
        meta = read_json(os.path.join(out, "run_meta.json"))
        rows = {r["name"]: r for r in read_csv(os.path.join(out, "products.csv"))}
        self.assertEqual(set(rows), {"too long", "spaced", "exactly 40", "invisible", "leading zeros"})   # none dropped
        self.assertEqual(rows["exactly 40"]["cj_product_id"], "P" * 40)
        self.assertEqual(rows["leading zeros"]["cj_product_id"], "0042")
        for name, reason in (("too long", "41 > 40"), ("spaced", "whitespace"), ("invisible", "U+200B")):
            self.assertEqual(rows[name]["cj_product_id"], "")
            self.assertIn("no usable id", rows[name]["needs_review"])
            self.assertIn(reason, rows[name]["needs_review"])                   # explained
        self.assertEqual(meta["products_without_id"], 3)
        self.assertEqual(meta["products_with_unusable_id"], 3)
        self.assertTrue(any("without a usable id" in w for w in meta["warnings"]))

    # ---- M-7: products without an id are never merged -------------------------------------------------
    def test_products_without_a_usable_id_are_never_merged(self):
        good = [vrow("N-V1", "US", 5)]
        noid = [pv(OMIT, good, nameEn="no key"), pv("", good, nameEn="empty"), pv(None, good, nameEn="null"),
                pv([], good, nameEn="list"), pv(True, good, nameEn="bool"), pv("   ", good, nameEn="blank")]
        dup_a, dup_b = pv("SAME", good), pv("SAME", good)
        self.write_cfg({"category_rules": [{"label": "Both", "patterns": ["kitchen", "decor"]}]})
        self.hook_for(lst={"C-KIT": noid + [dup_a], "C-DEC": [dup_b]})
        self.assertEqual(self.run_cli("run"), 0)
        out = self.latest("run")
        meta = read_json(os.path.join(out, "run_meta.json"))
        rows = read_csv(os.path.join(out, "products.csv"))
        names = [r["name"] for r in rows]
        self.assertEqual(sorted(n for n in names if n and not n.endswith("SAME")),
                         sorted(["no key", "empty", "null", "list", "bool", "blank"]))        # six rows, none merged
        self.assertEqual(meta["products_without_id"], 6)
        for r in rows:
            if r["name"] in ("no key", "empty", "null", "list", "bool", "blank"):
                self.assertIn("no usable id", r["needs_review"])
        same = [r for r in rows if r["cj_product_id"] == "SAME"]
        self.assertEqual(len(same), 1)                                                       # real duplicates still merge
        self.assertIn(" | ", same[0]["category_path"])
        self.assertEqual(meta["products_seen"], 7)
        self.assertTrue(any("without a usable id" in w for w in meta["warnings"]))

    def test_a_dropped_product_without_id_can_be_found_by_its_raw_index(self):
        rc, out = self.run_products([pv("OK-1", [vrow("OK-V1", "US", 5)]),
                                     pv(OMIT, [vrow("X-V1", "US", 0, 0)], nameEn="no id, other country"),
                                     pv(OMIT, [vrow("Y-V1", "US", 0, 0)], nameEn="another no id, other country")])
        self.assertEqual(rc, 0)
        meta = read_json(os.path.join(out, "run_meta.json"))
        dropped = read_csv(os.path.join(out, "dropped_products.csv"))
        self.assertEqual(meta["products_seen"], 3)                              # the two id-less products stay two
        self.assertEqual([(r["cj_product_id"], r["products_raw_index"], r["name"]) for r in dropped],
                         [("", "1", "no id, other country"), ("", "2", "another no id, other country")])
        for r in dropped:
            self.assertIn("no usable id", r["detail"])
        raw = read_json(os.path.join(out, "products_raw.json"))
        self.assertEqual(raw[1]["nameEn"], "no id, other country")

    # ---- I-7: country reported is not a warehouse identified ----------------------------------------------
    def test_us_country_without_warehouse_identifier_is_not_a_confirmed_warehouse(self):
        vids = ["W-ID", "W-NOAREA", "W-BLANK", "W-IDONLY", "W-MIXED", "W-UNREAD", "W-LOWER", "W-FACTORY"]
        stock = [vrow(v, "US", 5) for v in vids]
        us = dict(self.US_ROW)
        query = {
            "W-ID": [us],
            "W-NOAREA": [{k: v for k, v in us.items() if k not in ("areaEn", "areaId")}],
            "W-BLANK": [dict(us, areaEn="   ", areaId=None)],
            "W-IDONLY": [{k: v for k, v in us.items() if k != "areaEn"}],
            "W-MIXED": [dict(us, areaEn="", areaId=""), dict(us, areaEn="US-Texas", areaId="4")],
            "W-UNREAD": [dict(us, cjInventoryNum="abc")],
            "W-LOWER": [dict(us, countryCode="us")],
            "W-FACTORY": [dict(us, cjInventoryNum=0, factoryInventoryNum=30, totalInventoryNum=30)]}
        rc, out, prod, checks = self.enrich_one("E-WH", stock, query=query, extra_args=("--max-variants", "8"))
        self.assertEqual(rc, 0)
        status = {v: (c["us_area_reported_with_real_stock"], c["us_area_status"]) for v, c in checks.items()}
        self.assertEqual(status, {
            "W-ID": ("True", "us_area_reported_with_real_stock"),
            "W-NOAREA": ("False", "us_country_reported_warehouse_not_identified"),
            "W-BLANK": ("False", "us_country_reported_warehouse_not_identified"),
            "W-IDONLY": ("True", "us_area_reported_with_real_stock"),   # areaId alone is a usable area LABEL (not a warehouse)
            "W-MIXED": ("True", "us_area_reported_with_real_stock"),    # one row with a usable label is enough; the other is counted
            "W-UNREAD": ("False", "us_row_stock_unreadable"),
            "W-LOWER": ("False", "country_format_unexpected"),
            "W-FACTORY": ("False", "not_confirmed")})
        self.assertEqual(checks["W-NOAREA"]["us_area_labels"], "")             # no placeholder like "?" any more
        self.assertEqual(checks["W-IDONLY"]["us_area_labels"], "areaId:9")
        self.assertEqual((checks["W-MIXED"]["us_area_labels"], checks["W-MIXED"]["us_rows_without_usable_area_label"]),
                         ("areaEn:US-Texas", "1"))
        self.assertIn("country reported with real stock, but no usable area label",
                      checks["W-NOAREA"]["needs_review"])
        # no freight is requested (or described as quoted) for anything that is not confirmed
        quoted_vids = {r["vid"] for r in read_csv(os.path.join(out, "enrich_freight.csv"))}
        self.assertEqual(quoted_vids, {"W-ID", "W-IDONLY", "W-MIXED"})
        self.assertEqual({b["products"][0]["vid"] for b in State.freight_bodies}, {"W-ID", "W-IDONLY", "W-MIXED"})
        for v in ("W-NOAREA", "W-BLANK", "W-UNREAD", "W-LOWER", "W-FACTORY"):
            self.assertEqual(checks[v]["freight_status"], "not_requested_us_area_not_reported")
            self.assertIn("freight not quoted", checks[v]["needs_review"])
        self.assertEqual((prod["variants_queried"], prod["variants_us_area_reported"],
                          prod["variants_us_country_reported_warehouse_not_identified"]), ("8", "3", "2"))
        self.assertIn("US country reported, warehouse not identified", prod["needs_review"])

    # ---- I-5: freight: request recorded, response classified, origin never presented as known -----------
    def freight_case(self, freight_for_v1):
        rc, out, prod, checks = self.enrich_one(
            "E-FR", [vrow("F-V1", "US", 5)], query={"F-V1": [dict(self.US_ROW)]}, freight={"F-V1": freight_for_v1})
        rows = read_csv(os.path.join(out, "enrich_freight.csv"))
        raw = read_json(os.path.join(out, "enrich_raw.json"))["E-FR"]["freight"]
        return rc, out, prod, checks["F-V1"], rows, raw

    QUOTE = {"logisticName": "USPS Ground", "logisticAging": "3-5", "logisticPrice": 4.2, "totalPostageFee": 4.2}

    def test_freight_quoted_records_the_request_and_never_claims_a_warehouse(self):
        rc, out, prod, check, rows, raw = self.freight_case([self.QUOTE, dict(self.QUOTE, logisticName="UPS")])
        self.assertEqual(rc, 0)
        self.assertEqual([r["quote_status"] for r in rows], ["quoted", "quoted"])
        sent = State.freight_bodies[0]
        for r in rows:
            self.assertEqual((r["request_start_country"], r["request_end_country"]), ("US", "US"))
            self.assertEqual(json.loads(r["request_body_json"]), sent)
            self.assertEqual(sent, {"startCountryCode": "US", "endCountryCode": "US", "zip": "10001",
                                    "products": [{"quantity": 1, "vid": "F-V1"}]})
            self.assertEqual((r["origin_warehouse_identified"], r["usable_for_approval_or_final_margin"]),
                             ("False", "False"))
            self.assertIn("does not identify the warehouse", r["origin_note"])
            self.assertIn("Do NOT use this quote to approve a product", r["origin_note"])
        self.assertEqual(rows[0]["logisticAging_raw"], "3-5")
        self.assertTrue(rows[0]["five_day_assessment"].startswith("NOT_ASSESSED"))
        header = set(rows[0])
        self.assertFalse({h for h in header if "area" in h.lower() or "storage" in h.lower() or "warehouse_name" in h.lower()
                          or h == "us_warehouses"})                    # no warehouse is attached to a quote
        self.assertEqual(raw[0]["request"], sent)
        self.assertEqual((raw[0]["quote_status"], raw[0]["origin_warehouse_identified"]), ("quoted", False))
        self.assertEqual((prod["freight_requests"], prod["freight_quotes"], prod["freight_responses_without_quote"]),
                         ("1", "2", "0"))
        self.assertEqual(check["freight_status"], "quoted")
        meta = read_json(os.path.join(out, "enrich_meta.json"))
        self.assertIn("freight_origin_note", meta)

    def test_freight_empty_or_unexpected_answers_are_not_quotes(self):
        cases = {"empty_list": ([], "empty_answer"), "null": (None, "empty_answer"), "empty_object": ({}, "empty_answer"),
                 "empty_text": ("", "empty_answer"),
                 "object": ({"unexpected": 1}, "unexpected_shape"), "text": ("ok", "unexpected_shape"),
                 "number": (7, "unexpected_shape"), "list_of_text": (["x"], "unexpected_shape"),
                 "no_price": ([{"logisticName": "USPS"}], "unexpected_shape"),
                 "no_name": ([{"logisticPrice": 3}], "unexpected_shape"),
                 "one_bad_option": ([self.QUOTE, {"junk": 1}], "unexpected_shape")}
        for name, (data, expected) in cases.items():
            with self.subTest(answer=name):
                State.freight_bodies = []
                rc, out, prod, check, rows, raw = self.freight_case(data)
                self.assertEqual(rc, 0)
                self.assertEqual([r["quote_status"] for r in rows], [expected])         # one row, status says why
                row = rows[0]
                for col in ("logisticName", "logisticAging_raw", "logisticPrice_usd", "totalPostageFee"):
                    self.assertEqual(row[col], "", f"{col} must be empty when there is no quote")
                self.assertEqual(json.loads(row["request_body_json"]), State.freight_bodies[0])
                self.assertEqual((prod["freight_requests"], prod["freight_quotes"],
                                  prod["freight_responses_without_quote"]), ("1", "0", "1"))
                self.assertIn("without a valid quote", prod["needs_review"])
                self.assertEqual(check["freight_status"], "no_valid_quote")
                self.assertEqual(raw[0]["quote_status"], expected)
                self.assertEqual(raw[0]["response"], data)                               # the original answer is kept

    def test_freight_partial_across_zips_and_failed_request_are_recorded(self):
        # two ZIPs: the answer depends on the request body, so the first is quoted and the second is empty
        def hook(method, path, q, body):
            if path == "logistic/freightCalculate":
                State.freight_bodies.append(body)
                return (200, envelope([self.QUOTE] if body.get("zip") == "10001" else []), None)
        State.hook = hook
        self.assertEqual(self.run_cli("enrich", "--ids", "C-KIT-P1", "--zips", "10001,90001", "--max-variants", "1"), 0)
        out = self.latest("enrich")
        self.assertEqual([(r["zip"], r["quote_status"]) for r in read_csv(os.path.join(out, "enrich_freight.csv"))],
                         [("10001", "quoted"), ("90001", "empty_answer")])
        self.assertEqual(read_csv(os.path.join(out, "enrich_variant_checks.csv"))[0]["freight_status"], "partial")
        # a request that CJ rejects: the request is recorded, the run stops (as before) and is incomplete
        State.hook = lambda m, path, q, b: ((200, {"code": 1600300, "result": False, "message": "Param error"}, None)
                                            if path == "logistic/freightCalculate" else None)
        self.assertEqual(self.run_cli("enrich", "--ids", "C-KIT-P1,C-KIT-P2", "--max-variants", "1"), 3)
        out = self.latest("enrich")
        rows = read_csv(os.path.join(out, "enrich_freight.csv"))
        self.assertEqual([r["quote_status"] for r in rows], ["request_failed"])
        self.assertEqual(json.loads(rows[0]["request_body_json"])["products"][0]["vid"], "C-KIT-P1-V1")
        raw = read_json(os.path.join(out, "enrich_raw.json"))["C-KIT-P1"]["freight"][0]
        self.assertEqual((raw["quote_status"], raw["request"]["endCountryCode"]), ("request_failed", "US"))
        meta = read_json(os.path.join(out, "enrich_meta.json"))
        self.assertTrue(meta["incomplete"])
        self.assertEqual(meta["not_processed"], ["C-KIT-P2"])

    # ---- M-1 / M-3 ---------------------------------------------------------------------------------------------
    def test_version_is_the_v6_package_in_every_metadata_file(self):
        self.assertEqual(cj_extract.TOOL_VERSION, "v6-paqueteA-ronda8")
        self.run_cli("run", "--dry-run")
        self.run_cli("enrich", "--ids", "C-KIT-P1")
        self.run_cli("run")
        for prefix, name in (("run", "run_meta.json"), ("enrich", "enrich_meta.json")):
            meta = read_json(os.path.join(self.latest(prefix), name))
            self.assertEqual((meta["tool_version"], meta["config_effective"]["tool_version"]), ("v6-paqueteA-ronda8",) * 2)
        dry = [d for d in os.listdir(self.tmp) if d.startswith("run_") and
               os.path.exists(os.path.join(self.tmp, d, "dry_run_plan.json"))]
        self.assertEqual(read_json(os.path.join(self.tmp, dry[0], "dry_run_plan.json"))["tool_version"], "v6-paqueteA-ronda8")

    def test_max_variants_default_is_three_and_what_is_not_queried_is_reported(self):
        stock = [vrow(f"M-V{i}", "US", 5) for i in range(5)]
        query = {f"M-V{i}": [dict(self.US_ROW)] for i in range(5)}
        rc, out, prod, checks = self.enrich_one("E-MV", stock, query=query)
        self.assertEqual((prod["eligible_variants"], prod["variants_queried"], prod["variants_not_queried"]), ("5", "3", "2"))
        self.assertEqual(sorted(checks), ["M-V0", "M-V1", "M-V2"])              # the first three, in CJ's order
        self.assertIn("2 eligible variants not queried (--max-variants 3)", prod["needs_review"])
        meta = read_json(os.path.join(out, "enrich_meta.json"))
        self.assertEqual(meta["max_variants"], 3)
        self.assertIn("default is 3", meta["max_variants_note"])
        help_text = cj_extract.build_parser().parse_args(["enrich", "--ids", "a"]).max_variants
        self.assertEqual(help_text, 3)

    def test_the_security_limits_and_the_endpoint_list_did_not_change(self):
        self.assertEqual(cj_extract.ISOLATED_FAILURE_LIMIT, 3)
        self.assertEqual(ALLOWED, {("POST", "authentication/getAccessToken"), ("GET", "product/getCategory"),
                                   ("GET", "product/listV2"), ("GET", "product/stock/getInventoryByPid"),
                                   ("GET", "product/stock/queryByVid"), ("POST", "logistic/freightCalculate")})
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        for name in ("config.json", "config.example.json"):
            path = os.path.join(root, name)
            if os.path.exists(path):
                with open(path, encoding="utf-8-sig") as fh:
                    cfg = json.load(fh)
                self.assertEqual((cfg["max_pages_per_category"], cfg["max_points"]), (2, 3500), name)
        with open(os.path.join(root, "cj_client.py"), encoding="utf-8") as fh:
            source = fh.read()
        self.assertNotIn("storageId", source)
        with open(os.path.join(root, "cj_extract.py"), encoding="utf-8") as fh:
            source = fh.read()
        stripped = source
        for marker in ("WH_IDENTITY_NOTE = (", "FREIGHT_ORIGIN_NOTE = ("):  # the only mentions: notes saying it is undocumented / not equivalent
            start = stripped.index(marker)
            stripped = stripped.replace(stripped[start:stripped.index("\n\n", start)], "")
        self.assertNotIn("storageId", stripped)


    # =====================  v6 round 2: findings H-1 ... H-14 of the technical review  =====================
    def _enrich_rows(self, pid, variants, query, freight=None, extra_args=("--max-variants", "30")):
        rc, out, prod, checks = self.enrich_one(pid, variants, query=query, freight=freight or {}, extra_args=extra_args)
        return rc, out, prod, checks

    # ---- H-1 / H-12: an area label is not a warehouse; placeholders and the country itself are not labels ----
    def test_r2_h1_placeholder_and_country_area_labels_are_not_warehouse_identifiers(self):
        us = dict(self.US_ROW)
        base = {k: v for k, v in us.items() if k not in ("areaEn", "areaId")}
        audit_cases = {                                  # EXACTLY the values the review reported as accepted
            "A-ID0": dict(base, areaId=0), "A-ID0S": dict(base, areaId="0"), "A-IDNEG": dict(base, areaId=-1),
            "A-NULL": dict(base, areaEn="null"), "A-NA": dict(base, areaEn="N/A"), "A-DASH": dict(base, areaEn="-"),
            "A-US": dict(base, areaEn="US"), "A-UNITED": dict(base, areaEn="United States"),
            "A-CTRL": dict(base, areaEn="\x00\x01"), "A-BLANK": dict(base, areaEn="   "),
            "A-FLOAT": dict(base, areaId=1.0), "A-BOOL": dict(base, areaId=True),
            "A-USA": dict(base, areaEn="usa"), "A-NONE": dict(base, areaEn="None"), "A-ZEROSTR": dict(base, areaEn="000"),
            "A-LISTID": dict(base, areaId=[7]), "A-NUMEN": dict(base, areaEn=5),
            "A-OWNCOUNTRY": dict(base, areaEn="Narnia", countryNameEn="Narnia"),
            "A-STOCKONLY": dict(base, stock=[{"stockId": "S-77", "inventory": 5}], storageId="ST-1")}
        good = {"G-EN": dict(us), "G-ID": dict(base, areaId=7), "G-IDSTR": dict(base, areaId="WH-12"),
                "G-FALLBACK": dict(base, areaEn="N/A", areaId="9")}
        allq = dict(audit_cases, **good)
        variants = [vrow(v, "US", 5) for v in allq]
        rc, out, prod, checks = self._enrich_rows("H1", variants, {v: [row] for v, row in allq.items()})
        self.assertEqual(len(checks), len(allq))
        for vid in audit_cases:
            c = checks[vid]
            self.assertEqual((c["us_area_reported_with_real_stock"], c["us_area_status"], c["us_area_labels"]),
                             ("False", "us_country_reported_warehouse_not_identified", ""), vid)
            self.assertEqual(c["freight_status"], "not_requested_us_area_not_reported", vid)
        for vid, label in (("G-EN", "areaEn:US-California"), ("G-ID", "areaId:7"), ("G-IDSTR", "areaId:WH-12"),
                           ("G-FALLBACK", "areaId:9")):
            self.assertEqual((checks[vid]["us_area_reported_with_real_stock"], checks[vid]["us_area_labels"]),
                             ("True", label), vid)
        sent = {b["products"][0]["vid"] for b in State.freight_bodies}
        self.assertEqual(sent, set(good))                                   # no freight for a rejected label
        self.assertEqual(State.freight_bodies[0]["startCountryCode"], "US")
        for c in checks.values():                                           # identity is NEVER claimed
            self.assertEqual(c["warehouse_identity_demonstrated"], "False")
        # stockId travels only in its own column; storageId is never read; an area label never carries stockId
        whs = {r["vid"]: r for r in read_csv(os.path.join(out, "enrich_variant_warehouses.csv"))}
        self.assertEqual(whs["A-STOCKONLY"]["stock_ids"], "S-77")
        self.assertEqual(checks["A-STOCKONLY"]["us_area_labels"], "")
        self.assertNotIn("S-77", "".join(c["us_area_labels"] for c in checks.values()))
        self.assertNotIn("ST-1", "".join(",".join(c.values()) for c in checks.values()))
        meta = read_json(os.path.join(out, "enrich_meta.json"))
        self.assertIn("NOT demonstrated", meta["warehouse_identity_note"])
        self.assertIn("NO equivalence", meta["warehouse_identity_note"])

    def test_r2_h1_no_column_or_status_says_that_a_warehouse_is_confirmed(self):
        rc, out, prod, checks = self._enrich_rows("H1B", [vrow("B-V1", "US", 5), vrow("B-V2", "US", 5)],
                                                  {"B-V1": [dict(self.US_ROW)], "B-V2": [dict(self.US_ROW, countryCode="CN")]})
        for name in ("enrich_variant_checks.csv", "enrich_products.csv"):
            with open(os.path.join(out, name), encoding="utf-8-sig", newline="") as fh:
                header = next(csv.reader(fh))
            self.assertFalse([h for h in header if "warehouse_confirmed" in h or h == "us_warehouses"], (name, header))
        for c in checks.values():
            self.assertNotEqual(c["us_area_status"], "confirmed")
        self.assertEqual(checks["B-V1"]["us_area_status"], "us_area_reported_with_real_stock")
        self.assertEqual(checks["B-V2"]["us_area_status"], "not_confirmed")

    def test_r2_h12_freight_rows_and_check_rows_carry_the_origin_caveat(self):
        rc, out, prod, checks = self._enrich_rows("H12", [vrow("T-V1", "US", 5)], {"T-V1": [dict(self.US_ROW)]})
        c = checks["T-V1"]
        self.assertEqual((c["freight_status"], c["freight_origin_identified"]), ("quoted", "False"))
        self.assertIn("freight origin NOT identified", c["needs_review"])
        fr = read_csv(os.path.join(out, "enrich_freight.csv"))[0]
        self.assertEqual((fr["origin_warehouse_identified"], fr["usable_for_approval_or_final_margin"]), ("False", "False"))
        self.assertTrue(c["us_area_labels"].startswith("areaEn:"))          # the field of origin is part of the label

    # ---- H-2: strict config ----------------------------------------------------------------------------
    def test_r2_h2_min_variant_inventory_and_country_code_are_validated_before_anything_runs(self):
        bad = [("min_variant_inventory", v) for v in (0, -1, "1", 1.5, True, None, [1])] + \
              [("country_code", v) for v in ("us", "USA", "", "U1", 5, None, "U S", "Us")]
        for key, value in bad:
            with self.subTest(key=key, value=value):
                State.seen_paths = []
                self.write_cfg({key: value})
                before = set(os.listdir(self.tmp))
                self.assertEqual(self.run_cli("run", "--dry-run"), 1)
                self.assertEqual(State.seen_paths, [])                              # no authentication, no request
                self.assertEqual(set(os.listdir(self.tmp)), before)                 # no output folder
        for key, value in (("min_variant_inventory", 1), ("min_variant_inventory", 5), ("country_code", "US"),
                           ("country_code", "GB")):
            with self.subTest(good=(key, value)):
                self.write_cfg({key: value})
                self.assertEqual(self.run_cli("run", "--dry-run"), 0)
        err = io.StringIO()
        self.write_cfg({"min_variant_inventory": 0})
        with contextlib.redirect_stderr(err):
            self.run_cli("run", "--dry-run")
        self.assertIn("min_variant_inventory", err.getvalue())

    def test_r2_h2_zero_real_stock_is_never_eligible_and_below_minimum_is_known(self):
        rc, out = self.run_products([pv("Z0", [vrow("Z-V1", "US", 0, 0, verified=1)]),
                                     pv("Z1", [vrow("Z-V1", "US", 1, 0)]), pv("Z2", [vrow("Z-V1", "US", 1, 0)])],
                                    extra={"min_variant_inventory": 2})
        dropped = {r["cj_product_id"]: r for r in read_csv(os.path.join(out, "dropped_products.csv"))}
        self.assertEqual(dropped["Z0"]["drop_reason"], "us_zero_stock_confirmed")
        self.assertEqual((dropped["Z1"]["drop_reason"], dropped["Z1"]["inventory_knowledge"]), ("real_stock_below_minimum", "known"))
        self.assertEqual(read_csv(os.path.join(out, "products.csv")), [])

    # ---- H-3: freight validation ------------------------------------------------------------------------
    def test_r2_h3_freight_prices_and_carriers_are_validated_before_a_quote_is_declared(self):
        cf = cj_extract.classify_freight_response
        opt = lambda **kw: dict({"logisticName": "USPS", "logisticPrice": 4.2}, **kw)      # noqa: E731
        bad = {"price empty": [opt(logisticPrice="")], "price N/A": [opt(logisticPrice="N/A")],
               "price negative": [opt(logisticPrice=-5)], "price text number": [opt(logisticPrice="4.2")],
               "price nan": [opt(logisticPrice=float("nan"))], "price inf": [opt(logisticPrice=float("inf"))],
               "price -inf": [opt(logisticPrice=float("-inf"))], "price bool": [opt(logisticPrice=True)],
               "price list": [opt(logisticPrice=[4.2])], "no price at all": [{"logisticName": "USPS"}],
               "both prices null": [opt(logisticPrice=None, totalPostageFee=None)],
               "one valid one invalid": [opt(totalPostageFee="N/A")],
               "fee negative": [{"logisticName": "USPS", "totalPostageFee": -1}],
               "name number": [opt(logisticName=123)], "name empty": [opt(logisticName="")],
               "name blank": [opt(logisticName="   ")], "name null": [opt(logisticName=None)],
               "name absent": [{"logisticPrice": 1}], "mixed good and bad": [opt(), {"foo": 1}],
               "element not object": [opt(), "x"], "dict instead of list": {"list": [opt()]},
               "text": "ok", "number": 5, "true": True}
        for label, data in bad.items():
            status, options, problem = cf(data)
            self.assertEqual((status, options), ("unexpected_shape", []), label)
            self.assertTrue(problem, label)
        for empty in (None, [], {}, ""):
            self.assertEqual(cf(empty)[0], "empty_answer", repr(empty))
        for label, data in {"normal": [opt()], "free shipping (0)": [opt(logisticPrice=0)],
                            "fee only": [{"logisticName": "USPS", "totalPostageFee": 3}],
                            "aging absent or odd": [opt(logisticAging="abc"), opt(logisticName="UPS", logisticPrice=9)],
                            "both": [opt(totalPostageFee=4.2)]}.items():
            self.assertEqual(cf(data)[0], "quoted", label)

    def test_r2_h3_an_invalid_price_never_produces_a_quoted_row_end_to_end(self):
        cases = {"F-EMPTY": [{"logisticName": "USPS", "logisticPrice": ""}],
                 "F-NA": [{"logisticName": "USPS", "logisticPrice": "N/A"}],
                 "F-NEG": [{"logisticName": "USPS", "logisticPrice": -5}],
                 "F-NAME": [{"logisticName": 123, "logisticPrice": 1}],
                 "F-NAN": [{"logisticName": "USPS", "logisticPrice": float("nan")}],      # sent as the JSON literal NaN
                 "F-INF": [{"logisticName": "USPS", "logisticPrice": float("inf")}],
                 "F-OK": [{"logisticName": "USPS", "logisticPrice": 4.2, "logisticAging": "3-5"}]}
        rc, out, prod, checks = self._enrich_rows("H3", [vrow(v, "US", 5) for v in cases],
                                                  {v: [dict(self.US_ROW)] for v in cases}, freight=cases)
        fr = read_csv(os.path.join(out, "enrich_freight.csv"))
        by_vid = {r["vid"]: r for r in fr}
        for vid in cases:
            if vid == "F-OK":
                self.assertEqual((by_vid[vid]["quote_status"], by_vid[vid]["logisticPrice_usd"]), ("quoted", "4.2"))
                self.assertEqual(checks[vid]["freight_status"], "quoted")
            else:
                self.assertEqual((by_vid[vid]["quote_status"], by_vid[vid]["logisticPrice_usd"], by_vid[vid]["logisticName"]),
                                 ("unexpected_shape", "", ""), vid)
                self.assertTrue(by_vid[vid]["quote_problem"], vid)
                self.assertEqual(checks[vid]["freight_status"], "no_valid_quote", vid)
        self.assertEqual((prod["freight_quotes"], prod["freight_responses_without_quote"]), ("1", "6"))
        raw = read_json(os.path.join(out, "enrich_raw.json"))["H3"]["freight"]
        self.assertEqual(len(raw), 7)                                   # every response is kept as received

    # ---- H-4: JSON without a structure this tool can read ------------------------------------------------
    def _client_after_login(self):
        c = CJClient(API_KEY, base_url=self.url, min_interval=0, allow_test_server=True)
        c.authenticate()
        return c

    def test_r2_h4_a_json_object_without_code_or_result_is_not_a_success(self):
        for label, body in (("empty object", {}), ("foo", {"foo": 1}), ("message only", {"message": "maintenance"}),
                            ("data only", {"data": {"a": 1}}), ("request id only", {"requestId": "x"}),
                            ("pointsInfo only", {"pointsInfo": {"usedToday": 1, "remaining": 2, "total": 3}})):
            with self.subTest(label):
                State.hook = lambda m, p, q, b, body=body: (200, body, None) if p == "product/getCategory" else None
                c = self._client_after_login()
                with self.assertRaises(InvalidResponse) as cm:
                    c.get("product/getCategory")
                self.assertIn("neither `code` nor `result`", str(cm.exception))
                self.assertEqual(c.outcomes["unstructured_body"], 1)
                self.assertEqual(c.outcomes["success"], 1)                  # only the authentication
        for label, body in (("code only", {"code": 200, "data": []}), ("result only", {"result": True, "data": []})):
            with self.subTest(label):
                State.hook = lambda m, p, q, b, body=body: (200, body, None) if p == "product/getCategory" else None
                self.assertEqual(self._client_after_login().get("product/getCategory"), [])

    def test_r2_h4_enrich_with_answers_nobody_can_read_is_not_a_clean_success(self):
        ids = "S-NONE,S-LIST,S-STR,S-ZERO,S-EMPTYOBJ,S-NOINV"
        self.hook_for(stock={"S-NONE": None, "S-LIST": [{"a": 1}], "S-STR": "x", "S-ZERO": 0, "S-EMPTYOBJ": {},
                             "S-NOINV": {"inventories": []}})
        rc = self.run_cli("enrich", "--ids", ids)
        out = self.latest("enrich")
        meta = read_json(os.path.join(out, "enrich_meta.json"))
        self.assertEqual(rc, 3)                                             # NOT 0: it does not look complete
        self.assertFalse(meta["incomplete"])                                # nothing stopped it...
        self.assertEqual(meta["exit_code_reasons"], ["uninterpretable_answers"])   # ...but it needs attention
        self.assertEqual([a["id"] for a in meta["uninterpretable_answers"]],
                         ["S-NONE", "S-LIST", "S-STR", "S-ZERO", "S-EMPTYOBJ", "S-NOINV"])
        self.assertTrue(any("NOT reported as a clean success" in w for w in meta["warnings"]))
        prods = read_csv(os.path.join(out, "enrich_products.csv"))
        self.assertEqual(len(prods), 6)
        for r in prods:
            self.assertEqual((r["inventory_parse_ok"], r["us_inventory_status"], r["eligible_variants"], r["us_variant_rows"]),
                             ("False", "unknown_not_interpretable", "", ""), r["cj_product_id"])
        raw = read_json(os.path.join(out, "enrich_raw.json"))             # what CJ sent is kept as it came
        self.assertEqual([raw[i]["stock"] for i in ("S-NONE", "S-LIST", "S-STR", "S-ZERO", "S-EMPTYOBJ")],
                         [None, [{"a": 1}], "x", 0, {}])
        self.assertNotIn("AttributeError", meta["incomplete_reason"])

    def test_r2_h4_a_nameless_object_stops_enrich_and_keeps_what_was_done(self):
        self.hook_for(stock={"C-KIT-P1": None})            # replaced below by an envelope-less body for the 2nd product
        State.hook = lambda m, p, q, b: ((200, {"message": "maintenance"}, None)
                                         if p == "product/stock/getInventoryByPid" and q.get("pid") == "BAD" else None)
        rc = self.run_cli("enrich", "--ids", "C-KIT-P1,BAD,C-KIT-P2")
        meta = read_json(os.path.join(self.latest("enrich"), "enrich_meta.json"))
        self.assertEqual(rc, 3)
        self.assertTrue(meta["incomplete"])
        self.assertIn("InvalidResponse", meta["incomplete_reason"])
        self.assertEqual(meta["not_processed"], ["C-KIT-P2"])
        prods = {r["cj_product_id"]: r for r in read_csv(os.path.join(self.latest("enrich"), "enrich_products.csv"))}
        self.assertEqual(prods["C-KIT-P1"]["variants_us_area_reported"], "2")
        self.assertIn("InvalidResponse", prods["BAD"]["request_error"])

    def test_r2_h4_queryByVid_answers_that_are_not_lists_are_flagged_and_exit_3(self):
        for label, answer in (("null", None), ("object", {}), ("text", "x"), ("number", 0), ("empty list", [])):
            with self.subTest(label):
                rc, out, prod, checks = self.enrich_one("Q", [vrow("Q-V1", "US", 5)], query={"Q-V1": answer})
                meta = read_json(os.path.join(out, "enrich_meta.json"))
                self.assertEqual(rc, 3)
                self.assertEqual(checks["Q-V1"]["us_area_status"], "answer_unreadable")
                self.assertEqual(checks["Q-V1"]["freight_status"], "not_requested_us_area_not_reported")
                self.assertEqual([a["endpoint"] for a in meta["uninterpretable_answers"]], ["product/stock/queryByVid"])
                self.assertEqual(State.freight_bodies, [])
                State.freight_bodies = []

    def test_r2_h4_a_category_tree_without_the_documented_structure_is_rejected_before_any_product_request(self):
        good_third = {"categoryId": "C-KIT", "categoryName": "Kitchen Storage"}
        wrap = lambda third: [{"categoryFirstName": "H", "categoryFirstList": [                         # noqa: E731
            {"categorySecondName": "Kitchen", "categorySecondList": [third]}]}]
        cases = {"null": None, "object": {"a": 1}, "text": "x", "empty list": [], "entry not object": ["x"],
                 "first list not list": [{"categoryFirstName": "H", "categoryFirstList": {"a": 1}}],
                 "second list not list": [{"categoryFirstName": "H", "categoryFirstList": [
                     {"categorySecondName": "K", "categorySecondList": "x"}]}],
                 "third not object": wrap("x"),
                 "no categoryId": wrap({"categoryName": "Kitchen Storage"}),
                 "categoryId null": wrap({"categoryId": None, "categoryName": "Kitchen Storage"}),
                 "categoryId empty": wrap({"categoryId": "  ", "categoryName": "Kitchen Storage"}),
                 "categoryId bool": wrap({"categoryId": True, "categoryName": "Kitchen Storage"}),
                 "categoryId list": wrap({"categoryId": ["a"], "categoryName": "Kitchen Storage"})}
        for label, tree in cases.items():
            for command in ("categories", "run"):
                with self.subTest(label=label, command=command):
                    State.list_calls = 0
                    State.hook = lambda m, p, q, b, tree=tree: ok_resp(tree) if p == "product/getCategory" else None
                    self.assertEqual(self.run_cli(command), 1)
                    self.assertEqual(State.list_calls, 0)                       # no catalogue request (50 points)
        State.hook = lambda m, p, q, b: ok_resp(wrap(good_third)) if p == "product/getCategory" else None
        self.assertEqual(self.run_cli("categories"), 0)                         # the documented shape still works

    def test_r2_h8_authentication_with_data_of_an_unexpected_type_is_a_clean_global_failure(self):
        for data in ("string", [1, 2], 123, None, {}, {"accessToken": 123}, {"accessToken": ""}, {"accessToken": "  "},
                     {"accessToken": None}, {"accessToken": ["t"]}):
            with self.subTest(data=data):
                c = CJClient(API_KEY, base_url=self.url, min_interval=0, allow_test_server=True)
                with mock.patch.object(CJClient, "_call", return_value=data):
                    with self.assertRaises(CJGlobalError) as cm:
                        c.authenticate()
                self.assertIn("no access token", str(cm.exception))
                self.assertIsNone(c._token)
        c = CJClient(API_KEY, base_url=self.url, min_interval=0, allow_test_server=True)
        with mock.patch.object(CJClient, "_call", return_value={"accessToken": "TOK-ABCDEF-123", "refreshToken": 5}):
            c.authenticate()                                                    # a non-text refresh token is ignored
        self.assertEqual(c._token, "TOK-ABCDEF-123")

    # ---- H-5: totals kept apart --------------------------------------------------------------------------
    def test_r2_h5_unverified_stock_never_raises_a_figure_that_reads_as_verified(self):
        audit = pv("T-AUDIT", [vrow("a1", "US", 2, 0, verified=1), vrow("a2", "US", 5000, 0, verified=2)])
        mixed = pv("T-MIXED", [vrow("m1", "US", 2, 0, verified=1), vrow("m2", "US", 5, 0, verified=1),
                               vrow("m3", "US", 9, 0, verified=2), vrow("m4", "US", 0, 40, verified=1)])
        rc, out = self.run_products([audit, mixed], extra={"min_variant_inventory": 3})
        rows = {r["cj_product_id"]: r for r in read_csv(os.path.join(out, "products.csv"))}
        cols = ("us_variants_eligible", "us_real_stock_reported_total", "us_real_stock_verified_total",
                "us_real_stock_meeting_minimum_total", "us_real_stock_eligible_total", "us_factory_stock_reported_total")
        # audit case with minimum 3: variant a1 (2, verified) is below it, a2 (5000) is not verified
        self.assertNotIn("T-AUDIT", rows)
        dropped = {r["cj_product_id"]: r for r in read_csv(os.path.join(out, "dropped_products.csv"))}
        self.assertEqual(dropped["T-AUDIT"]["drop_reason"], "real_stock_but_not_verified")
        r = rows["T-MIXED"]
        self.assertEqual(tuple(r[c] for c in cols), ("1", "16", "7", "14", "5", "40"))
        self.assertEqual(r["us_eligibility_rule"], "min_variant_inventory=3; require_verified_variant=True")
        self.assertEqual(r["us_inventory_status"], "us_real_verified_stock_country_level")
        # the exact audit figures with the default minimum (1): 5002 reported, but only 2 verified / eligible
        rc, out = self.run_products([audit])
        r = read_csv(os.path.join(out, "products.csv"))[0]
        self.assertEqual(tuple(r[c] for c in cols), ("1", "5002", "2", "5002", "2", "0"))
        self.assertEqual(r["us_verified_flag_of_stock"], "mixed")
        # verification not required: the eligible figure includes unverified stock and the status says so
        rc, out = self.run_products([audit], extra={"require_verified_variant": False})
        r = read_csv(os.path.join(out, "products.csv"))[0]
        self.assertEqual(tuple(r[c] for c in cols), ("2", "5002", "2", "5002", "5002", "0"))
        self.assertEqual(r["us_inventory_status"], "us_real_stock_country_level_verification_not_required")
        self.assertEqual(r["us_eligibility_rule"], "min_variant_inventory=1; require_verified_variant=False")

    def test_r2_h5_unknown_inventory_leaves_every_total_empty(self):
        rc, out = self.run_products([pv("U-1", "not json"), pv("U-2", [vrow("u", "us", 9)]),
                                     pv("U-3", [vrow("u", "US", OMIT)])])
        for r in read_csv(os.path.join(out, "products.csv")):
            for col in ("us_variants_eligible", "us_real_stock_reported_total", "us_real_stock_verified_total",
                        "us_real_stock_meeting_minimum_total", "us_real_stock_eligible_total",
                        "us_factory_stock_reported_total", "us_verified_flag_of_stock"):
                self.assertEqual(r[col], "", (r["cj_product_id"], col))
            self.assertEqual(r["us_inventory_status"], "unknown_not_interpretable")
        header = read_csv(os.path.join(out, "products.csv"))[0].keys()
        for old in ("us_real_stock_total", "us_virtual_factory_stock_total", "us_variants_with_real_verified_stock"):
            self.assertNotIn(old, header)

    # ---- H-6: formulas in CSV ----------------------------------------------------------------------------
    def test_r2_h6_csv_protect_is_reversible_and_leaves_numbers_and_ids_exact(self):
        cp, cu = cj_extract.csv_protect, cj_extract.csv_unprotect
        for text in ("=1+1", "+1+1", "-1+1", "@SUM(A1)", "\t=x", "\r=x", "\n=x", "'=x", "''=x", "'-1+1", "-", "+", "@",
                     '=HYPERLINK("http://evil.example","x")', "+cmd|' /C calc'!A0", "-2+3", "=", "-abc"):
            protected = cp(text)
            self.assertEqual(protected, "'" + text, text)
            self.assertEqual(cu(protected), text, text)
        for same in ("-5", "+5", "007", "1234567890123456789", "-1234567890123456789", "1.5", "-1.5", "abc", "a=b", "x-1",
                     "", "'abc", "'5", " =x", "0", "US-California"):
            self.assertEqual(cp(same), same, same)
            self.assertEqual(cu(same), same, same)
        for value in (5, -5, 1.5, None, True, [1], {"a": 1}):
            self.assertIs(cp(value), value)

    def test_r2_h6_every_csv_is_protected_and_raw_json_is_untouched(self):
        evil = ['=HYPERLINK("http://evil.example","click")', "+cmd|' /C calc'!A0", "-1+1", "@SUM(1+1)", "\t=1", "\r=1",
                "\n=1", "'=1"]
        products = [pv(f"E-{i}", [vrow(f"E-V{i}", "US", 5)], nameEn=evil[i], supplierName=evil[(i + 1) % 8],
                       sku=evil[(i + 2) % 8]) for i in range(8)]
        products += [pv(f"D-{i}", [vrow(f"D-V{i}", "US", 0, 0)], nameEn=evil[i], sku=evil[(i + 3) % 8]) for i in range(8)]
        products.append(pv("-5", [vrow("-9", "US", 5)], nameEn="numeric-looking id"))            # a plain number: untouched
        tree = [{"categoryFirstName": "=Home", "categoryFirstList": [{"categorySecondName": "+Kitchen", "categorySecondList": [
            {"categoryId": "C-KIT", "categoryName": "@Kitchen Storage"}]}]}]
        row = dict(self.US_ROW, areaEn="=EVIL()", areaId="@9", stock=[{"stockId": "=S-1", "inventory": 5}])

        def hook(method, path, q, body):
            if path == "product/getCategory":
                return (200, envelope(tree), None)
            if path == "product/listV2":
                return (200, envelope(list_page(products)), None)
            if path == "product/stock/getInventoryByPid":
                return (200, envelope({"variantInventories": [vrow("-9", "US", 5)]}), None)
            if path == "product/stock/queryByVid":
                return (200, envelope([row]), None)
            if path == "logistic/freightCalculate":
                State.freight_bodies.append(body)
                return (200, envelope([{"logisticName": "=1+1", "logisticPrice": 4.2, "logisticAging": "+3-5"}]), None)
        State.hook = hook
        State.freight_bodies = []
        self.write_cfg(self.KIT_ONLY | {"category_rules": [{"label": "K", "patterns": ["kitchen"]}]})
        self.assertEqual(self.run_cli("run"), 0)
        self.assertEqual(self.run_cli("categories"), 0)
        self.assertEqual(self.run_cli("enrich", "--ids=-5,-abc", "--zips", "10001"), 0)
        self.assertTrue(State.freight_bodies)
        seen_files = 0
        for prefix in ("run", "categories", "enrich"):
            folder = self.latest(prefix)
            for name in sorted(os.listdir(folder)):
                if not name.endswith(".csv"):
                    continue
                seen_files += 1
                with open(os.path.join(folder, name), encoding="utf-8-sig", newline="") as fh:
                    for rec in csv.reader(fh):
                        for cell in rec:
                            if cell and cell[0] in "=+-@\t\r\n":
                                self.assertRegex(cell, r"^[+-]?[0-9]+(\.[0-9]+)?$", (name, cell))
        self.assertGreaterEqual(seen_files, 10)
        run_dir = self.latest("run")
        prods = {r["cj_product_id"]: r for r in read_csv(os.path.join(run_dir, "products.csv"))}
        for i in range(8):                                                       # originals come back exactly
            self.assertEqual(cj_extract.csv_unprotect(prods[f"E-{i}"]["name"]), evil[i])
            self.assertEqual(cj_extract.csv_unprotect(prods[f"E-{i}"]["supplier_name"]), evil[(i + 1) % 8])
        self.assertEqual(prods["-5"]["name"], "numeric-looking id")             # the id "-5" was not altered
        dropped = read_csv(os.path.join(run_dir, "dropped_products.csv"))
        self.assertEqual(sorted(cj_extract.csv_unprotect(r["name"]) for r in dropped), sorted(evil))
        cats = read_csv(os.path.join(self.latest("categories"), "categories_all.csv"))[0]
        self.assertEqual([cj_extract.csv_unprotect(cats[k]) for k in ("first", "second", "third")],
                         ["=Home", "+Kitchen", "@Kitchen Storage"])
        raw = read_json(os.path.join(run_dir, "products_raw.json"))             # the raw JSON is NOT protected
        self.assertEqual([p["nameEn"] for p in raw[:8]], evil)
        enr = self.latest("enrich")
        whs = read_csv(os.path.join(enr, "enrich_variant_warehouses.csv"))[0]
        self.assertEqual((cj_extract.csv_unprotect(whs["area"]), cj_extract.csv_unprotect(whs["area_id"]),
                          cj_extract.csv_unprotect(whs["stock_ids"])), ("=EVIL()", "@9", "=S-1"))
        fr = read_csv(os.path.join(enr, "enrich_freight.csv"))[0]
        self.assertEqual((cj_extract.csv_unprotect(fr["logisticName"]), cj_extract.csv_unprotect(fr["logisticAging_raw"])),
                         ("=1+1", "+3-5"))
        raw_enr = read_json(os.path.join(enr, "enrich_raw.json"))
        self.assertEqual(raw_enr["-5"]["freight"][0]["response"][0]["logisticName"], "=1+1")

    # ---- H-7: request failures show up in the tracking files -----------------------------------------------
    def test_r2_h7_a_failed_queryByVid_is_shown_in_its_variant_row_and_in_the_product_row(self):
        failing = (200, {"code": 1600300, "result": False, "message": "Param error", "data": None}, None)
        rc, out, prod, checks = self.enrich_one("H7Q", [vrow("Q-OK", "US", 5), vrow("Q-FAIL", "US", 5), vrow("Q-NEXT", "US", 5)],
                                                query={"Q-OK": [dict(self.US_ROW)], "Q-FAIL": failing, "Q-NEXT": [dict(self.US_ROW)]})
        self.assertEqual(rc, 3)
        self.assertEqual(set(checks), {"Q-OK", "Q-FAIL"})                        # the next variant was never asked
        c = checks["Q-FAIL"]
        self.assertEqual((c["us_area_status"], c["warehouse_parse_ok"], c["variant_query_attempted"]),
                         ("request_failed", "False", "True"))
        self.assertIn("CJRequestRejected", c["request_error"])
        self.assertIn("Param error", c["request_error"])
        self.assertIn("request failed", c["needs_review"])
        self.assertNotEqual(c["us_area_status"], "answer_unreadable")           # not mislabelled as a format problem
        self.assertEqual(checks["Q-OK"]["us_area_status"], "us_area_reported_with_real_stock")
        self.assertIn("CJRequestRejected", prod["request_error"])
        self.assertIn("INCOMPLETE", prod["needs_review"])

    def test_r2_h7_a_failed_freight_is_shown_in_its_variant_row_and_never_looks_like_a_quote(self):
        for label, answer in (("API code", (200, {"code": 1600300, "result": False, "message": "Param error",
                                                  "data": None}, None)),
                              ("HTML 200", (200, b"<html>maintenance</html>", "text/html"))):
            with self.subTest(label):
                rc, out, prod, checks = self.enrich_one("H7F", [vrow("F-V1", "US", 5)], query={"F-V1": [dict(self.US_ROW)]},
                                                        freight={"F-V1": answer})
                self.assertEqual(rc, 3)
                c = checks["F-V1"]
                self.assertEqual((c["freight_status"], c["us_area_reported_with_real_stock"]), ("request_failed", "True"))
                self.assertTrue(c["request_error"])
                self.assertIn("freightCalculate request failed", c["needs_review"])
                fr = read_csv(os.path.join(out, "enrich_freight.csv"))
                self.assertEqual([(r["quote_status"], r["logisticPrice_usd"], r["logisticName"]) for r in fr],
                                 [("request_failed", "", "")])
                self.assertTrue(fr[0]["quote_problem"])
                self.assertNotIn("quoted", [r["quote_status"] for r in fr])
                self.assertIn(prod["freight_requests"], ("1",))
                self.assertEqual((prod["freight_quotes"], prod["request_error"] != ""), ("0", True))

    # ---- H-9: products without id, entries that are not objects, ids that stay exact -------------------------
    def test_r2_h9_an_unusable_id_never_appears_in_the_id_column_and_non_objects_are_listed(self):
        good = [vrow("X-V1", "US", 5)]
        listing = [None, "text", 5, [1], pv(1.2345678901234567e18, good, nameEn="float id"),
                   pv(["x"], good, nameEn="list id"), pv(OMIT, good, nameEn="absent id"), pv("OK-1", good)]
        rc, out = self.run_products(listing, extra={"product_url_template": "https://example.test/p/{id}"})
        self.assertEqual(rc, 0)
        meta = read_json(os.path.join(out, "run_meta.json"))
        rows = {r["name"]: r for r in read_csv(os.path.join(out, "products.csv"))}
        for name in ("float id", "list id", "absent id"):
            self.assertEqual((rows[name]["cj_product_id"], rows[name]["cj_link"]), ("", ""), name)
            self.assertIn("id as received", rows[name]["needs_review"], name)
            self.assertIn("no usable id", rows[name]["cj_lookup_hint"], name)
        self.assertIn("id as received: absent", rows["absent id"]["needs_review"])
        self.assertEqual(rows["Synthetic OK-1"]["cj_link"], "https://example.test/p/OK-1")
        dropped = read_csv(os.path.join(out, "dropped_products.csv"))
        self.assertEqual([(r["products_raw_index"], r["drop_reason"], r["inventory_knowledge"]) for r in dropped],
                         [("0", "entry_not_an_object", "unknown"), ("1", "entry_not_an_object", "unknown"),
                          ("2", "entry_not_an_object", "unknown"), ("3", "entry_not_an_object", "unknown")])
        self.assertIn("NoneType", dropped[0]["detail"])
        self.assertEqual(meta["dropped_by_reason"], {"entry_not_an_object": 4})
        self.assertEqual(meta["malformed_products"], 4)
        self.assertEqual(len(read_json(os.path.join(out, "products_raw.json"))), 8)

    def test_r2_identifiers_of_19_digits_stay_exact_in_requests_csv_and_json(self):
        big, big2 = "1234567890123456789", "9007199254740993"
        tree = [{"categoryFirstName": "H", "categoryFirstList": [{"categorySecondName": "Kitchen", "categorySecondList": [
            {"categoryId": int(big), "categoryName": "Kitchen Storage"}]}]}]
        sent = []

        def hook(method, path, q, body):
            sent.append((path, dict(q), body))
            if path == "product/getCategory":
                return (200, envelope(tree), None)
            if path == "product/listV2":
                return (200, envelope(list_page([pv(int(big), [vrow(int(big2), "US", 5)]), pv(big2, [vrow(big, "US", 5)])])), None)
            if path == "product/stock/getInventoryByPid":
                return (200, envelope({"variantInventories": [vrow(big2, "US", 5)]}), None)
            if path == "product/stock/queryByVid":
                return (200, envelope([dict(self.US_ROW)]), None)
            if path == "logistic/freightCalculate":
                return (200, envelope([{"logisticName": "USPS", "logisticPrice": 1}]), None)
        State.hook = hook
        self.write_cfg(self.KIT_ONLY)
        self.assertEqual(self.run_cli("run"), 0)
        self.assertEqual([s[1]["categoryId"] for s in sent if s[0] == "product/listV2"], [big])
        out = self.latest("run")
        self.assertEqual(sorted(r["cj_product_id"] for r in read_csv(os.path.join(out, "products.csv"))), sorted([big, big2]))
        self.assertEqual(read_csv(os.path.join(out, "categories_all.csv"))[0]["category_id"], big)
        with open(os.path.join(out, "products_raw.json"), encoding="utf-8") as fh:
            self.assertIn(big, fh.read())
        path = self.write_ids(b"\xef\xbb\xbf# comment\r\n" + big.encode() + b"\r\n007\r\n  " + big2.encode() + b"  \r\n")
        sent.clear()
        self.assertEqual(self.run_cli("enrich", "--ids-file", path), 0)
        self.assertEqual([s[1]["pid"] for s in sent if s[0].endswith("getInventoryByPid")], [big, "007", big2])
        self.assertEqual({s[1]["vid"] for s in sent if s[0].endswith("queryByVid")}, {big2})
        self.assertEqual({s[2]["products"][0]["vid"] for s in sent if s[0].endswith("freightCalculate")}, {big2})
        enr = self.latest("enrich")
        self.assertEqual([r["cj_product_id"] for r in read_csv(os.path.join(enr, "enrich_products.csv"))], [big, "007", big2])
        self.assertEqual(list(read_json(os.path.join(enr, "enrich_raw.json"))), [big, "007", big2])

    # ---- H-10: what an identifier cannot be ------------------------------------------------------------------
    def test_r2_h10_ids_that_are_delimiters_urls_or_non_ascii_are_rejected_before_any_request(self):
        for text in ("a,b", '"123",', "a;b", "https://cjdropshipping.com/product/x.html", "../etc", "a&x=1", "a#b",
                     "١٢٣", "a=b", "a:b", "(1)", "'1'", "a|b", "a%20b", "<1>", "café", "a\\b", "a?b"):
            with self.subTest(line=text):
                State.seen_paths = []
                before = set(os.listdir(self.tmp))
                path = self.write_ids(text.encode("utf-8") + b"\n")
                self.assertEqual(self.run_cli("enrich", "--ids-file", path), 1)
                self.assertEqual(State.seen_paths, [])
                self.assertEqual({d for d in os.listdir(self.tmp) if d.startswith("enrich_")}, set())
        for text in ("a&x=1", "a#b", "(1)", "café", "a=b"):              # --ids takes the same rule
            with self.subTest(arg=text):
                self.assertEqual(self.run_cli("enrich", "--ids", text), 1)
                self.assertEqual(State.seen_paths, [])

    def test_r2_h10_no_id_format_is_enforced_and_the_evidence_is_documented(self):
        guid, digits, other = "0A1B2C3D-0000-4abc-8def-1234567890AB", "1234567890123456789", "ABC-123_x.y"
        State.hook = lambda m, p, q, b: ((200, envelope({"variantInventories": []}), None)
                                         if p == "product/stock/getInventoryByPid" else None)
        self.assertEqual(self.run_cli("enrich", "--ids", f"{guid},{digits},{other}"), 3)     # unknown inventory -> 3
        meta = read_json(os.path.join(self.latest("enrich"), "enrich_meta.json"))
        self.assertEqual(meta["id_shapes"], {"guid36": 1, "digits": 1, "other": 1})
        self.assertEqual(meta["requested_ids"], [guid, digits, other])                       # all three were accepted
        self.assertIn("NO se ha visto ningun valor real", meta["id_format_note"])
        self.assertIn("pid 40, vid 200", meta["id_format_note"])
        self.assertIn("NO valida ningun formato", meta["id_format_note"])

    # ---- H-11 ------------------------------------------------------------------------------------------------
    def test_r2_h11_python_float_syntax_is_not_read_as_a_count(self):
        for text in ("1_0", "1e3", "1E3", "٥", "١٢", "+5", "5 0", "0x10", "1,000", "5e0", " 1_0 "):
            self.assertIsNone(cj_extract.parse_count(text), text)
        rc, out = self.run_products([pv("N-1", [vrow("n", "US", "1_0")]), pv("N-2", [vrow("n", "US", "٥")]),
                                     pv("N-3", [vrow("n", "US", "1e3")])])
        rows = {r["cj_product_id"]: r for r in read_csv(os.path.join(out, "products.csv"))}
        for pid in ("N-1", "N-2", "N-3"):
            self.assertEqual((rows[pid]["us_inventory_status"], rows[pid]["us_real_stock_reported_total"]),
                             ("unknown_not_interpretable", ""), pid)

    # ---- H-13 / H-14 -----------------------------------------------------------------------------------------
    def test_r2_h13_the_project_has_no_leftover_patch_scripts(self):
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        self.assertEqual([f for f in os.listdir(root) if f.startswith("patch_")], [])

    def test_r2_h14_the_variant_id_1_and_the_text_1_are_one_variant(self):
        rc, out = self.run_products([pv("V-1", [vrow(1, "US", 2), vrow("1", "US", 2)])])
        self.assertEqual(read_csv(os.path.join(out, "products.csv"))[0]["us_variants_eligible"], "1")
        rc, out, prod, checks = self.enrich_one("V-ENR", [vrow(1, "US", 2), vrow("1", "US", 2)],
                                                query={"1": [dict(self.US_ROW)]})
        self.assertEqual((prod["eligible_variants"], prod["variants_queried"]), ("1", "1"))

    # (the round-2 version of this test asserted the OLD behaviour, other_country_only = "known" + dropped; round 3 (B)
    #  replaced it by test_r3_b_* because that was not conservative enough)


    # =====================  v6 round 3: F, D, E, B, C (second independent review)  =====================
    # ---- F: absolute ceilings ---------------------------------------------------------------------------
    def test_r3_f_the_ceilings_are_2_pages_and_3500_points_in_the_code(self):
        self.assertEqual(REAL_CEILINGS, {"pages": 2, "points": 3500})        # captured at import, before any patching
        with real_ceilings():
            self.assertEqual((cj_extract.ABSOLUTE_MAX_PAGES_PER_CATEGORY, cj_client.ABSOLUTE_MAX_POINTS), (2, 3500))
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        for name in ("config.json", "config.example.json"):
            with open(os.path.join(root, name), encoding="utf-8-sig") as fh:
                cfg = json.load(fh)
            self.assertEqual((cfg["max_pages_per_category"], cfg["max_points"]), (2, 3500), name)

    def test_r3_f_values_above_the_ceilings_are_rejected_before_anything_runs(self):
        with real_ceilings():
            for key, value in (("max_pages_per_category", 3), ("max_pages_per_category", 10),
                               ("max_pages_per_category", 60), ("max_points", 3501), ("max_points", 15000),
                               ("max_points", 50000)):
                for command in (("run", "--dry-run"), ("run",), ("enrich", "--ids", "X"), ("categories",)):
                    with self.subTest(key=key, value=value, command=command):
                        State.seen_paths = []
                        self.write_cfg({"max_pages_per_category": 2, "max_points": 3500, key: value})
                        before = set(os.listdir(self.tmp))
                        err = io.StringIO()
                        with contextlib.redirect_stderr(err):
                            self.assertEqual(self.run_cli(*command), 1)
                        self.assertEqual(State.seen_paths, [])                       # no authentication, no request
                        self.assertEqual(set(os.listdir(self.tmp)), before)          # no output folder
                        self.assertIn("MAXIMO ABSOLUTO", err.getvalue())
                        self.assertIn(key, err.getvalue())

    def test_r3_f_values_equal_to_or_below_the_ceilings_are_accepted(self):
        with real_ceilings():
            for pages, points in ((2, 3500), (1, 3500), (2, 10), (1, 10), (2, 100)):
                with self.subTest(pages=pages, points=points):
                    self.write_cfg({"max_pages_per_category": pages, "max_points": points})
                    self.assertEqual(self.run_cli("categories"), 0)

    def test_r3_f_max_points_on_the_command_line_can_lower_but_never_raise(self):
        with real_ceilings():
            self.write_cfg({"max_pages_per_category": 2, "max_points": 3500})
            err = io.StringIO()
            for cli in ("3501", "4000", "50000", "99999999"):
                with self.subTest(cli=cli), contextlib.redirect_stderr(err):
                    State.seen_paths = []
                    self.assertEqual(self.run_cli("run", "--dry-run", base_args=["--max-points", cli]), 1)
                    self.assertEqual(State.seen_paths, [])
            self.assertIn("MAXIMO ABSOLUTO", err.getvalue())
            self.assertIn("cli", err.getvalue())                                      # it names the origin
            self.write_cfg({"max_pages_per_category": 2, "max_points": 100})          # a low config cannot be raised either
            with contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(self.run_cli("run", "--dry-run", base_args=["--max-points", "3501"]), 1)
                self.assertEqual(self.run_cli("run", "--dry-run", base_args=["--max-points", "3500"]), 1)   # ronda 4 (H-1)
            self.assertEqual(self.run_cli("run", "--dry-run", base_args=["--max-points", "50"]), 0)   # lowering works
            rec = read_json(os.path.join(self.latest("run"), "dry_run_plan.json"))
            self.assertEqual(rec["config_effective"]["values"]["max_points"], 50)

    def test_r3_f_the_client_itself_refuses_a_budget_above_the_ceiling(self):
        with real_ceilings():
            self.assertEqual(CJClient(API_KEY, base_url=self.url, min_interval=0, allow_test_server=True).max_points, 3500)
            for ok_value in (0, 10, 3500):
                self.assertEqual(CJClient(API_KEY, base_url=self.url, min_interval=0, max_points=ok_value,
                                          allow_test_server=True).max_points, ok_value)
            for bad in (3501, 15000, 10 ** 6, -1, True, "100", 100.0, [100]):
                with self.subTest(bad=bad), self.assertRaises(ValueError):
                    CJClient(API_KEY, base_url=self.url, min_interval=0, max_points=bad, allow_test_server=True)

    def test_r3_f_page_size_still_bounds_the_pages_limit_below_the_ceiling(self):
        with real_ceilings():
            self.write_cfg({"page_size": 100, "max_pages_per_category": 2, "max_points": 3500})
            self.assertEqual(self.run_cli("run", "--dry-run"), 0)
            self.write_cfg({"page_size": 100, "max_pages_per_category": 0, "max_points": 3500})
            with contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(self.run_cli("run", "--dry-run"), 1)

    # ---- D: country_code is validated with fullmatch ----------------------------------------------------
    def test_r3_d_country_code_regex_must_match_the_whole_text(self):
        for bad in ("US\n", "US\r\n", "US\r", "US ", " US", "\nUS", "U\nS", "US\x00", "US\t", "us", "Us", "USA", "U", "",
                    "U1", "ÜS", "ＵＳ"):
            self.assertIsNone(cj_extract.COUNTRY_CODE_RE.fullmatch(bad), repr(bad))
        for good in ("US", "GB", "CN"):
            self.assertIsNotNone(cj_extract.COUNTRY_CODE_RE.fullmatch(good))

    def test_r3_d_a_country_code_with_a_line_break_is_rejected_in_the_config_before_anything_runs(self):
        for bad in ("US\n", "US\r\n", "\nUS", "U\nS", "US ", "US\x00"):
            with self.subTest(bad=bad):
                State.seen_paths = []
                self.write_cfg({"country_code": bad})
                before = set(os.listdir(self.tmp))
                err = io.StringIO()
                with contextlib.redirect_stderr(err):
                    self.assertEqual(self.run_cli("run", "--dry-run"), 1)
                self.assertEqual(State.seen_paths, [])
                self.assertEqual(set(os.listdir(self.tmp)), before)
                self.assertIn("country_code", err.getvalue())

    def test_r3_d_a_row_country_with_a_line_break_is_not_read_as_the_configured_country(self):
        a = cj_extract.analyze_variant_inventories
        res = a(json.dumps([vrow("V1", "US\n", 5)]), "US")
        self.assertEqual((res["ok"], res["problem"], res["rows"]), (False, "country_format_unexpected", []))
        rc, out = self.run_products([pv("NL", [vrow("v", "US\n", 5)])])
        row = read_csv(os.path.join(out, "products.csv"))[0]
        self.assertEqual((row["us_inventory_status"], row["us_inventory_problem"], row["us_real_stock_reported_total"]),
                         ("unknown_not_interpretable", "country_format_unexpected", ""))
        rc, out, prod, checks = self.enrich_one("NLQ", [vrow("NLQ-V1", "US", 5)],
                                                query={"NLQ-V1": [dict(self.US_ROW, countryCode="US\n")]})
        self.assertEqual((checks["NLQ-V1"]["us_area_status"], checks["NLQ-V1"]["us_area_reported_with_real_stock"]),
                         ("country_format_unexpected", "False"))
        self.assertEqual(State.freight_bodies, [])

    # ---- E: strict answer envelope ------------------------------------------------------------------------
    def test_r3_e_envelopes_that_do_not_say_success_unambiguously_are_not_successes(self):
        ambiguous = {"code null": {"code": None, "data": [1]}, "code text": {"code": "200", "data": [1]},
                     "code float": {"code": 200.0, "data": [1]}, "code true": {"code": True, "data": [1]},
                     "code list": {"code": [200], "data": [1]}, "result null": {"result": None, "data": [1]},
                     "result text": {"result": "true", "data": [1]}, "result Text": {"result": "True", "data": [1]},
                     "result one": {"result": 1, "data": [1]}, "result list": {"result": [True], "data": [1]},
                     "code 200 result null": {"code": 200, "result": None, "data": [1]},
                     "code null result true": {"code": None, "result": True, "data": [1]},
                     "code text result true": {"code": "200", "result": True, "data": [1]},
                     "code 200 result text": {"code": 200, "result": "true", "data": [1]},
                     "code 200 result one": {"code": 200, "result": 1, "data": [1]},
                     "neither": {"data": [1]}, "empty": {}, "message": {"message": "maintenance", "data": [1]}}
        for label, body in ambiguous.items():
            with self.subTest(label):
                State.hook = lambda m, p, q, b, body=body: (200, body, None) if p == "product/getCategory" else None
                c = CJClient(API_KEY, base_url=self.url, min_interval=0, allow_test_server=True)
                c.authenticate()
                with self.assertRaises(CJError):                          # InvalidResponse or a stopping API error
                    c.get("product/getCategory")
                self.assertEqual(c.outcomes["success"], 1)                # only the login was recorded as a success
                self.assertEqual(c.outcomes["unstructured_body"] + c.outcomes["api_error_http200"], 1)
        for label, body in {"code only": {"code": 200, "data": [1]}, "result only": {"result": True, "data": [1]},
                            "both": {"code": 200, "result": True, "data": [1]}}.items():
            with self.subTest(label):
                State.hook = lambda m, p, q, b, body=body: (200, body, None) if p == "product/getCategory" else None
                c = CJClient(API_KEY, base_url=self.url, min_interval=0, allow_test_server=True)
                c.authenticate()
                self.assertEqual(c.get("product/getCategory"), [1])
                self.assertEqual(c.outcomes["success"], 2)

    def test_r3_e_explicit_failures_in_the_envelope_are_still_api_errors_not_invalid_responses(self):
        for label, body in {"result false": {"code": 200, "result": False, "message": "no", "data": [1]},
                            "result false, code null": {"code": None, "result": False, "message": "no", "data": [1]},
                            "code 500": {"code": 500, "result": False, "message": "no", "data": [1]},
                            "code text 1600300": {"code": "1600300", "message": "no", "data": [1]}}.items():
            with self.subTest(label):
                State.hook = lambda m, p, q, b, body=body: (200, body, None) if p == "product/getCategory" else None
                c = CJClient(API_KEY, base_url=self.url, min_interval=0, allow_test_server=True)
                c.authenticate()
                with self.assertRaises(CJError) as cm:
                    c.get("product/getCategory")
                self.assertNotIsInstance(cm.exception, InvalidResponse)
                self.assertEqual(c.outcomes["success"], 1)

    def test_r3_e_the_login_answer_is_held_to_the_same_envelope(self):
        answers = []

        class Login(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_POST(self):
                self.rfile.read(int(self.headers.get("Content-Length", 0)))
                raw = json.dumps(answers[0]).encode()
                self.send_response(200)
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)

        srv = HTTPServer(("127.0.0.1", 0), Login)
        allow_local_server(srv)
        self.addCleanup(ALLOWED_LOCAL_PORTS.discard, srv.server_port)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        try:
            url = f"http://127.0.0.1:{srv.server_port}/api2.0/v1"
            data = {"accessToken": "T-1"}
            for label, body in {"code null": {"code": None, "result": True, "data": data},
                                "code float": {"code": 200.0, "result": True, "data": data},
                                "result null": {"code": 200, "result": None, "data": data},
                                "result text": {"code": 200, "result": "true", "data": data},
                                "no envelope": {"data": data}}.items():
                with self.subTest(label):
                    answers[:] = [body]
                    c = CJClient(API_KEY, base_url=url, min_interval=0, allow_test_server=True)
                    with self.assertRaises(CJError):
                        c.authenticate()
                    self.assertIsNone(c._token)
                    self.assertEqual((c.points_used, c.outcomes["success"]), (0, 0))   # the login costs no points
            answers[:] = [{"code": 200, "result": True, "data": data}]                 # the strict envelope still logs in
            c = CJClient(API_KEY, base_url=url, min_interval=0, allow_test_server=True)
            c.authenticate()
            self.assertEqual(c._token, "T-1")
        finally:
            srv.shutdown()
            srv.server_close()

    def test_r3_e_a_run_with_an_ambiguous_category_envelope_stops_before_any_product_request(self):
        for body in ({"code": None, "data": []}, {"code": "200", "data": []}, {"result": None, "data": []}):
            with self.subTest(body=body):
                State.list_calls = 0
                State.hook = lambda m, p, q, b, body=body: (200, body, None) if p == "product/getCategory" else None
                rc = self.run_cli("run")
                self.assertNotEqual(rc, 0)
                self.assertEqual(State.list_calls, 0)

    # ---- B: a product with no row of the configured country is UNKNOWN ---------------------------------------
    def test_r3_b_other_country_only_is_unknown_kept_in_products_csv_and_marked_for_review(self):
        rc, out = self.run_products([pv("B-CN", [vrow("c1", "CN", 99)]), pv("B-MIX", [vrow("m1", "CN", 5), vrow("m2", "GB", 4)]),
                                     pv("B-OK", [vrow("o1", "US", 5)])])
        self.assertEqual(rc, 0)
        rows = {r["cj_product_id"]: r for r in read_csv(os.path.join(out, "products.csv"))}
        self.assertEqual(set(rows), {"B-CN", "B-MIX", "B-OK"})                       # kept, not dropped
        for pid in ("B-CN", "B-MIX"):
            r = rows[pid]
            self.assertEqual((r["us_inventory_parse_ok"], r["us_inventory_status"], r["us_inventory_problem"]),
                             ("False", "unknown_not_interpretable", "other_country_only"), pid)
            for col in ("us_variants_eligible", "us_real_stock_reported_total", "us_real_stock_verified_total",
                        "us_real_stock_meeting_minimum_total", "us_real_stock_eligible_total",
                        "us_factory_stock_reported_total", "us_verified_flag_of_stock"):
                self.assertEqual(r[col], "", (pid, col))                              # unknown, never 0
            self.assertTrue(r["needs_review"], pid)
            self.assertIn("other_country_only", r["needs_review"], pid)
            self.assertIn("NOT a confirmed absence of stock", r["needs_review"], pid)
        self.assertIn("CN, GB", rows["B-MIX"]["needs_review"])
        self.assertEqual(rows["B-OK"]["us_inventory_status"], "us_real_verified_stock_country_level")
        self.assertEqual(read_csv(os.path.join(out, "dropped_products.csv")), [])
        meta = read_json(os.path.join(out, "run_meta.json"))
        self.assertEqual((meta["products_inventory_unknown"], meta["dropped_by_reason"]), (2, {}))
        self.assertEqual({v["cj_product_id"] for v in read_csv(os.path.join(out, "variants_us.csv"))}, {"B-OK"})

    def test_r3_b_with_keep_unparsed_inventory_false_it_is_dropped_but_still_as_unknown(self):
        rc, out = self.run_products([pv("B-CN", [vrow("c1", "CN", 99)]), pv("B-OK", [vrow("o1", "US", 5)])],
                                    {"keep_unparsed_inventory": False})
        dropped = read_csv(os.path.join(out, "dropped_products.csv"))
        self.assertEqual([(r["cj_product_id"], r["drop_reason"], r["inventory_knowledge"], r["countries_seen"])
                          for r in dropped], [("B-CN", "other_country_only", "unknown", "CN")])
        self.assertIn("NOT a confirmed absence", dropped[0]["detail"])
        self.assertIn("contradicts that filter", dropped[0]["detail"])

    def test_r3_b_a_product_that_does_have_a_row_of_the_country_is_still_classified_as_before(self):
        rc, out = self.run_products([pv("B-Z", [vrow("z1", "US", 0, 0), vrow("z2", "CN", 9)]),
                                     pv("B-F", [vrow("f1", "US", 0, 30), vrow("f2", "CN", 9)])])
        dropped = {r["cj_product_id"]: (r["drop_reason"], r["inventory_knowledge"])
                   for r in read_csv(os.path.join(out, "dropped_products.csv"))}
        self.assertEqual(dropped, {"B-Z": ("us_zero_stock_confirmed", "known"), "B-F": ("factory_only_us", "known")})

    # ---- C: duplicates by vid ---------------------------------------------------------------------------------
    def test_r3_c_identical_repeats_of_a_vid_are_counted_once(self):
        a = cj_extract.analyze_variant_inventories
        res = a(json.dumps([vrow("1", "US", 2, 0, verified=1), vrow(1, "US", 2, 0, verified=1)]), "US")
        self.assertTrue(res["ok"])
        # (round 5: " 1 " used to be read as "1" here; ids are no longer trimmed, so it is now an unreadable vid)
        self.assertFalse(a(json.dumps([vrow(" 1 ", "US", 2, 0, verified=1)]), "US")["ok"])
        self.assertEqual([(str(r["vid"]).strip(), r["cj_real"]) for r in res["rows"]], [("1", 2)])
        rc, out = self.run_products([pv("C-DUP", [vrow("1", "US", 2, 0, verified=1), vrow("1", "US", 2, 0, verified=1)])])
        row = read_csv(os.path.join(out, "products.csv"))[0]
        self.assertEqual((row["us_variants_eligible"], row["us_real_stock_reported_total"],
                          row["us_real_stock_verified_total"], row["us_real_stock_eligible_total"],
                          row["us_real_stock_meeting_minimum_total"]), ("1", "2", "2", "2", "2"))   # NOT 4
        self.assertEqual(len(read_csv(os.path.join(out, "variants_us.csv"))), 1)

    def test_r3_c_a_vid_with_contradictory_data_is_unknown_and_nothing_is_summed_or_chosen(self):
        a = cj_extract.analyze_variant_inventories
        conflicts = {"different real stock": [vrow("1", "US", 2), vrow("1", "US", 9)],
                     "verified vs unverified": [vrow("1", "US", 2, verified=1), vrow("1", "US", 2, verified=2)],
                     "factory differs": [vrow("1", "US", 2, 0), vrow("1", "US", 2, 7)],
                     "int vs text vid": [vrow(1, "US", 2), vrow("1", "US", 3)],
                     "third copy differs": [vrow("1", "US", 2), vrow("1", "US", 2), vrow("1", "US", 3)],
                     "other variant fine": [vrow("1", "US", 2), vrow("2", "US", 5), vrow("1", "US", 4)]}
        for label, inv in conflicts.items():
            res = a(json.dumps(inv), "US")
            self.assertEqual((res["ok"], res["rows"], res["problem"]), (False, [], "duplicate_vid_conflict"), label)
            self.assertIn("not summed", res["detail"], label)
        # other countries' repeats are never used for numbers: they do not make the answer unknown
        res = a(json.dumps([vrow("1", "US", 2), vrow("1", "CN", 5), vrow("1", "CN", 9)]), "US")
        self.assertTrue(res["ok"])
        rc, out = self.run_products([pv("C-BAD", [vrow("1", "US", 2, 0, verified=1), vrow("1", "US", 9, 0, verified=2)]),
                                     pv("C-OK", [vrow("o", "US", 5)])])
        rows = {r["cj_product_id"]: r for r in read_csv(os.path.join(out, "products.csv"))}
        r = rows["C-BAD"]
        self.assertEqual((r["us_inventory_parse_ok"], r["us_inventory_status"], r["us_inventory_problem"]),
                         ("False", "unknown_not_interpretable", "duplicate_vid_conflict"))
        for col in ("us_variants_eligible", "us_real_stock_reported_total", "us_real_stock_verified_total",
                    "us_real_stock_eligible_total", "us_verified_flag_of_stock"):
            self.assertEqual(r[col], "", col)                                       # not 11, not 2, not 9
        self.assertIn("duplicate_vid_conflict", r["needs_review"])
        self.assertEqual({v["cj_product_id"] for v in read_csv(os.path.join(out, "variants_us.csv"))}, {"C-OK"})
        rc, out = self.run_products([pv("C-BAD", [vrow("1", "US", 2), vrow("1", "US", 9)])], {"keep_unparsed_inventory": False})
        d = read_csv(os.path.join(out, "dropped_products.csv"))[0]
        self.assertEqual((d["drop_reason"], d["inventory_knowledge"]), ("duplicate_vid_conflict", "unknown"))

    def test_r3_c_enrich_dedupes_identical_repeats_and_flags_contradictions(self):
        rc, out, prod, checks = self.enrich_one("C-ENR", [vrow("1", "US", 2, 0, verified=1), vrow("1", "US", 2, 0, verified=1)],
                                                query={"1": [dict(self.US_ROW)]})
        self.assertEqual((rc, prod["inventory_parse_ok"], prod["us_variant_rows"], prod["eligible_variants"]),
                         (0, "True", "1", "1"))
        self.assertEqual(list(checks), ["1"])
        rc, out, prod, checks = self.enrich_one("C-ENR2", [vrow("1", "US", 2, 0, verified=1), vrow("1", "US", 9, 0, verified=1)])
        meta = read_json(os.path.join(out, "enrich_meta.json"))
        self.assertEqual(rc, 3)
        self.assertEqual((prod["inventory_parse_ok"], prod["us_inventory_status"], prod["us_variant_rows"],
                          prod["eligible_variants"]), ("False", "unknown_not_interpretable", "", ""))
        self.assertEqual(checks, {})                                                # no variant was queried
        self.assertEqual(meta["exit_code_reasons"], ["uninterpretable_answers"])
        self.assertIn("duplicate_vid_conflict", json.dumps(meta["uninterpretable_answers"]))


    # ---- A: additional .xlsx workbooks (ids and SKUs as real text) ---------------------------------------------------
    BIG, BIG2, LEAD = "1234567890123456789", "9007199254740993", "007"

    def xlsx_world(self, extra_products=(), freight_name="USPS"):
        """One run + one categories + one enrich on synthetic data full of hostile and identifier-like values."""
        evil = ['=HYPERLINK("http://evil.example","x")', "+cmd|' /C calc'!A0", "-1+1", "@SUM(1+1)"]
        products = [pv(int(self.BIG), [vrow(self.BIG2, "US", 5)], nameEn=evil[0], sku=self.LEAD, supplierName=evil[1]),
                    pv(self.BIG2, [vrow(self.BIG, "US", 6)], nameEn=evil[2], sku="00123", supplierName=evil[3]),
                    pv("007", [vrow("0042", "US", 7)], nameEn="leading zeros"),
                    pv("U-1", "not json", nameEn="unknown inventory")] + list(extra_products)
        tree = [{"categoryFirstName": "H", "categoryFirstList": [{"categorySecondName": "Kitchen", "categorySecondList": [
            {"categoryId": int(self.BIG), "categoryName": "Kitchen Storage"}]}]}]
        row = dict(self.US_ROW, areaEn="=EVIL()", areaId="007", stock=[{"stockId": "0099", "inventory": 5}])

        def hook(method, path, q, body):
            if path == "product/getCategory":
                return (200, envelope(tree), None)
            if path == "product/listV2":
                return (200, envelope(list_page(products)), None)
            if path == "product/stock/getInventoryByPid":
                return (200, envelope({"variantInventories": [vrow(self.BIG2, "US", 5), vrow("0042", "US", 3)]}), None)
            if path == "product/stock/queryByVid":
                return (200, envelope([row]), None)
            if path == "logistic/freightCalculate":
                return (200, envelope([{"logisticName": freight_name, "logisticPrice": 4.2, "logisticAging": "3-5"}]), None)
        State.hook = hook
        self.write_cfg(self.KIT_ONLY | {"category_rules": [{"label": "K", "patterns": ["kitchen"]}]})
        self.assertEqual(self.run_cli("run"), 0)
        self.assertEqual(self.run_cli("categories"), 0)
        path = self.write_ids(b"\xef\xbb\xbf" + self.BIG.encode() + b"\r\n007\r\n" + self.BIG2.encode() + b"\r\n")
        self.assertEqual(self.run_cli("enrich", "--ids-file", path, "--zips", "07001,10001"), 0)
        return {"run": os.path.join(self.latest("run"), "run_tables.xlsx"),
                "categories": os.path.join(self.latest("categories"), "categories_tables.xlsx"),
                "enrich": os.path.join(self.latest("enrich"), "enrich_tables.xlsx")}

    def test_r3_a_run_categories_and_enrich_each_write_a_valid_ooxml_workbook(self):
        books = self.xlsx_world()
        expected = {"run": ["products", "dropped_products", "variants_us"],
                    "categories": ["categories_all", "categories_matched"],
                    "enrich": ["enrich_products", "enrich_variant_checks", "enrich_variant_warehouses",
                               "enrich_variants_us", "enrich_freight"]}
        for kind, path in books.items():
            xl = read_xlsx_strict(path)                          # raises on any structural defect
            self.assertEqual(list(xl), expected[kind], kind)
            for sheet in xl:                                     # same header, same number of rows as its CSV
                folder = os.path.dirname(path)
                with open(os.path.join(folder, sheet + ".csv"), encoding="utf-8-sig", newline="") as fh:
                    recs = list(csv.reader(fh))
                header, rows = sheet_table(xl, sheet)
                self.assertEqual(header, recs[0], sheet)
                self.assertEqual(len(rows), len(recs) - 1, sheet)
        # the CSVs are still there and still the ones of round 2 (no id altered by an apostrophe)
        self.assertEqual(sorted(f for f in os.listdir(os.path.dirname(books["enrich"])) if f.endswith(".csv")),
                         ["enrich_freight.csv", "enrich_products.csv", "enrich_variant_checks.csv",
                          "enrich_variant_warehouses.csv", "enrich_variants_us.csv"])
        meta = read_json(os.path.join(os.path.dirname(books["run"]), "run_meta.json"))
        self.assertEqual((meta["xlsx_workbook"]["file"], meta["xlsx_workbook"]["truncated_cells"]), ("run_tables.xlsx", 0))
        self.assertEqual([s["name"] for s in meta["xlsx_workbook"]["sheets"]], expected["run"])
        meta = read_json(os.path.join(os.path.dirname(books["enrich"]), "enrich_meta.json"))
        self.assertEqual(meta["xlsx_workbook"]["file"], "enrich_tables.xlsx")

    def test_r3_a_19_digit_ids_and_leading_zeros_are_exact_text_cells(self):
        books = self.xlsx_world()
        header, rows = sheet_table(read_xlsx_strict(books["run"]), "products")
        by_id = {r["cj_product_id"][1]: r for r in rows}
        self.assertEqual(set(by_id), {self.BIG, self.BIG2, "007", "U-1"})
        for pid, r in by_id.items():
            for col in ("cj_product_id", "category_id"):
                kind, value, style = r[col]
                self.assertEqual((kind, style), ("text", "1"), (pid, col))
        self.assertEqual(by_id[self.BIG]["category_id"][1], self.BIG)                 # 19 digits, category_id from an int
        self.assertEqual(by_id[self.BIG]["cj_sku_spu"][1], "007")                     # SKU keeps its zeros
        self.assertEqual(by_id[self.BIG2]["cj_sku_spu"][1], "00123")
        self.assertEqual(by_id["007"]["cj_product_id"][1], "007")
        _, rows = sheet_table(read_xlsx_strict(books["run"]), "variants_us")
        self.assertEqual({r["vid"][1] for r in rows}, {self.BIG2, self.BIG, "0042"})
        self.assertTrue(all(r["vid"][0] == "text" for r in rows))
        _, rows = sheet_table(read_xlsx_strict(books["categories"]), "categories_all")
        self.assertEqual(rows[0]["category_id"][:1] + (rows[0]["category_id"][1],), ("text", self.BIG))
        xl = read_xlsx_strict(books["enrich"])
        for sheet, cols in (("enrich_products", ("cj_product_id",)), ("enrich_variant_checks", ("cj_product_id", "vid")),
                            ("enrich_variant_warehouses", ("cj_product_id", "vid", "area_id", "stock_ids")),
                            ("enrich_variants_us", ("cj_product_id", "vid")),
                            ("enrich_freight", ("cj_product_id", "vid", "zip"))):
            _, rows = sheet_table(xl, sheet)
            self.assertTrue(rows, sheet)
            for r in rows:
                for col in cols:
                    self.assertEqual(r[col][0], "text", (sheet, col))
        _, rows = sheet_table(xl, "enrich_freight")
        self.assertEqual(sorted({r["zip"][1] for r in rows}), ["07001", "10001"])      # a ZIP keeps its leading zero
        _, rows = sheet_table(xl, "enrich_variant_warehouses")
        self.assertEqual((rows[0]["area_id"][1], rows[0]["stock_ids"][1]), ("007", "0099"))
        _, rows = sheet_table(xl, "enrich_products")
        self.assertEqual([r["cj_product_id"][1] for r in rows], [self.BIG, "007", self.BIG2])

    def test_r3_a_formulas_are_text_cells_with_the_original_text_and_the_csvs_are_untouched(self):
        books = self.xlsx_world()
        with zipfile.ZipFile(books["run"]) as zf:
            for name in zf.namelist():
                self.assertNotIn(b"<f>", zf.read(name))
                self.assertNotIn(b"<f ", zf.read(name))
        _, rows = sheet_table(read_xlsx_strict(books["run"]), "products")
        names = {r["name"][1]: r for r in rows}
        for original in ('=HYPERLINK("http://evil.example","x")', "-1+1"):
            kind, value, style = names[original]["name"]
            self.assertEqual((kind, style), ("text", "1"))              # text cell with the Text format + quotePrefix
        suppliers = {r["supplier_name"][1] for r in rows if "supplier_name" in r}
        self.assertEqual(suppliers, {"+cmd|' /C calc'!A0", "@SUM(1+1)"})                 # no apostrophe added
        # ... while the CSV keeps its round-2 protection (one apostrophe) and the two agree after csv_unprotect
        csv_rows = read_csv(os.path.join(os.path.dirname(books["run"]), "products.csv"))
        self.assertEqual({cj_extract.csv_unprotect(r["name"]) for r in csv_rows if r["name"][:1] in "'"},
                         {'=HYPERLINK("http://evil.example","x")', "-1+1"})
        self.assertEqual({r["cj_product_id"] for r in csv_rows}, {self.BIG, self.BIG2, "007", "U-1"})   # ids: no apostrophe
        _, rows = sheet_table(read_xlsx_strict(books["enrich"]), "enrich_variant_warehouses")
        self.assertEqual(rows[0]["area"][1], "=EVIL()")
        _, rows = sheet_table(read_xlsx_strict(books["enrich"]), "enrich_freight")
        self.assertEqual(rows[0]["logisticName"][:1], ("text",))

    def test_r3_a_counts_are_numbers_and_unknown_or_large_values_are_never_numbers(self):
        books = self.xlsx_world()
        header, rows = sheet_table(read_xlsx_strict(books["run"]), "products")
        by_id = {r["cj_product_id"][1]: r for r in rows}
        ok = by_id["007"]
        self.assertEqual(ok["us_real_stock_reported_total"][:2], ("number", 7.0))
        self.assertEqual(ok["us_variants_eligible"][:2], ("number", 1.0))
        self.assertEqual(ok["us_inventory_parse_ok"][:2], ("text", "True"))              # booleans stay text, as in the CSV
        unknown = by_id["U-1"]
        for col in ("us_real_stock_reported_total", "us_variants_eligible", "us_verified_flag_of_stock"):
            self.assertNotIn(col, unknown)                                              # empty = no cell at all
        for r in rows:
            for col, (kind, value, style) in r.items():
                if kind == "number":
                    self.assertTrue(abs(value) < 10 ** 15, (col, value))
                    self.assertNotIn("id", col.split("_")[-1:], col)
        # direct: an int above Excel's 15 digits, an id-like column and a non-finite float are all text
        tmp = os.path.join(self.tmp, "t.xlsx")
        cj_xlsx.write_workbook(tmp, [{"name": "t", "columns": ["n", "big", "neg", "vid", "cj_product_id", "inf", "nan", "f", "b"],
                                      "rows": [{"n": 5, "big": 10 ** 15, "neg": -(10 ** 15), "vid": 7, "cj_product_id": 12,
                                                "inf": float("inf"), "nan": float("nan"), "f": 1.5, "b": True}]}])
        _, (r,) = sheet_table(read_xlsx_strict(tmp), "t")
        self.assertEqual({k: v[:2] for k, v in r.items()},
                         {"n": ("number", 5.0), "big": ("text", "1000000000000000"), "neg": ("text", "-1000000000000000"),
                          "vid": ("text", "7"), "cj_product_id": ("text", "12"), "inf": ("text", "inf"),
                          "nan": ("text", "nan"), "f": ("number", 1.5), "b": ("text", "True")})

    def test_r3_a_floats_of_extreme_magnitude_are_text_like_large_integers(self):
        tmp = os.path.join(self.tmp, "fl.xlsx")
        values = {"huge": 1e20, "huge_neg": -1e20, "limit": 1e15, "limit_neg": -1e15, "just_below": 999999999999999.0,
                  "just_below_neg": -999999999999999.0, "max": 1.7976931348623157e308, "small": 1.5e-20, "ok": 1.5}
        cj_xlsx.write_workbook(tmp, [{"name": "t", "columns": list(values), "rows": [values]}])
        _, (r,) = sheet_table(read_xlsx_strict(tmp), "t")
        self.assertEqual({k: v[:2] for k, v in r.items()},
                         {"huge": ("text", "1e+20"), "huge_neg": ("text", "-1e+20"), "limit": ("text", "1000000000000000.0"),
                          "limit_neg": ("text", "-1000000000000000.0"), "just_below": ("number", 999999999999999.0),
                          "just_below_neg": ("number", -999999999999999.0), "max": ("text", "1.7976931348623157e+308"),
                          "small": ("number", 1.5e-20), "ok": ("number", 1.5)})
        for k in ("huge", "huge_neg", "limit", "max"):
            self.assertEqual(r[k][2], "1", k)                     # text cells carry the Text style

    def test_r3_a_hostile_text_is_stored_without_corrupting_the_package(self):
        tmp = os.path.join(self.tmp, "h.xlsx")
        nasty = {"amp": "a & b < c > d \"q\" 'r'", "crlf": "line1\r\nline2\rline3\nline4\ttab", "ctrl": "x\x00y\x01z\x1f",
                 "lookalike": "_x0041_ and _X0041_ and _x00zz_", "emoji": "café \U0001f600 中文",
                 "surrogate": "lone\ud800half", "ffff": "a￾b￿c", "spaces": "  lead and trail  ",
                 "formula": "=1+1", "apostrophe": "'=1+1", "xml": "<?xml version='1.0'?><f>1</f>"}
        cj_xlsx.write_workbook(tmp, [{"name": "t", "columns": list(nasty), "rows": [nasty]}])
        _, (r,) = sheet_table(read_xlsx_strict(tmp), "t")                    # still a valid package
        for key, original in nasty.items():
            kind, stored, style = r[key]
            self.assertEqual((kind, style), ("text", "1"), key)
            self.assertEqual(excel_unescape(stored), original, key)        # what Excel reads back is the original
        self.assertEqual(r["amp"][1], nasty["amp"])                          # plain characters are not escaped at all
        self.assertEqual(r["emoji"][1], nasty["emoji"])
        self.assertIn("_x0000_", r["ctrl"][1])
        self.assertIn("_x005F_x0041_", r["lookalike"][1])
        with zipfile.ZipFile(tmp) as zf:                                     # no raw control character in any part
            for name in zf.namelist():
                self.assertFalse(re.search(rb"[\x00-\x08\x0b\x0c\x0e-\x1f]", zf.read(name)), name)

    def test_r3_a_over_long_text_is_cut_to_excels_limit_and_counted(self):
        tmp = os.path.join(self.tmp, "l.xlsx")
        info = cj_xlsx.write_workbook(tmp, [{"name": "t", "columns": ["a", "b"],
                                             "rows": [{"a": "x" * 40000, "b": "y" * 32767}]}])
        self.assertEqual(info["truncated_cells"], 1)
        _, (r,) = sheet_table(read_xlsx_strict(tmp), "t")
        self.assertEqual((len(r["a"][1]), len(r["b"][1])), (32767, 32767))

    def test_r3_a_invalid_sheets_are_refused_and_files_are_reproducible(self):
        base = {"columns": ["a"], "rows": [{"a": "x"}]}
        tmp = os.path.join(self.tmp, "s.xlsx")
        for bad in ("", "x" * 32, "a:b", "a/b", "a\\b", "a?b", "a*b", "[a]", "'a", "a'", None, 5):
            with self.subTest(name=bad), self.assertRaises(ValueError):
                cj_xlsx.write_workbook(tmp, [dict(base, name=bad)])
        with self.assertRaises(ValueError):
            cj_xlsx.write_workbook(tmp, [dict(base, name="A"), dict(base, name="a")])        # case-insensitive duplicate
        with self.assertRaises(ValueError):
            cj_xlsx.write_workbook(tmp, [])
        with self.assertRaises(ValueError):
            cj_xlsx.write_workbook(tmp, [{"name": "t", "columns": [], "rows": []}])
        a, b = os.path.join(self.tmp, "a.xlsx"), os.path.join(self.tmp, "b.xlsx")
        for path in (a, b):
            cj_xlsx.write_workbook(path, [dict(base, name="t")])
        with open(a, "rb") as fa, open(b, "rb") as fb:
            self.assertEqual(fa.read(), fb.read())
        self.assertEqual([cj_xlsx.col_letters(n) for n in (1, 26, 27, 52, 53, 702, 703, 16384)],
                         ["A", "Z", "AA", "AZ", "BA", "ZZ", "AAA", "XFD"])

    def test_r3_a_known_secrets_are_scrubbed_from_the_workbook_like_from_the_csv(self):
        books = self.xlsx_world(extra_products=[pv("SEC-1", [vrow("sv", "US", 5)], nameEn=f"leaks {API_KEY} here")])
        for path in books.values():
            with zipfile.ZipFile(path) as zf:
                for name in zf.namelist():
                    self.assertNotIn(API_KEY.encode(), zf.read(name), (path, name))
                    self.assertNotIn(TOKEN.encode(), zf.read(name), (path, name))
        _, rows = sheet_table(read_xlsx_strict(books["run"]), "products")
        leak = [r for r in rows if r["cj_product_id"][1] == "SEC-1"][0]
        self.assertNotIn(API_KEY, leak["name"][1])

    def test_r3_a_a_failure_writing_the_workbook_never_loses_the_csv_files(self):
        self.write_cfg(self.KIT_ONLY)
        self.hook_for(lst={"C-KIT": [pv("W-1", [vrow("w1", "US", 5)])]})
        with mock.patch.object(cj_xlsx, "write_workbook", side_effect=OSError("disk full")):
            self.assertEqual(self.run_cli("run"), 0)                         # the extra file is not what decides success
        out = self.latest("run")
        self.assertEqual([r["cj_product_id"] for r in read_csv(os.path.join(out, "products.csv"))], ["W-1"])
        meta = read_json(os.path.join(out, "run_meta.json"))
        self.assertEqual(meta["xlsx_workbook"], {"file": "run_tables.xlsx", "error": "OSError: disk full"})
        self.assertTrue(any("run_tables.xlsx could not be written" in w for w in meta["warnings"]))
        self.assertFalse(os.path.exists(os.path.join(out, "run_tables.xlsx")))

    def test_r3_a_read_back_with_openpyxl_when_it_is_installed(self):
        try:
            import openpyxl
        except ImportError:
            self.skipTest("openpyxl is not installed here: only the standard-library structural checks ran")
        books = self.xlsx_world()
        ws = openpyxl.load_workbook(books["run"])["products"]
        header = [c.value for c in ws[1]]
        ids = {ws.cell(r, header.index("cj_product_id") + 1).value: r for r in range(2, ws.max_row + 1)}
        self.assertEqual(set(ids), {self.BIG, self.BIG2, "007", "U-1"})
        cell = ws.cell(ids[self.BIG], header.index("cj_product_id") + 1)
        self.assertEqual((cell.value, cell.data_type, cell.number_format), (self.BIG, "s", "@"))
        self.assertEqual(ws.cell(ids[self.BIG], header.index("cj_sku_spu") + 1).value, "007")
        self.assertEqual(ws.cell(ids[self.BIG], header.index("name") + 1).value, '=HYPERLINK("http://evil.example","x")')
        self.assertEqual(ws.cell(ids[self.BIG], header.index("name") + 1).data_type, "s")      # not 'f' (formula)
        self.assertEqual(openpyxl.load_workbook(books["enrich"])["enrich_freight"].cell(2, 3).value in ("07001", "10001"), True)


    # ======================================================================================================
    # RONDA 5. H-7: huge integers / extreme numbers in min_interval_seconds. H-6: one coherent id policy.
    # ======================================================================================================
    HUGE_INTERVALS = [10 ** 1000, -10 ** 1000, 10 ** 400, 10 ** 20, -10 ** 20, 2 ** 64, -2 ** 64, 1e308, -1e308,
                      sys.float_info.max, -sys.float_info.max, 3600.0001, 3601, 10 ** 6, 10 ** 12,
                      float("nan"), float("inf"), float("-inf"), -1, -0.0001]
    OTHER_BAD_INTERVALS = [True, False, "1.1", "nan", "inf", "", None, [], [1], {}, {"a": 1}, (), (1,), b"1",
                           1 + 0j, object(), set()]

    def test_r5_h7_bounds_and_floor_are_the_documented_ones(self):
        self.assertEqual(cj_client.MAX_MIN_INTERVAL_SECONDS, 3600)
        self.assertEqual(MIN_INTERVAL_PRODUCTION, 1.1)

    def test_r5_h7_validate_min_interval_raises_only_a_controlled_valueerror(self):
        # an OverflowError (or any other exception) would make assertRaises(ValueError) fail the test
        for value in self.HUGE_INTERVALS + self.OTHER_BAD_INTERVALS:
            with self.subTest(value=repr(value)[:40]):
                with self.assertRaises(ValueError) as ctx:
                    cj_client.validate_min_interval(value)
                self.assertIn("min_interval", str(ctx.exception))
                self.assertLess(len(str(ctx.exception)), 300)          # a 1000-digit integer is never echoed back

    def test_r5_h7_the_client_refuses_them_in_production_and_in_test_mode(self):
        for value in self.HUGE_INTERVALS + self.OTHER_BAD_INTERVALS:
            for test_mode in (False, True):
                with self.subTest(value=repr(value)[:40], test_mode=test_mode):
                    with self.assertRaises(ValueError):
                        CJClient(API_KEY, base_url=self.url if test_mode else cj_client.OFFICIAL_BASE_URL,
                                 min_interval=value, allow_test_server=test_mode)

    def test_r5_h7_valid_values_including_the_limits_are_accepted_and_the_floor_is_kept(self):
        for value in (0, 0.0, -0.0, 5e-324, 0.5, 1, 1.1, 2.5, 3599.999, 3600, 3600.0):
            with self.subTest(value=value):
                self.assertEqual(cj_client.validate_min_interval(value), value)
                production = CJClient(API_KEY, base_url=cj_client.OFFICIAL_BASE_URL, min_interval=value)
                self.assertEqual(production.min_interval, max(value, 1.1))           # the 1.1 s floor of production
                tested = CJClient(API_KEY, base_url=self.url, min_interval=value, allow_test_server=True)
                self.assertEqual(tested.min_interval, value)

    def test_r5_h7_the_config_refuses_them_with_a_config_error_and_before_any_request(self):
        self._no_client_no_key()
        for value in self.HUGE_INTERVALS + [v for v in self.OTHER_BAD_INTERVALS if isinstance(v, (bool, str, list,
                                                                                                    dict, type(None)))]:
            with self.subTest(value=repr(value)[:40]):
                self.write_cfg({"min_interval_seconds": value})        # json writes 10**1000 digits, NaN and Infinity
                cfg, src = cj_extract.load_config(self.cfg)
                with self.assertRaises(cj_extract.ConfigError) as ctx:             # never an OverflowError
                    cj_extract.validate_config(cfg, src, "run")
                self.assertIn("min_interval_seconds", str(ctx.exception))
                for command in (("run", "--dry-run"), ("enrich", "--ids", "A-1")):
                    msg = self.run_expecting_config_error(*command)
                    self.assertIn("min_interval_seconds", msg)
        for ok in (0, 0.5, 1.1, 3600, 3600.0):
            self.write_cfg({"min_interval_seconds": ok})
            cfg, src = cj_extract.load_config(self.cfg)
            cj_extract.validate_config(cfg, src, "run")

    def test_r5_h7_an_absurdly_long_integer_in_the_file_is_a_controlled_error_too(self):
        self._no_client_no_key()
        self.write_cfg({"min_interval_seconds": 1})
        with open(self.cfg, encoding="utf-8") as fh:
            text = fh.read()
        self.assertIn('"min_interval_seconds": 1,', text)
        with open(self.cfg, "w", encoding="utf-8") as fh:
            fh.write(text.replace('"min_interval_seconds": 1,', '"min_interval_seconds": ' + "9" * 5000 + ","))
        State.seen_paths = []
        with contextlib.redirect_stderr(io.StringIO()) as err:
            rc = self.run_cli("run", "--dry-run")
        self.assertEqual(rc, 1)
        self.assertEqual(State.seen_paths, [])
        self.assertIn("ERROR DE CONFIGURACION", err.getvalue())

    # ---- H-6: one id policy --------------------------------------------------------------------------------
    def _enrich_verdicts(self, value):
        """What `enrich` makes of the text `value` typed in --ids and written as a line of --ids-file: the list of ids
        it would use, or None when it refuses the input."""
        out = {}
        for channel in ("ids", "file"):
            try:
                if channel == "ids":
                    out[channel] = cj_extract.read_ids(value, None)
                else:
                    out[channel] = cj_extract.read_ids(None, self.write_ids((value + "\n").encode("utf-8")))
            except cj_extract.InputError:
                out[channel] = None
        return out

    def test_r5_h6_catalog_and_enrich_agree_on_every_character(self):
        extra = [0x3000, 0x1680, 0x180E, 0xFE00, 0xFE0F, 0xFEFF, 0xFFF9, 0xFFFC, 0xFFFD, 0xE000, 0xE0001, 0xE0020,
                 0x10FFFF, 0x1F600, 0x20000]
        checked = 0
        for cp in list(range(0, 0x3000)) + extra:
            if 0xD800 <= cp <= 0xDFFF:
                continue                                              # surrogates cannot be written as UTF-8
            ch = chr(cp)
            for value in ("A" + ch + "B", ch + "A", "A" + ch):
                usable = cj_extract.usable_product_id(value) is not None
                for channel, got in self._enrich_verdicts(value).items():
                    where = f"U+{cp:04X} {channel} {value!r}"
                    if usable:
                        # everything the catalog calls usable is taken by enrich EXACTLY as it is
                        self.assertEqual(got, [value], where)
                    if got == [value]:
                        # and enrich never takes unchanged what the catalog would call unusable
                        self.assertTrue(usable, where)
                    for item in got or []:
                        # whatever enrich does take (after its documented trimming / splitting) is a valid pid
                        self.assertIsNotNone(cj_extract.usable_product_id(item), where)
                checked += 1
        self.assertGreater(checked, 12000)

    def test_r5_h6_outer_whitespace_is_never_trimmed_in_the_catalog_and_trimmed_explicitly_in_enrich(self):
        for value in (" A1", "A1 ", "  A1  ", "\tA1", "A1\n", "A1\r\n", " A1", "A1 ", "　A1", "A1 "):
            with self.subTest(catalog=repr(value)):
                self.assertIsNone(cj_extract.usable_product_id(value))
                self.assertRegex(cj_extract.id_problem(value, 40), "whitespace|control or invisible")
                self.assertRegex(cj_extract.id_problem(value, 40, strict=True), "whitespace|control or invisible")
        # typed input: ONLY ASCII space/tab/CR/LF at the edges are removed, and the trimmed text is what is used
        self.assertEqual(cj_extract.read_ids("  A1 ,\tA2\t", None), ["A1", "A2"])
        self.assertEqual(cj_extract.read_ids(None, self.write_ids(b"  A1\t\r\n\tA2  \n\r\n  \n# c\nA3\r\n")),
                         ["A1", "A2", "A3"])
        for item in cj_extract.read_ids(" A1 , A2 ", None):
            self.assertIsNotNone(cj_extract.usable_product_id(item))
        # any other edge whitespace is not trimmed and is therefore refused, in both channels
        for value in (" A1", "A1 ", "　A1", "A1 ", "​A1", "A1\x0b", "\x0cA1", " A1"):
            with self.subTest(enrich=repr(value)):
                self.assertEqual(self._enrich_verdicts(value), {"ids": None, "file": None})

    def test_r5_h6_commas(self):
        self.assertIsNone(cj_extract.usable_product_id("A,B"))
        self.assertIn("','", cj_extract.id_problem("A,B", 40, strict=True))
        self.assertEqual(cj_extract.read_ids("A,B", None), ["A", "B"])         # in --ids the comma is the separator
        for bad in ("A,,B", "A,B,", ",A"):
            with self.subTest(ids=bad):
                with self.assertRaises(cj_extract.InputError):
                    cj_extract.read_ids(bad, None)
        for line in ("A,B", "A;B", "A,", ",A"):
            with self.subTest(file=line):
                with self.assertRaises(cj_extract.InputError):
                    cj_extract.read_ids(None, self.write_ids((line + "\n").encode("utf-8")))
        rc, out = self.run_products([pv("A,B", [vrow("V1", "US", 5)], nameEn="comma id"),
                                     pv("OK-1", [vrow("V2", "US", 5)], nameEn="fine")])
        self.assertEqual(rc, 0)
        rows = {r["name"]: r for r in read_csv(os.path.join(out, "products.csv"))}
        self.assertEqual((rows["comma id"]["cj_product_id"], rows["fine"]["cj_product_id"]), ("", "OK-1"))
        self.assertIn("no usable id", rows["comma id"]["needs_review"])
        self.assertIn("','", rows["comma id"]["needs_review"])
        self.assertEqual(read_json(os.path.join(out, "run_meta.json"))["products_with_unusable_id"], 1)

    def test_r5_h6_tabs_controls_invisible_characters_and_line_separators_are_refused_everywhere(self):
        bad = ["A\tB", "A\rB", "A\x0bB", "A\x0cB", "A\x1cB", "A\x1dB", "A\x1eB", "A\x1fB", "A\x00B", "A\x07B", "A\x1bB",
               "A\x7fB", "A\x85B", "A\xa0B", "A B", "A᠎B", "A B", "A​B", "A‌B", "A‍B",
               "A⁠B", "A﻿B", "A­B", "A‮B", "A B", "A B", "A　B", "A\U000e0001B"]
        for value in bad:
            with self.subTest(value=ascii(value)):
                self.assertIsNone(cj_extract.usable_product_id(value))
                self.assertEqual(self._enrich_verdicts(value), {"ids": None, "file": None})
        # nothing is silently turned into two ids by a Unicode line separator (str.splitlines() would do it)
        for sep in (" ", " ", "\x85", "\x0b", "\x0c", "\x1c", "\r"):
            with self.subTest(file_separator=ascii(sep)):
                with self.assertRaises(cj_extract.InputError):
                    cj_extract.read_ids(None, self.write_ids(("PID-1" + sep + "PID-2\n").encode("utf-8")))
        # only LF and CRLF end a line in the ids file; in the catalog a newline inside an id is a problem
        self.assertEqual(cj_extract.read_ids(None, self.write_ids(b"PID-1\nPID-2\r\nPID-3")), ["PID-1", "PID-2", "PID-3"])
        self.assertIsNone(cj_extract.usable_product_id("PID-1\nPID-2"))
        with self.assertRaises(cj_extract.InputError):
            cj_extract.read_ids("PID-1\nPID-2", None)

    def test_r5_h6_leading_zeros_survive_catalog_and_enrich(self):
        for pid in ("0", "00", "007", "0001234567890", "0" * 40, "00A", "000-1"):
            with self.subTest(pid=pid):
                self.assertIs(cj_extract.usable_product_id(pid), pid)
                self.assertEqual(self._enrich_verdicts(pid), {"ids": [pid], "file": [pid]})

    def test_r5_h6_every_usable_id_of_a_catalog_run_reaches_enrich_unchanged(self):
        pids = ["0001234", "A-B_C.D", "P" * 40]
        bad_pids = ["A B", " A", "A,B", "A;B", "A/B", "A​B", "P" * 41, "Ä"]
        products = [pv(p, [vrow("V-" + str(i), "US", 5)], nameEn=f"ok {i}") for i, p in enumerate(pids)] + \
                   [pv(p, [vrow("W-" + str(i), "US", 5)], nameEn=f"bad {i}") for i, p in enumerate(bad_pids)]
        rc, out = self.run_products(products)
        self.assertEqual(rc, 0)
        rows = read_csv(os.path.join(out, "products.csv"))
        usable = [r["cj_product_id"] for r in rows if r["cj_product_id"]]
        self.assertEqual(usable, pids)                                          # exactly the valid ones, untouched
        self.assertEqual(sum(1 for r in rows if not r["cj_product_id"]), len(bad_pids))
        self.assertEqual(read_json(os.path.join(out, "run_meta.json"))["products_with_unusable_id"], len(bad_pids))
        for channel in ("ids", "file"):
            with self.subTest(channel=channel):
                self.hook_for(stock={p: {"inventories": [], "variantInventories": [vrow("V-" + str(i), "US", 5)]}
                                     for i, p in enumerate(pids)})
                inner, asked = State.hook, []

                def spy(method, path, q, body, inner=inner, asked=asked):
                    if path == "product/stock/getInventoryByPid":
                        asked.append(q.get("pid"))
                    return inner(method, path, q, body)
                State.hook = spy
                if channel == "ids":
                    self.run_cli("enrich", "--ids", ",".join(usable), "--max-variants", "1")
                else:
                    self.run_cli("enrich", "--ids-file", self.write_ids("\n".join(usable).encode("utf-8")),
                                 "--max-variants", "1")
                self.assertEqual(asked, pids)                                   # the very same ids reached CJ's endpoint

    def test_r5_h6_an_invalid_id_makes_enrich_stop_before_any_request(self):
        bad = ["A;B", "A B", "A​B", "P" * 41, "Ä", "A/B", "A\tB", "A\x00B", " A", "A,,B"]
        for value in bad:
            for channel in ("--ids", "--ids-file"):
                with self.subTest(value=ascii(value)[:30], channel=channel):
                    arg = value if channel == "--ids" else self.write_ids(("OK-1\n" + value + "\n").encode("utf-8"))
                    if channel == "--ids-file" and value == "A,,B":
                        continue                                                # (a --ids-only separator case)
                    msg = self.run_expecting_config_error("enrich", channel, arg)
                    self.assertIn("IDENTIFICADORES DE ENTRADA", msg)
                    self.assertIn("no se hizo ninguna llamada a CJ", msg)

    def test_r5_h6_variant_ids_are_never_trimmed_either(self):
        a = cj_extract.analyze_variant_inventories
        self.assertTrue(a([vrow("1", "US", 2)], "US")["ok"])
        for vid in (" 1", "1 ", " 1 ", " 1", "1　", "\t1"):
            with self.subTest(vid=ascii(vid)):
                res = a([vrow(vid, "US", 2)], "US")
                self.assertFalse(res["ok"])
                self.assertEqual(res["problem"], "inventory_fields_invalid")     # unknown, never 'no stock'
                self.assertRegex(res["detail"], "whitespace|control or invisible")
        self.assertEqual(a([vrow("0042", "US", 2)], "US")["rows"][0]["vid"], "0042")


    # ======================================================================================================
    # RONDA 6. H-8: huge integers in pointsInfo (cj_client). H-9: huge integers in _valid_price (cj_extract).
    # ======================================================================================================
    GOOD_POINTS_INFO = {"usedToday": 5, "remaining": 95, "total": 100}
    BAD_POINTS_VALUES = [10 ** 400, -10 ** 400, 10 ** 4000, -10 ** 4000, 2 ** 64, -2 ** 64, 10 ** 12 + 1, -1, -0.5,
                         1e308, -1e308, sys.float_info.max, float("nan"), float("inf"), float("-inf"), True, False,
                         "95", "", "nan", None, [95], [], {"a": 1}, {}, (), (95,), b"95", 1 + 0j, object()]

    def test_r6_h8_check_points_info_never_raises_and_never_accepts_an_invalid_number(self):
        for key in ("usedToday", "remaining", "total"):
            for value in self.BAD_POINTS_VALUES:
                with self.subTest(key=key, value=repr(value)[:40]):
                    info = dict(self.GOOD_POINTS_INFO, **{key: value})
                    # an OverflowError (or any exception) would fail the test: nothing but a verdict is allowed
                    ok, problems = cj_client.check_points_info(info)
                    self.assertFalse(ok)
                    self.assertTrue(any(key in p for p in problems), problems)
                    self.assertTrue(all(len(p) < 300 for p in problems), "a huge integer must not be echoed back")
        for not_an_object in (10 ** 400, 10 ** 4000, "x", None, [], [1], 5, True, 1.5, float("nan")):
            with self.subTest(info=repr(not_an_object)[:30]):
                ok, problems = cj_client.check_points_info(not_an_object)
                self.assertFalse(ok)
                self.assertTrue(problems)
        for missing in ("usedToday", "remaining", "total"):
            self.assertFalse(cj_client.check_points_info({k: v for k, v in self.GOOD_POINTS_INFO.items()
                                                          if k != missing})[0])

    def test_r6_h8_valid_values_and_the_limits_are_still_accepted(self):
        top = cj_client.POINTS_INFO_MAX_VALUE
        self.assertEqual(top, 10 ** 12)
        for info in ({"usedToday": 0, "remaining": 0, "total": 0}, self.GOOD_POINTS_INFO,
                     {"usedToday": 0.5, "remaining": 99.5, "total": 100.0},
                     {"usedToday": 1, "remaining": 2.5, "total": 3.5}, {"usedToday": -0.0, "remaining": 1, "total": 1},
                     {"usedToday": 0, "remaining": top, "total": top}, {"usedToday": top, "remaining": 0, "total": top},
                     {"usedToday": 0, "remaining": float(top), "total": top}):
            with self.subTest(info=info):
                self.assertEqual(cj_client.check_points_info(info), (True, []))
        # the relations between the fields are still enforced, and the bound itself is exclusive of top + 1
        self.assertFalse(cj_client.check_points_info({"usedToday": 1, "remaining": 500, "total": 100})[0])
        self.assertFalse(cj_client.check_points_info({"usedToday": 500, "remaining": 1, "total": 100})[0])
        self.assertFalse(cj_client.check_points_info({"usedToday": 0, "remaining": top + 1, "total": top + 1})[0])
        self.assertFalse(cj_client.check_points_info({"usedToday": 0, "remaining": top + 0.5, "total": top + 1})[0])

    def _drive_client(self, raw):
        """Three calls (login, getCategory, listV2) against the local server; `raw` replaces the whole pointsInfo
        value in every answer (None: the server sends none)."""
        State.emit_points, State.points_info_raw = raw is not None, raw
        c = self.flaky_client(1000)
        data = c.get("product/getCategory")
        listing = c.get("product/listV2", self.LIST_PARAMS)
        return c, data, listing

    def test_r6_h8_an_invalid_points_info_leaves_the_balance_unknown_and_changes_nothing_else(self):
        base, base_data, base_listing = self._drive_client(None)                 # the same calls with no pointsInfo
        reference = (base.calls, base.points_used, dict(base.outcomes), dict(base.points_by_outcome))
        for value in (10 ** 400, -10 ** 400, 10 ** 4000, 1e308, float("nan"), float("inf"), float("-inf"), True,
                      "95", None, [95], {"a": 1}):
            for where in ("remaining", "usedToday", "total"):
                with self.subTest(where=where, value=repr(value)[:30]):
                    State.list_calls = 0
                    raw = dict(self.GOOD_POINTS_INFO, **{where: value})
                    with self.assertLogs("cj", level="WARNING") as logs:
                        c, data, listing = self._drive_client(raw)             # no exception reaches the caller
                    self.assertTrue(any("invalid pointsInfo" in m for m in logs.output))
                    self.assertIsNotNone(data)                                  # the valid answer is classified normally
                    self.assertIsNotNone(listing)
                    self.assertEqual(data, base_data)
                    self.assertEqual(listing, base_listing)
                    self.assertIsNone(c.server_remaining)                       # unknown: not 0, not invented
                    self.assertEqual(c.points_info_valid, 0)
                    self.assertGreaterEqual(c.points_info_invalid, 2)
                    summary = c.points_summary()
                    self.assertEqual(summary["budget_verification"], "local_only_pointsinfo_invalid")
                    for key in ("points_info_first", "points_info_last", "server_remaining_last_numeric",
                                "server_used_today_change_first_to_last", "difference_server_minus_local",
                                "server_change_exceeds_local_change"):
                        self.assertIsNone(summary[key], key)
                    self.assertEqual(summary["points_info_invalid_samples"][0]["raw"][where]
                                     if not isinstance(value, float) or value == value else 0,
                                     value if not isinstance(value, float) or value == value else 0)
                    json.dumps(summary)                                         # the summary can still be written
                    # points consumed, request counters and outcomes: exactly those of the run without pointsInfo
                    self.assertEqual((c.calls, c.points_used, dict(c.outcomes), dict(c.points_by_outcome)), reference)

    def test_r6_h8_a_later_invalid_points_info_does_not_keep_an_earlier_balance(self):
        c = self.flaky_client(1000)
        State.emit_points = True
        c.get("product/getCategory")
        self.assertEqual(c.server_remaining, 50000)
        State.points_info_raw = {"usedToday": 0, "remaining": 10 ** 400, "total": 10 ** 400}
        with self.assertLogs("cj", level="WARNING"):
            c.get("product/getCategory")
        self.assertIsNone(c.server_remaining)
        self.assertEqual((c.points_info_valid, c.points_info_invalid), (1, 1))

    def test_r6_h8_the_largest_accepted_balance_is_recorded_and_does_not_raise_the_local_budget(self):
        top = cj_client.POINTS_INFO_MAX_VALUE
        State.emit_points, State.points_info_raw = True, {"usedToday": 0, "remaining": top, "total": top}
        c = self.flaky_client(60)                                  # local budget: one list page (50) fits, two do not
        c.get("product/listV2", self.LIST_PARAMS)
        self.assertEqual(c.server_remaining, top)
        self.assertEqual(c.points_summary()["budget_verification"], "local_and_cj_reported")
        with self.assertRaises(BudgetReached):
            c.get("product/listV2", self.LIST_PARAMS)               # CJ's huge balance never raises max_points

    def test_r6_h8_a_whole_run_with_a_huge_points_info_behaves_as_without_it(self):
        self.assertEqual(self.run_cli("run"), 0)                       # reference run: the server sends no pointsInfo
        ref_out = self.latest("run")
        ref_meta = read_json(os.path.join(ref_out, "run_meta.json"))
        ref_rows = read_csv(os.path.join(ref_out, "products.csv"))
        for d in os.listdir(self.tmp):                                 # (the second run must find its own folder)
            if d.startswith("run_"):
                os.rename(os.path.join(self.tmp, d), os.path.join(self.tmp, "ref_" + d))
        State.list_calls = State.stock_calls = 0
        State.emit_points, State.points_info_raw = True, {"usedToday": 10 ** 400, "remaining": 10 ** 400,
                                                          "total": -10 ** 400}
        self.assertEqual(self.run_cli("run"), 0)
        out = self.latest("run")
        meta = read_json(os.path.join(out, "run_meta.json"))
        self.assertEqual(read_csv(os.path.join(out, "products.csv")), ref_rows)               # same products, same rows
        self.assertEqual(len(ref_rows), 250 - 27)                                             # (as test_run_paginates...)
        self.assertEqual(meta["dropped_by_reason"], ref_meta["dropped_by_reason"])
        pts, ref_pts = meta["points"], ref_meta["points"]
        self.assertEqual((pts["responses_with_valid_points_info"], pts["budget_verification"]),
                         (0, "local_only_pointsinfo_invalid"))
        self.assertGreater(pts["responses_with_invalid_points_info"], 0)
        self.assertIsNone(pts["server_remaining_last_numeric"])
        self.assertEqual(pts["points_local_estimate"], ref_pts["points_local_estimate"])      # points consumed: identical
        self.assertEqual(pts["requests"], ref_pts["requests"])                                # request counters: identical

    # ---- H-9: prices -----------------------------------------------------------------------------------------
    BAD_PRICES = [10 ** 400, -10 ** 400, 10 ** 4000, -10 ** 4000, 2 ** 64, -2 ** 64, 10 ** 9, 10 ** 6 + 1, 1000000.01,
                  1e308, -1e308, sys.float_info.max, float("nan"), float("inf"), float("-inf"), -1, -0.01, -5e-324,
                  True, False, "4.2", "", "N/A", "nan", [4.2], [], {"a": 1}, {}, (4.2,), b"4.2", 1 + 0j, object()]
    GOOD_PRICES = [0, 0.0, -0.0, 5e-324, 0.01, 4.2, 9.99, 1, 100, 999999.99, 10 ** 6, 1e6, 10 ** 6 * 1.0]

    def test_r6_h9_valid_price_never_raises_and_never_accepts_an_invalid_value(self):
        self.assertEqual(cj_extract.MAX_FREIGHT_PRICE, 10 ** 6)
        for value in self.BAD_PRICES:
            with self.subTest(bad=repr(value)[:40]):
                self.assertIs(cj_extract._valid_price(value), False)    # False, not an exception, not a truthy value
        for value in self.GOOD_PRICES:
            with self.subTest(good=value):
                self.assertIs(cj_extract._valid_price(value), True)

    def test_r6_h9_freight_answers_with_an_invalid_price_are_not_quotes_and_say_why(self):
        cf = cj_extract.classify_freight_response
        good = {"logisticName": "USPS", "logisticPrice": 4.2}
        for field in ("logisticPrice", "totalPostageFee"):
            for value in self.BAD_PRICES:
                for data in ([{"logisticName": "X", field: value}],
                             [dict(good), {"logisticName": "Y", field: value}],            # a good option, then a bad one
                             [{"logisticName": "Y", field: value}, dict(good)]):           # a bad one, then a good one
                    with self.subTest(field=field, value=repr(value)[:30], options=len(data)):
                        status, options, problem = cf(data)
                        self.assertEqual((status, options), ("unexpected_shape", []))      # never a usable quotation
                        self.assertIn("is not a finite, non-negative number", problem)
                        self.assertLess(len(problem), 300)                                 # a huge integer is not echoed
        # `None` is an ABSENT price (not an invalid one): a different problem, or a quote if the other price is valid
        status, _, problem = cf([{"logisticName": "X"}])
        self.assertEqual(status, "unexpected_shape")
        self.assertIn("neither logisticPrice nor totalPostageFee is present", problem)
        self.assertEqual(cf([{"logisticName": "X", "logisticPrice": None, "totalPostageFee": 3}])[0], "quoted")
        for empty in (None, [], {}, ""):
            self.assertEqual(cf(empty)[0], "empty_answer")
        for value in self.GOOD_PRICES:
            with self.subTest(good=value):
                self.assertEqual(cf([{"logisticName": "USPS", "logisticPrice": value}])[0], "quoted")
                self.assertEqual(cf([{"logisticName": "USPS", "totalPostageFee": value}])[0], "quoted")

    def test_r6_h9_an_invalid_price_end_to_end_is_not_a_quote_and_the_rest_of_the_work_continues(self):
        cases = {"P-BIG": [{"logisticName": "USPS", "logisticPrice": 10 ** 400}],
                 "P-NEGBIG": [{"logisticName": "USPS", "logisticPrice": -10 ** 400}],
                 "P-FLOAT": [{"logisticName": "USPS", "totalPostageFee": 1e308}],
                 "P-OVER": [{"logisticName": "USPS", "logisticPrice": 10 ** 6 + 1}],
                 "P-ABSENT": [{"logisticName": "USPS"}],
                 "P-OK": [{"logisticName": "USPS", "logisticPrice": 4.2, "logisticAging": "3-5"}],
                 "P-FEE": [{"logisticName": "UPS", "totalPostageFee": 3}],
                 "P-FREE": [{"logisticName": "USPS", "logisticPrice": 0}],
                 "P-LIMIT": [{"logisticName": "USPS", "logisticPrice": 10 ** 6}]}
        rc, out, prod, checks = self._enrich_rows("H9", [vrow(v, "US", 5) for v in cases],
                                                  {v: [dict(self.US_ROW)] for v in cases}, freight=cases)
        self.assertEqual(rc, 0)
        by_vid = {r["vid"]: r for r in read_csv(os.path.join(out, "enrich_freight.csv"))}
        self.assertEqual(set(by_vid), set(cases))                          # every variant has its row: nothing stopped
        for vid in ("P-BIG", "P-NEGBIG", "P-FLOAT", "P-OVER", "P-ABSENT"):
            row = by_vid[vid]
            self.assertEqual((row["quote_status"], row["logisticPrice_usd"], row["totalPostageFee"],
                              row["logisticName"]), ("unexpected_shape", "", "", ""), vid)
            self.assertTrue(row["quote_problem"], vid)
            self.assertEqual(checks[vid]["freight_status"], "no_valid_quote", vid)
        self.assertIn("neither", by_vid["P-ABSENT"]["quote_problem"])                       # absent != invalid
        for vid in ("P-BIG", "P-NEGBIG", "P-FLOAT", "P-OVER"):
            self.assertIn("is not a finite, non-negative number", by_vid[vid]["quote_problem"], vid)
        for vid, price, fee in (("P-OK", "4.2", ""), ("P-FEE", "", "3"), ("P-FREE", "0", ""), ("P-LIMIT", "1000000", "")):
            self.assertEqual((by_vid[vid]["quote_status"], by_vid[vid]["logisticPrice_usd"],
                              by_vid[vid]["totalPostageFee"]), ("quoted", price, fee), vid)
            self.assertEqual(checks[vid]["freight_status"], "quoted", vid)
        self.assertEqual((prod["freight_quotes"], prod["freight_responses_without_quote"]), ("4", "5"))
        raw = read_json(os.path.join(out, "enrich_raw.json"))["H9"]["freight"]
        self.assertEqual(len(raw), len(cases))                              # every response is kept as received

    def test_r6_h9_an_invalid_price_for_one_product_does_not_stop_the_next_product(self):
        us = [dict(self.US_ROW)]
        self.hook_for(stock={"H9-A": {"inventories": [], "variantInventories": [vrow("A-V1", "US", 5)]},
                             "H9-B": {"inventories": [], "variantInventories": [vrow("B-V1", "US", 5)]}},
                      query={"A-V1": us, "B-V1": us},
                      freight={"A-V1": [{"logisticName": "USPS", "logisticPrice": 10 ** 400}],
                               "B-V1": [{"logisticName": "USPS", "logisticPrice": 6.5}]})
        self.assertEqual(self.run_cli("enrich", "--ids", "H9-A,H9-B", "--zips", "10001"), 0)
        rows = {r["cj_product_id"]: r for r in read_csv(os.path.join(self.latest("enrich"), "enrich_freight.csv"))}
        self.assertEqual((rows["H9-A"]["quote_status"], rows["H9-A"]["logisticPrice_usd"]), ("unexpected_shape", ""))
        self.assertEqual((rows["H9-B"]["quote_status"], rows["H9-B"]["logisticPrice_usd"]), ("quoted", "6.5"))
        meta = read_json(os.path.join(self.latest("enrich"), "enrich_meta.json"))
        self.assertEqual(meta["requested_ids"], ["H9-A", "H9-B"])
        self.assertFalse(meta["incomplete"])


    # ======================================================================================================
    # RONDA 7. parse_count: an absurd inventory quantity is unknown, never confirmed stock (bound: 10**9).
    # ======================================================================================================
    COUNT_TOO_BIG = [10 ** 9 + 1, 10 ** 10, 10 ** 400, 10 ** 4000, 2 ** 64, 1000000001.0, 1e10, 1e308,
                     sys.float_info.max, "1000000001", "1000000001.0", "1000000001.000", "0001000000001", " 1000000001 ",
                     "99999999999", "9" * 400, "9" * 400 + ".0", "9" * 4300, "9" * 4301, "9" * 5000, "9" * 5000 + ".0",
                     "1" + "0" * 5000, "0" * 5000 + "1" + "0" * 9 + "1"]
    COUNT_UNREADABLE = [None, True, False, float("nan"), float("inf"), float("-inf"), 1.5, 0.5, -1, -0.0001, -5e-324,
                        -10 ** 400, -10 ** 9, -1e308, [5], [], {"a": 1}, {}, (), (5,), b"5", 1 + 0j, object(),
                        "", " ", "1e3", "1_0", "7.5", "7.", ".5", "-1", "+1", "nan", "inf", "1,000", "0x10", "5 5",
                        "\u0665", "\uff15", "x", "-0", "1e9"]
    COUNT_VALID = [(0, 0), (0.0, 0), (-0.0, 0), (5, 5), (5.0, 5), (1, 1), (999999999, 999999999),
                   (10 ** 9, 10 ** 9), (1e9, 10 ** 9), (float(10 ** 9), 10 ** 9), ("0", 0), ("000", 0), ("0.0", 0),
                   ("5", 5), ("007", 7), (" 7 ", 7), ("\t7\n", 7), ("7.0", 7), ("7.00", 7), ("007.0", 7),
                   ("1000000000", 10 ** 9), ("1000000000.0", 10 ** 9), ("0001000000000", 10 ** 9),
                   ("999999999", 999999999), ("0" * 5000 + "7", 7), ("0" * 5000, 0), ("0" * 5000 + ".0", 0)]

    def test_r7_parse_count_the_bound_is_the_documented_one(self):
        self.assertEqual(cj_extract.MAX_INVENTORY_COUNT, 10 ** 9)

    def test_r7_parse_count_above_the_bound_is_unknown_and_never_raises(self):
        for value in self.COUNT_TOO_BIG:
            with self.subTest(value=repr(value)[:40]):
                # an exception (OverflowError, ValueError for a text of > 4300 digits) would fail the test
                self.assertIsNone(cj_extract.parse_count(value))

    def test_r7_parse_count_what_was_unreadable_stays_unreadable(self):
        for value in self.COUNT_UNREADABLE:
            with self.subTest(value=repr(value)[:40]):
                self.assertIsNone(cj_extract.parse_count(value))

    def test_r7_parse_count_valid_values_and_the_limit_keep_their_exact_behaviour(self):
        for value, expected in self.COUNT_VALID:
            with self.subTest(value=repr(value)[:40]):
                got = cj_extract.parse_count(value)
                self.assertEqual(got, expected)
                self.assertIs(type(got), int)                        # an int, as before (never a float or a str)
        self.assertIs(type(cj_extract.parse_count(0)), int)
        self.assertIsNotNone(cj_extract.parse_count(0))              # a REAL zero is a number, not 'unknown'
        self.assertNotEqual(cj_extract.parse_count(None), cj_extract.parse_count(0))

    def test_r7_parse_count_only_ever_returns_a_bounded_int_or_none(self):
        for value in self.COUNT_TOO_BIG + self.COUNT_UNREADABLE + [v for v, _ in self.COUNT_VALID]:
            got = cj_extract.parse_count(value)
            self.assertTrue(got is None or (type(got) is int and 0 <= got <= cj_extract.MAX_INVENTORY_COUNT),
                            repr(value)[:40])

    def test_r7_an_out_of_range_listing_quantity_makes_the_variant_inventory_unknown(self):
        a = cj_extract.analyze_variant_inventories
        for field in ("cjInventory", "factoryInventory", "totalInventory"):
            for value in (10 ** 9 + 1, 10 ** 400, 1e308, "9" * 400, "9" * 5000, 1000000001.0):
                with self.subTest(field=field, value=repr(value)[:30]):
                    row = {"countryCode": "US", "totalInventory": 5, "cjInventory": 5, "factoryInventory": 0,
                           "verifiedWarehouse": 1}
                    row[field] = value
                    res = a(json.dumps([{"vid": "V1", "inventory": [row]}]), "US")
                    self.assertFalse(res["ok"])
                    self.assertEqual(res["problem"], "inventory_fields_invalid")     # unknown, not stock and not zero
                    self.assertEqual(res["rows"], [])
                    self.assertIn(field, res["detail"])
        # the same field exactly at the bound, and normal values, are still read
        for value in (10 ** 9, 999999999, 5, 0, "5", "1000000000"):
            row = {"countryCode": "US", "totalInventory": value, "cjInventory": value, "factoryInventory": 0,
                   "verifiedWarehouse": 1}
            res = a(json.dumps([{"vid": "V1", "inventory": [row]}]), "US")
            self.assertTrue(res["ok"], res["detail"])
            self.assertEqual(res["rows"][0]["cj_real"], cj_extract.parse_count(value))

    def test_r7_an_out_of_range_quantity_in_another_country_does_not_touch_the_configured_country(self):
        row_us = {"countryCode": "US", "totalInventory": 5, "cjInventory": 5, "factoryInventory": 0, "verifiedWarehouse": 1}
        row_cn = {"countryCode": "CN", "totalInventory": 10 ** 400, "cjInventory": 10 ** 400, "factoryInventory": 0,
                  "verifiedWarehouse": 1}
        res = cj_extract.analyze_variant_inventories(json.dumps([{"vid": "V1", "inventory": [row_us, row_cn]}]), "US")
        self.assertTrue(res["ok"])
        by_country = {r["country"]: r for r in res["rows"]}
        self.assertEqual(by_country["US"]["cj_real"], 5)
        self.assertIsNone(by_country["CN"]["cj_real"])               # unknown, never the absurd number and never 0

    def test_r7_a_whole_run_keeps_out_of_range_products_as_unknown_not_as_stock_or_zero(self):
        too_big = {"P-BIG": 10 ** 400, "P-OVER": 10 ** 9 + 1, "P-FLOAT": 1e308, "P-TEXT": "9" * 5000,
                   "P-TEXT400": "9" * 400}
        products = [pv(pid, [vrow("V-" + pid, "US", value, 0, total=value, verified=1)], nameEn=pid)
                    for pid, value in too_big.items()]
        products += [pv("P-OK", [vrow("V-OK", "US", 5)], nameEn="P-OK"),
                     pv("P-LIMIT", [vrow("V-LIMIT", "US", 10 ** 9, 0, total=10 ** 9, verified=1)], nameEn="P-LIMIT"),
                     pv("P-ZERO", [vrow("V-ZERO", "US", 0, 0)], nameEn="P-ZERO")]
        rc, out = self.run_products(products)
        self.assertEqual(rc, 0)
        rows = {r["cj_product_id"]: r for r in read_csv(os.path.join(out, "products.csv"))}
        dropped = {r["cj_product_id"]: r for r in read_csv(os.path.join(out, "dropped_products.csv"))}
        meta = read_json(os.path.join(out, "run_meta.json"))
        for pid in too_big:
            with self.subTest(product=pid):
                self.assertIn(pid, rows)                                         # kept for review, not dropped
                self.assertNotIn(pid, dropped)
                self.assertEqual(rows[pid]["us_variants_eligible"], "")          # no derived number: unknown
                self.assertEqual(rows[pid]["us_real_stock_reported_total"], "")
                self.assertIn("cjInventory", rows[pid]["needs_review"])
        self.assertEqual(meta["products_inventory_unknown"], len(too_big))
        for pid, stock in (("P-OK", "5"), ("P-LIMIT", str(10 ** 9))):             # normal values and the bound itself
            self.assertEqual((rows[pid]["us_variants_eligible"], rows[pid]["us_real_stock_reported_total"]), ("1", stock))
        self.assertEqual(dropped["P-ZERO"]["drop_reason"], "us_zero_stock_confirmed")   # a real zero is still a KNOWN zero
        self.assertEqual(dropped["P-ZERO"]["inventory_knowledge"], "known")
        self.assertNotIn("P-ZERO", rows)

    def test_r7_enrich_never_reports_an_area_with_an_out_of_range_quantity(self):
        cases = {"V-OK": 5, "V-LIMIT": 10 ** 9, "V-ZERO": 0, "V-HUGE": 10 ** 400, "V-OVER": 10 ** 9 + 1,
                 "V-FLOAT": 1e308, "V-TEXT": "9" * 5000, "V-TEXT400": "9" * 400}
        rc, out, prod, checks = self._enrich_rows("H10", [vrow(v, "US", 5) for v in cases],
                                                  {v: [dict(self.US_ROW, cjInventoryNum=n)] for v, n in cases.items()})
        self.assertEqual(rc, 0)
        for vid in ("V-OK", "V-LIMIT"):
            self.assertEqual(checks[vid]["us_area_status"], cj_extract.WH_AREA_REPORTED, vid)
            self.assertEqual(checks[vid]["us_area_reported_with_real_stock"], "True", vid)
        for vid in ("V-HUGE", "V-OVER", "V-FLOAT", "V-TEXT", "V-TEXT400"):
            self.assertEqual(checks[vid]["us_area_status"], cj_extract.WH_US_FIELDS_UNREADABLE, vid)   # unknown
            self.assertEqual(checks[vid]["us_area_reported_with_real_stock"], "False", vid)
            self.assertIn("cannot be read (unknown, not zero)", checks[vid]["needs_review"], vid)
        self.assertEqual(checks["V-ZERO"]["us_area_status"], cj_extract.WH_NOT_CONFIRMED)              # real zero: known
        self.assertNotIn("cannot be read", checks["V-ZERO"]["needs_review"])
        self.assertEqual(prod["variants_us_area_reported"], "2")                                       # only OK and LIMIT



    # ---- round 8: the run.log handler must not outlive main() --------------------------------------------------
    # Windows refuses to rename (WinError 5) or delete a folder that holds a file still open in the same process.
    # main() used to leave the FileHandler of run.log attached to the logger "cj" after returning.
    def _r8_main_seen(self, *args, target=None, side_effect=None):
        """Runs main() with a spy on `target` ((object, name); cmd_run by default). Returns
        (exit code or the exception that escaped main(), the handlers of logger "cj" seen while the command ran)."""
        owner, name = target or (cj_extract, "cmd_run")
        real, seen = getattr(owner, name), []

        def spy(*a, **k):
            seen.extend(cj_extract.logging.getLogger("cj").handlers)
            if side_effect is not None:
                raise side_effect
            return real(*a, **k)
        with mock.patch.object(owner, name, spy):
            try:
                result = self.run_cli(*args)
            except BaseException as exc:                  # KeyboardInterrupt must be observable, not swallowed
                result = exc
        return result, seen

    def _r8_assert_released(self, seen, prefix):
        logger = cj_extract.logging.getLogger("cj")
        files = [h for h in seen if isinstance(h, cj_extract.logging.FileHandler)]
        self.assertEqual(len(files), 1)                                       # run.log was being written during the run
        self.assertTrue(any(type(h) is cj_extract.logging.StreamHandler for h in seen))
        for handler in seen:
            self.assertNotIn(handler, logger.handlers)                         # detached from the logger
        self.assertIsNone(files[0].stream)                                    # and closed: no open file object
        folder = self.latest(prefix)
        self.assertEqual(os.path.abspath(files[0].baseFilename), os.path.abspath(os.path.join(folder, "run.log")))
        with open(os.path.join(folder, "run.log"), encoding="utf-8") as fh:
            self.assertIn("Effective limits", fh.read())                      # everything logged was written first
        if os.path.isdir("/proc/self/fd"):                                    # Linux: no descriptor left inside the folder
            held = []
            for fd in os.listdir("/proc/self/fd"):
                try:
                    target = os.readlink("/proc/self/fd/" + fd)
                except OSError:
                    continue
                if target.startswith(os.path.abspath(folder) + os.sep):
                    held.append(target)
            self.assertEqual(held, [])
        moved = folder + "_moved"                                             # the operation that failed on Windows
        os.rename(folder, moved)
        os.rename(moved, folder)

    def test_r8_run_log_is_released_after_a_normal_run(self):
        code, seen = self._r8_main_seen("run")
        self.assertEqual(code, 0)
        self._r8_assert_released(seen, "run")

    def test_r8_run_log_is_released_after_a_dry_run(self):
        code, seen = self._r8_main_seen("run", "--dry-run")
        self.assertEqual(code, 0)
        self._r8_assert_released(seen, "run")

    def test_r8_run_log_is_released_after_categories_and_enrich(self):
        code, seen = self._r8_main_seen("categories", target=(cj_extract, "cmd_categories"))
        self.assertEqual(code, 0)
        self._r8_assert_released(seen, "categories")
        code, seen = self._r8_main_seen("enrich", "--ids", "C-KIT-P1", target=(cj_extract, "cmd_enrich"))
        self.assertEqual(code, 0)
        self._r8_assert_released(seen, "enrich")

    def test_r8_run_log_is_released_when_cj_rejects_the_key(self):
        os.environ["CJ_API_KEY"] = "WRONG-KEY-000000"
        code, seen = self._r8_main_seen("run", target=(CJClient, "authenticate"))   # the real authenticate still runs
        self.assertEqual(code, 1)                                                   # exit code unchanged
        self._r8_assert_released(seen, "run")

    def test_r8_run_log_is_released_when_the_command_fails_with_an_ordinary_exception(self):
        code, seen = self._r8_main_seen("run", side_effect=RuntimeError("boom"))
        self.assertEqual(code, 1)                                                   # main() still reports it and returns 1
        self._r8_assert_released(seen, "run")
        with open(os.path.join(self.latest("run"), "run.log"), encoding="utf-8") as fh:
            self.assertIn("Unexpected error: RuntimeError: boom", fh.read())

    def test_r8_run_log_is_released_when_an_exception_escapes_main(self):
        for exc_type in (KeyboardInterrupt, SystemExit):
            with self.subTest(exc_type.__name__):
                for d in os.listdir(self.tmp):
                    if d.startswith("run_"):
                        os.rename(os.path.join(self.tmp, d), os.path.join(self.tmp, "old_" + exc_type.__name__ + d))
                result, seen = self._r8_main_seen("run", side_effect=exc_type())
                self.assertIsInstance(result, exc_type)                              # not swallowed, not replaced
                self._r8_assert_released(seen, "run")

    def test_r8_only_the_handlers_the_tool_installed_are_closed(self):
        class Foreign(cj_extract.logging.Handler):
            closed = False

            def emit(self, record):
                pass

            def close(self):
                Foreign.closed = True
                super().close()
        foreign_cj, foreign_root = Foreign(), Foreign()
        root_logger = cj_extract.logging.getLogger()
        self.addCleanup(root_logger.removeHandler, foreign_root)
        self.addCleanup(cj_extract.logging.getLogger("cj").removeHandler, foreign_cj)
        root_logger.addHandler(foreign_root)
        real = cj_extract.cmd_run

        def adds_foreign_handlers_during_the_run(*a, **k):             # handlers that belong to somebody else
            cj_extract.logging.getLogger("cj").addHandler(foreign_cj)
            return real(*a, **k)
        with mock.patch.object(cj_extract, "cmd_run", adds_foreign_handlers_during_the_run), \
                mock.patch.object(cj_extract.logging, "shutdown", side_effect=AssertionError("global shutdown")):
            self.assertEqual(self.run_cli("run"), 0)
        self.assertIn(foreign_cj, cj_extract.logging.getLogger("cj").handlers)      # kept
        self.assertIn(foreign_root, root_logger.handlers)
        self.assertFalse(Foreign.closed)                                             # and never closed
        self.assertFalse(sys.stdout.closed)                                          # the console handler never closes stdout

    def test_r8_setup_logging_returns_its_handlers_and_release_is_idempotent(self):
        folder = os.path.join(self.tmp, "run_direct")
        handlers = cj_extract.setup_logging(folder, Redactor())
        try:
            self.assertEqual([type(h) for h in handlers], [cj_extract.logging.StreamHandler, cj_extract.logging.FileHandler])
            self.assertEqual(list(cj_extract.logging.getLogger("cj").handlers), handlers)
            cj_extract.logging.getLogger("cj").info("a line")
        finally:
            cj_extract.release_logging(handlers)
        cj_extract.release_logging(handlers)                                        # a second call changes nothing
        self.assertEqual(cj_extract.logging.getLogger("cj").handlers, [])
        self.assertIsNone(handlers[1].stream)
        os.rename(folder, folder + "_moved")
        with open(os.path.join(folder + "_moved", "run.log"), encoding="utf-8") as fh:
            self.assertIn("a line", fh.read())

class Trap:
    """A local TCP listener posing as a proxy. It records every connection made to it and never answers. Its
    port is NOT registered with allow_local_server(), so the guard must refuse to connect to it."""

    def __enter__(self):
        self.sock = socket.socket()
        self.sock.bind(("127.0.0.1", 0))
        self.sock.listen(5)
        self.sock.settimeout(0.05)
        self.port = self.sock.getsockname()[1]
        self.connections = 0
        self._stop = False
        self._thread = threading.Thread(target=self._accept, daemon=True)
        self._thread.start()
        return self

    def _accept(self):
        while not self._stop:
            try:
                conn, _ = self.sock.accept()
            except socket.timeout:
                continue
            except OSError:
                return
            self.connections += 1
            conn.close()

    def __exit__(self, *exc):
        time.sleep(0.15)                      # give a connection that slipped through time to be counted
        self._stop = True
        self._thread.join(2)
        self.sock.close()

    @property
    def proxies(self):
        return {"http": f"http://127.0.0.1:{self.port}", "https": f"http://127.0.0.1:{self.port}"}


# Tests that build a client with the default (official) URL. The first three try to use it and must be stopped by the
# guard; the last two only inspect the constructed object and never send anything.
OFFICIAL_URL_PROBES = {"test_the_network_guard_blocks_the_real_cj_host",
                       "test_the_official_url_with_fake_credentials_transmits_nothing",
                       "test_a_system_proxy_cannot_carry_traffic_to_cj",
                       "test_production_server_is_fixed", "test_production_pacing_floor_cannot_be_lowered"}


class NetworkGuardTests(unittest.TestCase):
    """Audit of the guard itself. Every probe aims at a destination that does not exist for this suite; all of
    them must be refused BEFORE any packet leaves, and none may reach the local proxy trap."""

    @classmethod
    def setUpClass(cls):
        cls.server = HTTPServer(("127.0.0.1", 0), Handler)
        allow_local_server(cls.server)
        cls.port = cls.server.server_port
        cls.url = f"http://127.0.0.1:{cls.port}/api2.0/v1"
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        ALLOWED_LOCAL_PORTS.discard(cls.port)

    def setUp(self):
        State.emit_points, State.points_info_raw, State.points_info_override = False, None, None
        State.drop_next, State.rate_limit_once, State.exhaust_after = 0, False, None
        self.passed_before = len(PASSED)

    def test_all_layers_are_installed_and_no_proxy_is_visible(self):
        self.assertIs(socket.getaddrinfo, _guard_getaddrinfo)
        self.assertIs(socket.socket.connect, _guard_connect)
        self.assertIs(socket.socket.connect_ex, _guard_connect_ex)
        self.assertIs(socket.socket.sendto, _guard_sendto)
        self.assertIs(http.client.HTTPConnection.connect, _guard_http_connect)
        self.assertEqual(urllib.request.getproxies(), {})
        self.assertEqual([k for k in os.environ if k.lower().endswith("_proxy")], [])
        # proxy discovery is neutralised, not merely absent: even with proxy variables set, none is reported
        with mock.patch.dict(os.environ, {"HTTPS_PROXY": "http://127.0.0.1:9", "https_proxy": "http://127.0.0.1:9"}):
            for name in ("getproxies", "getproxies_environment", "getproxies_registry"):
                if hasattr(urllib.request, name):
                    self.assertEqual(getattr(urllib.request, name)(), {}, name)

    def test_dns_resolution_of_external_names_is_refused(self):
        calls = [lambda: socket.getaddrinfo("example.com", 443), lambda: socket.gethostbyname("example.com"),
                 lambda: socket.gethostbyname_ex("example.com"),
                 lambda: socket.create_connection(("developers.cjdropshipping.com", 443), timeout=1)]
        with expect_blocked(self) as seen:
            for call in calls:
                with self.assertRaises(OSError):
                    call()
        self.assertEqual({layer for layer, _, _ in seen}, {"dns"})
        self.assertEqual(len(seen), 4)

    def test_direct_connections_to_external_addresses_are_refused_without_dns(self):
        seen, expected = self._refuse_direct_connections()
        layers = [layer for layer, _, _ in seen]
        self.assertEqual(set(layers), {"socket.connect", "socket.connect_ex", "socket.sendto"})
        self.assertGreaterEqual(len(layers), expected)

    def _refuse_direct_connections(self):
        """TCP and UDP checks always run; IPv6 where the machine has it; AF_UNIX only where the platform has it
        (not Windows). Returns the refusals and how many attempts were made, so that each one is accounted for."""
        attempts = 3                                                    # TCP connect, TCP connect_ex, UDP sendto
        with expect_blocked(self) as seen:
            sock = socket.socket()
            self.addCleanup(sock.close)
            with self.assertRaises(OSError):
                sock.connect(("93.184.216.34", 443))
            self.assertNotEqual(sock.connect_ex(("8.8.8.8", 53)), 0)
            udp = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            self.addCleanup(udp.close)
            with self.assertRaises(OSError):
                udp.sendto(b"x", ("8.8.8.8", 53))
            try:
                sock6 = socket.socket(socket.AF_INET6)
            except OSError:
                sock6 = None                                            # no IPv6 in this environment
            if sock6 is not None:
                attempts += 1
                self.addCleanup(sock6.close)
                with self.assertRaises(OSError):
                    sock6.connect(("2001:4860:4860::8888", 443, 0, 0))
            if hasattr(socket, "AF_UNIX"):
                attempts += 1
                unix = socket.socket(socket.AF_UNIX)
                self.addCleanup(unix.close)
                with self.assertRaises(OSError):
                    unix.connect("/var/run/some-local-proxy.sock")
        return seen, attempts

    def test_the_guard_checks_still_run_when_the_platform_has_no_af_unix(self):
        had_unix = hasattr(socket, "AF_UNIX")
        original = getattr(socket, "AF_UNIX", None)
        with attribute_absent(socket, "AF_UNIX"):   # what Windows looks like
            self.assertFalse(hasattr(socket, "AF_UNIX"))
            seen, expected = self._refuse_direct_connections()  # must not raise AttributeError
        self.assertEqual(hasattr(socket, "AF_UNIX"), had_unix)       # state of socket restored
        self.assertIs(getattr(socket, "AF_UNIX", None), original)
        layers = [layer for layer, _, _ in seen]
        self.assertEqual(set(layers), {"socket.connect", "socket.connect_ex", "socket.sendto"})
        self.assertGreaterEqual(len(layers), expected)  # TCP connect, connect_ex, UDP sendto (+ IPv6 when available)
        self.assertGreaterEqual(expected, 3)
        self.assertEqual(BLOCKED, [])

    def test_attribute_absent_restores_the_state_when_the_attribute_existed(self):
        fake = types.ModuleType("fake_socket")
        marker = object()
        fake.AF_UNIX = marker
        with attribute_absent(fake, "AF_UNIX"):
            self.assertFalse(hasattr(fake, "AF_UNIX"))
        self.assertIs(fake.AF_UNIX, marker)
        class Boom(Exception):
            pass
        with self.assertRaises(Boom):
            with attribute_absent(fake, "AF_UNIX"):
                self.assertFalse(hasattr(fake, "AF_UNIX"))
                raise Boom()                                   # restored even if the body fails
        self.assertIs(fake.AF_UNIX, marker)
        with attribute_absent(fake, "AF_UNIX"):
            fake.AF_UNIX = "put back by the body"              # body re-creating it does not matter
        self.assertIs(fake.AF_UNIX, marker)

    def test_attribute_absent_does_not_fail_when_the_attribute_was_already_missing(self):
        # the Windows case: there is no AF_UNIX to begin with; leaving the context must not try to delete it again
        fake = types.ModuleType("fake_socket_windows")
        with attribute_absent(fake, "AF_UNIX"):
            self.assertFalse(hasattr(fake, "AF_UNIX"))
        self.assertFalse(hasattr(fake, "AF_UNIX"))
        class Boom(Exception):
            pass
        with self.assertRaises(Boom):                          # nor when the body fails
            with attribute_absent(fake, "AF_UNIX"):
                raise Boom()
        self.assertFalse(hasattr(fake, "AF_UNIX"))
        with attribute_absent(fake, "AF_UNIX"):
            fake.AF_UNIX = "created inside"                    # what the old patch could not clean up after
        self.assertFalse(hasattr(fake, "AF_UNIX"))
        # the real socket module is left exactly as found, with or without AF_UNIX, after a failing body
        before = dict(vars(socket))
        with self.assertRaises(Boom):
            with attribute_absent(socket, "AF_UNIX"):
                raise Boom()
        self.assertEqual(vars(socket), before)

    def test_expect_blocked_counts_and_hands_back_the_expected_blocks(self):
        before = list(BLOCKED)
        with expect_blocked(self) as seen:
            for _ in range(2):
                with self.assertRaises(OSError):
                    socket.create_connection(("example.com", 443), timeout=1)
        self.assertEqual(len(seen), 2)
        self.assertEqual({layer for layer, _, _ in seen}, {"dns"})
        self.assertEqual(BLOCKED, before)
        # nested contexts: the inner one only takes its own refusals, the outer one the rest
        with expect_blocked(self) as outer:
            with self.assertRaises(OSError):
                socket.getaddrinfo("example.com", 443)
            with expect_blocked(self) as inner:
                with self.assertRaises(OSError):
                    socket.getaddrinfo("example.org", 443)
            with self.assertRaises(OSError):
                socket.getaddrinfo("example.net", 443)
        self.assertEqual([host for _, host, _ in inner], ["example.org"])
        self.assertEqual(sorted(host for _, host, _ in outer), ["example.com", "example.net"])
        self.assertEqual(BLOCKED, before)

    def test_expect_blocked_still_fails_when_nothing_was_blocked_and_leaves_earlier_entries_alone(self):
        sentinel = ("test-sentinel", "earlier.invalid", 1)
        BLOCKED.append(sentinel)
        try:
            with self.assertRaises(AssertionError):
                with expect_blocked(self):
                    pass                              # nothing refused inside
            self.assertEqual(BLOCKED[-1:], [sentinel])        # an entry that was there before is not touched
        finally:
            BLOCKED.remove(sentinel)

    def test_expect_blocked_cleans_blocked_and_keeps_the_original_exception_when_the_body_fails(self):
        class Boom(Exception):
            pass
        before = list(BLOCKED)
        boom = Boom("interrupted")
        with self.assertRaises(Boom) as raised:
            with expect_blocked(self):
                with self.assertRaises(OSError):
                    socket.create_connection(("example.com", 443), timeout=1)
                self.assertEqual(len(BLOCKED), len(before) + 1)      # the refusal is there while the body runs
                raise boom
        self.assertIs(raised.exception, boom)                  # not replaced by the "something was blocked" check
        self.assertEqual(BLOCKED, before)
        # same when nothing had been refused yet (the original error, not the missing-block assertion)
        with self.assertRaises(Boom) as raised2:
            with expect_blocked(self):
                raise Boom("early")
        self.assertEqual(str(raised2.exception), "early")
        self.assertEqual(BLOCKED, before)
        # and the AttributeError that Windows produced: it must come out as itself and not leak refusals
        with self.assertRaises(AttributeError):
            with expect_blocked(self):
                with self.assertRaises(OSError):
                    socket.getaddrinfo("example.com", 443)
                socket.NO_SUCH_ATTRIBUTE_FOR_THIS_TEST
        self.assertEqual(BLOCKED, before)

    def test_loopback_is_not_enough_only_the_local_test_servers_are_reachable(self):
        with Trap() as trap:
            with expect_blocked(self) as seen:
                with self.assertRaises(OSError):
                    socket.create_connection(("127.0.0.1", trap.port), timeout=1)
                sock = socket.socket()
                self.addCleanup(sock.close)
                with self.assertRaises(OSError):
                    sock.connect(("127.0.0.1", trap.port))
        self.assertEqual(trap.connections, 0)
        self.assertEqual({port for _, _, port in seen}, {trap.port})

    def test_the_local_mock_server_still_works(self):
        with socket.create_connection(("127.0.0.1", self.port), timeout=3) as sock:
            sock.sendall(b"GET /api2.0/v1/product/getCategory HTTP/1.0\r\n\r\n")
            self.assertTrue(sock.recv(64).startswith(b"HTTP/1.0 200"))
        client = CJClient(API_KEY, base_url=self.url, min_interval=0, allow_test_server=True)
        client.authenticate()
        self.assertTrue(client.get("product/getCategory"))
        with urllib.request.urlopen(self.url + "/product/getCategory", timeout=3) as resp:
            self.assertEqual(resp.status, 200)

    def test_a_system_proxy_cannot_carry_traffic_to_cj(self):
        # Simulates a proxy configured in ANY way (environment, Windows registry, macOS settings): urllib's proxy
        # discovery is made to report it, and the environment variables are set as well.
        with Trap() as trap:
            env = {"HTTPS_PROXY": trap.proxies["https"], "https_proxy": trap.proxies["https"],
                   "HTTP_PROXY": trap.proxies["http"], "http_proxy": trap.proxies["http"]}
            with mock.patch.object(urllib.request, "getproxies", lambda: dict(trap.proxies)), \
                    mock.patch.dict(os.environ, env):
                client = CJClient(API_KEY, max_retries=0, sleep=lambda s: None)         # production mode, official URL
                with expect_blocked(self) as seen:
                    with self.assertRaises(CJError):
                        client.authenticate()
        self.assertEqual(trap.connections, 0)
        self.assertEqual([(layer, port) for layer, _, port in seen], [("http.client", trap.port)])

    def test_the_test_mode_client_never_uses_system_proxies(self):
        with Trap() as trap:
            with mock.patch.object(urllib.request, "getproxies", lambda: dict(trap.proxies)), \
                    mock.patch.dict(os.environ, {"HTTP_PROXY": trap.proxies["http"], "http_proxy": trap.proxies["http"]}):
                client = CJClient(API_KEY, base_url=self.url, min_interval=0, allow_test_server=True)
                client.authenticate()                                  # goes straight to the local server
                self.assertTrue(client.get("product/getCategory"))
        self.assertEqual(trap.connections, 0)
        # with a proxy reported by the system, urllib's default opener WOULD carry a ProxyHandler; this one has none
        self.assertFalse(any(isinstance(h, urllib.request.ProxyHandler) for h in client._opener.handlers))
        with mock.patch.object(urllib.request, "getproxies", lambda: dict(trap.proxies)):
            self.assertTrue(any(isinstance(h, urllib.request.ProxyHandler)
                                for h in urllib.request.build_opener().handlers))

    def test_proxies_configured_in_an_http_session_cannot_evade_the_guard(self):
        target = "https://developers.cjdropshipping.com/api2.0/v1/product/getCategory"
        with Trap() as trap:
            # (a) an opener built with an explicit ProxyHandler
            opener = urllib.request.build_opener(urllib.request.ProxyHandler(trap.proxies))
            with expect_blocked(self) as seen_a:
                with self.assertRaises(OSError):
                    opener.open(target, timeout=2)
            # (b) the same opener installed globally and used through urlopen()
            urllib.request.install_opener(opener)
            try:
                with expect_blocked(self) as seen_b:
                    with self.assertRaises(OSError):
                        urllib.request.urlopen(target, timeout=2)
            finally:
                urllib.request.install_opener(None)
            # (c) http.client with a CONNECT tunnel through the proxy
            tunnel = http.client.HTTPSConnection("127.0.0.1", trap.port, timeout=2)
            tunnel.set_tunnel("developers.cjdropshipping.com", 443)
            with expect_blocked(self) as seen_c:
                with self.assertRaises(OSError):
                    tunnel.request("GET", "/api2.0/v1/product/getCategory")
        self.assertEqual(trap.connections, 0)
        for seen in (seen_a, seen_b, seen_c):
            self.assertEqual([(layer, port) for layer, _, port in seen], [("http.client", trap.port)])

    def test_the_http_layer_blocks_even_if_the_socket_layer_were_missing(self):
        def tripwire(*a, **k):
            raise AssertionError("the HTTP layer let the request reach the socket layer")
        with mock.patch.object(socket, "getaddrinfo", tripwire), mock.patch.object(socket.socket, "connect", tripwire), \
                mock.patch.object(socket.socket, "connect_ex", tripwire):
            with expect_blocked(self) as seen:
                with self.assertRaises(OSError):
                    http.client.HTTPSConnection("developers.cjdropshipping.com", 443, timeout=1).connect()
        self.assertEqual(seen[0][0], "http.client")

    def test_the_socket_layer_blocks_even_if_the_http_layer_were_missing(self):
        def tripwire(*a, **k):
            raise AssertionError("a REAL network function was reached for an external host")
        with mock.patch.object(http.client.HTTPConnection, "connect", _real_http_connect), \
                mock.patch.dict(globals(), {"_real_getaddrinfo": tripwire, "_real_connect": tripwire,
                                            "_real_connect_ex": tripwire, "_real_sendto": tripwire}):
            with expect_blocked(self) as seen:
                with self.assertRaises(OSError):
                    http.client.HTTPSConnection("developers.cjdropshipping.com", 443, timeout=1).connect()
        self.assertEqual(seen[0][0], "dns")

    def test_the_official_url_with_fake_credentials_transmits_nothing(self):
        with expect_blocked(self) as seen:
            client = CJClient("FAKE-KEY@api@NOT-REAL", max_retries=0, sleep=lambda s: None)
            with self.assertRaises(CJError):
                client.authenticate()
            tmp = tempfile.mkdtemp()
            cfg = os.path.join(tmp, "cfg.json")
            with open(cfg, "w") as fh:
                json.dump({"max_pages_per_category": 1, "max_points": 100,
                           "category_rules": [{"label": "Kitchen", "patterns": ["kitchen"]}]}, fh)
            quick = lambda *a, **k: CJClient(*a, **dict(k, max_retries=0, sleep=lambda s: None))     # no backoff waits
            with mock.patch.dict(os.environ, {"CJ_API_KEY": "FAKE-KEY@api@NOT-REAL"}), \
                    mock.patch.object(cj_extract, "CJClient", quick), contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(cj_extract.main(["--out", tmp, "--config", cfg, "categories"]), 1)   # official URL
        self.assertEqual({host for _, host, _ in seen}, {"developers.cjdropshipping.com"})
        self.assertEqual(client.points_used, 0)
        self.assertEqual(PASSED[self.passed_before:], [], "nothing may pass the guard on the way to the official URL")

    def test_urls_other_than_the_official_one_are_refused_by_the_client_itself(self):
        bad = ["https://developers.cjdropshipping.com.evil.example/api2.0/v1", "http://developers.cjdropshipping.com/api2.0/v1",
               "https://example.com/api2.0/v1", "http://127.0.0.1.evil.example:8080/api2.0/v1",
               "http://localhost@evil.example/api2.0/v1", "http://evil.example/api2.0/v1",
               "https://127.0.0.1:8080/api2.0/v1"]
        for url in bad:
            for allow in (False, True):
                with self.subTest(url=url, allow_test_server=allow):
                    with self.assertRaises(CJError):
                        CJClient(API_KEY, base_url=url, allow_test_server=allow)
        with self.assertRaises(CJError):                                   # loopback only with the test flag
            CJClient(API_KEY, base_url="http://127.0.0.1:8080/api2.0/v1", allow_test_server=False)

    def test_every_client_in_this_suite_points_at_a_local_server_or_is_a_blocked_probe(self):
        with open(__file__, encoding="utf-8-sig") as fh:
            tree = ast.parse(fh.read())
        offenders = []
        for fn in [n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)]:
            for call in [n for n in ast.walk(fn) if isinstance(n, ast.Call)]:
                if isinstance(call.func, ast.Name) and call.func.id == "CJClient":
                    if "base_url" not in {k.arg for k in call.keywords} and fn.name not in OFFICIAL_URL_PROBES:
                        offenders.append((fn.name, call.lineno))
        self.assertEqual(offenders, [], "CJClient built with the default (official) URL outside the blocked probes")


if __name__ == "__main__":
    unittest.main(verbosity=2)

