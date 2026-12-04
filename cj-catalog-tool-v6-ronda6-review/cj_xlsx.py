"""Minimal XLSX (Office Open XML) writer using ONLY the Python standard library.

Why it exists: CSV files cannot protect long identifiers. Excel keeps 15 significant digits, so a 19-digit id such as
1234567890123456789 shown from a CSV is rounded to 1234567890123450000 and a leading-zero code such as 007 loses its
zeros the moment the file is saved. In this writer every id / SKU / ZIP column, and every text value, is written as
a TEXT cell (t="inlineStr") whose style has the Text number format (@) and quotePrefix, so Excel does not turn it
into a number, a date or a formula. Nothing is prefixed with an apostrophe in the data and no CSV is touched.

Cell types written (and nothing else): inlineStr (text) and plain numbers (no `t`). A value becomes a number ONLY
if it is a Python int/float (never a str), it is finite, its column is not an id-like column and its magnitude is
below 10**15 (Excel's precision; this applies to integers AND floats). Everything else is text, exactly as received.

What this module does NOT claim: the files were checked structurally by the test-suite (well-formed XML parts,
content types, relationships, style indexes, cell references, cell types) and, where available, read back with other
tools; they were NOT opened in Microsoft Excel.
"""
from __future__ import annotations

import math
import re
import zipfile

MAX_CELL_CHARS = 32767          # Excel's limit of characters per cell
MAX_ROWS = 1048576
MAX_COLS = 16384
MAX_SHEET_NAME = 31
NUMBER_PRECISION_LIMIT = 10 ** 15

# Columns whose values are identifiers / codes: text even when the value arrives as an int.
ID_COLUMN_NAMES = {"vid", "sku", "spu", "cj_sku_spu", "zip", "id", "area_id"}


def is_text_column(name):
    n = str(name).lower()
    return n in ID_COLUMN_NAMES or n.endswith("_id") or n.endswith("_ids")


_ESCAPE_LOOKALIKE = re.compile(r"_(x[0-9A-Fa-f]{4}_)")
# Characters that cannot appear in XML 1.0 text (control characters, lone surrogates, U+FFFE, U+FFFF).
_XML_INVALID = re.compile("[^\t\n\r\x20-퟿-�\U00010000-\U0010ffff]")


def xml_text(value):
    """Text of a cell as it is written inside <t>. Characters XML cannot carry are written with Excel's own
    escape _xHHHH_ (and a literal '_xHHHH_' is protected as '_x005F_xHHHH_'), so Excel reads back the original.
    A carriage return is written as the character reference &#13; because XML parsers turn a raw CR into LF."""
    s = _ESCAPE_LOOKALIKE.sub(lambda m: "_x005F_" + m.group(1), value)
    s = _XML_INVALID.sub(lambda m: "_x%04X_" % ord(m.group(0)), s)
    s = s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    return s.replace("\r", "&#13;")


def col_letters(n):
    """1 -> A, 26 -> Z, 27 -> AA ..."""
    out = ""
    while n:
        n, r = divmod(n - 1, 26)
        out = chr(65 + r) + out
    return out


def _check_sheet_name(name, seen):
    if (not isinstance(name, str) or not name or len(name) > MAX_SHEET_NAME or re.search(r"[\[\]:*?/\\]", name)
            or name.startswith("'") or name.endswith("'")):
        raise ValueError(f"invalid sheet name {name!r}")
    if name.lower() in seen:
        raise ValueError(f"duplicate sheet name {name!r}")
    seen.add(name.lower())


def _cell(ref, value, force_text, style_text=1, transform=None, counters=None):
    """XML of one cell, or '' for an empty one (None / empty text are not written)."""
    if value is None:
        return ""
    if (not force_text and isinstance(value, (int, float)) and not isinstance(value, bool)
            and (isinstance(value, int) and abs(value) < NUMBER_PRECISION_LIMIT
                 or isinstance(value, float) and math.isfinite(value)
                 and abs(value) < NUMBER_PRECISION_LIMIT)):
        return f'<c r="{ref}"><v>{value!r}</v></c>'
    text = value if isinstance(value, str) else str(value)
    if transform is not None:
        text = transform(text)
    if text == "":
        return ""
    if len(text) > MAX_CELL_CHARS:
        text = text[:MAX_CELL_CHARS]
        if counters is not None:
            counters["truncated_cells"] += 1
    return f'<c r="{ref}" s="{style_text}" t="inlineStr"><is><t xml:space="preserve">{xml_text(text)}</t></is></c>'


_NS = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
_REL_NS = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
_PKG_REL_NS = "http://schemas.openxmlformats.org/package/2006/relationships"
_CT_NS = "http://schemas.openxmlformats.org/package/2006/content-types"
_XML = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'

STYLES_XML = _XML + (
    f'<styleSheet xmlns="{_NS}">'
    '<fonts count="2"><font><sz val="11"/><name val="Calibri"/></font>'
    '<font><b/><sz val="11"/><name val="Calibri"/></font></fonts>'
    '<fills count="2"><fill><patternFill patternType="none"/></fill><fill><patternFill patternType="gray125"/></fill></fills>'
    '<borders count="1"><border><left/><right/><top/><bottom/><diagonal/></border></borders>'
    '<cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>'
    '<cellXfs count="3">'
    '<xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/>'                                       # 0: numbers
    '<xf numFmtId="49" fontId="0" fillId="0" borderId="0" xfId="0" applyNumberFormat="1" quotePrefix="1"/>'  # 1: text
    '<xf numFmtId="49" fontId="1" fillId="0" borderId="0" xfId="0" applyNumberFormat="1" applyFont="1"/>'    # 2: header
    '</cellXfs>'
    '<cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles>'
    '</styleSheet>')


def _sheet_xml(columns, rows, text_cols, transform, counters):
    ncols = len(columns)
    last_row = len(rows) + 1
    parts = [_XML, f'<worksheet xmlns="{_NS}">',
             f'<dimension ref="A1:{col_letters(ncols)}{last_row}"/>',
             '<sheetViews><sheetView workbookViewId="0"><pane ySplit="1" topLeftCell="A2" activePane="bottomLeft" '
             'state="frozen"/></sheetView></sheetViews>',
             '<sheetFormatPr defaultRowHeight="15"/>',
             f'<cols><col min="1" max="{ncols}" width="22" customWidth="1"/></cols>', "<sheetData>"]
    head = "".join(_cell(f"{col_letters(i)}1", str(name), True, 2, None, None) for i, name in enumerate(columns, 1))
    parts.append(f'<row r="1">{head}</row>')
    for n, row in enumerate(rows, 2):
        cells = []
        for i, name in enumerate(columns, 1):
            c = _cell(f"{col_letters(i)}{n}", row.get(name), text_cols[i - 1], 1, transform, counters)
            if c:
                cells.append(c)
        parts.append(f'<row r="{n}">{"".join(cells)}</row>')
    parts.append("</sheetData></worksheet>")
    return "".join(parts)


def write_workbook(path, sheets, transform=None):
    """sheets: [{"name": str, "columns": [str], "rows": [dict]}]. Writes the .xlsx and returns a summary dict:
    {"file", "sheets": [{"name", "rows", "columns"}], "truncated_cells"}."""
    if not sheets:
        raise ValueError("a workbook needs at least one sheet")
    seen, counters, summary = set(), {"truncated_cells": 0}, []
    sheet_xml = []
    for sh in sheets:
        _check_sheet_name(sh["name"], seen)
        columns, rows = list(sh["columns"]), list(sh["rows"])
        if not columns or len(columns) > MAX_COLS or len(rows) + 1 > MAX_ROWS:
            raise ValueError(f"sheet {sh['name']!r}: {len(columns)} columns / {len(rows)} rows are outside Excel's limits")
        text_cols = [is_text_column(c) for c in columns]
        sheet_xml.append(_sheet_xml(columns, rows, text_cols, transform, counters))
        summary.append({"name": sh["name"], "rows": len(rows), "columns": len(columns)})
    n = len(sheets)
    content_types = _XML + (
        f'<Types xmlns="{_CT_NS}">'
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        '<Default Extension="xml" ContentType="application/xml"/>'
        '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
        + "".join(f'<Override PartName="/xl/worksheets/sheet{i}.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
                  for i in range(1, n + 1)) +
        '<Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>'
        '</Types>')
    root_rels = _XML + (f'<Relationships xmlns="{_PKG_REL_NS}"><Relationship Id="rId1" '
                        f'Type="{_REL_NS}/officeDocument" Target="xl/workbook.xml"/></Relationships>')
    workbook = _XML + (f'<workbook xmlns="{_NS}" xmlns:r="{_REL_NS}"><bookViews><workbookView/></bookViews><sheets>' +
                       "".join(f'<sheet name="{xml_text(sh["name"])}" sheetId="{i}" r:id="rId{i}"/>'
                               for i, sh in enumerate(sheets, 1)) + "</sheets></workbook>")
    wb_rels = _XML + (f'<Relationships xmlns="{_PKG_REL_NS}">' +
                      "".join(f'<Relationship Id="rId{i}" Type="{_REL_NS}/worksheet" Target="worksheets/sheet{i}.xml"/>'
                              for i in range(1, n + 1)) +
                      f'<Relationship Id="rId{n + 1}" Type="{_REL_NS}/styles" Target="styles.xml"/></Relationships>')
    parts = [("[Content_Types].xml", content_types), ("_rels/.rels", root_rels), ("xl/workbook.xml", workbook),
             ("xl/_rels/workbook.xml.rels", wb_rels), ("xl/styles.xml", STYLES_XML)]
    parts += [(f"xl/worksheets/sheet{i}.xml", x) for i, x in enumerate(sheet_xml, 1)]
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as zf:
        for name, text in parts:
            info = zipfile.ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))      # fixed date: reproducible files
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o644 << 16
            zf.writestr(info, text.encode("utf-8"))
    return {"file": path, "sheets": summary, "truncated_cells": counters["truncated_cells"]}
