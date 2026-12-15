#!/usr/bin/env python3
"""Build outputs/powerquery_report_SAMPLE.pdf (P49, reportlab).

Run: python3 src/build_report.py (after analysis + charts)
"""
import json
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import (Image, PageBreak, Paragraph, SimpleDocTemplate,
                                Spacer, Table, TableStyle)

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "outputs"
TEAL = colors.HexColor("#0f766e")


def pkr(v):
    return f"PKR {v:,.0f}"


def table(data, widths):
    t = Table(data, colWidths=widths, repeatRows=1)
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), TEAL),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 9),
        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#cbd5e1")),
        ("ALIGN", (1, 0), (-1, -1), "RIGHT"),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1),
         [colors.white, colors.HexColor("#f0fdfa")]),
        ("TOPPADDING", (0, 0), (-1, -1), 3),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
    ]))
    return t


def footer(canvas, doc):
    canvas.saveState()
    canvas.setFont("Helvetica", 8)
    canvas.setFillColor(colors.HexColor("#64748b"))
    canvas.drawString(15 * mm, 12 * mm,
                      "Kohat General Traders (SAMPLE, fictional) - P49 Power Query Automation Pack")
    canvas.drawRightString(195 * mm, 12 * mm, f"Page {doc.page}")
    canvas.restoreState()


def main():
    s = json.loads((OUT / "powerquery_summary.json").read_text(encoding="utf-8"))
    a = s["audit"]
    n_files = a["files_read"]
    months = s["months"]
    period = (f"{months[0]} to {months[-1]}" if len(months) > 1
              else months[0])
    styles = getSampleStyleSheet()
    h1, h2, body = styles["Title"], styles["Heading2"], styles["BodyText"]
    body.fontSize, body.leading = 10.5, 15
    story = [
        Paragraph(f"{n_files} messy monthly files, one refresh", h1),
        Paragraph("Excel Power Query Automation Pack - Kohat General "
                  f"Traders (SAMPLE, fictional), {period}", h2),
        Paragraph(
            f"{n_files} monthly sales exports arrived in different "
            f"shapes: different column names and order, a declared "
            f"date format per file, money "
            f"as text ('Rs 1,200'), duplicate rows, negative returns and "
            f"blank categories. One Power Query refresh now combines, "
            f"cleans and reports them: <b>{a['rows_in']:,} rows in, "
            f"{a['rows_out']:,} clean order lines out, net revenue "
            f"{pkr(s['net_revenue_pkr'])}</b> over {len(s['months'])} "
            f"months, with {s['defects_fixed_total']} defects handled "
            f"and {a['rows_quarantined']} untrustworthy rows refused "
            f"with reasons instead of silently deleted.", body),
        Spacer(1, 4 * mm),
        Paragraph("Headline numbers (SAMPLE)", h2),
        table([["Metric", "Value"],
               ["Net revenue (after returns)", pkr(s["net_revenue_pkr"])],
               ["Gross revenue", pkr(s["gross_revenue_pkr"])],
               ["Returns value", pkr(s["returns_pkr"])],
               ["Clean order lines", f"{a['rows_out']:,}"],
               ["Return lines", f"{s['return_lines']}"],
               ["Average sale line", pkr(s["avg_sale_line_pkr"])],
               ["Rows in / defects handled",
                f"{a['rows_in']:,} / {s['defects_fixed_total']}"]],
              [95 * mm, 55 * mm]),
        Spacer(1, 4 * mm),
        Image(str(OUT / "monthly_revenue.png"), width=165 * mm, height=82 * mm),
        Paragraph("Monthly trend", h2),
        table([["Month", "Lines", "Gross PKR", "Returns PKR", "Net PKR", "MoM %"]] +
              [[m["month"], f"{m['lines']}", f"{m['gross_pkr']:,.0f}",
                f"{m['returns_pkr']:,.0f}", f"{m['net_pkr']:,.0f}",
                "-" if m["net_mom_pct"] is None else f"{m['net_mom_pct']:+.1f}%"]
               for m in s["monthly"]],
              [28 * mm, 20 * mm, 32 * mm, 32 * mm, 32 * mm, 22 * mm]),
        PageBreak(),
        Paragraph("Where the money comes from", h2),
        Image(str(OUT / "category_revenue.png"), width=165 * mm, height=78 * mm),
        Spacer(1, 3 * mm),
        table([["Category", "Lines", "Net PKR", "Share"]] +
              [[c["category"], f"{c['lines']}", f"{c['net_pkr']:,.0f}",
                f"{c['share_pct']:.1f}%"] for c in s["category"]],
              [55 * mm, 30 * mm, 40 * mm, 30 * mm]),
        Spacer(1, 4 * mm),
        Image(str(OUT / "channel_revenue.png"), width=165 * mm, height=73 * mm),
        Spacer(1, 3 * mm),
        table([["Channel", "Lines", "Net PKR", "Share"]] +
              [[c["channel"], f"{c['lines']}", f"{c['net_pkr']:,.0f}",
                f"{c['share_pct']:.1f}%"] for c in s["channel"]],
              [55 * mm, 30 * mm, 40 * mm, 30 * mm]),
        PageBreak(),
        Paragraph("What the refresh fixed", h2),
        Image(str(OUT / "defects_fixed.png"), width=165 * mm, height=82 * mm),
        Spacer(1, 3 * mm),
        table([["Defect", "Rows", "Rule"],
               ["Duplicate rows dropped", f"{a['duplicate_rows_dropped']}",
                "Same order_id twice, incl. a later file re-sending earlier rows"],
               ["Blank categories filled", f"{a['blank_category_filled']}",
                "Product-to-category lookup, never guessed"],
               ["Rows quarantined", f"{a['rows_quarantined']}",
                "Refused with a reason (bad date, zero qty, missing id, "
                "unknown product/channel, bad price)"],
               ["Blank rows dropped", f"{a['blank_rows_dropped']}",
                "Fully empty export rows"],
               ["Unit prices derived", f"{a['unit_price_derived']}",
                "amount / qty when the price cell was blank"],
               ["Amounts corrected", f"{a['amount_mismatch_corrected']}",
                "amount recomputed as qty x unit_price"]],
              [52 * mm, 18 * mm, 95 * mm]),
        Spacer(1, 4 * mm),
        Paragraph("How to refresh next month", h2),
        Paragraph(
            "Save the new export into the monthly folder (do not rename "
            "columns or delete rows), add its date format to the manifest "
            "if it is new, then Data &gt; Refresh All. Check the "
            "DataQuality audit and the quarantine list before reporting: "
            "a sudden jump means the export changed shape. Full steps are "
            "on the workbook's Refresh_Guide sheet.", body),
        Paragraph("Honest limits", h2),
        Paragraph(
            "The Power Query M code (powerquery/*.pq) was written to spec "
            "but <b>not executed in Excel</b> on the build machine - there "
            "is no Excel there. The identical transformations were "
            "implemented in Python + SQLite (src/transform.py) as the "
            "working proof, and every number in this report comes from "
            "that proof, independently recomputed by src/checks.py. "
            "Verify the audit counts on the first real Excel refresh "
            "before trusting it on client data. Kohat General Traders is "
            "fictional and the defects were planted on purpose (seed 49); "
            "this is a sample delivery, never real client work. Dedupe "
            "trusts order_id uniqueness, and category fill trusts the "
            "product lookup - a new product with a blank category is "
            "quarantined, not guessed.", body),
    ]
    path = OUT / "powerquery_report_SAMPLE.pdf"
    SimpleDocTemplate(str(path), pagesize=A4,
                      leftMargin=15 * mm, rightMargin=15 * mm,
                      topMargin=15 * mm, bottomMargin=16 * mm,
                      title="P49 Power Query Automation Pack (SAMPLE)",
                      author="Hashir - Data Analyst portfolio (SAMPLE)"
                      ).build(story, onFirstPage=footer, onLaterPages=footer)
    print(f"wrote {path.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
