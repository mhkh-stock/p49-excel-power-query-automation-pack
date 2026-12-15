#!/usr/bin/env python3
"""Build the 4 P49 charts from outputs/powerquery_summary.json.

Run: python3 src/build_charts.py (after src/analysis.py)
"""
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "outputs"
TEAL, AMBER, GREY, RED = "#0f766e", "#d97706", "#64748b", "#b91c1c"
plt.rcParams.update({"font.size": 10, "axes.spines.top": False,
                     "axes.spines.right": False, "figure.dpi": 150})


def save(fig, name):
    fig.tight_layout()
    fig.savefig(OUT / name, bbox_inches="tight")
    plt.close(fig)
    print(f"wrote outputs/{name}")


def main():
    s = json.loads((OUT / "powerquery_summary.json").read_text(encoding="utf-8"))
    monthly = s["monthly"]
    months = s["months"]
    period = (f"{months[0]} to {months[-1]}" if len(months) > 1
              else months[0])
    labels = [m["month"] for m in monthly]

    fig, ax = plt.subplots(figsize=(7.2, 3.6))
    ax.bar(labels, [m["gross_pkr"] / 1000 for m in monthly],
           color=TEAL, alpha=0.35, label="Gross")
    ax.bar(labels, [m["net_pkr"] / 1000 for m in monthly],
           color=TEAL, label="Net (after returns)")
    for i, m in enumerate(monthly):
        ax.annotate(f"{m['net_pkr']/1000:,.0f}k", (i, m["net_pkr"] / 1000),
                    ha="center", va="bottom", fontsize=8)
    ax.set_ylabel("PKR thousands")
    ax.set_title(f"Monthly revenue, {period} (SAMPLE)")
    ax.legend(frameon=False)
    save(fig, "monthly_revenue.png")

    cats = s["category"]
    fig, ax = plt.subplots(figsize=(7.2, 3.4))
    ax.barh([c["category"] for c in cats][::-1],
            [c["net_pkr"] / 1000 for c in cats][::-1], color=TEAL)
    for i, c in enumerate(cats[::-1]):
        ax.annotate(f" {c['share_pct']:.1f}%", (c["net_pkr"] / 1000, i),
                    va="center", fontsize=8)
    ax.set_xlabel("Net revenue, PKR thousands")
    ax.set_title("Net revenue by category (SAMPLE)")
    save(fig, "category_revenue.png")

    chans = s["channel"]
    fig, ax = plt.subplots(figsize=(7.2, 3.2))
    ax.bar([c["channel"] for c in chans],
           [c["net_pkr"] / 1000 for c in chans],
           color=[TEAL, AMBER, GREY][:len(chans)])
    for i, c in enumerate(chans):
        ax.annotate(f"{c['share_pct']:.1f}%\n{c['lines']} lines",
                    (i, c["net_pkr"] / 1000), ha="center", va="bottom",
                    fontsize=8)
    ax.set_ylabel("Net revenue, PKR thousands")
    ax.set_title("Net revenue by channel (SAMPLE)")
    save(fig, "channel_revenue.png")

    a = s["audit"]
    defects = [("Duplicates\ndropped", a["duplicate_rows_dropped"]),
               ("Blank category\nfilled", a["blank_category_filled"]),
               ("Rows\nquarantined", a["rows_quarantined"]),
               ("Blank rows\ndropped", a["blank_rows_dropped"]),
               ("Unit prices\nderived", a["unit_price_derived"]),
               ("Amounts\ncorrected", a["amount_mismatch_corrected"])]
    fig, ax = plt.subplots(figsize=(7.2, 3.6))
    ax.bar([d[0] for d in defects], [d[1] for d in defects],
           color=[RED if "quarantined" in d[0] else AMBER for d in defects])
    for i, d in enumerate(defects):
        ax.annotate(str(d[1]), (i, d[1]), ha="center", va="bottom", fontsize=9)
    ax.set_ylabel("Rows")
    ax.set_title(f"Defects handled by the refresh: {s['defects_fixed_total']} "
                 f"of {a['rows_in']:,} rows in (SAMPLE)")
    save(fig, "defects_fixed.png")


if __name__ == "__main__":
    main()
