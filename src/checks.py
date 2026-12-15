#!/usr/bin/env python3
"""Verification suite for P49 -- independent recompute, 0 trust.

Re-parses the six raw monthly files with its OWN parser (not
src/transform.py), recomputes every headline, then cross-checks:
the summary JSON, cleaned/quarantine/monthly CSVs, the SQLite
views, the LibreOffice-recalculated workbook formulas, the PDF
text, the README numbers, and the Power Query M files' required
steps. Prints total checks and failures; exits non-zero on any
failure.

Run: python3 src/checks.py (after src/run_all.py steps)
"""
import base64
import csv
import json
import re
import sqlite3
import sys
import zlib
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RAW, OUT = ROOT / "data" / "raw", ROOT / "outputs"

CHECKS = 0
FAILURES = []


def check(name, condition, detail=""):
    global CHECKS
    CHECKS += 1
    if not condition:
        FAILURES.append(f"{name}: {detail}")
        print(f"FAIL {name} {detail}")


def close(name, got, want, tol=0.01):
    check(name, got is not None and abs(float(got) - float(want)) <= tol,
          f"got {got}, want {want}")


# ---- independent parser (deliberately not src/transform.py) ----
CAT = {"Atta 10kg": "Grocery", "Rice 5kg": "Grocery", "Sugar 1kg": "Grocery",
       "Cooking Oil 1L": "Grocery", "Daal Chana 1kg": "Grocery",
       "Tea 950g": "Beverages", "Soft Drink 1.5L": "Beverages",
       "Juice 1L": "Beverages", "Detergent 1kg": "Household",
       "Soap 3-pack": "Household", "Dishwash Liquid": "Household",
       "Shampoo 340ml": "Personal Care", "Toothpaste": "Personal Care",
       "Hand Wash": "Personal Care", "Biscuits Family Pack": "Snacks",
       "Chips Large": "Snacks", "Namkeen 400g": "Snacks",
       "Milk 1L": "Dairy", "Yogurt 500g": "Dairy", "Butter 200g": "Dairy"}
CHAN = {"counter": "In-store", "walk-in": "In-store", "shop": "In-store",
        "in-store": "In-store", "retail": "In-store", "whatsapp": "WhatsApp",
        "wa": "WhatsApp", "whatsapp order": "WhatsApp", "online": "Online",
        "web": "Online", "e-store": "Online"}
FMT = {"YYYY-MM-DD": "%Y-%m-%d", "DD/MM/YYYY": "%d/%m/%Y",
       "DD-Mon-YYYY": "%d-%b-%Y", "MM/DD/YYYY": "%m/%d/%Y",
       "DD.MM.YYYY": "%d.%m.%Y", "DD Mon YYYY": "%d %b %Y"}


def money(t):
    t = (t or "").strip()
    if not t:
        return None
    neg = t.startswith("(") or t.startswith("-")
    digits = re.sub(r"[^0-9.]", "", re.sub(r"(?i)rs\.?|pkr", "", t))
    try:
        v = float(digits)
    except ValueError:
        return None
    return -v if neg else v


def recompute():
    manifest = json.loads((RAW / "data_manifest.json").read_text(encoding="utf-8"))
    audit, rows, quar, seen = Counter(), [], [], set()
    for spec in manifest["files"]:
        audit["files_read"] += 1
        inv = {v: k for k, v in spec["header_map"].items()}
        with (RAW / spec["file"]).open(newline="", encoding="utf-8") as fh:
            for raw in csv.DictReader(fh):
                audit["rows_in"] += 1
                if all(not (v or "").strip() for v in raw.values()):
                    audit["blank_rows_dropped"] += 1
                    continue
                g = lambda f: (raw.get(inv.get(f, "")) or "").strip()  # noqa: E731
                oid, reason = g("order_id"), None
                if not oid:
                    reason = "missing order_id"
                try:
                    d = datetime.strptime(g("sale_date"), FMT[spec["date_format"]]).date()
                except ValueError:
                    d, reason = None, reason or "unparseable date"
                qm = re.match(r"^(-?\d+)", g("qty"))
                qty = int(qm.group(1)) if qm else None
                if qty is None:
                    reason = reason or "unparseable qty"
                elif qty == 0:
                    reason = reason or "zero qty"
                price, stated = money(g("unit_price")), money(g("amount"))
                if stated is None:
                    reason = reason or "unparseable amount"
                cat = g("category").title()
                filled = False
                if not cat:
                    cat = CAT.get(g("product"), "")
                    filled = bool(cat)
                    if not cat:
                        reason = reason or "unknown product, blank category"
                chan = CHAN.get(g("channel").lower())
                if chan is None:
                    reason = reason or "unknown channel"
                if reason:
                    audit["rows_quarantined"] += 1
                    quar.append(reason)
                    continue
                if oid in seen:
                    audit["duplicate_rows_dropped"] += 1
                    continue
                seen.add(oid)
                if filled:
                    audit["blank_category_filled"] += 1
                if price is None:
                    price = round(abs(stated) / abs(qty), 2)
                    audit["unit_price_derived"] += 1
                amount = round(qty * price, 2)
                if abs(amount - stated) > 0.01:
                    audit["amount_mismatch_corrected"] += 1
                if qty < 0:
                    audit["return_rows"] += 1
                rows.append({"order_id": oid, "month": d.isoformat()[:7],
                             "category": cat, "channel": chan, "qty": qty,
                             "amount_pkr": amount})
    audit["rows_out"] = len(rows)
    return rows, quar, audit


def pdf_text(path):
    data = path.read_bytes()
    chunks = []
    for m in re.finditer(rb"stream\r?\n(.*?)endstream", data, re.S):
        raw = m.group(1).strip()
        try:
            chunks.append(zlib.decompress(raw))
        except zlib.error:
            try:  # reportlab: ASCII85 + Flate
                chunks.append(zlib.decompress(
                    base64.a85decode(raw, adobe=True)))
            except Exception:
                continue
    blob = b" ".join(chunks).decode("latin-1", "ignore")
    parts = re.findall(r"\((?:[^()\\]|\\.)*\)", blob)
    return " ".join(p[1:-1].replace("\\(", "(").replace("\\)", ")")
                    for p in parts)


def main():
    rows, quar, audit = recompute()
    net = round(sum(r["amount_pkr"] for r in rows), 2)
    gross = round(sum(r["amount_pkr"] for r in rows if r["qty"] > 0), 2)
    returns = round(sum(r["amount_pkr"] for r in rows if r["qty"] < 0), 2)
    s = json.loads((OUT / "powerquery_summary.json").read_text(encoding="utf-8"))

    # summary JSON vs independent recompute
    for key in ["files_read", "rows_in", "rows_out", "blank_rows_dropped",
                "duplicate_rows_dropped", "blank_category_filled",
                "unit_price_derived", "amount_mismatch_corrected",
                "rows_quarantined", "return_rows"]:
        check(f"audit.{key}", s["audit"][key] == audit[key],
              f"json {s['audit'][key]} vs recomputed {audit[key]}")
    close("net_revenue", s["net_revenue_pkr"], net)
    close("gross_revenue", s["gross_revenue_pkr"], gross)
    close("returns", s["returns_pkr"], returns)
    check("net=gross+returns", abs(net - gross - returns) < 0.01)
    check("rows reconcile",
          audit["rows_in"] == audit["rows_out"] + audit["blank_rows_dropped"]
          + audit["duplicate_rows_dropped"] + audit["rows_quarantined"],
          str(dict(audit)))
    defects = sum(audit[k] for k in
                  ["blank_rows_dropped", "duplicate_rows_dropped",
                   "blank_category_filled", "unit_price_derived",
                   "amount_mismatch_corrected", "rows_quarantined"])
    check("defects_fixed_total", s["defects_fixed_total"] == defects,
          f"{s['defects_fixed_total']} vs {defects}")
    check("six months", s["months"] == [f"2026-{m:02d}" for m in range(6, 12)],
          str(s["months"]))

    # monthly / category / channel aggregates
    for label, key in [("monthly", "month"), ("category", "category"),
                       ("channel", "channel")]:
        agg = defaultdict(float)
        lines = Counter()
        for r in rows:
            agg[r[key]] += r["amount_pkr"]
            lines[r[key]] += 1
        for entry in s[label]:
            name = entry[key]
            close(f"{label}.{name}.net", entry["net_pkr"], round(agg[name], 2))
            check(f"{label}.{name}.lines", entry["lines"] == lines[name])
        close(f"{label} sums to net",
              round(sum(e["net_pkr"] for e in s[label]), 2), net)

    # cleaned CSV
    with (OUT / "cleaned_sales_SAMPLE.csv").open(newline="", encoding="utf-8") as fh:
        cleaned = list(csv.DictReader(fh))
    check("cleaned csv rows", len(cleaned) == len(rows))
    close("cleaned csv net",
          round(sum(float(r["amount_pkr"]) for r in cleaned), 2), net)
    check("cleaned csv ids unique",
          len({r["order_id"] for r in cleaned}) == len(cleaned))
    check("cleaned csv no blank category/channel",
          all(r["category"] and r["channel"] in
              ("In-store", "WhatsApp", "Online") for r in cleaned))
    check("cleaned csv amount=qty*price",
          all(abs(float(r["amount_pkr"])
                  - int(r["qty"]) * float(r["unit_price_pkr"])) < 0.01
              for r in cleaned))
    with (OUT / "quarantine_SAMPLE.csv").open(newline="", encoding="utf-8") as fh:
        qrows = list(csv.DictReader(fh))
    check("quarantine csv rows", len(qrows) == len(quar))
    check("quarantine reasons match",
          Counter(r["reason"] for r in qrows) == Counter(quar),
          f"{Counter(r['reason'] for r in qrows)} vs {Counter(quar)}")
    with (OUT / "monthly_summary_SAMPLE.csv").open(newline="", encoding="utf-8") as fh:
        mrows = list(csv.DictReader(fh))
    check("monthly csv rows", len(mrows) == 6)
    close("monthly csv net",
          round(sum(float(r["net_pkr"]) for r in mrows), 2), net)

    # SQLite views
    db = ROOT / "data" / "processed" / "sales.db"
    check("db exists", db.exists())
    if db.exists():
        con = sqlite3.connect(db)
        close("db net", con.execute(
            "SELECT SUM(amount_pkr) FROM sales_clean").fetchone()[0], net)
        check("db rows", con.execute(
            "SELECT COUNT(*) FROM sales_clean").fetchone()[0] == len(rows))
        check("db quarantine", con.execute(
            "SELECT COUNT(*) FROM quarantine").fetchone()[0] == len(quar))
        close("db v_monthly net", con.execute(
            "SELECT SUM(net_pkr) FROM v_monthly").fetchone()[0], net)
        close("db v_category net", con.execute(
            "SELECT SUM(net_pkr) FROM v_category").fetchone()[0], net)
        close("db v_channel net", con.execute(
            "SELECT SUM(net_pkr) FROM v_channel").fetchone()[0], net)
        sql = (ROOT / "sql" / "analysis_queries.sql").read_text(encoding="utf-8")
        queries = [q.strip() for q in sql.split(";")
                   if "SELECT" in q.upper()]
        check("sql queries present", len(queries) >= 8, str(len(queries)))
        for i, q in enumerate(queries, 1):
            try:
                con.execute(q).fetchall()
                ok = True
            except sqlite3.Error as e:
                ok, detail = False, str(e)
            check(f"sql query {i} runs", ok, "" if ok else detail)
        con.close()

    # workbook: formulas present + LibreOffice-recalculated values
    from openpyxl import load_workbook
    wb = load_workbook(OUT / "powerquery_workbook_SAMPLE.xlsx")
    check("workbook sheets", wb.sheetnames == [
        "ReadMe", "Dashboard", "Monthly_Trend", "Category_Pivot",
        "Channel_Pivot", "Clean_Data", "Data_Quality", "Refresh_Guide",
        "Method"], str(wb.sheetnames))
    dash = wb["Dashboard"]
    for cell in ["B4", "B5", "B6", "B7", "B8", "B9", "B10", "B11"]:
        v = dash[cell].value
        check(f"dashboard {cell} is formula",
              isinstance(v, str) and v.startswith("="), repr(v))
    banned = ("AGGREGATE", "MINIFS", "MAXIFS", "_xlfn")
    bad = [f"{ws.title}!{c.coordinate}"
           for ws in wb.worksheets for row in ws.iter_rows()
           for c in row if isinstance(c.value, str)
           and any(b in c.value.upper() for b in banned)]
    check("no AGGREGATE/MINIFS/MAXIFS/_xlfn", not bad, str(bad))
    recalc = OUT / ".recalc" / "powerquery_workbook_SAMPLE.xlsx"
    check("recalc copy exists (run src/recalc.py)", recalc.exists())
    if recalc.exists():
        rw = load_workbook(recalc, data_only=True)
        rd = rw["Dashboard"]
        close("recalc net", rd["B4"].value, net)
        close("recalc gross", rd["B5"].value, gross)
        close("recalc returns", rd["B6"].value, returns)
        check("recalc lines", rd["B7"].value == len(rows), str(rd["B7"].value))
        check("recalc return lines", rd["B8"].value == audit["return_rows"])
        for sheet, key in [("Monthly_Trend", "month"),
                           ("Category_Pivot", "category"),
                           ("Channel_Pivot", "channel")]:
            ws = rw[sheet]
            total_row = 4 + len(s[{"month": "monthly", "category": "category",
                                   "channel": "channel"}[key]])
            close(f"recalc {sheet} total net",
                  ws.cell(row=total_row, column=7).value, net)
            check(f"recalc {sheet} total lines",
                  ws.cell(row=total_row, column=2).value == len(rows))

    # PDF + README numbers
    text = pdf_text(OUT / "powerquery_report_SAMPLE.pdf")
    for needle in [f"{net:,.0f}", f"{audit['rows_in']:,}",
                   f"{audit['rows_out']:,}", "SAMPLE", "not executed in Excel"]:
        check(f"pdf contains {needle!r}", needle in text)
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    for needle in [f"{net:,.0f}", f"{audit['rows_in']:,}",
                   f"{audit['rows_out']:,}", f"{defects}",
                   "Kohat General Traders", "NOT executed in Excel",
                   "SAMPLE"]:
        check(f"readme contains {needle!r}", needle in readme)
    for m in s["monthly"]:
        check(f"readme month {m['month']} net",
              f"{m['net_pkr']:,.0f}" in readme)

    # Power Query M files: required steps present, honesty stated
    pq = {p.name: p.read_text(encoding="utf-8")
          for p in (ROOT / "powerquery").glob("*.pq")}
    check("5 pq files", len(pq) == 5, str(sorted(pq)))
    required = {
        "fnCleanMonth.pq": ["HeaderMap", "Csv.Document", "ParseMoney",
                            "ParseQty", "Date.FromText", "ChannelMap",
                            "ProductCategory"],
        "SalesFolderCombine.pq": ["Folder.Files", "fnCleanMonth",
                                  "Table.Combine", "date_format"],
        "SalesClean.pq": ["Table.Distinct", "order_id"],
        "SalesQuarantine.pq": ["reason", "missing order_id",
                               "unparseable date"],
        "DataQuality.pq": ["rows_quarantined", "duplicates_dropped",
                           "net_revenue_pkr"],
    }
    for fname, needles in required.items():
        for needle in needles:
            check(f"{fname} has {needle}", needle in pq.get(fname, ""))
        check(f"{fname} honesty note",
              "NOT executed in Excel" in re.sub(
                  r"\s+", " ", pq.get(fname, "").replace("//", " ")))
    check("LICENSE 270 bytes", (ROOT / "LICENSE").stat().st_size == 270)
    for chart in ["monthly_revenue.png", "category_revenue.png",
                  "channel_revenue.png", "defects_fixed.png"]:
        p = OUT / chart
        check(f"chart {chart}", p.exists() and p.stat().st_size > 5000)

    print(f"\n{CHECKS} checks, {len(FAILURES)} failures")
    if FAILURES:
        print("FAILURES:\n" + "\n".join(FAILURES))
        sys.exit(1)
    print("All checks passed.")


if __name__ == "__main__":
    main()
