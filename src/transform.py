#!/usr/bin/env python3
"""The cleaning transformations, implemented in Python (P49 proof).

This module is the executable twin of powerquery/*.pq. The M code
is written to the same specification but was NOT executed in Excel
(no Excel on the build machine); this Python implementation runs
the identical steps so every output number is proven, and
src/checks.py recomputes them a second, independent way.

Steps (same order as the M queries):
 1. read every monthly file listed in data_manifest.json (a CSV in
    the folder that the manifest does not declare is an error, not
    a silent skip -- its date format would be a guess)
 2. map each file's headers to canonical names (extra columns
    dropped; a declared header missing from the file is an error,
    so a renamed column fails loudly instead of quarantining
    every row)
 3. drop rows whose canonical fields are all blank
 4. trim/case-normalise text; map channel synonyms to canonical
 5. parse dates with the file's declared format (never guessed --
    03/04/2026 is 3 Apr in the DD/MM file and 4 Mar in the MM/DD file)
 6. parse money text ("Rs 1,200", "PKR 1,200.00", "(Rs 450)") to
    numbers (strict: no inf/nan/scientific notation)
 7. parse qty text ("2 pcs") to integers; negative qty = return
 8. fill blank category from the product->category lookup (product
    match is case-insensitive); a stated category that contradicts
    the lookup for a known product quarantines the row
 9. derive a blank unit price from amount/qty, or a blank amount
    from qty*unit_price; recompute amount as qty*unit_price and
    flag rows whose stated amount disagreed. Garbage (non-blank,
    unparseable) price/amount text quarantines -- only blanks are
    derived. A stated unit price of zero or less quarantines.
10. quarantine rows that cannot be trusted (missing order_id,
    unparseable date, zero qty, unknown product with no category,
    unknown channel, ...)
11. dedupe on order_id across the whole append (exact re-exports
    and the November file re-sending October rows); a duplicate
    whose values conflict with the kept row is counted separately
    in the audit (duplicate_conflicts) so it is never silent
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
# case-insensitive product lookup -> (canonical product, category)
PRODUCT_LOOKUP = {name.casefold(): (name, cat)
                  for name, cat in PRODUCT_CATEGORY.items()}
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

MONEY_RE = re.compile(r"^\d+(\.\d+)?$")


def parse_money(text):
    """'Rs 1,200' / 'PKR 1,200.00' / '(Rs 450)' / '-Rs 450' -> float or None.

    Strict: after the optional currency prefix and sign, only digits
    with an optional decimal part. 'inf', 'nan', '1e5', '1.2.3' and
    other garbage return None instead of becoming numbers.
    """
    if text is None:
        return None
    s = str(text).strip()
    if not s:
        return None
    neg = False
    if s.startswith("(") and s.endswith(")"):
        neg, s = True, s[1:-1].strip()
    signed = False
    if s.startswith("-"):
        neg, signed, s = True, True, s[1:].strip()
    s = re.sub(r"(?i)^(rs\.?|pkr)\s*", "", s).strip()
    s = re.sub(r"(?i)\s*(rs\.?|pkr)$", "", s).strip()
    if s.startswith("-") and not signed:  # 'Rs -450'
        neg, s = True, s[1:].strip()
    s = s.replace(",", "")
    if not MONEY_RE.match(s):
        return None
    v = float(s)
    return -v if neg else v


def parse_qty(text):
    if text is None:
        return None
    m = re.match(r"^\s*([+-]?\d+)\s*(pcs)?\s*$", str(text), re.I)
    return int(m.group(1)) if m else None


def _load_manifest(raw_dir):
    path = raw_dir / "data_manifest.json"
    if not path.exists():
        raise ValueError(f"manifest not found: {path}")
    try:
        manifest = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as e:
        raise ValueError(f"manifest is not valid JSON: {path} ({e})") from e
    files = manifest.get("files")
    if not files:
        raise ValueError("manifest declares no files")
    names = [spec.get("file") for spec in files]
    if len(set(names)) != len(names):
        raise ValueError(f"manifest lists a file twice: {names}")
    for spec in files:
        if spec.get("date_format") not in DATE_FORMATS:
            raise ValueError(
                f"{spec.get('file')}: unknown date_format "
                f"{spec.get('date_format')!r} (declare one of "
                f"{sorted(DATE_FORMATS)})")
        mapped = set(spec.get("header_map", {}).values())
        unknown = mapped - set(CANONICAL) - {"notes"}
        if unknown:
            raise ValueError(
                f"{spec['file']}: header_map maps to unknown fields "
                f"{sorted(unknown)}")
    # A CSV in the folder that the manifest does not declare would
    # need a guessed date format -- refuse loudly instead of
    # silently skipping a month of sales.
    declared = set(names)
    extra = sorted(p.name for p in raw_dir.glob("*.csv")
                   if p.name not in declared)
    if extra:
        raise ValueError(
            f"CSV files in {raw_dir} are not declared in the manifest "
            f"(add each with its date format, or remove it): {extra}")
    return manifest


def clean_all(raw_dir=RAW):
    """Return (clean_rows, quarantine_rows, audit Counter).

    Raises ValueError with a one-line message on structural input
    problems (missing/undeclared file, renamed header, bad
    manifest) so callers can fail cleanly without touching the
    previously built database or outputs.
    """
    raw_dir = Path(raw_dir)
    manifest = _load_manifest(raw_dir)
    audit = Counter()
    clean, quarantine, seen = [], [], {}

    for spec in manifest["files"]:
        audit["files_read"] += 1
        header_map = spec["header_map"]
        dfmt = DATE_FORMATS[spec["date_format"]]
        path = raw_dir / spec["file"]
        if not path.exists():
            raise ValueError(f"declared file not found: {path}")
        # utf-8-sig: Excel exports often carry a BOM, which would
        # otherwise rename the first header and quarantine every row
        with path.open(newline="", encoding="utf-8-sig") as fh:
            reader = csv.DictReader(fh)
            headers = reader.fieldnames or []
            if len(set(headers)) != len(headers):
                raise ValueError(
                    f"{spec['file']}: duplicate header names {headers}")
            missing = [h for h in header_map if h not in headers]
            if missing:
                raise ValueError(
                    f"{spec['file']}: declared headers missing from "
                    f"file (renamed column?): {missing}")
            for raw in reader:
                audit["rows_in"] += 1
                # missing canonical columns become blank and fail
                # quarantine checks downstream, loudly (method.md)
                rec = {field: "" for field in CANONICAL}
                rec.update({field: (raw.get(header) or "").strip()
                            for header, field in header_map.items()
                            if field in CANONICAL})
                rec["source_file"] = spec["file"]
                if all(not rec[field] for field in CANONICAL):
                    audit["blank_rows_dropped"] += 1
                    continue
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
                if rec["unit_price"] and unit_price is None:
                    reason = reason or "unparseable unit price"
                elif unit_price is not None and unit_price <= 0:
                    reason = reason or "non-positive unit price"
                if rec["amount"] and stated_amount is None:
                    reason = reason or "unparseable amount"
                elif stated_amount is None and unit_price is None:
                    reason = reason or "unparseable amount"

                canonical_product, lookup_category = PRODUCT_LOOKUP.get(
                    rec["product"].casefold(), (rec["product"], ""))
                category = rec["category"].strip().title()
                filled_category = False
                if not category:
                    category = lookup_category
                    filled_category = bool(category)
                    if not category:
                        reason = reason or "unknown product, blank category"
                elif lookup_category and category != lookup_category:
                    reason = reason or "category contradicts product lookup"
                channel = CHANNEL_MAP.get(rec["channel"].strip().lower())
                if channel is None:
                    reason = reason or "unknown channel"

                if reason:
                    audit["rows_quarantined"] += 1
                    quarantine.append({**rec, "reason": reason})
                    continue
                if rec["order_id"] in seen:
                    audit["duplicate_rows_dropped"] += 1
                    kept_product, kept_qty, kept_price, kept_stated = \
                        seen[rec["order_id"]]
                    if (kept_product != canonical_product
                            or kept_qty != qty
                            or (unit_price is not None
                                and kept_price is not None
                                and abs(kept_price - unit_price) > 0.01)
                            or (stated_amount is not None
                                and kept_stated is not None
                                and abs(kept_stated - stated_amount) > 0.01)):
                        audit["duplicate_conflicts"] += 1
                    continue
                if filled_category:
                    audit["blank_category_filled"] += 1

                if unit_price is None:
                    unit_price = round(abs(stated_amount) / abs(qty), 2)
                    audit["unit_price_derived"] += 1
                amount = round(qty * unit_price, 2)
                if stated_amount is None:
                    audit["amount_derived"] += 1
                elif abs(amount - stated_amount) > 0.01:
                    audit["amount_mismatch_corrected"] += 1
                if qty < 0:
                    audit["return_rows"] += 1
                row = {
                    "order_id": rec["order_id"],
                    "sale_date": sale_date.isoformat(),
                    "month": sale_date.isoformat()[:7],
                    "product": canonical_product,
                    "category": category,
                    "channel": channel,
                    "qty": qty,
                    "unit_price_pkr": unit_price,
                    "amount_pkr": amount,
                    "is_return": 1 if qty < 0 else 0,
                    "source_file": spec["file"],
                }
                seen[rec["order_id"]] = (canonical_product, qty,
                                         unit_price, stated_amount)
                clean.append(row)
    clean.sort(key=lambda r: (r["sale_date"], r["order_id"]))
    audit["rows_out"] = len(clean)
    # audit keys are always present so consumers never KeyError
    for key in ("blank_rows_dropped", "duplicate_rows_dropped",
                "duplicate_conflicts", "blank_category_filled",
                "unit_price_derived", "amount_derived",
                "amount_mismatch_corrected", "rows_quarantined",
                "return_rows"):
        audit[key] += 0
    return clean, quarantine, audit


if __name__ == "__main__":
    clean, quarantine, audit = clean_all()
    for k in sorted(audit):
        print(f"{k}: {audit[k]}")
    print(f"net revenue PKR {sum(r['amount_pkr'] for r in clean):,.2f}")
