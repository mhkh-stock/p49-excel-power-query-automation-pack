#!/usr/bin/env python3
"""Compute headline numbers and write the CSV/JSON outputs (P49).

Reads the cleaned rows from src/transform.py, aggregates monthly /
category / channel, and writes:
  outputs/cleaned_sales_SAMPLE.csv
  outputs/quarantine_SAMPLE.csv
  outputs/monthly_summary_SAMPLE.csv
  outputs/powerquery_summary.json   (every other file reads this)

Run: python3 src/analysis.py
"""
import csv
import json
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from transform import clean_all  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "outputs"


def agg(rows, key):
    groups = defaultdict(list)
    for r in rows:
        groups[r[key]].append(r)
    result = []
    for name in sorted(groups):
        g = groups[name]
        result.append({
            key: name, "lines": len(g),
            "return_lines": sum(r["is_return"] for r in g),
            "units_net": sum(r["qty"] for r in g),
            "gross_pkr": round(sum(r["amount_pkr"] for r in g if r["qty"] > 0), 2),
            "returns_pkr": round(sum(r["amount_pkr"] for r in g if r["qty"] < 0), 2),
            "net_pkr": round(sum(r["amount_pkr"] for r in g), 2),
        })
    return result


def main():
    try:
        clean, quarantine, audit = clean_all()
    except ValueError as e:
        print(f"FAIL: {e}", file=sys.stderr)
        raise SystemExit(1)
    if not clean:
        print("FAIL: no clean rows -- every row was quarantined or "
              "dropped; outputs left untouched. Read the quarantine "
              "reasons and fix the input or the manifest.",
              file=sys.stderr)
        raise SystemExit(1)
    OUT.mkdir(parents=True, exist_ok=True)
    monthly = agg(clean, "month")
    prev = None
    for m in monthly:
        m["net_mom_pct"] = (None if prev is None or prev == 0 else
                            round(100.0 * (m["net_pkr"] - prev) / prev, 2))
        prev = m["net_pkr"]
    category = sorted(agg(clean, "category"), key=lambda x: -x["net_pkr"])
    channel = sorted(agg(clean, "channel"), key=lambda x: -x["net_pkr"])
    net = round(sum(r["amount_pkr"] for r in clean), 2)
    for group in (category, channel):
        for g in group:
            g["share_pct"] = (round(100.0 * g["net_pkr"] / net, 2)
                          if net else None)
    products = sorted(agg(clean, "product"), key=lambda x: -x["net_pkr"])[:10]
    sale_lines = [r for r in clean if r["qty"] > 0]
    summary = {
        "store": "Kohat General Traders (SAMPLE, fictional)",
        "months": [m["month"] for m in monthly],
        "audit": dict(audit),
        "net_revenue_pkr": net,
        "gross_revenue_pkr": round(sum(r["amount_pkr"] for r in sale_lines), 2),
        "returns_pkr": round(sum(r["amount_pkr"] for r in clean if r["qty"] < 0), 2),
        "return_lines": sum(r["is_return"] for r in clean),
        "avg_sale_line_pkr": (round(
            sum(r["amount_pkr"] for r in sale_lines) / len(sale_lines), 2)
            if sale_lines else None),
        "monthly": monthly, "category": category, "channel": channel,
        "top_products": products,
        "quarantine_reasons": sorted(
            ({"reason": reason,
              "rows": sum(1 for q in quarantine if q["reason"] == reason)}
             for reason in {q["reason"] for q in quarantine}),
            key=lambda x: (-x["rows"], x["reason"])),
        "defects_fixed_total": int(
            audit["blank_rows_dropped"] + audit["duplicate_rows_dropped"]
            + audit["blank_category_filled"] + audit["unit_price_derived"]
            + audit["amount_derived"]
            + audit["amount_mismatch_corrected"] + audit["rows_quarantined"]),
    }
    with (OUT / "cleaned_sales_SAMPLE.csv").open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(clean[0]))
        w.writeheader(); w.writerows(clean)
    qfields = ["order_id", "sale_date", "product", "category", "channel",
               "qty", "unit_price", "amount", "source_file", "reason"]
    with (OUT / "quarantine_SAMPLE.csv").open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=qfields, extrasaction="ignore")
        w.writeheader(); w.writerows(quarantine)
    with (OUT / "monthly_summary_SAMPLE.csv").open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(monthly[0]))
        w.writeheader(); w.writerows(monthly)
    (OUT / "powerquery_summary.json").write_text(
        json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print(f"net PKR {net:,.2f} | {audit['rows_in']} in -> {audit['rows_out']} out "
          f"| defects fixed {summary['defects_fixed_total']}")


if __name__ == "__main__":
    main()
