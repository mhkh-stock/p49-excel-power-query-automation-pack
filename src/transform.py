#!/usr/bin/env python3
"""The cleaning transformations, implemented in Python (P49 proof).

This module is the executable twin of powerquery/*.pq. The M code
is written to the same specification but was NOT executed in Excel
(no Excel on the build machine); this Python implementation runs
the identical steps so every output number is proven, and
src/checks.py recomputes them a second, independent way.

Steps (same order as the M queries):
 1. read every monthly file listed in data_manifest.json
 2. map each file's headers to canonical names (extra columns dropped)
 3. drop fully blank rows
 4. trim/case-normalise text; map channel synonyms to canonical
 5. parse dates with the file's declared format (never guessed --
    03/04/2026 is 3 Apr in the DD/MM file and 4 Mar in the MM/DD file)
 6. parse money text ("Rs 1,200", "PKR 1,200.00", "(Rs 450)") to numbers
 7. parse qty text ("2 pcs") to integers; negative qty = return
 8. fill blank category from the product->category lookup
 9. derive a missing unit price from amount/qty; recompute amount as
    qty*unit_price and flag rows whose stated amount disagreed
10. quarantine rows that cannot be trusted (missing order_id,
    unparseable date, zero qty, unknown product with no category)
11. dedupe on order_id across the whole append (exact re-exports
    and the November file re-sending October rows)
"""
import csv
import json
import re
from collections import Counter
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"

PRODUCT_CATEGORY = {
    "Atta 10kg": "Grocery", "Rice 5kg": "Grocery", "Sugar 1kg": "Grocery",
    "Cooking Oil 1L": "Grocery", "Daal Chana 1kg": "Grocery",
    "Tea 950g": "Beverages", "Soft Drink 1.5L": "Beverages", "Juice 1L": "Beverages",
    "Detergent 1kg": "Household", "Soap 3-pack": "Household",
    "Dishwash Liquid": "Household",
    "Shampoo 340ml": "Personal Care",
    "Toothpaste": "Personal Care", "Hand Wash": "Personal Care",
    "Biscuits Family Pack": "Snacks", "Chips Large": "Snacks",
    "Namkeen 400g": "Snacks",
    "Milk 1L": "Dairy", "Yogurt 500g": "Dairy", "Butter 200g": "Dairy",
}
CHANNEL_MAP = {
    "counter": "In-store", "walk-in": "In-store", "shop": "In-store",
    "in-store": "In-store", "retail": "In-store",
    "whatsapp": "WhatsApp", "wa": "WhatsApp", "whatsapp order": "WhatsApp",
    "online": "Online", "web": "Online", "e-store": "Online",
}
DATE_FORMATS = {"YYYY-MM-DD": "%Y-%m-%d", "DD/MM/YYYY": "%d/%m/%Y",
                "DD-Mon-YYYY": "%d-%b-%Y", "MM/DD/YYYY": "%m/%d/%Y",
                "DD.MM.YYYY": "%d.%m.%Y", "DD Mon YYYY": "%d %b %Y"}
CANONICAL = ["order_id", "sale_date", "product", "category", "channel",
             "qty", "unit_price", "amount"]


def parse_money(text):
    """'Rs 1,200' / 'PKR 1,200.00' / '(Rs 450)' / '-Rs 450' -> float or None."""
    if text is None:
        return None
    s = str(text).strip()
    if not s:
        return None
    neg = False
    if s.startswith("(") and s.endswith(")"):
        neg, s = True, s[1:-1].strip()
    if s.startswith("-"):
        neg, s = True, s[1:].strip()
    s = re.sub(r"(?i)^(rs\.?|pkr)\s*", "", s).replace(",", "").strip()
    try:
        v = float(s)
    except ValueError:
        return None
    return -v if neg else v


def parse_qty(text):
    if text is None:
        return None
    m = re.match(r"^\s*(-?\d+)\s*(pcs)?\s*$", str(text), re.I)
    return int(m.group(1)) if m else None


def clean_all(raw_dir=RAW):
    """Return (clean_rows, quarantine_rows, audit Counter)."""
    manifest = json.loads((raw_dir / "data_manifest.json").read_text(encoding="utf-8"))
    audit = Counter()
    clean, quarantine, seen_ids = [], [], set()

    for spec in manifest["files"]:
        audit["files_read"] += 1
        header_map = spec["header_map"]
        dfmt = DATE_FORMATS[spec["date_format"]]
        with (raw_dir / spec["file"]).open(newline="", encoding="utf-8") as fh:
            reader = csv.DictReader(fh)
            for raw in reader:
                audit["rows_in"] += 1
                if all(not (v or "").strip() for v in raw.values()):
                    audit["blank_rows_dropped"] += 1
                    continue
                rec = {field: (raw.get(header) or "").strip()
                       for header, field in header_map.items()
                       if field in CANONICAL}
                rec["source_file"] = spec["file"]
                reason = None

                if not rec["order_id"]:
                    reason = "missing order_id"
                try:
                    sale_date = datetime.strptime(rec["sale_date"], dfmt).date()
                except ValueError:
                    sale_date = None
                    reason = reason or "unparseable date"
                qty = parse_qty(rec["qty"])
                if qty is None:
                    reason = reason or "unparseable qty"
                elif qty == 0:
                    reason = reason or "zero qty"
                unit_price = parse_money(rec["unit_price"])
                stated_amount = parse_money(rec["amount"])
                if stated_amount is None:
                    reason = reason or "unparseable amount"

                category = rec["category"].strip().title()
                filled_category = False
                if not category:
                    category = PRODUCT_CATEGORY.get(rec["product"], "")
                    filled_category = bool(category)
                    if not category:
                        reason = reason or "unknown product, blank category"
                channel = CHANNEL_MAP.get(rec["channel"].strip().lower())
                if channel is None:
                    reason = reason or f"unknown channel: {rec['channel']!r}"

                if reason:
                    audit["rows_quarantined"] += 1
                    quarantine.append({**rec, "reason": reason})
                    continue
                if rec["order_id"] in seen_ids:
                    audit["duplicate_rows_dropped"] += 1
                    continue
                seen_ids.add(rec["order_id"])
                if filled_category:
                    audit["blank_category_filled"] += 1

                if unit_price is None:
                    unit_price = round(abs(stated_amount) / abs(qty), 2)
                    audit["unit_price_derived"] += 1
                amount = round(qty * unit_price, 2)
                if abs(amount - stated_amount) > 0.01:
                    audit["amount_mismatch_corrected"] += 1
                if qty < 0:
                    audit["return_rows"] += 1
                clean.append({
                    "order_id": rec["order_id"],
                    "sale_date": sale_date.isoformat(),
                    "month": sale_date.isoformat()[:7],
                    "product": rec["product"],
                    "category": category,
                    "channel": channel,
                    "qty": qty,
                    "unit_price_pkr": unit_price,
                    "amount_pkr": amount,
                    "is_return": 1 if qty < 0 else 0,
                    "source_file": spec["file"],
                })
    clean.sort(key=lambda r: (r["sale_date"], r["order_id"]))
    audit["rows_out"] = len(clean)
    return clean, quarantine, audit


if __name__ == "__main__":
    clean, quarantine, audit = clean_all()
    for k in sorted(audit):
        print(f"{k}: {audit[k]}")
    print(f"net revenue PKR {sum(r['amount_pkr'] for r in clean):,.2f}")
