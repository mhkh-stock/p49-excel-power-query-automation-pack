#!/usr/bin/env python3
"""Verification suite for P49 -- independent recompute, 0 trust.

Re-parses the raw monthly files with its OWN strict parser (not
src/transform.py), recomputes every headline, then cross-checks:
every summary JSON field, the cleaned/quarantine/monthly CSVs
cell by cell, the SQLite views and the VALUES of all 8 SQL
queries, the LibreOffice-recalculated workbook (dashboard, every
pivot row, data-quality ledger), the PDF text, the README numbers,
the Power Query M files' required steps, and unit regressions for
the transform's refusal rules (garbage money, negative price,
renamed header, undeclared file, ...). Prints total checks and
failures; exits non-zero on any failure.

Run: python3 src/checks.py (after src/run_all.py steps)
"""
import base64
import csv
import hashlib
import json
import re
import sqlite3
import sys
import tempfile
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
CAT_CI = {k.casefold(): (k, v) for k, v in CAT.items()}
CHAN = {"counter": "In-store", "walk-in": "In-store", "shop": "In-store",
        "in-store": "In-store", "retail": "In-store", "whatsapp": "WhatsApp",
        "wa": "WhatsApp", "whatsapp order": "WhatsApp", "online": "Online",
        "web": "Online", "e-store": "Online"}
FMT = {"YYYY-MM-DD": "%Y-%m-%d", "DD/MM/YYYY": "%d/%m/%Y",
       "DD-Mon-YYYY": "%d-%b-%Y", "MM/DD/YYYY": "%m/%d/%Y",
       "DD.MM.YYYY": "%d.%m.%Y", "DD Mon YYYY": "%d %b %Y"}
CANON = ["order_id", "sale_date", "product", "category", "channel",
         "qty", "unit_price", "amount"]


def money(t):
    """Strict money: optional ( ) / - sign, optional Rs/PKR prefix,
    then digits with one optional decimal part. Nothing else."""
    t = (t or "").strip()
    if not t:
        return None
    neg = False
    if t.startswith("(") and t.endswith(")"):
        neg, t = True, t[1:-1].strip()
    signed = False
    if t.startswith("-"):
        neg, signed, t = True, True, t[1:].strip()
    t = re.sub(r"(?i)^(rs\.?|pkr)\s*", "", t).strip()
    t = re.sub(r"(?i)\s*(rs\.?|pkr)$", "", t).strip()
    if t.startswith("-") and not signed:
        neg, t = True, t[1:].strip()
    t = t.replace(",", "")
    if not re.fullmatch(r"\d+(\.\d+)?", t):
        return None
    v = float(t)
    return -v if neg else v


def recompute():
    manifest = json.loads((RAW / "data_manifest.json").read_text(encoding="utf-8"))
    audit, rows, quar, seen = Counter(), [], [], {}
    for spec in manifest["files"]:
        audit["files_read"] += 1
        inv = {v: k for k, v in spec["header_map"].items()}
        with (RAW / spec["file"]).open(newline="", encoding="utf-8-sig") as fh:
            for raw in csv.DictReader(fh):
                audit["rows_in"] += 1
                g = lambda f: (raw.get(inv.get(f, "")) or "").strip()  # noqa: E731
                if all(not g(f) for f in CANON):
                    audit["blank_rows_dropped"] += 1
                    continue
                oid, reason = g("order_id"), None
                if not oid:
                    reason = "missing order_id"
                try:
                    d = datetime.strptime(g("sale_date"), FMT[spec["date_format"]]).date()
                except ValueError:
                    d, reason = None, reason or "unparseable date"
                qm = re.fullmatch(r"([+-]?\d+)\s*(pcs)?", g("qty"), re.I)
                qty = int(qm.group(1)) if qm else None
                if qty is None:
                    reason = reason or "unparseable qty"
                elif qty == 0:
                    reason = reason or "zero qty"
                price, stated = money(g("unit_price")), money(g("amount"))
                if g("unit_price") and price is None:
                    reason = reason or "unparseable unit price"
                elif price is not None and price <= 0:
                    reason = reason or "non-positive unit price"
                if g("amount") and stated is None:
                    reason = reason or "unparseable amount"
                elif stated is None and price is None:
                    reason = reason or "unparseable amount"
                product, lookup_cat = CAT_CI.get(g("product").casefold(),
                                                 (g("product"), ""))
                cat = g("category").title()
                filled = False
                if not cat:
                    cat = lookup_cat
                    filled = bool(cat)
                    if not cat:
                        reason = reason or "unknown product, blank category"
                elif lookup_cat and cat != lookup_cat:
                    reason = reason or "category contradicts product lookup"
                chan = CHAN.get(g("channel").lower())
                if chan is None:
                    reason = reason or "unknown channel"
                if reason:
                    audit["rows_quarantined"] += 1
                    quar.append({"order_id": oid, "sale_date": g("sale_date"),
                                 "product": g("product"), "category": g("category"),
                                 "channel": g("channel"), "qty": g("qty"),
                                 "unit_price": g("unit_price"),
                                 "amount": g("amount"),
                                 "source_file": spec["file"],
                                 "reason": reason})
                    continue
                if oid in seen:
                    audit["duplicate_rows_dropped"] += 1
                    kp, kq, kprice, kstated = seen[oid]
                    if (kp != product or kq != qty
                            or (price is not None and kprice is not None
                                and abs(kprice - price) > 0.01)
                            or (stated is not None and kstated is not None
                                and abs(kstated - stated) > 0.01)):
                        audit["duplicate_conflicts"] += 1
                    continue
                seen[oid] = (product, qty, price, stated)
                if filled:
                    audit["blank_category_filled"] += 1
                if price is None:
                    price = round(abs(stated) / abs(qty), 2)
                    audit["unit_price_derived"] += 1
                amount = round(qty * price, 2)
                if stated is None:
                    audit["amount_derived"] += 1
                elif abs(amount - stated) > 0.01:
                    audit["amount_mismatch_corrected"] += 1
                if qty < 0:
                    audit["return_rows"] += 1
                rows.append({"order_id": oid, "sale_date": d.isoformat(),
                             "month": d.isoformat()[:7], "product": product,
                             "category": cat, "channel": chan, "qty": qty,
                             "unit_price_pkr": price, "amount_pkr": amount,
                             "is_return": 1 if qty < 0 else 0,
                             "source_file": spec["file"]})
    rows.sort(key=lambda r: (r["sale_date"], r["order_id"]))
    audit["rows_out"] = len(rows)
    for key in ("blank_rows_dropped", "duplicate_rows_dropped",
                "duplicate_conflicts", "blank_category_filled",
                "unit_price_derived", "amount_derived",
                "amount_mismatch_corrected", "rows_quarantined",
                "return_rows"):
        audit[key] += 0
    return rows, quar, audit


def agg(rows, key):
    groups = defaultdict(list)
    for r in rows:
        groups[r[key]].append(r)
    out = []
    for name in sorted(groups):
        g = groups[name]
        out.append({key: name, "lines": len(g),
                    "return_lines": sum(r["is_return"] for r in g),
                    "units_net": sum(r["qty"] for r in g),
                    "gross_pkr": round(sum(r["amount_pkr"] for r in g
                                           if r["qty"] > 0), 2),
                    "returns_pkr": round(sum(r["amount_pkr"] for r in g
                                             if r["qty"] < 0), 2),
                    "net_pkr": round(sum(r["amount_pkr"] for r in g), 2)})
    return out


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


def regressions():
    """Unit regressions for the transform's refusal rules."""
    sys.path.insert(0, str(ROOT / "src"))
    import transform
    check("parse_money inf refused", transform.parse_money("inf") is None)
    check("parse_money nan refused", transform.parse_money("nan") is None)
    check("parse_money 1e5 refused", transform.parse_money("1e5") is None)
    check("parse_money 1.2.3 refused", transform.parse_money("1.2.3") is None)
    check("parse_money Rs -450", transform.parse_money("Rs -450") == -450)
    check("parse_money (Rs 450)", transform.parse_money("(Rs 450)") == -450)
    check("parse_money lowercase rs", transform.parse_money("rs 1,200") == 1200)
    check("parse_qty 2.5 refused", transform.parse_qty("2.5") is None)
    check("parse_qty +2", transform.parse_qty("+2") == 2)
    check("parse_qty 2 pcs", transform.parse_qty("2 pcs") == 2)

    hdr = "Order ID,Date,Item,Category,Channel,Qty,Unit Price (Rs),Amount\n"
    row = "A1,2026-06-05,Rice 5kg,Grocery,Counter,2,Rs 100,Rs 200\n"
    hmap = {"Order ID": "order_id", "Date": "sale_date", "Item": "product",
            "Category": "category", "Channel": "channel", "Qty": "qty",
            "Unit Price (Rs)": "unit_price", "Amount": "amount"}

    def run(files, manifest_files=None):
        with tempfile.TemporaryDirectory() as td:
            td = Path(td)
            for name, text in files.items():
                (td / name).write_text(text, encoding="utf-8")
            if manifest_files is None:
                manifest_files = [{"file": n, "month": "2026-06",
                                   "date_format": "YYYY-MM-DD", "headers": [],
                                   "header_map": hmap} for n in files]
            (td / "data_manifest.json").write_text(json.dumps(
                {"store": "x", "seed": 1, "files": manifest_files}),
                encoding="utf-8")
            return transform.clean_all(td)

    def expect(label, files, clean_n, reasons, manifest_files=None):
        try:
            clean, quar, audit = run(files, manifest_files)
            check(f"regression {label}",
                  len(clean) == clean_n
                  and [q["reason"] for q in quar] == reasons,
                  f"clean={len(clean)} quar={[q['reason'] for q in quar]}")
            return clean, quar, audit
        except Exception as e:  # noqa: BLE001
            check(f"regression {label}", False, f"raised {e!r}")
            return [], [], Counter()

    def expect_error(label, files, manifest_files=None):
        try:
            run(files, manifest_files)
            check(f"regression {label}", False, "no error raised")
        except ValueError:
            check(f"regression {label}", True)
        except Exception as e:  # noqa: BLE001
            check(f"regression {label}", False, f"wrong error {e!r}")

    expect("blank amount derived from price",
           {"a.csv": hdr + "A1,2026-06-05,Rice 5kg,Grocery,Counter,2,Rs 100,\n"},
           1, [])
    expect("garbage amount quarantined",
           {"a.csv": hdr + "A1,2026-06-05,Rice 5kg,Grocery,Counter,2,Rs 100,abc\n"},
           0, ["unparseable amount"])
    expect("garbage price quarantined, not derived",
           {"a.csv": hdr + "A1,2026-06-05,Rice 5kg,Grocery,Counter,2,abc,Rs 200\n"},
           0, ["unparseable unit price"])
    expect("negative unit price quarantined",
           {"a.csv": hdr + "A1,2026-06-05,Rice 5kg,Grocery,Counter,2,(Rs 100),(Rs 200)\n"},
           0, ["non-positive unit price"])
    expect("zero unit price quarantined",
           {"a.csv": hdr + "A1,2026-06-05,Rice 5kg,Grocery,Counter,2,Rs 0,Rs 0\n"},
           0, ["non-positive unit price"])
    expect("inf amount quarantined",
           {"a.csv": hdr + "A1,2026-06-05,Rice 5kg,Grocery,Counter,2,Rs 100,inf\n"},
           0, ["unparseable amount"])
    expect("unknown channel quarantined by name",
           {"a.csv": hdr + "A1,2026-06-05,Rice 5kg,Grocery,TikTok Shop,2,Rs 100,Rs 200\n"},
           0, ["unknown channel"])
    expect("category contradicts lookup quarantined",
           {"a.csv": hdr + "A1,2026-06-05,Rice 5kg,Dairy,Counter,2,Rs 100,Rs 200\n"},
           0, ["category contradicts product lookup"])
    clean, _, _ = expect("new category + new product accepted",
           {"a.csv": hdr + "A1,2026-06-05,LED Bulb,Electronics,Counter,2,Rs 100,Rs 200\n"},
           1, [])
    check("regression new category kept",
          bool(clean) and clean[0]["category"] == "Electronics")
    clean, _, _ = expect("product case variant fills category",
           {"a.csv": hdr + "A1,2026-06-05,rice 5kg,,Counter,2,Rs 100,Rs 200\n"},
           1, [])
    check("regression product canonicalised",
          bool(clean) and clean[0]["product"] == "Rice 5kg"
          and clean[0]["category"] == "Grocery")
    expect("BOM header loads", {"a.csv": "﻿" + hdr + row}, 1, [])
    expect("notes-only row is blank, not quarantined",
           {"a.csv": hdr.strip() + ",Notes\n,,,,,,,,hello\n"},
           0, [], [{"file": "a.csv", "month": "2026-06",
                    "date_format": "YYYY-MM-DD", "headers": [],
                    "header_map": {**hmap, "Notes": "notes"}}])
    expect("missing category column fills from lookup",
           {"a.csv": "Order ID,Date,Item,Channel,Qty,Unit Price (Rs),Amount\n"
                     "A1,2026-06-05,Rice 5kg,Counter,2,Rs 100,Rs 200\n"},
           1, [], [{"file": "a.csv", "month": "2026-06",
                    "date_format": "YYYY-MM-DD", "headers": [],
                    "header_map": {k: v for k, v in hmap.items()
                                   if v != "category"}}])
    _, _, audit = expect("conflicting duplicate counted",
           {"a.csv": hdr + row
            + "A1,2026-06-05,Rice 5kg,Grocery,Counter,2,Rs 999,Rs 1998\n"},
           1, [])
    check("regression duplicate_conflicts=1",
          audit.get("duplicate_conflicts") == 1, str(dict(audit)))
    _, _, audit = expect("exact duplicate not a conflict",
           {"a.csv": hdr + row + row}, 1, [])
    check("regression duplicate_conflicts=0",
          audit.get("duplicate_conflicts") == 0, str(dict(audit)))
    expect_error("renamed header fails loudly",
                 {"a.csv": hdr.replace("Order ID", "OrderID") + row})
    expect_error("undeclared CSV fails loudly",
                 {"a.csv": hdr + row, "b.csv": hdr + row},
                 [{"file": "a.csv", "month": "2026-06",
                   "date_format": "YYYY-MM-DD", "headers": [],
                   "header_map": hmap}])
    expect_error("missing declared file fails loudly", {},
                 [{"file": "nope.csv", "month": "2026-06",
                   "date_format": "YYYY-MM-DD", "headers": [],
                   "header_map": hmap}])
    expect_error("unknown date_format fails loudly",
                 {"a.csv": hdr + row},
                 [{"file": "a.csv", "month": "2026-06",
                   "date_format": "YYYY/MM/DD", "headers": [],
                   "header_map": hmap}])
    expect_error("duplicate headers fail loudly",
                 {"a.csv": "Order ID,Order ID,Date,Item,Category,Channel,"
                           "Qty,Unit Price (Rs),Amount\n"
                           "A1,A2,2026-06-05,Rice 5kg,Grocery,Counter,2,"
                           "Rs 100,Rs 200\n"})


def main():
    rows, quar, audit = recompute()
    net = round(sum(r["amount_pkr"] for r in rows), 2)
    gross = round(sum(r["amount_pkr"] for r in rows if r["qty"] > 0), 2)
    returns = round(sum(r["amount_pkr"] for r in rows if r["qty"] < 0), 2)
    sale = [r for r in rows if r["qty"] > 0]
    avg = round(gross / len(sale), 2) if sale else None
    s = json.loads((OUT / "powerquery_summary.json").read_text(encoding="utf-8"))

    # summary JSON vs independent recompute -- every field
    for key in ["files_read", "rows_in", "rows_out", "blank_rows_dropped",
                "duplicate_rows_dropped", "duplicate_conflicts",
                "blank_category_filled", "unit_price_derived",
                "amount_derived", "amount_mismatch_corrected",
                "rows_quarantined", "return_rows"]:
        check(f"audit.{key}", s["audit"].get(key) == audit[key],
              f"json {s['audit'].get(key)} vs recomputed {audit[key]}")
    close("net_revenue", s["net_revenue_pkr"], net)
    close("gross_revenue", s["gross_revenue_pkr"], gross)
    close("returns", s["returns_pkr"], returns)
    check("return_lines", s["return_lines"] == audit["return_rows"])
    close("avg_sale_line", s["avg_sale_line_pkr"], avg)
    check("net=gross+returns", abs(net - gross - returns) < 0.01)
    check("rows reconcile",
          audit["rows_in"] == audit["rows_out"] + audit["blank_rows_dropped"]
          + audit["duplicate_rows_dropped"] + audit["rows_quarantined"],
          str(dict(audit)))
    defects = sum(audit[k] for k in
                  ["blank_rows_dropped", "duplicate_rows_dropped",
                   "blank_category_filled", "unit_price_derived",
                   "amount_derived", "amount_mismatch_corrected",
                   "rows_quarantined"])
    check("defects_fixed_total", s["defects_fixed_total"] == defects,
          f"{s['defects_fixed_total']} vs {defects}")
    monthly = agg(rows, "month")
    prev = None
    for m in monthly:
        m["net_mom_pct"] = (None if prev is None or prev == 0 else
                            round(100.0 * (m["net_pkr"] - prev) / prev, 2))
        prev = m["net_pkr"]
    check("months", s["months"] == [m["month"] for m in monthly],
          str(s["months"]))
    expected = {"monthly": monthly,
                "category": sorted(agg(rows, "category"),
                                   key=lambda x: -x["net_pkr"]),
                "channel": sorted(agg(rows, "channel"),
                                  key=lambda x: -x["net_pkr"])}
    for label in ("category", "channel"):
        for g in expected[label]:
            g["share_pct"] = round(100.0 * g["net_pkr"] / net, 2) if net else None
    for label, key in [("monthly", "month"), ("category", "category"),
                       ("channel", "channel")]:
        check(f"{label} groups", [e[key] for e in s[label]]
              == [e[key] for e in expected[label]],
              f"{[e[key] for e in s[label]]} vs "
              f"{[e[key] for e in expected[label]]}")
        for entry, want in zip(s[label], expected[label]):
            for field in ("lines", "return_lines", "units_net"):
                check(f"{label}.{want[key]}.{field}",
                      entry[field] == want[field],
                      f"{entry[field]} vs {want[field]}")
            for field in ("gross_pkr", "returns_pkr", "net_pkr"):
                close(f"{label}.{want[key]}.{field}",
                      entry[field], want[field])
            if label == "monthly":
                check(f"monthly.{want[key]}.net_mom_pct",
                      entry["net_mom_pct"] == want["net_mom_pct"],
                      f"{entry['net_mom_pct']} vs {want['net_mom_pct']}")
            else:
                close(f"{label}.{want[key]}.share_pct",
                      entry["share_pct"], want["share_pct"], tol=0.001)
        close(f"{label} sums to net",
              round(sum(e["net_pkr"] for e in s[label]), 2), net)
    top = sorted(agg(rows, "product"), key=lambda x: -x["net_pkr"])[:10]
    check("top_products", len(s["top_products"]) == len(top))
    for entry, want in zip(s["top_products"], top):
        check(f"top.{want['product']}.name",
              entry["product"] == want["product"])
        for field in ("lines", "return_lines", "units_net"):
            check(f"top.{want['product']}.{field}",
                  entry[field] == want[field])
        for field in ("gross_pkr", "returns_pkr", "net_pkr"):
            close(f"top.{want['product']}.{field}", entry[field], want[field])
    want_reasons = sorted(
        ({"reason": r, "rows": n}
         for r, n in Counter(q["reason"] for q in quar).items()),
        key=lambda x: (-x["rows"], x["reason"]))
    check("quarantine_reasons", s["quarantine_reasons"] == want_reasons,
          f"{s['quarantine_reasons']} vs {want_reasons}")

    # cleaned / quarantine / monthly CSVs, cell by cell
    with (OUT / "cleaned_sales_SAMPLE.csv").open(newline="", encoding="utf-8") as fh:
        cleaned = list(csv.DictReader(fh))
    check("cleaned csv rows", len(cleaned) == len(rows))
    mismatches = 0
    for got, want in zip(cleaned, rows):
        for field in ("order_id", "sale_date", "month", "product",
                      "category", "channel", "source_file"):
            mismatches += got[field] != want[field]
        mismatches += int(got["qty"]) != want["qty"]
        mismatches += int(got["is_return"]) != want["is_return"]
        mismatches += abs(float(got["unit_price_pkr"])
                          - want["unit_price_pkr"]) > 0.001
        mismatches += abs(float(got["amount_pkr"])
                          - want["amount_pkr"]) > 0.001
    check("cleaned csv cellwise", mismatches == 0, f"{mismatches} cells differ")
    with (OUT / "quarantine_SAMPLE.csv").open(newline="", encoding="utf-8") as fh:
        qrows = list(csv.DictReader(fh))
    check("quarantine csv rows", len(qrows) == len(quar))
    check("quarantine csv cellwise", qrows == quar,
          "quarantine CSV differs from recomputed quarantine")
    with (OUT / "monthly_summary_SAMPLE.csv").open(newline="", encoding="utf-8") as fh:
        mrows = list(csv.DictReader(fh))
    check("monthly csv rows", len(mrows) == len(monthly))
    for got, want in zip(mrows, monthly):
        check(f"monthly csv {want['month']}",
              got["month"] == want["month"]
              and int(got["lines"]) == want["lines"]
              and int(got["return_lines"]) == want["return_lines"]
              and int(got["units_net"]) == want["units_net"]
              and abs(float(got["net_pkr"]) - want["net_pkr"]) < 0.01
              and abs(float(got["gross_pkr"]) - want["gross_pkr"]) < 0.01
              and abs(float(got["returns_pkr"]) - want["returns_pkr"]) < 0.01
              and ((got["net_mom_pct"] == "" and want["net_mom_pct"] is None)
                   or abs(float(got["net_mom_pct"])
                          - want["net_mom_pct"]) < 0.001),
              f"{got} vs {want}")

    # SQLite views + SQL query VALUES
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
        for view in ("v_monthly", "v_category", "v_channel"):
            close(f"db {view} net", con.execute(
                f"SELECT SUM(net_pkr) FROM {view}").fetchone()[0], net)
        sql = (ROOT / "sql" / "analysis_queries.sql").read_text(encoding="utf-8")
        queries = [q.strip() for q in sql.split(";") if "SELECT" in q.upper()]
        check("sql queries present", len(queries) >= 8, str(len(queries)))
        results = []
        for i, q in enumerate(queries, 1):
            try:
                results.append(con.execute(q).fetchall())
                ok, detail = True, ""
            except sqlite3.Error as e:
                results.append(None)
                ok, detail = False, str(e)
            check(f"sql query {i} runs", ok, detail)
        if len(results) >= 8 and all(r is not None for r in results[:8]):
            q1 = results[0][0]
            check("sql q1 lines/returns",
                  q1[0] == len(rows) and q1[1] == audit["return_rows"], str(q1))
            close("sql q1 gross", q1[2], gross)
            close("sql q1 returns", q1[3], returns)
            close("sql q1 net", q1[4], net)
            close("sql q1 avg", q1[5], avg)
            check("sql q2 months", [r[0] for r in results[1]]
                  == [m["month"] for m in monthly])
            for r, m in zip(results[1], monthly):
                close(f"sql q2 {m['month']} net", r[5], m["net_pkr"])
                check(f"sql q2 {m['month']} mom",
                      (r[6] is None and m["net_mom_pct"] is None)
                      or abs(r[6] - m["net_mom_pct"]) < 0.001,
                      f"{r[6]} vs {m['net_mom_pct']}")
            for qi, label, key in [(2, "category", "category"),
                                   (3, "channel", "channel")]:
                check(f"sql q{qi+1} {label} order",
                      [r[0] for r in results[qi]]
                      == [e[key] for e in expected[label]])
                for r, e in zip(results[qi], expected[label]):
                    close(f"sql q{qi+1} {e[key]} net", r[3], e["net_pkr"])
                    close(f"sql q{qi+1} {e[key]} share", r[4],
                          e["share_pct"], tol=0.001)
            check("sql q5 top product",
                  results[4][0][0] == top[0]["product"]
                  and abs(results[4][0][4] - top[0]["net_pkr"]) < 0.01,
                  str(results[4][0]))
            check("sql q7 reasons",
                  [(r[0], r[1]) for r in results[6]]
                  == [(e["reason"], e["rows"]) for e in want_reasons],
                  str(results[6]))
            close("sql q8 difference", results[7][0][2], 0.0)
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
        errors = [f"{ws.title}!{c.coordinate}={c.value}"
                  for ws in rw.worksheets for row in ws.iter_rows()
                  for c in row if isinstance(c.value, str)
                  and c.value.startswith("#")]
        check("recalc zero formula errors", not errors, str(errors[:5]))
        rd = rw["Dashboard"]
        close("recalc net", rd["B4"].value, net)
        close("recalc gross", rd["B5"].value, gross)
        close("recalc returns", rd["B6"].value, returns)
        check("recalc lines", rd["B7"].value == len(rows), str(rd["B7"].value))
        check("recalc return lines", rd["B8"].value == audit["return_rows"])
        close("recalc return pct", rd["B9"].value,
              audit["return_rows"] / len(rows), tol=0.0001)
        close("recalc avg line", rd["B10"].value, avg, tol=0.01)
        check("recalc units", rd["B11"].value
              == sum(r["qty"] for r in rows), str(rd["B11"].value))
        check("recalc months", rd["B12"].value == len(monthly))
        check("recalc rows in", rd["B13"].value == audit["rows_in"])
        check("recalc defects", rd["B14"].value == defects)
        for sheet, label, key in [("Monthly_Trend", "monthly", "month"),
                                  ("Category_Pivot", "category", "category"),
                                  ("Channel_Pivot", "channel", "channel")]:
            ws = rw[sheet]
            for i, e in enumerate(expected[label]):
                r = 4 + i
                check(f"recalc {sheet} {e[key]} label",
                      ws.cell(row=r, column=1).value == e[key])
                check(f"recalc {sheet} {e[key]} lines",
                      ws.cell(row=r, column=2).value == e["lines"])
                check(f"recalc {sheet} {e[key]} return lines",
                      ws.cell(row=r, column=3).value == e["return_lines"])
                check(f"recalc {sheet} {e[key]} units",
                      ws.cell(row=r, column=4).value == e["units_net"])
                close(f"recalc {sheet} {e[key]} gross",
                      ws.cell(row=r, column=5).value, e["gross_pkr"])
                close(f"recalc {sheet} {e[key]} returns",
                      ws.cell(row=r, column=6).value, e["returns_pkr"])
                close(f"recalc {sheet} {e[key]} net",
                      ws.cell(row=r, column=7).value, e["net_pkr"])
                close(f"recalc {sheet} {e[key]} share",
                      ws.cell(row=r, column=8).value,
                      e["net_pkr"] / net if net else 0, tol=0.0001)
            total_row = 4 + len(expected[label])
            check(f"recalc {sheet} TOTAL label",
                  ws.cell(row=total_row, column=1).value == "TOTAL")
            check(f"recalc {sheet} TOTAL lines",
                  ws.cell(row=total_row, column=2).value == len(rows))
            close(f"recalc {sheet} TOTAL net",
                  ws.cell(row=total_row, column=7).value, net)
        dq = rw["Data_Quality"]
        ledger = {dq.cell(row=r, column=1).value:
                  dq.cell(row=r, column=2).value
                  for r in range(4, 40)
                  if dq.cell(row=r, column=1).value}
        for label, want in [
                ("Files combined", audit["files_read"]),
                ("Rows in (incl. blank rows)", audit["rows_in"]),
                ("Blank rows dropped", audit["blank_rows_dropped"]),
                ("Duplicate rows dropped", audit["duplicate_rows_dropped"]),
                ("Blank categories filled", audit["blank_category_filled"]),
                ("Unit prices derived", audit["unit_price_derived"]),
                ("Amounts derived", audit["amount_derived"]),
                ("Duplicate conflicts", audit["duplicate_conflicts"]),
                ("Amounts corrected", audit["amount_mismatch_corrected"]),
                ("Rows quarantined", audit["rows_quarantined"]),
                ("Clean rows out", audit["rows_out"]),
                ("Return lines (kept, negative)", audit["return_rows"])]:
            check(f"recalc ledger {label}", ledger.get(label) == want,
                  f"{ledger.get(label)} vs {want}")
        for e in want_reasons:
            check(f"recalc ledger reason {e['reason']}",
                  ledger.get(e["reason"]) == e["rows"])

    # PDF + README numbers (computed needles, not typed ones)
    text = pdf_text(OUT / "powerquery_report_SAMPLE.pdf")
    pdf_needles = [f"{net:,.0f}", f"{gross:,.0f}", f"{audit['rows_in']:,}",
                   f"{audit['rows_out']:,}", f"{defects}",
                   "SAMPLE", "not executed in Excel"]
    pdf_needles += [f"{m['net_pkr']:,.0f}" for m in monthly]
    pdf_needles += [f"{e['net_pkr']:,.0f}" for e in expected["category"]]
    pdf_needles += [f"{e['net_pkr']:,.0f}" for e in expected["channel"]]
    pdf_needles += [str(audit[k]) for k in
                    ("duplicate_rows_dropped", "blank_category_filled",
                     "rows_quarantined", "blank_rows_dropped",
                     "unit_price_derived", "amount_mismatch_corrected")]
    for needle in pdf_needles:
        check(f"pdf contains {needle!r}", needle in text)
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    readme_needles = [f"{net:,.0f}", f"{gross:,.0f}",
                      f"{abs(returns):,.0f}", f"{audit['rows_in']:,}",
                      f"{audit['rows_out']:,}", f"{defects}",
                      f"{avg:,.0f}", "Kohat General Traders",
                      "NOT executed in Excel", "SAMPLE",
                      top[0]["product"], f"{top[0]['net_pkr']:,.0f}"]
    readme_needles += [f"{m['net_pkr']:,.0f}" for m in monthly]
    readme_needles += [f"{e['net_pkr']:,.0f}" for e in expected["category"]]
    readme_needles += [f"{e['net_pkr']:,.0f}" for e in expected["channel"]]
    for needle in readme_needles:
        check(f"readme contains {needle!r}", needle in readme)

    # Power Query M files: required steps present, honesty stated.
    # (The M code cannot run here -- no Excel -- so these checks
    # verify the specification steps exist in the text; the Python
    # twin above is the executed proof.)
    pq = {p.name: p.read_text(encoding="utf-8")
          for p in (ROOT / "powerquery").glob("*.pq")}
    check("5 pq files", len(pq) == 5, str(sorted(pq)))
    required = {
        "fnCleanMonth.pq": ["HeaderMap", "Csv.Document", "ParseMoney",
                            "ParseQty", "Date.FromText", "ChannelMap",
                            "ProductCategory", "price_unparseable",
                            "amount_unparseable", "lookup_category",
                            "Number.Mod"],
        "SalesFolderCombine.pq": ["Folder.Files", "fnCleanMonth",
                                  "Table.Combine", "date_format",
                                  "Manifest mismatch"],
        "SalesClean.pq": ["Table.Distinct", "order_id",
                          "unit_price] > 0",
                          "lookup_category"],
        "SalesQuarantine.pq": ["reason", "missing order_id",
                               "unparseable date",
                               "unparseable unit price",
                               "non-positive unit price",
                               "category contradicts product lookup",
                               "unknown channel"],
        "DataQuality.pq": ["rows_quarantined", "duplicates_dropped",
                           "net_revenue_pkr"],
    }
    for fname, needles in required.items():
        for needle in needles:
            check(f"{fname} has {needle}", needle in pq.get(fname, ""))
        check(f"{fname} honesty note",
              "NOT executed in Excel" in re.sub(
                  r"\s+", " ", pq.get(fname, "").replace("//", " ")))
    lic = (ROOT / "LICENSE").read_bytes()
    blob = hashlib.sha1(b"blob " + str(len(lic)).encode()
                        + b"\0" + lic).hexdigest()
    check("LICENSE canonical blob",
          blob == "c21c637a14c63a8fe8985918596cba936c88f949", blob)
    for chart in ["monthly_revenue.png", "category_revenue.png",
                  "channel_revenue.png", "defects_fixed.png"]:
        p = OUT / chart
        check(f"chart {chart}", p.exists() and p.stat().st_size > 5000)

    regressions()

    print(f"\n{CHECKS} checks, {len(FAILURES)} failures")
    if FAILURES:
        print("FAILURES:\n" + "\n".join(FAILURES))
        sys.exit(1)
    print("All checks passed.")


if __name__ == "__main__":
    main()
