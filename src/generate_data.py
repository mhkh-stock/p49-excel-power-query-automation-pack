#!/usr/bin/env python3
"""Generate the P49 SAMPLE messy monthly sales files (seed 49).

Kohat General Traders is a fictional store. Six monthly CSVs
(2026-06 .. 2026-11) each arrive the way real shop exports do:
different column names and order, different date formats, money as
text ("Rs 1,200"), exact duplicate rows, negative returns, blank
categories, channel synonyms, blank rows and a few broken rows.
One month (Nov) also re-sends 8 October rows, the classic
"same file attached twice" accident.

The per-file format declarations the cleaner is allowed to read are
written to data/raw/data_manifest.json. Planted-defect counts are
NOT written anywhere the cleaner reads; src/checks.py recounts them
from the raw files.

Run: python3 src/generate_data.py
Outputs: data/raw/sales_YYYY-MM_SAMPLE.csv (x6), data_manifest.json
"""
import csv
import json
import random
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
SEED = 49

# product -> (category, base unit price PKR)
CATALOGUE = {
    "Atta 10kg": ("Grocery", 1450), "Rice 5kg": ("Grocery", 1650),
    "Sugar 1kg": ("Grocery", 175), "Cooking Oil 1L": ("Grocery", 560),
    "Daal Chana 1kg": ("Grocery", 340),
    "Tea 950g": ("Beverages", 1180), "Soft Drink 1.5L": ("Beverages", 190),
    "Juice 1L": ("Beverages", 320),
    "Detergent 1kg": ("Household", 620), "Soap 3-pack": ("Household", 280),
    "Dishwash Liquid": ("Household", 240),
    "Shampoo 340ml": ("Personal Care", 540), "Toothpaste": ("Personal Care", 260),
    "Hand Wash": ("Personal Care", 310),
    "Biscuits Family Pack": ("Snacks", 220), "Chips Large": ("Snacks", 150),
    "Namkeen 400g": ("Snacks", 380),
    "Milk 1L": ("Dairy", 210), "Yogurt 500g": ("Dairy", 180),
    "Butter 200g": ("Dairy", 460),
}
PRODUCTS = list(CATALOGUE)
CHANNELS = ["In-store", "WhatsApp", "Online"]
CHANNEL_WEIGHTS = [0.62, 0.23, 0.15]
# raw spellings each month's exporter uses for the canonical channel
CHANNEL_RAW = {
    "2026-06": {"In-store": "Counter", "WhatsApp": "WhatsApp", "Online": "Online"},
    "2026-07": {"In-store": "Walk-in", "WhatsApp": "WA", "Online": "Web"},
    "2026-08": {"In-store": "Shop", "WhatsApp": "WhatsApp Order", "Online": "online"},
    "2026-09": {"In-store": "In-store", "WhatsApp": "WhatsApp", "Online": "Online"},
    "2026-10": {"In-store": "counter ", "WhatsApp": "wa", "Online": "ONLINE"},
    "2026-11": {"In-store": "Retail", "WhatsApp": "WhatsApp", "Online": "E-store"},
}

# month -> (headers in file order, canonical field per header,
#           strftime for dates, money style, qty style, base rows)
MONTHS = {
    "2026-06": (["Order ID", "Date", "Item", "Category", "Channel", "Qty",
                 "Unit Price (Rs)", "Amount"],
                ["order_id", "sale_date", "product", "category", "channel",
                 "qty", "unit_price", "amount"], "%Y-%m-%d", "rs", "plain", 205),
    "2026-07": (["amount_pkr", "qty_sold", "product_name", "sale_dt",
                 "channel_name", "cat", "unit_price", "invoice_no"],
                ["amount", "qty", "product", "sale_date", "channel",
                 "category", "unit_price", "order_id"], "%d/%m/%Y", "plain", "plain", 218),
    "2026-08": (["Bill No", "Bill Date", "Product", "Dept", "Sale Type",
                 "Quantity", "Rate", "Total (Rs)"],
                ["order_id", "sale_date", "product", "category", "channel",
                 "qty", "unit_price", "amount"], "%d-%b-%Y", "paren", "plain", 231),
    "2026-09": (["order_id", "txn_date", "sku_name", "category", "channel",
                 "units", "price_pkr", "line_total_pkr", "Notes"],
                ["order_id", "sale_date", "product", "category", "channel",
                 "qty", "unit_price", "amount", "notes"], "%m/%d/%Y", "pkr2", "plain", 244),
    "2026-10": (["Invoice", "Dated", "Item Name", "Group", "Medium",
                 "Qty (pcs)", "Price", "Net Amount"],
                ["order_id", "sale_date", "product", "category", "channel",
                 "qty", "unit_price", "amount"], "%d.%m.%Y", "rs2", "pcs", 257),
    "2026-11": (["ID", "Sale Date", "Product Name", "Category", "Channel",
                 "Quantity Sold", "Unit Price PKR", "Amount PKR"],
                ["order_id", "sale_date", "product", "category", "channel",
                 "qty", "unit_price", "amount"], "%d %b %Y", "plain2", "plain", 272),
}
DATE_FORMAT_LABEL = {"2026-06": "YYYY-MM-DD", "2026-07": "DD/MM/YYYY",
                     "2026-08": "DD-Mon-YYYY", "2026-09": "MM/DD/YYYY",
                     "2026-10": "DD.MM.YYYY", "2026-11": "DD Mon YYYY"}


def money(value, style):
    neg = value < 0
    v = abs(value)
    if style == "rs":
        s = f"Rs {v:,}"
    elif style == "paren":
        s = f"Rs {v:,}"
        return f"({s})" if neg else s
    elif style == "pkr2":
        s = f"PKR {v:,.2f}"
    elif style == "rs2":
        s = f"Rs. {v:,.2f}"
    elif style == "plain2":
        s = f"{v:,.2f}"
    else:
        s = str(v)
    return f"-{s}" if neg else s


def main():
    rng = random.Random(SEED)
    RAW.mkdir(parents=True, exist_ok=True)
    manifest = {"store": "Kohat General Traders (SAMPLE, fictional)",
                "seed": SEED, "files": []}
    october_rows = None

    for month, (headers, fields, dfmt, mstyle, qstyle, n_base) in MONTHS.items():
        year, mon = int(month[:4]), int(month[5:7])
        rows = []
        for i in range(1, n_base + 1):
            product = rng.choice(PRODUCTS)
            category, base_price = CATALOGUE[product]
            price = int(round(base_price * rng.uniform(0.97, 1.05) / 5.0) * 5)
            is_return = rng.random() < 0.03
            qty = rng.randint(1, 6)
            if is_return:
                qty = -rng.randint(1, 3)
            amount = qty * price
            day = rng.randint(1, 28)
            rec = {
                "order_id": f"KGT-{year}{mon:02d}-{i:04d}",
                "sale_date": date(year, mon, day).strftime(dfmt),
                "product": product,
                "category": category,
                "channel": CHANNEL_RAW[month][
                    rng.choices(CHANNELS, CHANNEL_WEIGHTS)[0]],
                "qty": f"{qty} pcs" if qstyle == "pcs" else str(qty),
                "unit_price": money(price, mstyle),
                "amount": money(amount, mstyle),
                "notes": rng.choice(["", "", "regular", "paid cash", "credit"]),
            }
            # planted defects (rates chosen so every type appears monthly)
            r = rng.random()
            if r < 0.04:
                rec["category"] = ""                      # blank category
            elif r < 0.14:
                rec["category"] = rng.choice(
                    [category.upper(), f" {category.lower()} ", category.title()])
            if rng.random() < 0.02:
                rec["unit_price"] = ""                    # price missing, amount present
            elif rng.random() < 0.02:
                rec["amount"] = money(amount + rng.choice([-50, 50, 100]), mstyle)
            rows.append(rec)

        # exact duplicates appended at the end (re-exported block)
        dupes = [dict(r) for r in rng.sample(rows, 6)]
        rows.extend(dupes)
        # broken rows -> quarantine: bad date, zero qty, missing id,
        # unknown product with blank category
        bad = []
        b = dict(rows[0]); b.update(order_id=f"KGT-{year}{mon:02d}-9001",
                                    sale_date="32/13/2026"); bad.append(b)
        b = dict(rows[1]); b.update(order_id=f"KGT-{year}{mon:02d}-9002",
                                    qty="0 pcs" if qstyle == "pcs" else "0",
                                    amount=money(0, mstyle)); bad.append(b)
        b = dict(rows[2]); b.update(order_id=""); bad.append(b)
        b = dict(rows[3]); b.update(order_id=f"KGT-{year}{mon:02d}-9004",
                                    product="Mystery Item X", category="")
        bad.append(b)
        rows.extend(bad)
        if month == "2026-10":
            october_rows = [dict(r) for r in rows[:8]]
        if month == "2026-11" and october_rows:
            # November file re-sends 8 October rows verbatim, in
            # November's column layout but with October values/dates
            # re-expressed in November formats is NOT what happens in
            # real life -- the rows keep October ids, so dedupe on
            # order_id must catch them across the append.
            for r in october_rows:
                rec = dict(r)
                rec["sale_date"] = date(2026, 10, rng.randint(1, 28)).strftime(dfmt)
                rows.append(rec)

        rng.shuffle(rows)
        path = RAW / f"sales_{month}_SAMPLE.csv"
        with path.open("w", newline="", encoding="utf-8") as fh:
            w = csv.writer(fh)
            w.writerow(headers)
            blank_at = {len(rows) // 4, len(rows) // 2, 3 * len(rows) // 4}
            for idx, rec in enumerate(rows):
                if idx in blank_at:
                    w.writerow([""] * len(headers))       # blank row
                w.writerow([rec[f] for f in fields])
        manifest["files"].append({
            "file": path.name, "month": month,
            "date_format": DATE_FORMAT_LABEL[month],
            "headers": headers,
            "header_map": dict(zip(headers, fields)),
        })
        print(f"wrote {path.name}: {len(rows)} data rows + 3 blank rows")

    (RAW / "data_manifest.json").write_text(
        json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print("wrote data_manifest.json")


if __name__ == "__main__":
    main()
