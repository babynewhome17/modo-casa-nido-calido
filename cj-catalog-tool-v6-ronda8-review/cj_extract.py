#!/usr/bin/env python3
"""CJdropshipping catalog extractor (READ-ONLY, standard library only).

Commands
  categories   Download CJ's category tree and show which categories your config matches.
  run          Extract products (Product List V2) with US warehouse + verified inventory filters.
  enrich       For a shortlist of product IDs: stock per variant AND warehouse + freight options.

Nothing here imports products, creates/pays orders, edits Shopify or changes inventory.
No product is ever classified as "5-day eligible": delivery data is saved raw, with caveats.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import logging
import math
import os
import re
import sys
import unicodedata
from collections import Counter
from datetime import datetime, timezone

import cj_client
import cj_xlsx
from cj_client import (OFFICIAL_BASE_URL, POINT_COST, BudgetReached, CJClient, CJError, CJGlobalError,
                       CJRequestRejected, InvalidResponse, PointsExhausted, Redactor, RedactingFilter,
                       get_api_key)

log = logging.getLogger("cj")

FIVE_DAY_NOTE = ("NOT_ASSESSED: CJ fields deliveryCycle / logisticAging are raw, unit and business-vs-calendar "
                 "days are not specified by the docs, and they do not include a documented order-processing "
                 "time. Require written supplier/CJ confirmation before approving any product.")

TOOL_VERSION = "v6-paqueteA-ronda8"
# Error isolation: how many categories may end with an error that belongs to the category itself before the
# whole run stops (a systemic change in CJ's answers would otherwise cost one page per category).
ISOLATED_FAILURE_LIMIT = 3
CJ_TOTAL_RECORDS_CAP = 6000          # CJ docs: Product List V2 totalRecords maximum
MAX_POINTS_MIN = 10                  # 10 = cheapest call
# ABSOLUTE ceilings of this code (not defaults): config and --max-points may choose lower values, never higher.
# The points ceiling lives in cj_client (ABSOLUTE_MAX_POINTS, 3500) because the client enforces it too.
ABSOLUTE_MAX_PAGES_PER_CATEGORY = 2

# Length limits that CJ's documentation gives for identifiers (a LENGTH only: no format is documented).
MAX_PID_LENGTH = 40      # CJ docs: product id (pid) length 40
MAX_VID_LENGTH = 200     # CJ docs: variant id (vid) length 200
MAX_ID_LENGTH = MAX_VID_LENGTH   # generic limit for text that is not a product id (e.g. ZIPs)

# ID POLICY (one definition, used by the catalog, by `enrich --ids` and by `--ids-file`). It is NOT a format: CJ
# documents only a LENGTH. An id is refused when it cannot travel safely or cannot be an identifier:
#   * pid (product id, the value `enrich` takes): 1-40 characters, ASCII only, no whitespace anywhere (neither inside
#     nor at the edges), no control or invisible characters, none of ID_FORBIDDEN_CHARS (commas, semicolons, quotes,
#     slashes and other list/URL/text delimiters that would split or alter the id in an argument, a file or a CSV).
#   * vid (variant id, sent to CJ by the tool itself): 1-200 characters, no whitespace anywhere, no control or
#     invisible characters (any other character is passed on as it is).
# Nothing is trimmed or converted inside the catalog: the value that is validated is the value that is stored and
# sent, and leading zeros stay. The ONLY normalisation is on what a person types (`--ids`, `--ids-file`): ASCII
# space, tab, CR and LF at the two ends of an entry are removed (see _trim_input) and the trimmed value is the
# one validated and used.
ID_FORBIDDEN_CHARS = frozenset(",;\"'`/\\&?#=%<>{}[]()|*:@!^~$+")
INPUT_TRIM_CHARS = " \t\r\n"

# These two limits have NO default on purpose: they must be written in the config file, so a typo or an
# omission stops the program instead of silently falling back to a value nobody chose.
REQUIRED_LIMIT_KEYS = ("max_pages_per_category", "max_points")

POINTS_COUNTER_NOTES = [
    "points_used_local_estimate is this tool's own conservative ESTIMATE, not CJ's meter and not a guarantee.",
    "Every request attempt that is sent (retries included) is counted BEFORE it is sent at its documented cost "
    "and is NEVER refunded: attempts CJ rejects (HTTP 429/401/403/4xx, redirects), HTTP 5xx, network errors and "
    "HTTP 200 answers with result=false all stay counted. CJ's docs do not say whether failed calls consume "
    "points, so none is assumed free.",
    "'requests attempted' is a count of requests sent; it is not a count of points charged by CJ. Both are "
    "reported by outcome in `points`.",
    "Endpoints not in CJ's points table (authentication, getCategory) are counted as 0, as CJ's docs state.",
    "The counter starts at 0 in every run: it knows nothing about other runs, other tools or other users of "
    "the same account today.",
    "CONFIRMED BY CJ is only what the top-level `pointsInfo` of its responses says, and only if it passes the "
    "tool's validation. Absent or invalid pointsInfo means the budget is checked against the LOCAL ESTIMATE only. "
    "A previous `remaining` is never reused.",
    "Retries, errors, extra charges and anything CJ bills differently from its published table are not "
    "quantified by this tool. The point costs come from CJ's published table of 2026-12-03 and can change.",
]

DEFAULT_CONFIG = {
    "country_code": "US",
    "verified_warehouse": 1,
    "start_warehouse_inventory": 1,
    "min_variant_inventory": 1,
    "require_verified_variant": True,
    "page_size": 100,
    "order_by": None,
    "max_categories": 60,
    "min_interval_seconds": 1.1,
    "match_levels": ["second", "third"],
    "keep_unparsed_inventory": True,
    "product_url_template": "",
    "category_rules": [
        {"label": "Home & Garden", "patterns": ["home\\s*(&|and)?\\s*garden"]},
        {"label": "Kitchen", "patterns": ["kitchen"]},
        {"label": "Bathroom", "patterns": ["bath"]},
        {"label": "Storage", "patterns": ["storage", "organi[sz]"]},
        {"label": "Lighting", "patterns": ["lighting", "lamp"]},
        {"label": "Decor", "patterns": ["decor"]},
    ],
}

# Scrubs known secrets from everything written to disk (set in main()).
_redact = lambda text: text  # noqa: E731


# ------------------------------------------------------------------ helpers
class ConfigError(CJError):
    """The configuration is missing something or has an invalid value. Raised before anything runs."""


def _is_int(v):
    return isinstance(v, int) and not isinstance(v, bool)


def load_config(path):
    """Returns (cfg, sources). `sources[key]` is 'default' or 'config_file' (later 'cli' for overrides)."""
    cfg = json.loads(json.dumps(DEFAULT_CONFIG))
    sources = {k: "default" for k in cfg}
    if path:
        try:
            with open(path, encoding="utf-8-sig") as fh:      # utf-8-sig: Windows Notepad may add a BOM
                file_cfg = json.load(fh)
        except OSError as exc:
            raise ConfigError(f"no se pudo leer el archivo de configuracion '{path}': {exc.strerror or exc}")
        except ValueError as exc:
            raise ConfigError(f"el archivo de configuracion '{path}' no es JSON valido: {exc}")
        if not isinstance(file_cfg, dict):
            raise ConfigError(f"el archivo de configuracion '{path}' debe contener un objeto JSON {{...}}")
        cfg.update(file_cfg)
        for key in file_cfg:
            sources[key] = "config_file"
    return cfg, sources


MATCH_LEVELS_ALLOWED = ("first", "second", "third")      # the keys of the category rows (see flatten_categories)


def _check_bool(cfg, key, problems):
    value = cfg.get(key)
    if not isinstance(value, bool):
        problems.append(f"'{key}' debe ser true o false (booleano JSON; ni texto como \"false\" ni numero); "
                        f"valor actual: {value!r}")


def _check_int_min(cfg, key, minimum, problems, note=""):
    value = cfg.get(key)
    if not _is_int(value) or value < minimum:
        problems.append(f"'{key}' debe ser un numero entero >= {minimum}{note}; valor actual: {value!r}")


def _check_selection_fields(cfg, problems):
    """Types and structure of the options that decide WHICH categories and products are selected. Nothing is
    coerced: a text "false" is not the boolean false. Only limits that follow from the code are imposed."""
    _check_bool(cfg, "require_verified_variant", problems)
    _check_bool(cfg, "keep_unparsed_inventory", problems)
    value = cfg.get("verified_warehouse")
    if not _is_int(value) or value not in (1, 2):
        problems.append(f"'verified_warehouse' debe ser el entero 1 o 2 (los unicos valores del indicador "
                        f"verifiedWarehouse que esta herramienta reconoce); valor actual: {value!r}")
    _check_int_min(cfg, "start_warehouse_inventory", 0, problems)
    _check_int_min(cfg, "max_categories", 1, problems)
    try:
        cj_client.validate_min_interval(cfg.get("min_interval_seconds"))
    except ValueError as exc:
        problems.append(f"'min_interval_seconds' invalido: {exc}")
    order_by = cfg.get("order_by")
    if order_by is not None and not (isinstance(order_by, str) and order_by.strip()):
        problems.append(f"'order_by' debe ser null o un texto no vacio; valor actual: {order_by!r}")
    if not isinstance(cfg.get("product_url_template"), str):
        problems.append(f"'product_url_template' debe ser un texto (puede ser vacio); "
                        f"valor actual: {cfg.get('product_url_template')!r}")
    levels = cfg.get("match_levels")
    if (not isinstance(levels, list) or not levels
            or any(not isinstance(lv, str) or lv not in MATCH_LEVELS_ALLOWED for lv in levels)):
        problems.append(f"'match_levels' debe ser una lista no vacia con valores de "
                        f"{', '.join(MATCH_LEVELS_ALLOWED)}; valor actual: {levels!r}")
    rules = cfg.get("category_rules")
    if not isinstance(rules, list) or not rules:
        problems.append(f"'category_rules' debe ser una lista no vacia de reglas {{\"label\": ..., "
                        f"\"patterns\": [...]}}; valor actual: {rules!r}")
        return
    for i, rule in enumerate(rules, 1):
        where = f"category_rules[{i}]"
        if not isinstance(rule, dict):
            problems.append(f"{where} debe ser un objeto con 'label' y 'patterns'; valor actual: {rule!r}")
            continue
        extra = sorted(str(k) for k in rule if k not in ("label", "patterns"))
        if extra:
            problems.append(f"{where}: clave(s) desconocida(s): {', '.join(extra)} (solo 'label' y 'patterns')")
        label = rule.get("label")
        if not (isinstance(label, str) and label.strip()):
            problems.append(f"{where}: 'label' debe ser un texto no vacio; valor actual: {label!r}")
        patterns = rule.get("patterns")
        if not isinstance(patterns, list) or not patterns:
            problems.append(f"{where}: 'patterns' debe ser una lista no vacia de expresiones regulares; "
                            f"valor actual: {patterns!r}")
            continue
        for j, pattern in enumerate(patterns, 1):
            if not (isinstance(pattern, str) and pattern):
                problems.append(f"{where}.patterns[{j}] debe ser un texto no vacio; valor actual: {pattern!r}")
                continue
            try:
                re.compile(pattern, re.I)
            except re.error as exc:
                problems.append(f"{where}.patterns[{j}] no es una expresion regular valida ({exc}): {pattern!r}")


def validate_config(cfg, sources, command, cli_max_points=None):
    """Stops (ConfigError) on unknown keys, on wrong types/structures of the selection options and on a
    missing/invalid page_size, max_pages_per_category or max_points. `run` and `enrich` spend points, so for them
    both limits are REQUIRED in the config file (max_points may instead come from --max-points). `categories`
    spends no points, so for it the limits are only validated if present. Nothing falls back silently to a default.
    `cli_max_points` (--max-points) is checked here, BEFORE anything is requested, and it can only LOWER the limit:
    it must not exceed the max_points of the config file (when there is one) nor the absolute ceiling."""
    problems = []
    known = set(DEFAULT_CONFIG) | set(REQUIRED_LIMIT_KEYS)
    unknown = sorted(k for k in cfg if k not in known)
    if unknown:
        problems.append(f"clave(s) desconocida(s) en la configuracion: {', '.join(unknown)} "
                        f"(revisa la ortografia; claves validas: {', '.join(sorted(known))})")
    size = cfg.get("page_size")
    size_ok = _is_int(size) and 1 <= size <= 100
    if not size_ok:
        problems.append(f"'page_size' debe ser un entero entre 1 y 100 (maximo de CJ en Product List V2); "
                        f"valor actual: {size!r}")
    mvi = cfg.get("min_variant_inventory")
    if not _is_int(mvi) or mvi < 1:
        problems.append(f"'min_variant_inventory' debe ser un numero entero >= 1 (con 0 o menos una variante sin "
                        f"unidades reales contaria como 'con stock real'); valor actual: {mvi!r}")
    cc = cfg.get("country_code")
    if not (isinstance(cc, str) and COUNTRY_CODE_RE.fullmatch(cc)):
        problems.append(f"'country_code' debe ser un codigo de pais de dos letras MAYUSCULAS (CJ documenta "
                        f"'CN', 'US', 'GB'); valor actual: {cc!r}")
    spends_points = command in ("run", "enrich")
    _check_selection_fields(cfg, problems)
    for key in REQUIRED_LIMIT_KEYS:
        if key not in cfg:
            if spends_points and not (key == "max_points" and cli_max_points is not None):
                problems.append(f"falta '{key}'. Escribelo en el archivo de configuracion (--config config.json); "
                                "no hay valor por defecto a proposito")
            continue
        value = cfg[key]
        if key == "max_pages_per_category":
            absolute = ABSOLUTE_MAX_PAGES_PER_CATEGORY
            lo, hi = 1, min(absolute, -(-CJ_TOTAL_RECORDS_CAP // size) if size_ok else absolute)
        else:
            absolute = cj_client.ABSOLUTE_MAX_POINTS
            lo, hi = MAX_POINTS_MIN, absolute
        if _is_int(value) and value > absolute:
            problems.append(f"'{key}' = {value} supera el MAXIMO ABSOLUTO del codigo ({absolute}) "
                            f"(origen: {sources.get(key, '?')}). La configuracion y --max-points solo pueden "
                            f"fijar valores iguales o inferiores; el programa no lo ajusta en silencio")
        elif not _is_int(value) or not lo <= value <= hi:
            problems.append(f"'{key}' invalido: {value!r} (origen: {sources.get(key, '?')}). Debe ser un "
                            f"numero entero entre {lo} y {hi}")
    if cli_max_points is not None:
        absolute = cj_client.ABSOLUTE_MAX_POINTS
        configured = cfg.get("max_points")
        limit = configured if (_is_int(configured) and MAX_POINTS_MIN <= configured <= absolute) else absolute
        if not _is_int(cli_max_points) or cli_max_points < MAX_POINTS_MIN:
            problems.append(f"'max_points' (--max-points) invalido: {cli_max_points!r} (origen: cli). Debe ser un numero entero "
                            f">= {MAX_POINTS_MIN}")
        elif cli_max_points > absolute:
            problems.append(f"'max_points' (--max-points) = {cli_max_points} supera el MAXIMO ABSOLUTO del codigo ({absolute}) "
                            f"(origen: cli). --max-points solo puede fijar un valor igual o inferior al limite "
                            f"configurado; el programa no lo ajusta en silencio")
        elif cli_max_points > limit:
            problems.append(f"'max_points' (--max-points) = {cli_max_points} supera el 'max_points' de la configuracion "
                            f"({limit}, origen: {sources.get('max_points', '?')}) (origen: cli). --max-points solo "
                            f"puede REDUCIR el limite configurado, nunca subirlo; el programa no lo ajusta en silencio")
    if problems:
        raise ConfigError("\n  - " + "\n  - ".join(problems))


def effective_limits(cfg, sources, file_limits=None):
    """The limits that are really in force, where each comes from, what the config file said and the ceiling."""
    file_limits = file_limits or {}
    ceilings = {"max_points": cj_client.ABSOLUTE_MAX_POINTS,
                "max_pages_per_category": ABSOLUTE_MAX_PAGES_PER_CATEGORY}
    return {key: {"value": cfg.get(key), "source": sources.get(key), "config_file_value": file_limits.get(key),
                  "absolute_ceiling": ceilings[key]} for key in REQUIRED_LIMIT_KEYS}


def build_config_record(cfg, sources, args, file_limits=None):
    """The EFFECTIVE configuration of this execution, for run_meta.json / enrich_meta.json."""
    digest = None
    if args.config and os.path.exists(args.config):
        with open(args.config, "rb") as fh:
            digest = hashlib.sha256(fh.read()).hexdigest()
    return {"tool_version": TOOL_VERSION, "command": args.command, "config_file": args.config,
            "config_file_sha256": digest, "values": json.loads(json.dumps(cfg)), "sources": dict(sources),
            "effective_limits": effective_limits(cfg, sources, file_limits),
            "cli_overrides": {"max_points": args.max_points} if args.max_points is not None else {}}


def now_iso():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def setup_logging(out_dir, redactor):
    os.makedirs(out_dir, exist_ok=True)
    root = logging.getLogger("cj")
    root.setLevel(logging.INFO)
    for old in list(root.handlers):
        old.close()
    root.handlers.clear()
    fmt = logging.Formatter("%(asctime)s %(levelname)s %(message)s")
    installed = []
    for handler in (logging.StreamHandler(sys.stdout),
                    logging.FileHandler(os.path.join(out_dir, "run.log"), encoding="utf-8")):
        handler.setFormatter(fmt)
        handler.addFilter(RedactingFilter(redactor))
        root.addHandler(handler)
        installed.append(handler)
    return installed


def release_logging(handlers):
    """Detaches from the logger "cj" and closes exactly the handlers setup_logging() installed (the list it returned).
    Handlers that belong to somebody else are left alone and logging.shutdown() is never called. Safe to call twice.
    Why it matters: run.log lives inside the run folder. On Windows an open file blocks renaming or deleting that
    folder (WinError 5), so main() must not return while the FileHandler still holds it. Closing the console handler
    only flushes it: it does not close sys.stdout."""
    root = logging.getLogger("cj")
    for handler in handlers:
        root.removeHandler(handler)
        handler.close()


# CSV formula protection. A text cell that starts with = + - @ (or a tab / CR / LF) can be run as a formula when the
# CSV is opened in Excel, and much of this text comes from third parties (product names, suppliers, SKUs). Such a
# cell is written with ONE leading apostrophe. Cells that are plain numbers ("-5", "007", a 19-digit id) are NOT
# touched, so identifiers are never altered. The raw JSON files are never protected or changed.
# Reversible: csv_unprotect() removes exactly the one apostrophe that csv_protect() added.
_CSV_FORMULA_START = re.compile(r"^'*[=+\-@\t\r\n]")
_CSV_PLAIN_NUMBER = re.compile(r"^[+-]?[0-9]+(\.[0-9]+)?$")
_CSV_PROTECTED = re.compile(r"^'+[=+\-@\t\r\n]")


def csv_protect(value):
    if isinstance(value, str) and _CSV_FORMULA_START.match(value) and not _CSV_PLAIN_NUMBER.match(value):
        return "'" + value
    return value


def csv_unprotect(value):
    """Original text of a cell written by write_csv (a protected cell loses exactly one leading apostrophe)."""
    if isinstance(value, str) and _CSV_PROTECTED.match(value):
        return value[1:]
    return value


def write_csv(path, rows, columns):
    buf = io.StringIO(newline="")
    w = csv.DictWriter(buf, fieldnames=columns, extrasaction="ignore")
    w.writeheader()
    for r in rows:
        w.writerow({k: csv_protect(v) for k, v in r.items()})
    # utf-8-sig: BOM so Excel on Windows reads accents. Every file is scrubbed of known secrets.
    with open(path, "w", newline="", encoding="utf-8-sig") as fh:
        fh.write(_redact(buf.getvalue()))


def write_tables(out_dir, workbook, tables):
    """tables: [(csv_file_name, rows, columns)]. Writes every CSV exactly as write_csv always did (formula-protected,
    untouched otherwise) and then ONE extra Excel workbook with a sheet per CSV. In the workbook the values are NOT
    prefixed with apostrophes: text cells (all identifiers, SKUs, ZIPs and every string) are real text cells with the
    Text format, so a 19-digit id or a leading-zero code is kept exactly and nothing can run as a formula. The workbook
    is an extra: if it cannot be written the CSVs are already on disk, and the problem is returned, not hidden.
    Returns the summary of the workbook (for the meta file)."""
    for name, rows, columns in tables:
        write_csv(os.path.join(out_dir, name), rows, columns)
    try:
        info = cj_xlsx.write_workbook(
            os.path.join(out_dir, workbook),
            [{"name": name[:-4], "columns": columns, "rows": rows} for name, rows, columns in tables],
            transform=_redact)
        info["file"] = workbook
        if info["truncated_cells"]:
            log.warning("%s: %d cell(s) were cut to Excel's 32,767-character limit (the CSV and the raw JSON keep "
                        "the full text).", workbook, info["truncated_cells"])
    except Exception as exc:                                  # the CSVs exist already: report, do not stop the run
        log.warning("The Excel workbook %s could not be written (%s: %s). The CSV files are complete.",
                    workbook, type(exc).__name__, exc)
        info = {"file": workbook, "error": f"{type(exc).__name__}: {exc}"}
    return info


def write_json(path, obj):
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(_redact(json.dumps(obj, ensure_ascii=False, indent=2)))


def make_out_dir(base, label):
    path = os.path.join(base, f"{label}_{datetime.now().strftime('%Y%m%d_%H%M%S')}")
    os.makedirs(path, exist_ok=True)
    return path


# --------------------------------------------------------------- categories
def _list_or_empty(value, where):
    """A list as is, an absent/null value as an empty list; anything else is a structure nobody described."""
    if value is None:
        return []
    if not isinstance(value, list):
        raise UnexpectedResponse(f"getCategory: {where} is {type(value).__name__}, expected a list")
    return value


def _category_object(value, where):
    if not isinstance(value, dict):
        raise UnexpectedResponse(f"getCategory: {where} is {type(value).__name__}, expected an object")
    return value


def flatten_categories(data):
    """Third-level categories from product/getCategory. A structure that is not the documented tree (a `data`
    that is not a list, entries that are not objects, a category without a usable categoryId) raises
    UnexpectedResponse: nothing is guessed. A category without an id would otherwise be requested WITHOUT a
    categoryId (the client drops empty parameters), i.e. for the whole catalogue."""
    if not isinstance(data, list):
        raise UnexpectedResponse(f"getCategory: `data` is {type(data).__name__}, expected the list of categories")
    rows = []
    for i, first in enumerate(data):
        first = _category_object(first, f"data[{i}]")
        for j, sec in enumerate(_list_or_empty(first.get("categoryFirstList"), f"data[{i}].categoryFirstList")):
            sec = _category_object(sec, f"data[{i}].categoryFirstList[{j}]")
            for k, third in enumerate(_list_or_empty(sec.get("categorySecondList"),
                                                     f"data[{i}].categoryFirstList[{j}].categorySecondList")):
                third = _category_object(third, f"data[{i}].categoryFirstList[{j}].categorySecondList[{k}]")
                cid = third.get("categoryId")        # docs: deepest list; ids are third-level
                if isinstance(cid, bool) or not (isinstance(cid, int) or (isinstance(cid, str) and cid.strip())):
                    raise UnexpectedResponse(f"getCategory: the category {third.get('categoryName')!r} has no usable "
                                             f"categoryId (received {cid!r})")
                rows.append({"first": first.get("categoryFirstName") or "",
                             "second": sec.get("categorySecondName") or "",
                             "third": third.get("categoryName") or "",
                             "category_id": cid})
    return rows


def match_categories(rows, rules, levels):
    found = {}
    for rule in rules:
        pats = [re.compile(p, re.I) for p in rule["patterns"]]
        for r in rows:
            targets = [r.get(l) or "" for l in levels]
            if any(p.search(t) for p in pats for t in targets):
                entry = found.setdefault(r["category_id"], dict(r, matched_rules=[]))
                if rule["label"] not in entry["matched_rules"]:
                    entry["matched_rules"].append(rule["label"])
    return list(found.values())


def cmd_categories(client, cfg, out_dir):
    rows = flatten_categories(client.get("product/getCategory"))
    if not rows:
        raise UnexpectedResponse("getCategory: the answer contains no third-level category (CJ's real tree has "
                                 "hundreds): not treated as a successful download")
    matched = match_categories(rows, cfg["category_rules"], cfg["match_levels"])
    write_tables(out_dir, "categories_tables.xlsx",
                 [("categories_all.csv", rows, ["first", "second", "third", "category_id"]),
                  ("categories_matched.csv", matched, ["first", "second", "third", "category_id", "matched_rules"])])
    log.info("Categories in CJ: %d third-level. Matched by your rules: %d.", len(rows), len(matched))
    for m in matched[:200]:
        log.info("  %s > %s > %s  [%s]  id=%s", m["first"], m["second"], m["third"],
                 ", ".join(m["matched_rules"]), m["category_id"])
    log.info("Review categories_matched.csv, then refine category_rules in your config if needed.")
    return rows, matched


# ------------------------------------------------------------------ parsing
def _maybe_json(value):
    if isinstance(value, str):
        value = value.strip()
        if not value:
            return None
        try:
            return json.loads(value)
        except ValueError:
            return None
    return value


COUNTRY_CODE_RE = re.compile(r"^[A-Z]{2}$")        # ISO 3166-1 alpha-2 as CJ documents it ("CN", "US", "GB"...)

# Why an inventory could NOT be interpreted (UNKNOWN: never to be read as "no stock"):
UNKNOWN_INVENTORY_PROBLEMS = ("inventory_structure_unreadable", "no_inventory_rows", "inventory_fields_invalid",
                              "country_format_unexpected", "duplicate_vid_conflict", "other_country_only")


# Added to UNKNOWN_INVENTORY_PROBLEMS-style reasons by summarize_product (list context only):
OTHER_COUNTRY_ONLY = "other_country_only"
DUPLICATE_VID_CONFLICT = "duplicate_vid_conflict"

_COUNT_TEXT = re.compile(r"^[0-9]+(\.0+)?$")     # ASCII digits only: no '1_0', '1e3', '٥', signs, spaces inside


MAX_INVENTORY_COUNT = 10 ** 9   # sanity bound of CASA NOVA for one inventory field of one variant, NOT a CJ rule


def parse_count(v):
    """A WHOLE number from 0 to MAX_INVENTORY_COUNT (10**9) from an int, a float or a text of ASCII digits (optionally
    '.0'); None when the value is absent, cannot be read or is above the bound. It never returns 0 for 'unknown': 0
    means CJ said zero, and a count above the bound is treated like any unreadable value (unknown, which the callers
    already handle as 'no conclusion'), never as a confirmed quantity. Text that Python's float() would accept but
    that is not a plain count ('1_0', '1e3', non-ASCII digits, 'nan') is NOT read. Nothing can raise: integers are
    only compared (never converted to float) and a text is measured (leading zeros removed, at most 10 digits) BEFORE
    int() is called, so a text of thousands of digits cannot hit Python's 4300-digit limit. Leading zeros of a valid
    text are accepted as before ('007' is 7)."""
    if isinstance(v, bool) or v is None:
        return None
    if isinstance(v, str):
        v = v.strip()
        if not _COUNT_TEXT.match(v):
            return None
        digits = v.split(".")[0].lstrip("0")
        if len(digits) > len(str(MAX_INVENTORY_COUNT)):
            return None
        n = int(digits) if digits else 0
        return n if n <= MAX_INVENTORY_COUNT else None
    if isinstance(v, (int, float)):
        if isinstance(v, float):
            if not math.isfinite(v) or v != int(v):
                return None
            if v > MAX_INVENTORY_COUNT:
                return None
            v = int(v)
        return v if 0 <= v <= MAX_INVENTORY_COUNT else None
    return None


def id_problem(value, max_len, strict=False):
    """Why `value` cannot be used as a CJ identifier, or None if it can (see ID POLICY above). The value is judged
    exactly as it is: nothing is trimmed, so whitespace at the edges is a problem too, and it is never converted or
    altered (leading zeros stay). strict=True is the product-id (pid) rule: only ASCII and none of ID_FORBIDDEN_CHARS,
    which is exactly what `enrich --ids` / `--ids-file` accept, so every pid the catalog calls usable can be passed
    to enrich unchanged."""
    if value is None:
        return "absent or null"
    if isinstance(value, bool):
        return "a boolean"
    if isinstance(value, int):
        text = str(value)
    elif isinstance(value, str):
        text = value
    else:
        return f"a {type(value).__name__}, not text or an integer"
    if not text:
        return "empty"
    for ch in text:
        if unicodedata.category(ch).startswith("C"):
            return f"contains a control or invisible character (U+{ord(ch):04X})"
        if ch.isspace():
            return f"contains whitespace (U+{ord(ch):04X}); ids are never trimmed"
    if len(text) > max_len:
        return f"is longer than the documented maximum ({len(text)} > {max_len} characters)"
    if strict:
        bad = sorted({c for c in text if c in ID_FORBIDDEN_CHARS or not c.isascii()})
        if bad:
            return ("contains characters that cannot travel safely in an argument, a file or a CSV (delimiters "
                    f"or non-ASCII): {' '.join(repr(c) for c in bad[:6])}")
    return None


def _valid_vid(vid):
    return id_problem(vid, MAX_VID_LENGTH) is None


def _dedupe_rows_by_vid(rows, country):
    """Rows of the configured country are collapsed by vid BEFORE any quantity is computed: identical repeats count
    once; repeats with different data are a conflict (returned as text) and nothing is summed or chosen.
    Rows of other countries are never used for numbers and are left as they came."""
    kept, first_by_vid, conflicts, reported = [], {}, [], set()
    for r in rows:
        if r["country"] != country:
            kept.append(r)
            continue
        key = str(r["vid"]).strip()
        sig = (r["total"], r["cj_real"], r["factory_virtual"], str(r["verified"]).strip())
        if key not in first_by_vid:
            first_by_vid[key] = (r, sig)
            kept.append(r)
        elif first_by_vid[key][1] != sig and key not in reported:
            reported.add(key)
            conflicts.append(f"vid {key!r}: {first_by_vid[key][1]} vs {sig} (total, cjInventory, factoryInventory, "
                             "verifiedWarehouse)")
    return kept, conflicts


def analyze_variant_inventories(raw, country):
    """Strict reading of a `variantInventories` value (the product-list field, or the one from
    getInventoryByPid). Returns {ok, rows, problem, detail, countries_seen}.

    Expected shape (CJ docs, inventory-by-product endpoint):
      [{"vid": ..., "inventory": [{"countryCode","totalInventory","cjInventory","factoryInventory","verifiedWarehouse"}]}]
    The Product List V2 docs only say 'JSON string', so anything unexpected means UNKNOWN (ok=False, rows=[]),
    never 'no stock'. `problem` is one of UNKNOWN_INVENTORY_PROBLEMS:
      * inventory_structure_unreadable: not JSON / not the expected list-of-variants shape.
      * no_inventory_rows: absent, null, empty text or an empty list: CJ gave no rows to read.
      * inventory_fields_invalid: a row of the configured country lacks a readable cjInventory,
        factoryInventory or totalInventory (or its vid, or a readable verifiedWarehouse when it has stock).
      * country_format_unexpected: a countryCode that is not two capital letters (e.g. "us", "USA", ""): it
        could be the country we are looking for, so it is not guessed.
    Rows of OTHER (well-formed) countries are kept tolerantly (None where a number is unreadable): they are
    never used to conclude anything about the configured country."""
    out = {"ok": False, "rows": [], "problem": "", "detail": "", "countries_seen": []}
    if raw is None or (isinstance(raw, str) and not raw.strip()):
        out["problem"], out["detail"] = "no_inventory_rows", "variantInventories is absent, null or empty"
        return out
    data = raw
    if isinstance(raw, str):
        try:
            data = json.loads(raw)
        except ValueError:
            out["problem"], out["detail"] = "inventory_structure_unreadable", "variantInventories is not valid JSON"
            return out
    if not isinstance(data, list):
        out["problem"] = "inventory_structure_unreadable"
        out["detail"] = f"variantInventories is {type(data).__name__}, expected a list of variants"
        return out
    rows, seen, bad_country, bad_fields = [], set(), [], []
    for item in data:
        if not isinstance(item, dict):
            out["problem"], out["detail"] = "inventory_structure_unreadable", "a variant entry is not an object"
            return out
        vid = item.get("vid")
        inv_list = item.get("inventory")
        if isinstance(inv_list, dict):
            inv_list = [inv_list]
        if inv_list is None and "countryCode" in item:
            inv_list = [item]
        if not isinstance(inv_list, list):
            out["problem"], out["detail"] = "inventory_structure_unreadable", "a variant has no readable inventory list"
            return out
        for inv in inv_list:
            if not isinstance(inv, dict) or "countryCode" not in inv:
                out["problem"], out["detail"] = "inventory_structure_unreadable", "an inventory row has no countryCode"
                return out
            cc = inv.get("countryCode")
            if not (isinstance(cc, str) and COUNTRY_CODE_RE.fullmatch(cc)):
                bad_country.append(repr(cc))
                continue
            seen.add(cc)
            cj, fac, tot = (parse_count(inv.get(k)) for k in ("cjInventory", "factoryInventory", "totalInventory"))
            verified = inv.get("verifiedWarehouse")
            if cc == country:
                why = [k for k, v in (("cjInventory", cj), ("factoryInventory", fac), ("totalInventory", tot))
                       if v is None]
                vid_why = id_problem(vid, MAX_VID_LENGTH)
                if vid_why:
                    why.append(f"vid ({vid_why})")
                if (cj or fac) and str(verified).strip() not in ("1", "2"):
                    why.append("verifiedWarehouse")
                if why:
                    bad_fields.append(f"vid {vid!r}: {', '.join(why)}")
                    continue
            rows.append({"vid": vid, "country": cc, "total": tot, "cj_real": cj, "factory_virtual": fac,
                         "verified": verified})
    out["countries_seen"] = sorted(seen)
    rows, conflicts = _dedupe_rows_by_vid(rows, country)
    if conflicts:
        out["problem"] = "duplicate_vid_conflict"
        out["detail"] = (f"the same vid appears more than once for {country} with different data (not summed, "
                         f"no record chosen): " + "; ".join(conflicts[:5]) +
                         (f" (+{len(conflicts) - 5} more)" if len(conflicts) > 5 else ""))
        return out
    if not rows and not bad_country and not bad_fields:
        out["problem"], out["detail"] = "no_inventory_rows", "variantInventories has no inventory rows"
    elif bad_fields:
        out["problem"] = "inventory_fields_invalid"
        out["detail"] = f"{country} rows with unreadable fields: " + "; ".join(bad_fields[:5]) + \
            (f" (+{len(bad_fields) - 5} more)" if len(bad_fields) > 5 else "")
    elif bad_country:
        out["problem"] = "country_format_unexpected"
        out["detail"] = "countryCode values that are not two capital letters: " + ", ".join(bad_country[:5])
    else:
        out["ok"], out["rows"] = True, rows
    return out


def parse_variant_inventories(raw, country="US"):
    """(ok, rows) view of analyze_variant_inventories (rows is [] unless ok)."""
    res = analyze_variant_inventories(raw, country)
    return res["ok"], res["rows"]


def is_eligible_variant_row(r, cfg):
    """Real (non-virtual) stock >= minimum, and, unless disabled, verified inventory (flag == 1)."""
    if r["cj_real"] is None or r["cj_real"] < cfg["min_variant_inventory"]:
        return False
    return (not cfg.get("require_verified_variant", True)) or str(r["verified"]).strip() == "1"


def summarize_product(p, cat, cfg):
    """One product -> one row. Derived numbers exist ONLY when the inventory was interpreted: if it was not
    (parse_ok False) they are left EMPTY (unknown), never 0. 0 always means 'CJ said zero'."""
    country = cfg["country_code"]
    inv = analyze_variant_inventories(p.get("variantInventories"), country)
    ok, inv_rows = inv["ok"], inv["rows"]
    if ok and not any(r["country"] == country for r in inv_rows):
        # The listing was requested with countryCode=<country>, so rows for OTHER countries only contradict that
        # filter: this tool cannot tell whether the answer format differs or the stock is really absent. That is
        # UNKNOWN, kept for review, never a confirmed absence of stock.
        ok, inv_rows = False, []
        inv = dict(inv, ok=False, rows=[], problem=OTHER_COUNTRY_ONLY,
                   detail=(f"CJ listed inventory only for other countries ({', '.join(inv['countries_seen'])}) and "
                           f"no row for {country}. The listing was requested with countryCode={country}, so this "
                           "contradicts that filter; the real format of variantInventories may differ from the one "
                           "this tool assumes. Unknown, NOT a confirmed absence of stock"))
    us = [r for r in inv_rows if r["country"] == country]
    eligible_rows = [r for r in us if is_eligible_variant_row(r, cfg)]
    eligible = sorted({str(r["vid"]) for r in eligible_rows})      # by text: the id 1 and the text "1" are one variant

    pid = usable_product_id(p.get("id"))
    notes, drop_reason, drop_detail, knowledge = [], "", "", "known"
    if not ok:
        knowledge = "unknown"
        drop_reason, drop_detail = inv["problem"], inv["detail"]
        notes.append(f"variantInventories could not be parsed: check raw JSON ({inv['problem']}: {inv['detail']})")
    elif not eligible:
        if any(r["cj_real"] >= cfg["min_variant_inventory"] for r in us):
            drop_reason = "real_stock_but_not_verified"
            drop_detail = "real US stock exists but the verifiedWarehouse flag is not 1"
            notes.append("real US stock exists but is not flagged verified (verifiedWarehouse != 1)")
        elif any(r["cj_real"] > 0 for r in us):
            drop_reason = "real_stock_below_minimum"
            drop_detail = f"real US stock is below min_variant_inventory ({cfg['min_variant_inventory']})"
            notes.append(drop_detail)
        elif any(r["factory_virtual"] > 0 for r in us):
            drop_reason = "factory_only_us"
            drop_detail = "US rows hold only factory/virtual inventory (cjInventory is 0)"
            notes.append("no variant with real (non-virtual) US stock: only factory/virtual stock")
        else:
            drop_reason = "us_zero_stock_confirmed"
            drop_detail = "US rows were read correctly and CJ reports 0 real and 0 factory inventory"
            notes.append("no variant with real (non-virtual) US stock")
    if ok and any(r["factory_virtual"] and not r["cj_real"] for r in us):
        notes.append("some variants show only factory/virtual stock")
    flags = {str(r["verified"]).strip() for r in us if r["cj_real"] or r["factory_virtual"]}
    verified_label = "" if (not ok or not flags) else ("1" if flags == {"1"} else "2" if flags == {"2"} else "mixed")
    tmpl = cfg.get("product_url_template") or ""
    sku = p.get("sku") or p.get("spu")
    require_verified = cfg.get("require_verified_variant", True)
    min_inv = cfg["min_variant_inventory"]
    rule = f"min_variant_inventory={min_inv}; require_verified_variant={require_verified}"
    return {
        "cj_product_id": pid if pid is not None else "",
        "cj_sku_spu": sku,
        "name": p.get("nameEn"),
        "category_path": " > ".join(x for x in (cat["first"], cat["second"], cat["third"]) if x),
        "category_id": cat["category_id"],
        "image_url": p.get("bigImage"),
        "sell_price_usd_raw": p.get("sellPrice"),
        "now_price_raw": p.get("nowPrice"),
        "discount_price_raw": p.get("discountPrice"),
        "free_shipping_flag": p.get("addMarkStatus"),
        "variant_options_raw": p.get("variantKeyEn"),
        "supplier_name": p.get("supplierName"),
        "list_warehouse_inventory_num": p.get("warehouseInventoryNum"),
        "list_total_verified_inventory": p.get("totalVerifiedInventory"),
        "list_total_unverified_inventory": p.get("totalUnVerifiedInventory"),
        "list_verified_warehouse_flag": p.get("verifiedWarehouse"),
        "us_inventory_parse_ok": ok,
        "us_inventory_status": (eligible_status(cfg) if (ok and eligible)
                                else "unknown_not_interpretable" if not ok else "known_no_eligible_us_variant"),
        "us_inventory_problem": inv["problem"],
        # Totals are kept apart so unverified stock can never raise a figure that reads as verified. All of them
        # are EMPTY (unknown) when the inventory could not be interpreted; 0 means CJ said zero.
        "us_variants_eligible": len(eligible) if ok else None,
        "us_eligibility_rule": rule,
        "us_real_stock_reported_total": sum(r["cj_real"] for r in us) if ok else None,
        "us_real_stock_verified_total": (sum(r["cj_real"] for r in us if str(r["verified"]).strip() == "1")
                                         if ok else None),
        "us_real_stock_meeting_minimum_total": (sum(r["cj_real"] for r in us if r["cj_real"] >= min_inv)
                                                if ok else None),
        "us_real_stock_eligible_total": sum(r["cj_real"] for r in eligible_rows) if ok else None,
        "us_factory_stock_reported_total": sum(r["factory_virtual"] for r in us) if ok else None,
        "us_verified_flag_of_stock": verified_label,
        "specific_us_warehouse": "NOT_IN_LIST_DATA: run enrich (per-variant warehouse)",
        "delivery_cycle_raw": p.get("deliveryCycle"),
        "processing_time": "NOT_AVAILABLE_IN_API_DOCS",
        "five_day_assessment": FIVE_DAY_NOTE,
        "has_ce_certification": p.get("hasCECertification"),
        "customization": p.get("customization"),
        "listed_num": p.get("listedNum"),
        "sale_status": p.get("saleStatus"),
        "cj_link": (tmpl.replace("{id}", str(pid)).replace("{sku}", str(sku)) if (tmpl and pid is not None) else ""),
        "cj_lookup_hint": (f"Search SKU {sku} in CJ, or use product id {pid}" if pid is not None
                           else f"Search SKU {sku} in CJ (this product has no usable id)"),
        "needs_review": "; ".join(notes),
        "_drop_reason": drop_reason,
        "_drop_detail": drop_detail,
        "_inventory_knowledge": knowledge,
        "_countries_seen": ", ".join(inv["countries_seen"]),
        "_keep": bool(eligible) or (not ok and cfg["keep_unparsed_inventory"]),
        "_variant_rows": [dict(r, cj_product_id=pid if pid is not None else "") for r in us],
    }


def eligible_status(cfg):
    """Status text for a product/variant that meets the configured eligibility rule. It says 'verified' only when
    the rule really requires the verifiedWarehouse flag."""
    if cfg.get("require_verified_variant", True):
        return "us_real_verified_stock_country_level"
    return "us_real_stock_country_level_verification_not_required"


PRODUCT_COLUMNS = ["cj_product_id", "cj_sku_spu", "name", "category_path", "category_id", "image_url",
                   "sell_price_usd_raw", "now_price_raw", "discount_price_raw", "free_shipping_flag",
                   "variant_options_raw", "supplier_name", "us_variants_eligible", "us_eligibility_rule",
                   "us_real_stock_reported_total", "us_real_stock_verified_total",
                   "us_real_stock_meeting_minimum_total", "us_real_stock_eligible_total",
                   "us_factory_stock_reported_total", "us_verified_flag_of_stock",
                   "specific_us_warehouse", "us_inventory_parse_ok", "us_inventory_status",
                   "us_inventory_problem", "list_warehouse_inventory_num",
                   "list_total_verified_inventory", "list_total_unverified_inventory",
                   "list_verified_warehouse_flag", "delivery_cycle_raw", "processing_time",
                   "five_day_assessment", "has_ce_certification", "customization", "listed_num",
                   "sale_status", "cj_link", "cj_lookup_hint", "needs_review"]
VARIANT_COLUMNS = ["cj_product_id", "vid", "country", "total", "cj_real", "factory_virtual", "verified"]
# One row per product that did NOT make it to products.csv. `inventory_knowledge` says whether the drop rests on
# data CJ gave and the tool read ("known") or on data it could not read ("unknown": only possible when
# keep_unparsed_inventory is false). `products_raw_index` is the position in products_raw.json (0-based), the
# only identifier a product without an id has.
DROPPED_COLUMNS = ["cj_product_id", "products_raw_index", "cj_sku_spu", "name", "category_path", "category_id",
                   "drop_reason", "inventory_knowledge", "countries_seen", "detail"]


# ---------------------------------------------------------------------- run
NO_ID_NOTE = ("product has no usable id in CJ's answer: it was not merged with any other product, and it cannot "
              "be looked up with enrich; find it in products_raw.json by its position (products_raw_index)")


def usable_product_id(pid):
    """The id as received (never converted: leading zeros stay) when it can be a CJ product id: a non-empty text or
    a (non-boolean) integer that follows the pid policy (id_problem(strict=True): at most 40 characters, no
    whitespace anywhere, no control/invisible characters, ASCII without list/URL delimiters). Anything else is 'no
    usable id': the caller keeps the product, flags it and says why, it is never dropped silently and it is never
    handed to `enrich`. What is stored is what was validated, untrimmed and unconverted."""
    return pid if id_problem(pid, MAX_PID_LENGTH, strict=True) is None else None


UNQUANTIFIED_RISKS = [
    "Retries (up to max_retries per request) are not included: every attempt is counted by the local counter, "
    "but how many will happen is not quantified.",
    "Errors and rejected requests: CJ does not document whether they consume points; the local counter counts "
    "them, but this plan does not quantify them.",
    "Additional charges: anything CJ bills differently from its published table, or that other processes using "
    "the same account consume, is not quantified.",
    "The number of pages per category is unknown before asking; every category is assumed to use the maximum.",
]


def plan_worst_case(n_categories, cfg, max_retries=5):
    """Product List V2 points if EVERY selected category used max_pages_per_category pages with NO retries.
    That is a planning figure, NOT the absolute maximum: see UNQUANTIFIED_RISKS."""
    cost = POINT_COST["product/listV2"]
    pages_each = cfg["max_pages_per_category"]
    budget = cfg["max_points"]
    max_calls = n_categories * pages_each
    worst = max_calls * cost
    plan = {"categories": n_categories, "max_pages_per_category": pages_each, "points_per_page": cost,
            "max_page_requests": max_calls, "worst_case_points_no_retries": worst,
            "worst_case_is_absolute_maximum": False, "budget_points": budget,
            "exceeds_budget": worst > budget,
            "status": "NOT_SAFE_EXCEEDS_BUDGET" if worst > budget else "WORST_CASE_FITS_LOCAL_COUNTER",
            "unquantified_risks": list(UNQUANTIFIED_RISKS)}
    affordable = budget // cost
    if worst > budget:
        rounds, extra = divmod(affordable, n_categories)
        plan.update({"shortfall_points": worst - budget,
                     "if_budget_runs_out": {"affordable_page_requests": affordable,
                                            "pages_for_every_category": rounds,
                                            "categories_getting_one_more_page": extra,
                                            "categories_never_attempted": (n_categories - extra) if rounds == 0 else 0}})
    else:
        plan.update({"headroom_points_in_local_counter": budget - worst,
                     "headroom_attempts_in_local_counter": (budget - worst) // cost})
    return plan


def log_plan(plan, server_remaining=None):
    log.info("Plan, worst case WITHOUT retries: %d categories x up to %d pages x %d points = %d points. "
             "Local budget: %d.", plan["categories"], plan["max_pages_per_category"], plan["points_per_page"],
             plan["worst_case_points_no_retries"], plan["budget_points"])
    if plan["exceeds_budget"]:
        cov = plan["if_budget_runs_out"]
        log.warning("WARNING - PLAN NOT SAFE: the worst case (%d points) EXCEEDS the local budget (%d) by %d points.",
                    plan["worst_case_points_no_retries"], plan["budget_points"], plan["shortfall_points"])
        if cov["pages_for_every_category"] == 0:
            log.warning("  If the budget runs out, only %d of %d categories would get even a first page; %d would "
                        "not be attempted.", cov["categories_getting_one_more_page"], plan["categories"],
                        cov["categories_never_attempted"])
        else:
            log.warning("  If the budget runs out, every category would get %d page(s) and %d categories one more.",
                        cov["pages_for_every_category"], cov["categories_getting_one_more_page"])
        log.warning("  Raise max_points, lower max_pages_per_category, or narrow category_rules. Pages are requested "
                    "in rounds (page 1 of every category first), so a stop leaves coverage even, and categories "
                    "without any request are recorded as not attempted.")
    else:
        log.info("This worst case fits the LOCAL counter, with %d points of headroom in that counter (%d more "
                 "attempts). That is NOT the absolute maximum and NOT a guarantee about what CJ will charge.",
                 plan["headroom_points_in_local_counter"], plan["headroom_attempts_in_local_counter"])
    log.info("NOT QUANTIFIED in this plan: retries, errors and rejected requests, additional charges, and use of the "
             "same account by other processes. The local counter counts every attempt sent and never refunds, "
             "and stops the run at max_points.")
    if server_remaining is not None and plan["worst_case_points_no_retries"] > server_remaining:
        log.warning("WARNING: CJ reports only %s points remaining (pointsInfo), below the worst case.", server_remaining)


class UnexpectedResponse(InvalidResponse):
    """CJ answered HTTP 200 / code 200 but the body does not have the documented structure. (Its parent,
    InvalidResponse, is the client's error for a 2xx answer whose body is not even a JSON object.)"""


class TooManyIsolatedFailures(CJGlobalError):
    """Several categories failed on their own: probably not a one-category problem, so the run stops."""


def is_isolatable(exc):
    """ONLY these errors may stop a single category while the run continues: CJ refused this one request
    (CJRequestRejected) or answered with a body that is not what the documentation describes
    (InvalidResponse: not a JSON object; its subclass UnexpectedResponse: a JSON object with another structure). Everything else stops the whole run: authentication, budget, points, rate limits,
    network, persistent server errors, redirects, interruptions and any error of the program itself."""
    return isinstance(exc, (CJRequestRejected, InvalidResponse))


def new_category_state(cat):
    return {"cat": cat, "isolated": False, "products": [], "pages_requested": 0, "pages_fetched": 0, "total_pages": None,
            "total_pages_raw": None, "total_records_raw": None, "complete": False, "capped": False,
            "truncated_by_max_pages": False, "pagination": "in_progress", "pagination_reason": "",
            "empty_confirmed": False, "ids_seen": set(), "notes": [], "failure": None, "ingest_failure": None,
            "request_sent": False}


def _is_strict_int(v):
    return isinstance(v, int) and not isinstance(v, bool)


def _stable_ids(products):
    """Set of product ids, or None if ANY product lacks a stable id (a non-empty str or a non-bool int):
    without stable ids two pages cannot be compared."""
    ids = set()
    for p in products:
        if not isinstance(p, dict):
            return None
        pid = p.get("id")
        if isinstance(pid, bool) or not isinstance(pid, (str, int)) or pid == "":
            return None
        ids.add(pid)
    return ids


def parse_list_response(data):
    """Validate the documented structure of a Product List V2 answer. Returns the flat list of products on
    the page. Anything else raises UnexpectedResponse (the run stops: nothing is guessed)."""
    if not isinstance(data, dict):
        raise UnexpectedResponse(f"Product List V2: 'data' is not an object ({type(data).__name__}).")
    content = data.get("content")
    if not isinstance(content, list):
        raise UnexpectedResponse("Product List V2: 'content' is missing or is not a list.")
    products = []
    for i, entry in enumerate(content):
        if not isinstance(entry, dict):
            raise UnexpectedResponse(f"Product List V2: content[{i}] is not an object.")
        plist = entry.get("productList")
        if not isinstance(plist, list):
            raise UnexpectedResponse(f"Product List V2: content[{i}].productList is missing or is not a list.")
        products.extend(plist)
    return products


def _unverified(st, reason):
    st["pagination"] = "unverified"
    st["pagination_reason"] = reason


def fetch_page(client, st, cfg, page):
    """ONE Product List V2 request for one category. What arrives is stored in `st` immediately, so pages
    already downloaded survive a later failure. Pagination is decided ONLY from what CJ states:
      * totalPages must be a real integer >= 1 (no numeric strings, floats, booleans); otherwise the
        pagination is 'unverified' and no further page of that category is requested;
      * an empty page 1 is 'empty_confirmed' only if totalRecords or totalPages is exactly 0 and no counter is
        positive; an empty later page is 'unverified';
      * a page whose products are all already known (same stable ids) is 'unverified' (CJ ignored the page)."""
    cat = st["cat"]
    params = {"categoryId": cat["category_id"], "countryCode": cfg["country_code"],
              "verifiedWarehouse": cfg["verified_warehouse"], "page": page, "size": cfg["page_size"],
              "startWarehouseInventory": cfg.get("start_warehouse_inventory"),
              "orderBy": cfg.get("order_by")}
    data = client.get("product/listV2", params)
    st["request_sent"] = True
    st["pages_requested"] = page
    products = parse_list_response(data)            # raises UnexpectedResponse before anything is stored
    tp, tr = data.get("totalPages"), data.get("totalRecords")
    st["total_pages_raw"], st["total_records_raw"] = tp, tr
    if _is_strict_int(tr) and tr >= CJ_TOTAL_RECORDS_CAP:
        st["capped"] = True

    if not products:
        if page == 1:
            zero = any(_is_strict_int(v) and v == 0 for v in (tp, tr))
            positive = any(isinstance(v, (int, float)) and not isinstance(v, bool) and v > 0 for v in (tp, tr))
            if zero and not positive:
                st["pagination"], st["complete"], st["empty_confirmed"] = "empty_confirmed", True, True
                st["pagination_reason"] = "page 1 had no products and CJ reports 0 in totalRecords/totalPages"
            else:
                _unverified(st, f"page 1 had no products and the counters do not confirm an empty category "
                                f"(totalPages={tp!r}, totalRecords={tr!r})")
        else:
            _unverified(st, f"page {page} had no products before the end CJ declared (totalPages={tp!r}); "
                            "the pagination cannot be trusted")
        return

    ids = _stable_ids(products)
    if page > 1 and ids is not None and st["ids_seen"] is not None and ids <= st["ids_seen"]:
        _unverified(st, f"page {page} only repeated products already received (same stable ids): CJ seems to "
                        "ignore the page parameter; the page was not stored again")
        return
    st["ids_seen"] = None if (ids is None or st["ids_seen"] is None) else st["ids_seen"] | ids
    st["products"].extend(products)
    st["pages_fetched"] = page

    if not (_is_strict_int(tp) and tp >= 1):
        _unverified(st, f"totalPages is missing or not an integer >= 1 (received {tp!r}); not converted or "
                        "assumed, so it is not known whether more pages exist")
        return
    st["total_pages"] = tp
    if _is_strict_int(tr) and tr > 0 and -(-tr // cfg["page_size"]) != tp:
        st["notes"].append(f"totalRecords={tr} and page size {cfg['page_size']} imply "
                           f"{-(-tr // cfg['page_size'])} pages, but totalPages={tp}")
    if page >= tp:
        st["pagination"], st["complete"] = "confirmed_complete", True
        st["pagination_reason"] = f"page {page} of totalPages={tp}"
    elif page >= cfg["max_pages_per_category"]:
        st["pagination"], st["truncated_by_max_pages"] = "truncated_confirmed", True
        st["pagination_reason"] = f"stopped at max_pages_per_category; CJ states totalPages={tp}"


def fetch_round_robin(client, states, cfg, progress_cb=None):
    """Pages are requested in ROUNDS: page 1 of every category, then page 2 of every category that has
    more, and so on up to max_pages_per_category. If the budget (or the account's points) runs out, or an
    error stops the run, the categories already reached all have their earlier pages and the others are
    simply recorded as not attempted. No category can use the budget of the ones after it. A category whose
    pagination is not 'in_progress' (complete, truncated, unverified, invalid, failed) is not requested again.

    Error isolation: an error that belongs to ONE category (see is_isolatable) ends that category only; what it
    had already received is kept, the error is recorded, and the other categories continue. Any other error is
    re-raised and stops the run. If ISOLATED_FAILURE_LIMIT categories have ended that way, the run stops too."""
    for page in range(1, cfg["max_pages_per_category"] + 1):
        active = [st for st in states if st["pagination"] == "in_progress"]
        if not active:
            return
        for st in active:
            isolated = [x["cat"]["category_id"] for x in states if x["isolated"]]
            if len(isolated) >= ISOLATED_FAILURE_LIMIT:
                raise TooManyIsolatedFailures(
                    f"{len(isolated)} categories ended with errors isolated to each category ({', '.join(isolated)}; "
                    f"limit {ISOLATED_FAILURE_LIMIT}): probably not a one-category problem, so the whole run stops "
                    "instead of repeating it.")
            calls_before = client.calls
            try:
                fetch_page(client, st, cfg, page)
            except BaseException as exc:      # recorded on the category; isolated, or re-raised to stop the run
                st["failure"] = exc
                sent = client.calls > calls_before
                st["request_sent"] = st["request_sent"] or sent
                if sent:
                    st["pages_requested"] = page
                if not (isinstance(exc, Exception) and is_isolatable(exc)):
                    raise
                st["isolated"] = True
                st["pagination"] = "invalid_response" if isinstance(exc, InvalidResponse) else "failed"
                st["pagination_reason"] = f"{type(exc).__name__}: {exc}"
                log.error("Category %s ended with an error isolated to it (%s: %s). What it had received is "
                          "kept; the other categories continue.", st["cat"]["category_id"], type(exc).__name__, exc)
                continue
            if progress_cb:
                progress_cb(st, page)


def category_record(st, stop_reason):
    cat = st["cat"]
    failure = st["failure"] or st["ingest_failure"]
    attempted = st["request_sent"] or st["pages_fetched"] > 0
    own_failure = failure is not None and not isinstance(failure, (BudgetReached, PointsExhausted))
    pagination = st["pagination"]
    if own_failure and attempted:
        status = "invalid_response" if pagination == "invalid_response" else "failed"
    elif pagination == "empty_confirmed":
        status = "empty_confirmed"
    elif pagination == "confirmed_complete":
        status = "complete"
    elif pagination == "truncated_confirmed":
        status = "truncated_by_max_pages"
    elif pagination == "unverified":
        status = "pagination_unverified"
    elif st["pages_fetched"] > 0:
        status = "partial_run_stopped"
    else:
        status = "not_attempted"
    rec = {"id": cat["category_id"], "path": f"{cat['first']} > {cat['second']} > {cat['third']}",
           "status": status, "pagination": pagination, "pagination_reason": st["pagination_reason"],
           "products_returned": len(st["products"]), "pages_requested": st["pages_requested"],
           "pages_fetched": st["pages_fetched"], "total_pages": st["total_pages"],
           "total_pages_raw": st["total_pages_raw"], "total_records_raw": st["total_records_raw"],
           "complete": bool(st["complete"] and failure is None),
           "truncated_by_max_pages": st["truncated_by_max_pages"],
           "failure": f"{type(failure).__name__}: {failure}" if failure else "",
           "failure_scope": ("" if not failure else "category_only" if st["isolated"] else "run_wide")}
    if st["notes"]:
        rec["notes"] = list(st["notes"])
    if status in ("not_attempted", "partial_run_stopped"):
        rec["stopped_reason"] = stop_reason or "run ended before reaching this category"
    return rec


def report_points(client, meta, label):
    """End-of-run statement about what is ESTIMATED and what CJ reported; discrepancies go to the warnings."""
    pts = client.points_summary()
    if pts["budget_verification"] == "local_and_cj_reported":
        log.info("Points: local estimate %d; last pointsInfo from CJ: %s.", pts["local_estimate_total"],
                 pts["points_info_last"])
    else:
        log.info("Points: LOCAL ESTIMATE only (%d): CJ sent %s pointsInfo, so the server balance is unknown and "
                 "only the local max_points limit protected this run.", pts["local_estimate_total"],
                 "no usable" if pts["responses_with_invalid_points_info"] else "no")
    if pts["responses_with_invalid_points_info"]:
        meta["warnings"].append(f"{pts['responses_with_invalid_points_info']} response(s) carried an invalid "
                                "pointsInfo; ignored (see points.points_info_invalid_samples)")
    if pts["discrepancy_direction"] == "server_greater":
        msg = (f"CJ's meter moved more than this tool's local estimate (+{pts['difference_server_minus_local']} "
               "points between the first and last valid pointsInfo): the local counter under-counted OR another "
               "process used the same account; this tool cannot tell which.")
        meta["warnings"].append(msg)
        log.warning(msg)
    elif pts["discrepancy_direction"] == "local_greater":
        log.info("CJ's meter moved less than the local estimate (%d points): expected if CJ does not charge "
                 "rejected or lost attempts; not proof of anything.", -pts["difference_server_minus_local"])
    return pts


def cmd_run(client, cfg, out_dir, dry_run=False, config_record=None):
    rows, matched = cmd_categories(client, cfg, out_dir)
    if not matched:
        raise CJError("No categories matched your rules. Open categories_all.csv and adjust category_rules.")
    if len(matched) > cfg["max_categories"]:
        raise CJError(f"{len(matched)} categories matched (limit {cfg['max_categories']}). Narrow category_rules "
                      "or raise max_categories, so you do not spend your daily points by accident.")
    plan = plan_worst_case(len(matched), cfg, max_retries=client.max_retries)
    selected = [{"id": c["category_id"], "path": f"{c['first']} > {c['second']} > {c['third']}"} for c in matched]
    plan["server_remaining_reported"] = client.server_remaining
    log_plan(plan, client.server_remaining)
    if dry_run:
        write_json(os.path.join(out_dir, "dry_run_plan.json"),
                   {"tool_version": TOOL_VERSION, "config_effective": config_record, "plan": plan,
                    "categories_selected": selected, "points": client.points_summary(),
                    "note": "Nothing was requested from Product List V2. Pages are an upper bound: a category may "
                            "have fewer."})
        log.info("Dry run: no products requested. Plan saved to dry_run_plan.json.")
        return False
    meta = {"tool_version": TOOL_VERSION, "started": now_iso(), "config_effective": config_record, "plan": plan,
            "points_counter_notes": POINTS_COUNTER_NOTES, "categories_selected": selected,
            "categories_processed": [], "categories_not_attempted": [], "warnings": [], "incomplete": False,
            "incomplete_reason": "", "malformed_products": 0, "products_without_id": 0,
            "products_with_unusable_id": 0,
            "pagination_verified": True,
            "pagination_unverified_categories": [], "invalid_response_categories": [], "failed_categories": [],
            "exit_code_reasons": []}
    if plan["exceeds_budget"]:
        meta["warnings"].append(f"plan worst case {plan['worst_case_points_no_retries']} points exceeds the budget "
                                f"{plan['budget_points']}: coverage may be partial")
    seen, summaries, raw_all, entry_drops = {}, [], [], []
    states = [new_category_state(cat) for cat in matched]

    def ingest(cat, products):
        for p in products:
            raw_all.append(p)
            if not isinstance(p, dict):
                meta["malformed_products"] += 1
                entry_drops.append({"cj_product_id": "", "products_raw_index": len(raw_all) - 1, "cj_sku_spu": "",
                                    "name": "", "category_path": " > ".join(x for x in (cat["first"], cat["second"],
                                                                                         cat["third"]) if x),
                                    "category_id": cat["category_id"], "drop_reason": "entry_not_an_object",
                                    "inventory_knowledge": "unknown", "countries_seen": "",
                                    "detail": f"the listing entry is {type(p).__name__}, not an object: nothing "
                                              "could be read from it (see products_raw.json at this position)"})
                continue
            pid = usable_product_id(p.get("id"))
            path = " > ".join(x for x in (cat["first"], cat["second"], cat["third"]) if x)
            if pid is not None and pid in seen:
                seen[pid]["category_path"] += " | " + path
                continue
            summary = summarize_product(p, cat, cfg)
            summary["_raw_index"] = len(raw_all) - 1
            if pid is None:
                # No usable id: it can be neither de-duplicated nor looked up later, so it is NEVER merged with
                # another product (each one keeps its own row) and it is flagged.
                meta["products_without_id"] += 1
                received = "absent" if "id" not in p else json.dumps(p.get("id"), ensure_ascii=False)[:80]
                why_id = id_problem(p.get("id"), MAX_PID_LENGTH, strict=True)
                if "id" in p and p.get("id") is not None:
                    meta["products_with_unusable_id"] += 1
                note = f"{NO_ID_NOTE} (id as received: {received}; reason: {why_id})"
                summary["needs_review"] = "; ".join(x for x in (summary["needs_review"], note) if x)
                summary["_drop_detail"] = "; ".join(x for x in (summary["_drop_detail"], note) if x)
            else:
                seen[pid] = summary
            summaries.append(summary)

    def progress(st, page):
        log.info("%s: page %s of %s, %d products so far (local estimate %d points)", st["cat"]["third"], page,
                 st["total_pages"] if st["total_pages"] is not None else "?", len(st["products"]),
                 client.points_used)

    stop_exc = None
    try:
        fetch_round_robin(client, states, cfg, progress)
    except (Exception, KeyboardInterrupt) as exc:  # budget, points, network, API or unexpected error
        stop_exc = exc
        meta["incomplete"] = True
        meta["incomplete_reason"] = f"{type(exc).__name__}: {exc}"
        log.error("Stopped early, saving partial results: %s: %s", type(exc).__name__, exc)
    for st in states:                               # always, even for categories that failed midway
        try:
            ingest(st["cat"], st["products"])
        except Exception as exc:                    # unexpected product shape: record, keep going
            st["ingest_failure"] = exc
            meta["warnings"].append(f"category {st['cat']['category_id']}: could not summarise products "
                                    f"({type(exc).__name__}: {exc})")
        if st["capped"]:
            meta["warnings"].append(f"category {st['cat']['category_id']}: totalRecords hit CJ's 6000 cap")
        if st["truncated_by_max_pages"]:
            meta["warnings"].append(f"category {st['cat']['category_id']}: stopped at max_pages_per_category "
                                    f"({cfg['max_pages_per_category']}); more pages exist")
        for note in st["notes"]:
            meta["warnings"].append(f"category {st['cat']['category_id']}: {note}")
    stop_reason = meta["incomplete_reason"]
    records = [category_record(st, stop_reason) for st in states]
    meta["categories_processed"] = [r for r in records if r["status"] != "not_attempted"]
    meta["categories_not_attempted"] = [r for r in records if r["status"] == "not_attempted"]
    meta["category_summary"] = dict(Counter(r["status"] for r in records), selected=len(records))
    meta["pagination_unverified_categories"] = [{"id": r["id"], "path": r["path"], "reason": r["pagination_reason"]}
                                                for r in records if r["status"] == "pagination_unverified"]
    meta["invalid_response_categories"] = [{"id": r["id"], "path": r["path"], "reason": r["failure"]}
                                           for r in records if r["status"] == "invalid_response"]
    meta["failed_categories"] = [{"id": r["id"], "path": r["path"], "reason": r["failure"],
                                  "failure_scope": r["failure_scope"]} for r in records if r["status"] == "failed"]
    meta["pagination_verified"] = not (meta["pagination_unverified_categories"] or meta["invalid_response_categories"])
    for r in records:
        if r["failure_scope"] == "category_only":
            meta["warnings"].append(f"category {r['id']}: ended with an error isolated to it ({r['failure']}); "
                                    "its earlier pages were kept and the other categories continued")
    reasons = [name for name, present in (("incomplete", meta["incomplete"]),
                                          ("pagination_unverified", meta["pagination_unverified_categories"]),
                                          ("invalid_response", meta["invalid_response_categories"]),
                                          ("failed_category", meta["failed_categories"])) if present]
    meta["exit_code_reasons"] = reasons
    for r in meta["pagination_unverified_categories"]:
        meta["warnings"].append(f"category {r['id']}: PAGINATION UNVERIFIED - {r['reason']}")
    if not meta["pagination_verified"]:
        log.warning("PAGINATION NOT VERIFIED for %d categories and %d invalid responses: the results may be "
                    "incomplete (exit code 3). See run_meta.json.", len(meta["pagination_unverified_categories"]),
                    len(meta["invalid_response_categories"]))
    if meta["categories_not_attempted"]:
        log.warning("%d of %d categories were NOT attempted (see categories_not_attempted in run_meta.json).",
                    len(meta["categories_not_attempted"]), len(records))

    kept = [s for s in summaries if s["_keep"]]
    dropped = [s for s in summaries if not s["_keep"]]
    dropped_rows = [{"cj_product_id": s["cj_product_id"], "products_raw_index": s["_raw_index"],
                     "cj_sku_spu": s["cj_sku_spu"], "name": s["name"], "category_path": s["category_path"],
                     "category_id": s["category_id"], "drop_reason": s["_drop_reason"],
                     "inventory_knowledge": s["_inventory_knowledge"], "countries_seen": s["_countries_seen"],
                     "detail": s["_drop_detail"]} for s in dropped] + entry_drops
    dropped_rows.sort(key=lambda r: r["products_raw_index"])
    meta["xlsx_workbook"] = write_tables(
        out_dir, "run_tables.xlsx",
        [("products.csv", kept, PRODUCT_COLUMNS), ("dropped_products.csv", dropped_rows, DROPPED_COLUMNS),
         ("variants_us.csv", [v for s in kept for v in s["_variant_rows"]], VARIANT_COLUMNS)])
    if "error" in meta["xlsx_workbook"]:
        meta["warnings"].append("run_tables.xlsx could not be written (" + meta["xlsx_workbook"]["error"] +
                                "); the CSV files are complete")
    write_json(os.path.join(out_dir, "products_raw.json"), raw_all)
    points = report_points(client, meta, "run")
    meta.update({"finished": now_iso(), "products_seen": len(summaries), "products_kept": len(kept),
                 "dropped_by_reason": dict(Counter([s["_drop_reason"] for s in dropped] +
                                                           [d["drop_reason"] for d in entry_drops])),
                 "dropped_products_file": "dropped_products.csv",
                 "products_inventory_unknown": sum(1 for s in summaries if not s["us_inventory_parse_ok"]),
                 "points_used_local_estimate": client.points_used, "api_calls": client.calls,
                 "points": points, "five_day_note": FIVE_DAY_NOTE})
    if meta["products_without_id"]:
        meta["warnings"].append(f"{meta['products_without_id']} product(s) without a usable id: kept as separate "
                                "rows, never merged (see needs_review / dropped_products.csv)")
    write_json(os.path.join(out_dir, "run_meta.json"), meta)
    needs_attention = bool(meta["exit_code_reasons"])
    log.info("Done%s: %d seen, %d kept. Output: %s",
             " (INCOMPLETE)" if meta["incomplete"] else " (WITH CATEGORY ERRORS / UNVERIFIED PAGINATION)" if needs_attention else "",
             len(summaries), len(kept), out_dir)
    return needs_attention


# ------------------------------------------------------------------- enrich
class InputError(ConfigError):
    """A problem in the identifiers (or ZIPs) the user typed or put in a file. Found BEFORE anything is
    requested from CJ."""


# Characters that come from pasted CSV rows, URLs, lists or code, not from an identifier. This is NOT a format
# check: the only real identifiers seen so far are category ids (see ID_FORMAT_NOTE), and none for pid / vid.
ID_FORMAT_NOTE = ("Evidencia de formatos: solo hay valores REALES de category_id (578 categorias en los registros del "
                  "propietario: GUID de 36 caracteres con guiones, o numerico de 19 digitos; 159 de las 578 eran "
                  "numericas). De cj_product_id (pid) y vid NO se ha visto ningun valor real: la documentacion de CJ "
                  "solo da un largo maximo (pid 40, vid 200). Por eso la herramienta NO valida ningun formato de ID: "
                  "solo rechaza lo que no puede ser un identificador (vacio, espacios, caracteres de control o "
                  "invisibles, caracteres que no son ASCII, delimitadores de texto/URL/lista y mas del largo "
                  "maximo documentado: 40 caracteres para un pid, 200 para un vid). La forma de cada ID solo se informa "
                  "en enrich_meta.json (id_shapes), sin rechazarla.")

_GUID36 = re.compile(r"^[0-9A-Fa-f]{8}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{12}$")


def id_shape(item):
    """Informational only: 'guid36' / 'digits' / 'other'. Never used to accept or reject an id."""
    if _GUID36.match(item):
        return "guid36"
    if item.isascii() and item.isdigit():
        return "digits"
    return "other"


def _check_token(item, where, problems, what="identificador", strict=False, max_len=MAX_ID_LENGTH):
    """Empty, with control/invisible characters, with inner whitespace or longer than max_len -> problem text.
    With strict=True (product ids) also characters that are not ASCII or that are text/URL/list delimiters.
    For product ids the VERDICT is id_problem(strict=True), the same function the catalog uses to decide whether a
    pid is usable, so there is one policy; the code below only words the reason in Spanish."""
    reason = id_problem(item, max_len, strict=True) if strict else None
    if strict and reason is None:
        return True
    if not item:
        problems.append(f"{where}: entrada vacia")
        return False
    for ch in item:
        if unicodedata.category(ch).startswith("C"):
            problems.append(f"{where}: el {what} {item!r} contiene un caracter de control o invisible "
                            f"(U+{ord(ch):04X})")
            return False
        if ch.isspace():
            problems.append(f"{where}: el {what} {item!r} contiene espacios")
            return False
    if len(item) > max_len:
        problems.append(f"{where}: el {what} es demasiado largo ({len(item)} caracteres; maximo {max_len})")
        return False
    if strict:
        bad = sorted({c for c in item if c in ID_FORBIDDEN_CHARS or not c.isascii()})
        if bad:
            problems.append(f"{where}: el {what} {item!r} contiene caracteres que no pertenecen a un identificador "
                            f"({' '.join(repr(c) for c in bad[:6])}): delimitadores de texto, URL o lista, o "
                            "caracteres que no son ASCII")
            return False
    if strict:                                    # defensive: the two wordings must never disagree
        problems.append(f"{where}: el {what} {item!r} no es valido: {reason}")
        return False
    return True


def _trim_input(text):
    """The ONLY normalisation of typed ids: ASCII space, tab, CR and LF at the two ends are removed. Any other edge
    character (NBSP, other Unicode spaces, control characters) is kept and therefore rejected by the check."""
    return text.strip(INPUT_TRIM_CHARS)


def read_ids(ids_arg, ids_file):
    """Product ids for `enrich`. `--ids` is comma separated; an EMPTY element ("a,,b", "a,b,") is an error.
    `--ids-file` is read as UTF-8 (a BOM, as Windows Notepad writes it, is accepted), one id per line; blank
    lines and lines starting with # are skipped. Every id is trimmed of ASCII space/tab/CR/LF at its ends (and nothing else) and
    validated under the pid policy (not empty, no control or invisible characters, no whitespace inside, ASCII
    without delimiters, at most 40 characters) BEFORE any request is made. Nothing is
    converted or guessed. Returns the ids without duplicates, in order."""
    problems, ids = [], []
    if ids_arg is not None:
        for n, part in enumerate(ids_arg.split(","), 1):
            item = _trim_input(part)
            if _check_token(item, f"--ids (elemento {n})", problems, what="pid", strict=True,
                            max_len=MAX_PID_LENGTH):
                ids.append(item)
    if ids_file:
        try:
            with open(ids_file, encoding="utf-8-sig", newline="") as fh:     # newline="": no CR -> LF translation
                # only LF and CRLF end a line: str.splitlines() would also split on U+2028, U+0085, a lone CR, ... and
                # turn one entry into two; anything else stays inside the entry and is rejected by the check
                lines = fh.read().replace("\r\n", "\n").split("\n")
        except UnicodeDecodeError:
            raise InputError(f"'{ids_file}' no esta guardado como UTF-8. Guardalo como UTF-8 (Bloc de notas: "
                             "Guardar como > Codificacion UTF-8; PowerShell 5 con '>' escribe UTF-16).")
        except OSError as exc:
            raise InputError(f"no se pudo leer el archivo de IDs '{ids_file}': {exc.strerror or exc}")
        for n, line in enumerate(lines, 1):
            item = _trim_input(line)
            if not item or item.startswith("#"):
                continue
            if _check_token(item, f"{ids_file} (linea {n})", problems, what="pid", strict=True,
                            max_len=MAX_PID_LENGTH):
                ids.append(item)
    if problems:
        raise InputError("\n  - " + "\n  - ".join(problems))
    if not ids:
        raise InputError("indica --ids o --ids-file con al menos un identificador de producto")
    return list(dict.fromkeys(ids))


def read_zips(zips_arg):
    """ZIPs for freight: comma separated; empty elements are ignored (optional), control characters are not."""
    problems, zips = [], []
    for n, part in enumerate((zips_arg or "").split(","), 1):
        item = part.strip()
        if item and _check_token(item, f"--zips (elemento {n})", problems, what="codigo postal"):
            zips.append(item)
    if problems:
        raise InputError("\n  - " + "\n  - ".join(problems))
    return zips


WAREHOUSE_COLUMNS = ["cj_product_id", "vid", "area", "area_id", "country", "total", "cj_real", "factory_virtual", "stock_ids", "stock_details_raw"]
VARIANT_CHECK_COLUMNS = ["cj_product_id", "vid", "variant_query_attempted", "warehouse_parse_ok",
                         "us_area_reported_with_real_stock", "us_area_status", "us_area_labels",
                         "warehouse_identity_demonstrated", "us_rows_without_usable_area_label", "warehouse_rows",
                         "freight_status", "freight_origin_identified", "request_error", "needs_review"]
PRODUCT_ENRICH_COLUMNS = ["cj_product_id", "inventory_parse_ok", "us_inventory_status", "us_inventory_problem",
                          "us_variant_rows", "eligible_variants", "variants_queried",
                          "variants_us_area_reported", "variants_us_country_reported_warehouse_not_identified",
                          "variants_not_queried", "freight_requests", "freight_quotes",
                          "freight_responses_without_quote", "request_error", "needs_review"]
FREIGHT_COLUMNS = ["cj_product_id", "vid", "zip", "quote_status", "quote_problem", "request_start_country",
                   "request_end_country", "request_body_json", "logisticName", "logisticAging_raw",
                   "logisticPrice_usd", "totalPostageFee", "origin_warehouse_identified",
                   "usable_for_approval_or_final_margin", "origin_note", "five_day_assessment"]

# Possible values of enrich_variant_checks.csv `us_area_status`. NONE of them says "warehouse confirmed": CJ's docs
# name areaId / areaEn / stockId in the per-warehouse rows of queryByVid, but they show no real value and do not say
# that any of them identifies a physical warehouse, and they give no equivalence between areaId, stockId and the
# storage identifiers of the freight endpoint. This tool therefore only reports that CJ's answer carries a usable AREA LABEL on a US row with real stock.
WH_AREA_REPORTED = "us_area_reported_with_real_stock"
WH_US_COUNTRY_NO_WAREHOUSE = "us_country_reported_warehouse_not_identified"
WH_NOT_CONFIRMED = "not_confirmed"
WH_ANSWER_UNREADABLE = "answer_unreadable"
WH_US_FIELDS_UNREADABLE = "us_row_stock_unreadable"
WH_COUNTRY_FORMAT = "country_format_unexpected"
WH_REQUEST_FAILED = "request_failed"

WH_IDENTITY_NOTE = ("Warehouse identity is NOT demonstrated: countryCode is a country; areaId / areaEn are labels of "
                    "the per-warehouse rows of queryByVid, but CJ's docs show no real value and do not say they "
                    "identify a physical warehouse; stockId (sub-warehouse) and storageId (undocumented in "
                    "freightCalculate) are different fields and NO equivalence between areaId, stockId and "
                    "storageId is assumed anywhere in this tool. 'us_area_reported_with_real_stock' only means: a "
                    "US row with real stock and a usable area label (not empty, not a placeholder such as 'null', "
                    "'N/A', '-', 0, not the country itself).")

FREIGHT_ORIGIN_NOTE = ("CJ's answer does not identify the warehouse this quote was calculated from. The request only "
                       "sends the country of origin; CJ's docs do not say which warehouse CJ uses in that case, and "
                       "storageIdList is undocumented. Do NOT use this quote to approve a product or to compute a "
                       "final margin until CJ confirms the origin in writing.")


def parse_warehouse_rows(resp):
    """queryByVid should return a non-empty list of per-warehouse dicts that include countryCode."""
    if not isinstance(resp, list) or not resp:
        return False, []
    if not all(isinstance(w, dict) and "countryCode" in w for w in resp):
        return False, []
    return True, resp


# Text that says "there is no value" (case-insensitive) and whole numbers <= 0: never an area label. These rules only
# WITHHOLD a label (the status stays 'country reported'); they cannot create one. If CJ really used such a value as
# a label, the tool would report "not identified", never the opposite.
AREA_NO_VALUE_TEXT = frozenset({"null", "none", "nil", "n/a", "na", "nan", "undefined", "unknown", "-", "--", "?", "??"})
# Well-known names of the country itself, for the configured country only (nothing is invented for other countries:
# there the country code and the row's own country fields are used).
COUNTRY_NAME_ALIASES = {"US": frozenset({"us", "usa", "u.s.", "u.s.a.", "united states", "united states of america"})}


def _area_text_problem(text, country_names):
    t = text.strip()
    if not t:
        return "is empty"
    if any(unicodedata.category(ch).startswith("C") for ch in t):
        return "contains control or invisible characters"
    low = t.casefold()
    if low in AREA_NO_VALUE_TEXT or (re.match(r"^[+-]?[0-9]+$", t) and int(t) <= 0):
        return f"is a no-value placeholder ({t!r})"
    if low in country_names:
        return f"is the country itself ({t!r}), not an area"
    return ""


def area_label(w, country):
    """(label, problems) for one queryByVid row. `label` is 'areaEn:<text>' or 'areaId:<value>' (the field it came
    from is part of it, so the two are never mixed up) or '' when the row has no usable area label. areaEn is tried
    first, then areaId. NOTHING here says the label identifies a physical warehouse (see WH_IDENTITY_NOTE)."""
    names = {country.casefold()} | set(COUNTRY_NAME_ALIASES.get(country, ()))
    for key in ("countryCode", "countryNameEn", "countryName"):
        v = w.get(key)
        if isinstance(v, str) and v.strip():
            names.add(v.strip().casefold())
    problems = []
    name = w.get("areaEn")
    if name is not None:
        if not isinstance(name, str):
            problems.append(f"areaEn is {type(name).__name__}, not text")
        else:
            why = _area_text_problem(name, names)
            if not why:
                return f"areaEn:{name.strip()}", problems
            problems.append(f"areaEn {why}")
    aid = w.get("areaId")
    if aid is not None:
        if isinstance(aid, bool) or not isinstance(aid, (int, str)):
            problems.append(f"areaId is {type(aid).__name__}, not an integer or text")
        else:
            why = _area_text_problem(str(aid), names)
            if not why:
                return f"areaId:{str(aid).strip()}", problems
            problems.append(f"areaId {why}")
    return "", problems


MAX_FREIGHT_PRICE = 10 ** 6   # USD; sanity bound of this tool for a shipping price, NOT a CJ rule


def _price_text(v):
    """repr() of a value for a message, without ever raising (repr of an integer of thousands of digits can)."""
    if isinstance(v, int) and not isinstance(v, bool) and v.bit_length() > 64:
        return f"an integer of {v.bit_length()} bits"
    return repr(v)


def _valid_price(v):
    """A usable shipping price: a (non-boolean) int or float from 0 to MAX_FREIGHT_PRICE. It only COMPARES, so no
    value can raise: math.isfinite(10**400) raised OverflowError (Python converts the int to float), NaN fails every
    comparison and +/-inf is outside the range. Nothing is coerced: a price written as text is not a price, and an
    invalid price is never turned into 0."""
    return isinstance(v, (int, float)) and not isinstance(v, bool) and 0 <= v <= MAX_FREIGHT_PRICE


def _freight_option_problem(o, i):
    if not isinstance(o, dict):
        return f"option {i} is {type(o).__name__}, not an object"
    name = o.get("logisticName")
    if not (isinstance(name, str) and name.strip()):
        return f"option {i}: logisticName is missing, empty or not text ({name!r})"
    present = [k for k in ("logisticPrice", "totalPostageFee") if o.get(k) is not None]
    if not present:
        return f"option {i}: neither logisticPrice nor totalPostageFee is present"
    for k in present:
        if not _valid_price(o[k]):
            return f"option {i}: {k} is not a finite, non-negative number up to {MAX_FREIGHT_PRICE} ({_price_text(o[k])})"
    return ""


def classify_freight_response(data):
    """(status, options, problem). `quoted`: a non-empty list in which EVERY option is an object with a carrier
    name (non-empty text) and a price that is a finite, non-negative NUMBER up to MAX_FREIGHT_PRICE (logisticPrice and/or totalPostageFee;
    a price written as text, empty, negative, infinite, NaN or absurdly large is not a price). `empty_answer`: nothing came back
    (null, [], {} or ''). `unexpected_shape`: anything else, with the first problem found. Only `quoted` yields
    quote rows. A price of exactly 0 is a valid number (CJ also lists free shipping)."""
    if data is None or data == [] or data == {} or data == "":
        return "empty_answer", [], "CJ returned no shipping options"
    if not isinstance(data, list):
        return "unexpected_shape", [], f"data is {type(data).__name__}, expected a list of shipping options"
    for i, o in enumerate(data):
        problem = _freight_option_problem(o, i)
        if problem:
            return "unexpected_shape", [], problem
    return "quoted", data, ""


def cmd_enrich(client, cfg, out_dir, ids, zips, max_variants=3, config_record=None):
    """Per product: variant inventory (getInventoryByPid), the AREA rows of the eligible variants (queryByVid) and
    freight options per variant and ZIP. By default only the FIRST 3 eligible variants of each product (in the
    order CJ lists them) are queried; `--max-variants N` changes that number. The eligible variants that were not
    queried are counted in `variants_not_queried` and noted in `needs_review`: nothing is queried "for all" unless
    N is at least the number of eligible variants. A variant counts as 'US area reported with real stock' ONLY if
    queryByVid returned a well-formed answer with a US row that has real (non-virtual) stock AND a usable area
    label (areaEn or areaId, see area_label); that is NOT an identified physical warehouse (WH_IDENTITY_NOTE). A US
    row without a usable label is reported as 'US country reported, warehouse not identified'; an empty, malformed
    or non-US answer is flagged. Freight is requested only for variants with a US area reported, and its answer is
    classified (quoted / empty_answer / unexpected_shape): CJ's answer never identifies the origin warehouse of a
    quote. An answer that could not be interpreted is listed in `uninterpretable_answers` and the run ends with
    exit code 3 even if nothing stopped it. Returns True if the run needs attention (incomplete or such answers)."""
    country = cfg["country_code"]
    prod_rows, check_rows, wh_rows, var_rows, freight_rows, raw = [], [], [], [], [], {}
    meta = {"started": now_iso(), "requested_ids": ids, "incomplete": False, "incomplete_reason": "",
            "not_processed": [], "zips": zips, "max_variants": max_variants, "tool_version": TOOL_VERSION,
            "config_effective": config_record, "points_counter_notes": POINTS_COUNTER_NOTES,
            "max_variants_note": "Only the first max_variants eligible variants of each product (in the order CJ "
                                 "listed them) are queried; the default is 3. The rest are counted in "
                                 "variants_not_queried.",
            "freight_origin_note": FREIGHT_ORIGIN_NOTE, "warehouse_identity_note": WH_IDENTITY_NOTE,
            "id_format_note": ID_FORMAT_NOTE, "id_shapes": dict(Counter(id_shape(i) for i in ids)),
            "uninterpretable_answers": [], "exit_code_reasons": [], "warnings": []}
    if max_variants is None:
        max_variants = 3
    if max_variants < 1:
        raise CJError("--max-variants must be at least 1")
    zip_count = max(1, len(zips))
    estimated_points = len(ids) * (10 + max_variants * 10 + max_variants * zip_count * 10)
    remaining_points = client.max_points - client.points_used
    meta["max_variants"] = max_variants
    meta["estimated_points_worst_case"] = estimated_points
    meta["points_budget_remaining_before_enrich"] = remaining_points
    if estimated_points > remaining_points:
        raise CJError(f"Enrich worst-case estimate is {estimated_points} points, but only {remaining_points} local budget points remain.")
    log.info("Enrich worst-case estimate: %d points for %d products, up to %d variants and %d ZIP(s).", estimated_points, len(ids), max_variants, zip_count)

    def freight_row(pid, vid, zip_code, body, status, problem="", option=None):
        option = option or {}
        return {"cj_product_id": pid, "vid": vid, "zip": zip_code or "", "quote_status": status,
                "quote_problem": problem,
                "request_start_country": body.get("startCountryCode"),
                "request_end_country": body.get("endCountryCode"),
                "request_body_json": json.dumps(body, ensure_ascii=False, sort_keys=True),
                "logisticName": option.get("logisticName"), "logisticAging_raw": option.get("logisticAging"),
                "logisticPrice_usd": option.get("logisticPrice"), "totalPostageFee": option.get("totalPostageFee"),
                "origin_warehouse_identified": False, "usable_for_approval_or_final_margin": False,
                "origin_note": FREIGHT_ORIGIN_NOTE, "five_day_assessment": FIVE_DAY_NOTE}

    def uninterpretable(endpoint, ident, reason):
        meta["uninterpretable_answers"].append({"endpoint": endpoint, "id": ident, "reason": reason})

    for index, pid in enumerate(ids):
        # Counters about the INVENTORY are None (empty in the CSV = unknown) until the inventory is interpreted.
        row = {"cj_product_id": pid, "inventory_parse_ok": "", "us_inventory_status": "", "us_inventory_problem": "",
               "us_variant_rows": None, "eligible_variants": None, "variants_queried": 0,
               "variants_us_area_reported": 0, "variants_us_country_reported_warehouse_not_identified": 0,
               "variants_not_queried": None, "freight_requests": 0, "freight_quotes": 0,
               "freight_responses_without_quote": 0, "request_error": "", "needs_review": ""}
        notes = []
        try:
            stock = client.get("product/stock/getInventoryByPid", {"pid": pid})
            raw[pid] = {"stock": stock, "warehouses_by_variant": [], "freight": []}      # exactly as CJ sent it
            if isinstance(stock, dict):
                inv = analyze_variant_inventories(stock.get("variantInventories"), country)
            else:
                inv = {"ok": False, "rows": [], "problem": "inventory_structure_unreadable", "countries_seen": [],
                       "detail": f"getInventoryByPid: `data` is {type(stock).__name__}, not an object"}
            ok, rows = inv["ok"], inv["rows"]
            row["inventory_parse_ok"] = ok
            row["us_inventory_problem"] = inv["problem"]
            us = [dict(r, cj_product_id=pid) for r in rows if r["country"] == country]
            var_rows.extend(us)
            if not ok:
                row["us_inventory_status"] = "unknown_not_interpretable"
                notes.append("variantInventories could not be parsed: NO conclusion about inventory can be "
                             f"drawn ({inv['problem']}: {inv['detail']}); read enrich_raw.json")
                uninterpretable("product/stock/getInventoryByPid", pid, f"{inv['problem']}: {inv['detail']}")
            else:
                row["us_variant_rows"] = len(us)
            eligible, seen_vids = [], set()
            for r in us:
                if is_eligible_variant_row(r, cfg) and str(r["vid"]) not in seen_vids:
                    seen_vids.add(str(r["vid"]))
                    eligible.append(r)
            if ok:
                row["eligible_variants"] = len(eligible)
                row["us_inventory_status"] = (eligible_status(cfg) if eligible else "known_no_eligible_us_variant")
            if ok and not eligible:
                notes.append("no variant with real, verified US stock" if cfg.get("require_verified_variant", True)
                             else "no variant with real US stock")
            to_check = eligible if not max_variants else eligible[:max_variants]
            if ok:
                row["variants_not_queried"] = len(eligible) - len(to_check)
                if row["variants_not_queried"]:
                    notes.append(f"{row['variants_not_queried']} eligible variants not queried (--max-variants {max_variants})")
            for r in to_check:
                check = {"cj_product_id": pid, "vid": r["vid"], "variant_query_attempted": True,
                         "warehouse_parse_ok": False, "us_area_reported_with_real_stock": False,
                         "us_area_status": WH_ANSWER_UNREADABLE, "us_area_labels": "",
                         "warehouse_identity_demonstrated": False, "us_rows_without_usable_area_label": 0,
                         "warehouse_rows": 0, "freight_status": "", "freight_origin_identified": "",
                         "request_error": "", "needs_review": ""}
                check_rows.append(check)           # appended first: kept even if the next call fails
                try:
                    resp = client.get("product/stock/queryByVid", {"vid": r["vid"]})
                except BaseException as exc:       # the request failed: say so in THIS file, then stop as before
                    check["us_area_status"] = WH_REQUEST_FAILED
                    check["request_error"] = f"{type(exc).__name__}: {exc}"
                    check["needs_review"] = ("queryByVid request failed, no usable answer was received: US area "
                                             "NOT reported (this is not 'answer in an unexpected format')")
                    raise
                row["variants_queried"] += 1
                raw[pid]["warehouses_by_variant"].append({"vid": r["vid"], "response": resp})
                parse_ok, whs = parse_warehouse_rows(resp)
                check["warehouse_parse_ok"] = parse_ok
                check["warehouse_rows"] = len(whs)
                us_labels, unidentified, unreadable, bad_country, label_problems = [], 0, 0, 0, []
                for w in whs:
                    stock_details = w.get("stock")
                    if isinstance(stock_details, list):
                        stock_ids = " | ".join(str(item.get("stockId")) for item in stock_details
                                               if isinstance(item, dict) and item.get("stockId") is not None)
                        stock_details_raw = json.dumps(stock_details, ensure_ascii=False, sort_keys=True)
                    else:
                        stock_ids = ""
                        stock_details_raw = ""
                    wh_rows.append({"cj_product_id": pid, "vid": r["vid"], "area": w.get("areaEn"),
                                    "area_id": w.get("areaId"), "country": w.get("countryCode"),
                                    "total": w.get("totalInventoryNum"), "cj_real": w.get("cjInventoryNum"),
                                    "factory_virtual": w.get("factoryInventoryNum"),
                                    "stock_ids": stock_ids, "stock_details_raw": stock_details_raw})
                    cc = w.get("countryCode")
                    if cc == country:
                        cj_real = parse_count(w.get("cjInventoryNum"))
                        if cj_real is None:
                            unreadable += 1
                        elif cj_real >= cfg["min_variant_inventory"]:
                            label, problems = area_label(w, country)
                            if label:
                                us_labels.append(label)
                            else:
                                unidentified += 1
                                label_problems.extend(problems)
                    elif not (isinstance(cc, str) and COUNTRY_CODE_RE.fullmatch(cc)):
                        bad_country += 1
                check["us_area_labels"] = " | ".join(us_labels)
                check["us_rows_without_usable_area_label"] = unidentified
                check["us_area_reported_with_real_stock"] = bool(parse_ok and us_labels)
                if not parse_ok:
                    status = WH_ANSWER_UNREADABLE
                    check["needs_review"] = "queryByVid answer empty or not in the expected format: US area NOT reported"
                    uninterpretable("product/stock/queryByVid", r["vid"],
                                    "not a non-empty list of objects that carry countryCode")
                elif us_labels:
                    status = WH_AREA_REPORTED
                elif unidentified:
                    status = WH_US_COUNTRY_NO_WAREHOUSE
                    check["needs_review"] = (f"{country} country reported with real stock, but no usable area label "
                                             f"({'; '.join(label_problems[:3]) or 'areaEn / areaId absent'}): "
                                             "warehouse NOT identified")
                elif unreadable:
                    status = WH_US_FIELDS_UNREADABLE
                    check["needs_review"] = (f"{country} row(s) whose cjInventoryNum cannot be read (unknown, not zero): "
                                             "US area NOT reported")
                elif bad_country:
                    status = WH_COUNTRY_FORMAT
                    check["needs_review"] = ("countryCode values that are not two capital letters in the answer "
                                             "(not guessed): US area NOT reported")
                else:
                    status = WH_NOT_CONFIRMED
                    check["needs_review"] = f"no {country} row with real stock in the answer: US area NOT reported"
                check["us_area_status"] = status
                if check["us_area_reported_with_real_stock"]:
                    row["variants_us_area_reported"] += 1
                if status == WH_US_COUNTRY_NO_WAREHOUSE:
                    row["variants_us_country_reported_warehouse_not_identified"] += 1
                if check["us_area_reported_with_real_stock"]:
                    statuses = []
                    check["freight_origin_identified"] = False
                    for zip_code in (zips or [None]):
                        body = {"startCountryCode": country, "endCountryCode": country,
                                "products": [{"quantity": 1, "vid": r["vid"]}]}
                        if zip_code:
                            body["zip"] = zip_code
                        entry = {"vid": r["vid"], "zip": zip_code, "request": body, "response": None,
                                 "quote_status": "request_failed", "origin_warehouse_identified": False}
                        raw[pid]["freight"].append(entry)
                        row["freight_requests"] += 1
                        try:
                            data = client.post("logistic/freightCalculate", body)
                        except BaseException as exc:   # the request WAS sent: keep its record, then stop as before
                            entry["error"] = f"{type(exc).__name__}: {exc}"
                            freight_rows.append(freight_row(pid, r["vid"], zip_code, body, "request_failed",
                                                            entry["error"]))
                            check["freight_status"] = "request_failed"
                            check["request_error"] = entry["error"]
                            check["needs_review"] = (check["needs_review"] + "; " if check["needs_review"] else "") + \
                                "freightCalculate request failed: no quote (see enrich_freight.csv)"
                            raise
                        entry["response"] = data
                        q_status, options, q_problem = classify_freight_response(data)
                        entry["quote_status"] = q_status
                        entry["quote_problem"] = q_problem
                        statuses.append(q_status)
                        if q_status == "quoted":
                            for opt in options:
                                freight_rows.append(freight_row(pid, r["vid"], zip_code, body, q_status, "", opt))
                                row["freight_quotes"] += 1
                        else:
                            freight_rows.append(freight_row(pid, r["vid"], zip_code, body, q_status, q_problem))
                            row["freight_responses_without_quote"] += 1
                    check["freight_status"] = ("quoted" if all(s == "quoted" for s in statuses)
                                               else "no_valid_quote" if not any(s == "quoted" for s in statuses)
                                               else "partial")
                    note = "freight origin NOT identified: a quote does not come from the area listed here"
                    if check["freight_status"] != "quoted":
                        note = f"freight: {check['freight_status']} ({', '.join(sorted(set(statuses)))}); see enrich_freight.csv; " + note
                    check["needs_review"] = (check["needs_review"] + "; " if check["needs_review"] else "") + note
                else:
                    check["freight_status"] = "not_requested_us_area_not_reported"
                    check["needs_review"] = (check["needs_review"] + "; " if check["needs_review"] else "") + "freight not quoted: no US area reported"
            unconfirmed = row["variants_queried"] - row["variants_us_area_reported"]
            if unconfirmed:
                notes.append(f"{unconfirmed} queried variants: no US area reported with real stock (see enrich_variant_checks.csv)")
            if row["variants_us_country_reported_warehouse_not_identified"]:
                notes.append(f"{row['variants_us_country_reported_warehouse_not_identified']} variant(s): "
                             f"{country} country reported, warehouse not identified")
            if row["freight_responses_without_quote"]:
                notes.append(f"{row['freight_responses_without_quote']} freight response(s) without a valid quote "
                             "(empty_answer / unexpected_shape): see enrich_freight.csv")
            row["needs_review"] = "; ".join(notes)
            prod_rows.append(row)
            log.info("%s: %s eligible, %d queried, %d US area reported (points used %d)", pid,
                     "?" if row["eligible_variants"] is None else row["eligible_variants"],
                     row["variants_queried"], row["variants_us_area_reported"], client.points_used)
        except (Exception, KeyboardInterrupt) as exc:   # budget, points, network, API or UNEXPECTED error: keep everything
            meta["incomplete"] = True
            meta["incomplete_reason"] = f"{type(exc).__name__}: {exc}"
            row["request_error"] = f"{type(exc).__name__}: {exc}"
            notes.append("INCOMPLETE: stopped before finishing this product")
            if row["eligible_variants"] is not None:
                row["variants_not_queried"] = max(row["eligible_variants"] - row["variants_queried"], 0)
            row["needs_review"] = "; ".join(notes)
            prod_rows.append(row)
            meta["not_processed"] = ids[index + 1:]
            log.error("Stopped early, saving partial results: %s: %s", type(exc).__name__, exc)
            break
    if meta["incomplete"]:
        meta["exit_code_reasons"].append("incomplete")
    if meta["uninterpretable_answers"]:
        meta["exit_code_reasons"].append("uninterpretable_answers")
        meta["warnings"].append(f"{len(meta['uninterpretable_answers'])} answer(s) from CJ could not be interpreted "
                                "(see uninterpretable_answers): this run is NOT reported as a clean success (exit "
                                "code 3). Unknown is not zero: nothing was concluded from them.")
        log.warning("%d answer(s) from CJ could not be interpreted: exit code 3 (see enrich_meta.json).",
                    len(meta["uninterpretable_answers"]))
    meta["xlsx_workbook"] = write_tables(
        out_dir, "enrich_tables.xlsx",
        [("enrich_products.csv", prod_rows, PRODUCT_ENRICH_COLUMNS),
         ("enrich_variant_checks.csv", check_rows, VARIANT_CHECK_COLUMNS),
         ("enrich_variant_warehouses.csv", wh_rows, WAREHOUSE_COLUMNS),
         ("enrich_variants_us.csv", var_rows, VARIANT_COLUMNS), ("enrich_freight.csv", freight_rows, FREIGHT_COLUMNS)])
    if "error" in meta["xlsx_workbook"]:
        meta["warnings"].append("enrich_tables.xlsx could not be written (" + meta["xlsx_workbook"]["error"] +
                                "); the CSV files are complete")
    write_json(os.path.join(out_dir, "enrich_raw.json"), raw)
    points = report_points(client, meta, "enrich")
    meta.update({"finished": now_iso(), "points_used_local_estimate": client.points_used,
                 "api_calls": client.calls, "points": points, "five_day_note": FIVE_DAY_NOTE})
    write_json(os.path.join(out_dir, "enrich_meta.json"), meta)
    log.info("Enrichment saved to %s (points used %d).", out_dir, client.points_used)
    return bool(meta["exit_code_reasons"])

# ---------------------------------------------------------------------- CLI
def build_parser():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--config", help="JSON config (see config.example.json)")
    ap.add_argument("--out", default="output", help="base output folder (default: output)")
    ap.add_argument("--max-points", type=int, help="override max_points from config (it can only LOWER it: "
                    "the absolute maximum of the code is 3500)")
    sub = ap.add_subparsers(dest="command", required=True)
    sub.add_parser("categories", help="download category tree and show matches")
    r = sub.add_parser("run", help="extract products")
    r.add_argument("--dry-run", action="store_true", help="resolve categories and print the plan only")
    e = sub.add_parser("enrich", help="stock by warehouse/variant + freight for a shortlist")
    e.add_argument("--ids", help="comma-separated CJ PRODUCT ids (the cj_product_id column of products.csv; "
                                 "NOT category ids, NOT variant ids)")
    e.add_argument("--ids-file", help="text file (UTF-8, a BOM is fine), one CJ product id per line; blank lines "
                                      "and lines starting with # are skipped")
    e.add_argument("--zips", help="comma-separated US destination ZIPs to test (optional)")
    e.add_argument("--max-variants", type=int, default=3,
                   help="how many ELIGIBLE variants of each product are queried, in the order CJ lists them "
                        "(default: 3, NOT all). The eligible variants beyond that number are not queried and are "
                        "reported as variants_not_queried")
    return ap


def main(argv=None, _test_base_url=None):
    """_test_base_url exists for the automated tests only (loopback mock server). There is
    deliberately no command-line or config option to change the server."""
    global _redact
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.command == "enrich" and args.max_variants < 1:
        parser.error("--max-variants must be at least 1")
    try:                                   # config problems stop here: no output folder, no API contact
        cfg, sources = load_config(args.config)
        file_limits = {k: cfg[k] for k in REQUIRED_LIMIT_KEYS if k in cfg and sources.get(k) == "config_file"}
        validate_config(cfg, sources, args.command, cli_max_points=args.max_points)   # the override is checked FIRST
        if args.max_points is not None:
            cfg["max_points"] = args.max_points            # only reached when it does not exceed any limit
            sources["max_points"] = "cli"
        ids = zips = None
        if args.command == "enrich":              # validated BEFORE the output folder, the key or any request
            ids = read_ids(args.ids, args.ids_file)
            zips = read_zips(args.zips)
    except InputError as exc:
        print(f"ERROR EN LOS IDENTIFICADORES DE ENTRADA (no se hizo ninguna llamada a CJ): {exc}", file=sys.stderr)
        return 1
    except ConfigError as exc:
        print(f"ERROR DE CONFIGURACION (no se hizo ninguna llamada a CJ): {exc}", file=sys.stderr)
        return 1
    config_record = build_config_record(cfg, sources, args, file_limits)
    redactor = Redactor()
    _redact = redactor
    out_dir = make_out_dir(args.out, args.command)
    handlers = setup_logging(out_dir, redactor)
    try:                                   # run.log must be released whatever happens below (Windows: WinError 5)
        limits = config_record["effective_limits"]
        log.info("Effective limits: max_points=%s (source: %s; config file: %s; absolute ceiling %s), "
                 "max_pages_per_category=%s (source: %s; absolute ceiling %s).",
                 limits["max_points"]["value"], limits["max_points"]["source"], limits["max_points"]["config_file_value"],
                 limits["max_points"]["absolute_ceiling"], limits["max_pages_per_category"]["value"],
                 limits["max_pages_per_category"]["source"], limits["max_pages_per_category"]["absolute_ceiling"])
        try:
            client = CJClient(get_api_key(), base_url=_test_base_url or OFFICIAL_BASE_URL,
                              min_interval=cfg["min_interval_seconds"], max_points=cfg.get("max_points", 0),
                              redactor=redactor, allow_test_server=bool(_test_base_url))
            client.authenticate()
            if args.command == "categories":
                cmd_categories(client, cfg, out_dir)
            elif args.command == "run":
                return 3 if cmd_run(client, cfg, out_dir, dry_run=args.dry_run, config_record=config_record) else 0
            else:
                return 3 if cmd_enrich(client, cfg, out_dir, ids, zips, args.max_variants,
                                       config_record=config_record) else 0
        except CJError as exc:
            log.error("%s", exc)
            return 1
        except Exception as exc:  # last resort: report without a traceback; the message is secret-scrubbed
            log.error("Unexpected error: %s: %s", type(exc).__name__, exc)
            return 1
        return 0
    finally:
        release_logging(handlers)

if __name__ == "__main__":
    sys.exit(main())


