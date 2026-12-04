"""E7 (outside v6): reads the .xlsx files the tool writes with TWO independent readers: openpyxl and LibreOffice
(headless conversion to CSV). Neither is Microsoft Excel: this does NOT prove Excel behaviour."""
from harness import *
import subprocess, shutil, openpyxl, zipfile
print("=== E7: lectura del XLSX con openpyxl y LibreOffice (NO es Excel) ===")
BIG, BIG2 = "1234567890123456789", "9007199254740993"
V = T.vrow
e = Env()
EVIL = '=HYPERLINK("http://evil.example","x")'
prods = [T.pv(int(BIG), [V(BIG2, "US", 5)], nameEn=EVIL, sku="007", supplierName="+cmd|' /C calc'!A0"),
         T.pv("007", [V("0042", "US", 7)], nameEn="-1+1", sku="00123")]
tree = [{"categoryFirstName": "H", "categoryFirstList": [{"categorySecondName": "Kitchen", "categorySecondList": [{"categoryId": int(BIG), "categoryName": "Kitchen Storage"}]}]}]
def hook(m, p, q, b):
    if p == "product/getCategory": return (200, T.envelope(tree), None)
    if p == "product/listV2": return (200, T.envelope(T.list_page(prods)), None)
    if p == "product/stock/getInventoryByPid": return (200, T.envelope({"variantInventories": [V(BIG2, "US", 5)]}), None)
    if p == "product/stock/queryByVid": return (200, T.envelope([{"areaEn": "=EVIL()", "areaId": "007", "countryCode": "US", "totalInventoryNum": 5, "cjInventoryNum": 5, "factoryInventoryNum": 0}]), None)
    if p == "logistic/freightCalculate": return (200, T.envelope([{"logisticName": "USPS", "logisticPrice": 4.2}]), None)
T.State.hook = hook
e2 = Env(category_rules=[{"label": "K", "patterns": ["kitchen"]}], match_levels=["third"])
T.State.hook = hook
code, _ = e2.cli("run"); print("run exit", code)
run_dir = e2.latest("run")
x = os.path.join(run_dir, "run_tables.xlsx")
ok = True
def check(name, cond):
    global ok; ok &= bool(cond); print(("PASS " if cond else "FAIL ") + name)
wb = openpyxl.load_workbook(x); ws = wb["products"]
hdr = [c.value for c in ws[1]]
rows = {ws.cell(r, hdr.index("cj_product_id") + 1).value: r for r in range(2, ws.max_row + 1)}
check("openpyxl: ids exactos (19 digitos y 007)", set(rows) == {BIG, "007"})
r = rows[BIG]
check("openpyxl: celda de id es texto '@'", ws.cell(r, hdr.index("cj_product_id")+1).data_type == "s" and ws.cell(r, 1).number_format == "@")
check("openpyxl: SKU 007 conserva ceros", ws.cell(r, hdr.index("cj_sku_spu")+1).value == "007")
check("openpyxl: =HYPERLINK es texto, no formula", ws.cell(r, hdr.index("name")+1).value == EVIL and ws.cell(r, hdr.index("name")+1).data_type == "s")
# LibreOffice: convert each sheet to CSV and read the text back
soffice = shutil.which("soffice")
tmp = tempfile.mkdtemp(prefix="lo_")
prof = "-env:UserInstallation=file://" + os.path.join(tmp, "profile")
res = subprocess.run([soffice, prof, "--headless", "--convert-to", "csv:Text - txt - csv (StarCalc):44,34,76,1,,0,false,true,false,false,false,-1",
                      "--outdir", tmp, x], capture_output=True, text=True, timeout=180)
print("soffice rc", res.returncode, res.stderr.strip()[:200])
files = sorted(f for f in os.listdir(tmp) if f.endswith(".csv"))
print("csv from LibreOffice:", files)
prod_csv = [f for f in files if f.endswith("-products.csv")]
if prod_csv:
    recs = list(csv.DictReader(open(os.path.join(tmp, prod_csv[0]), encoding="utf-8", newline="")))
    byid = {r["cj_product_id"]: r for r in recs}
    print("   ids leidos por LibreOffice:", sorted(byid))
    check("LibreOffice: ids 19 digitos exactos", set(byid) == {BIG, "007"})
    check("LibreOffice: sku 007 / 00123", byid[BIG]["cj_sku_spu"] == "007" and byid["007"]["cj_sku_spu"] == "00123")
    check("LibreOffice: texto =HYPERLINK intacto (no evaluado)", byid[BIG]["name"] == EVIL)
    check("LibreOffice: '-1+1' y '+cmd' como texto", byid["007"]["name"] == "-1+1" and byid[BIG]["supplier_name"] == "+cmd|' /C calc'!A0")
else:
    check("LibreOffice produjo los CSV", False)
print("\nFALLOS" if not ok else "\nTODO PASS (lectores externos; NO es Excel)")
sys.exit(0 if ok else 1)
