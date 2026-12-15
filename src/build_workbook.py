#!/usr/bin/env python3
"""Build outputs/powerquery_workbook_SAMPLE.xlsx (P49).

Sheets: ReadMe, Dashboard (live KPIs), Monthly_Trend,
Category_Pivot, Channel_Pivot (all live SUMIFS/COUNTIFS formula
tables over Clean_Data), Clean_Data (the cleaned rows the Power
Query refresh would load), Data_Quality, Refresh_Guide, Method.
Formulas are deliberately plain SUM/SUMIFS/COUNTIFS/AVERAGEIFS --
no AGGREGATE/MINIFS/MAXIFS -- so they calculate identically in
Excel and LibreOffice (src/recalc.py proves the values).

Run: python3 src/build_workbook.py (after src/analysis.py)
"""
import csv
import json
import sys
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill

sys.path.insert(0, str(Path(__file__).resolve().parent))
from transform import clean_all  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "outputs"
TEAL = "0F766E"
TITLE = Font(size=16, bold=True, color=TEAL)
HEAD = Font(bold=True, color="FFFFFF")
HEAD_FILL = PatternFill("solid", fgColor=TEAL)
BOLD = Font(bold=True)
PKR = '#,##0'
PKR2 = '#,##0.00'
PCT = '0.0%'


def style_header(ws, row, cols):
    for c in range(1, cols + 1):
        cell = ws.cell(row=row, column=c)
        cell.font, cell.fill = HEAD, HEAD_FILL
        cell.alignment = Alignment(horizontal="center", wrap_text=True)


def widths(ws, spec):
    for col, w in spec.items():
        ws.column_dimensions[col].width = w


def print_ready(ws, landscape=False):
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    ws.page_setup.fitToWidth, ws.page_setup.fitToHeight = 1, 0
    ws.page_setup.orientation = "landscape" if landscape else "portrait"
    ws.page_setup.paperSize = ws.PAPERSIZE_A4
    ws.oddFooter.center.text = "Kohat General Traders (SAMPLE) - P49 - Page &P of &N"


def main():
    s = json.loads((OUT / "powerquery_summary.json").read_text(encoding="utf-8"))
    clean, quarantine, audit = clean_all()
    months = s["months"]
    period = (f"{months[0]} to {months[-1]}" if len(months) > 1
              else months[0])
    wb = Workbook()

    # ---------- Clean_Data first (formulas point at it) ----------
    ws = wb.active
    ws.title = "Clean_Data"
    headers = ["order_id", "sale_date", "month", "product", "category",
               "channel", "qty", "unit_price_pkr", "amount_pkr",
               "is_return", "source_file"]
    ws.append(headers)
    for r in clean:
        ws.append([r[h] for h in headers])
    n = len(clean)
    last = n + 1
    style_header(ws, 1, len(headers))
    ws.freeze_panes = "A2"
    ws.auto_filter.ref = f"A1:K{last}"
    widths(ws, {"A": 16, "B": 12, "C": 9, "D": 20, "E": 15, "F": 11,
                "G": 7, "H": 14, "I": 13, "J": 10, "K": 28})
    for row in ws.iter_rows(min_row=2, max_row=last, min_col=8, max_col=9):
        for cell in row:
            cell.number_format = PKR2
    print_ready(ws, landscape=True)
    # column letters: C month, E category, F channel, G qty, I amount, J is_return
    # Whole-column ranges (header text is ignored by SUM/SUMIFS) so
    # rows a later Power Query refresh loads below the current data
    # are counted without editing formulas.
    AMT, QTY, MON, CAT, CHAN, RET = ("Clean_Data!$I:$I",
        "Clean_Data!$G:$G", "Clean_Data!$C:$C",
        "Clean_Data!$E:$E", "Clean_Data!$F:$F",
        "Clean_Data!$J:$J")

    # ---------- ReadMe ----------
    rm = wb.create_sheet("ReadMe", 0)
    rm["A1"] = "P49 - Excel Power Query Automation Pack (SAMPLE)"
    rm["A1"].font = TITLE
    lines = [
        "Client (SAMPLE): Kohat General Traders - fictional store.",
        f"{audit['files_read']} messy monthly sales files ({period})",
        "combined, cleaned and reported by one refresh: no manual",
        "copy-paste, no retyping.",
        "",
        "HONEST NOTE: the Power Query M code in powerquery/ was written",
        "to spec but NOT executed in Excel on the build machine (no",
        "Excel there). The identical transformations ran in Python +",
        "SQLite as the working proof, and Clean_Data below is that",
        "proven output. First refresh in real Excel: follow",
        "Refresh_Guide, then compare Data_Quality with this workbook.",
        "",
        "Sheets: Dashboard (live KPIs) | Monthly_Trend | Category_Pivot",
        "| Channel_Pivot | Clean_Data | Data_Quality | Refresh_Guide |",
        "Method. Revenue/line KPIs are live formulas over Clean_Data -",
        "change a row there and the dashboard moves.",
    ]
    for i, line in enumerate(lines, start=3):
        rm.cell(row=i, column=1, value=line)
    widths(rm, {"A": 78})
    print_ready(rm)

    # ---------- Dashboard ----------
    db = wb.create_sheet("Dashboard", 1)
    db["A1"] = f"Dashboard - Kohat General Traders (SAMPLE), {period}"
    db["A1"].font = TITLE
    kpis = [
        ("Net revenue (PKR)", f"=SUM({AMT})", PKR),
        ("Gross revenue (PKR)", f'=SUMIFS({AMT},{QTY},">0")', PKR),
        ("Returns value (PKR)", f'=SUMIFS({AMT},{QTY},"<0")', PKR),
        ("Clean order lines", "=COUNTA(Clean_Data!$A:$A)-1", '#,##0'),
        ("Return lines", f"=SUM({RET})", '#,##0'),
        ("Return line %", f"=IF(B7=0,0,B8/B7)", PCT),
        ("Average sale line (PKR)", f'=AVERAGEIFS({AMT},{QTY},">0")', PKR),
        ("Units sold (net)", f"=SUM({QTY})", '#,##0'),
        ("Months combined", len(s["months"]), '#,##0'),
        ("Rows in (all files)", audit["rows_in"], '#,##0'),
        ("Defects handled", s["defects_fixed_total"], '#,##0'),
    ]
    db["A3"], db["B3"] = "KPI", "Value (live formula)"
    style_header(db, 3, 2)
    for i, (label, value, fmt) in enumerate(kpis, start=4):
        db.cell(row=i, column=1, value=label)
        cell = db.cell(row=i, column=2, value=value)
        cell.number_format, cell.font = fmt, BOLD
    db["A16"] = ("Revenue/line KPIs are live formulas over Clean_Data; "
                 "months, rows-in and defects are refresh-audit counts. "
                 "Returns are negative lines, so net = gross + returns.")
    db["A16"].alignment = Alignment(wrap_text=True)
    db.merge_cells("A16:B17")
    widths(db, {"A": 30, "B": 22})
    print_ready(db)

    # ---------- formula pivot tables ----------
    def pivot_sheet(title, key_col, groups, label):
        sh = wb.create_sheet(title)
        sh["A1"] = f"{label} (SAMPLE) - live SUMIFS over Clean_Data"
        sh["A1"].font = TITLE
        sh.append([])  # row 2 blank; header lands on row 3 via append below
        headers2 = [label, "Lines", "Return lines", "Units (net)",
                    "Gross PKR", "Returns PKR", "Net PKR", "Share of net"]
        for c, h in enumerate(headers2, start=1):
            sh.cell(row=3, column=c, value=h)
        style_header(sh, 3, len(headers2))
        r = 4
        for g in groups:
            name = g["month"] if "month" in g else g.get("category", g.get("channel"))
            sh.cell(row=r, column=1, value=name)
            sh.cell(row=r, column=2, value=f"=COUNTIF({key_col},$A{r})")
            sh.cell(row=r, column=3,
                    value=f"=SUMIFS({RET},{key_col},$A{r})")
            sh.cell(row=r, column=4,
                    value=f"=SUMIFS({QTY},{key_col},$A{r})")
            sh.cell(row=r, column=5,
                    value=f'=SUMIFS({AMT},{key_col},$A{r},{QTY},">0")')
            sh.cell(row=r, column=6,
                    value=f'=SUMIFS({AMT},{key_col},$A{r},{QTY},"<0")')
            sh.cell(row=r, column=7,
                    value=f"=SUMIFS({AMT},{key_col},$A{r})")
            sh.cell(row=r, column=8, value=f"=IF(Dashboard!$B$4=0,0,G{r}/Dashboard!$B$4)")
            for c in range(2, 9):
                sh.cell(row=r, column=c).number_format = (
                    PCT if c == 8 else PKR if c >= 5 else '#,##0')
            r += 1
        sh.cell(row=r, column=1, value="TOTAL").font = BOLD
        # TOTAL reads Clean_Data directly, not the group rows above:
        # if a refresh brings a new month/category/channel that is
        # not listed yet, TOTAL still ties to the Dashboard and the
        # gap against the group rows is visible instead of hidden.
        totals = {2: "=COUNTA(Clean_Data!$A:$A)-1",
                  3: f"=SUM({RET})", 4: f"=SUM({QTY})",
                  5: f'=SUMIFS({AMT},{QTY},">0")',
                  6: f'=SUMIFS({AMT},{QTY},"<0")',
                  7: f"=SUM({AMT})"}
        for c in range(2, 8):
            cell = sh.cell(row=r, column=c, value=totals[c])
            cell.font = BOLD
            cell.number_format = PKR if c >= 5 else '#,##0'
        sh.freeze_panes = "A4"
        widths(sh, {"A": 18, "B": 10, "C": 13, "D": 12, "E": 15,
                    "F": 14, "G": 15, "H": 13})
        print_ready(sh, landscape=True)
        return sh

    pivot_sheet("Monthly_Trend", MON, s["monthly"], "Month")
    pivot_sheet("Category_Pivot", CAT, s["category"], "Category")
    pivot_sheet("Channel_Pivot", CHAN, s["channel"], "Channel")

    # ---------- Data_Quality ----------
    dq = wb.create_sheet("Data_Quality")
    dq["A1"] = "Data-quality ledger - what the refresh handled (SAMPLE)"
    dq["A1"].font = TITLE
    dq.cell(row=3, column=1, value="Check")
    dq.cell(row=3, column=2, value="Rows")
    dq.cell(row=3, column=3, value="Rule")
    style_header(dq, 3, 3)
    ledger = [
        ("Files combined", audit["files_read"], "Folder combine, manifest formats"),
        ("Rows in (incl. blank rows)", audit["rows_in"], "Counted before any cleaning"),
        ("Blank rows dropped", audit["blank_rows_dropped"], "Fully empty export rows"),
        ("Duplicate rows dropped", audit["duplicate_rows_dropped"],
         "Same order_id twice (incl. a later file re-sending earlier rows)"),
        ("Blank categories filled", audit["blank_category_filled"],
         "Product -> category lookup, never guessed"),
        ("Unit prices derived", audit["unit_price_derived"],
         "amount / qty when price cell was blank"),
        ("Amounts derived", audit["amount_derived"],
         "qty x unit_price when the amount cell was blank"),
        ("Duplicate conflicts", audit["duplicate_conflicts"],
         "Dropped duplicates whose values disagreed with the kept row"),
        ("Amounts corrected", audit["amount_mismatch_corrected"],
         "amount recomputed as qty x unit_price"),
        ("Rows quarantined", audit["rows_quarantined"],
         "Refused with a reason - see quarantine_SAMPLE.csv"),
        ("Clean rows out", audit["rows_out"], "Loaded to Clean_Data"),
        ("Return lines (kept, negative)", audit["return_rows"],
         "Negative qty; included in net revenue"),
    ]
    for i, (label, value, rule) in enumerate(ledger, start=4):
        dq.cell(row=i, column=1, value=label)
        c = dq.cell(row=i, column=2, value=value)
        c.number_format, c.font = '#,##0', BOLD
        dq.cell(row=i, column=3, value=rule)
    r = 4 + len(ledger) + 1
    dq.cell(row=r, column=1, value="Quarantine reasons").font = BOLD
    for j, q in enumerate(s["quarantine_reasons"], start=r + 1):
        dq.cell(row=j, column=1, value=q["reason"])
        dq.cell(row=j, column=2, value=q["rows"]).number_format = '#,##0'
    widths(dq, {"A": 36, "B": 10, "C": 62})
    print_ready(dq)

    # ---------- Refresh_Guide ----------
    rg = wb.create_sheet("Refresh_Guide")
    rg["A1"] = "Refresh guide - add next month in 2 minutes"
    rg["A1"].font = TITLE
    steps = [
        "ONE-TIME SETUP (once, ~10 minutes):",
        "1. Put the monthly CSV files in one folder, e.g. C:\\Sales\\Monthly.",
        "2. Data > Get Data > From Other Sources > Blank Query. Paste",
        "   powerquery/fnCleanMonth.pq; rename the query fnCleanMonth.",
        "3. Repeat for SalesFolderCombine.pq, SalesClean.pq,",
        "   SalesQuarantine.pq, DataQuality.pq (same names).",
        "4. Create a parameter FolderPath (Home > Manage Parameters,",
        "   type Text) with the folder path from step 1.",
        "5. Close & Load SalesClean to a table; point this workbook's",
        "   Clean_Data formulas at it (or load over Clean_Data).",
        "   Load SalesQuarantine and DataQuality to their own sheets.",
        "",
        "EVERY MONTH (~2 minutes):",
        "6. Save the new month's export into the folder. Do not rename",
        "   columns, do not delete rows - the queries handle the mess.",
        "7. If the new file uses a new date format or new column names,",
        "   add its format to the manifest in SalesFolderCombine and",
        "   any new header spelling to HeaderMap in fnCleanMonth.",
        "8. Data > Refresh All.",
        "9. Check DataQuality: rows in should grow by roughly one",
        "   month; quarantine should stay small. A sudden jump means",
        "   the export changed shape - read SalesQuarantine reasons",
        "   before reporting any number.",
        "10. Dashboard, Monthly_Trend, Category_Pivot, Channel_Pivot",
        "    update themselves. Print from Dashboard (fit-to-page set).",
        "",
        "RULES THAT KEEP IT HONEST:",
        "- Date formats are declared per file, never guessed:",
        "  03/04/2026 is 3 April in a DD/MM file, 4 March in MM/DD.",
        "- Returns stay negative; net revenue always includes them.",
        "- Quarantined rows are refused with a reason, never deleted",
        "  silently and never guessed into the totals.",
        "- Duplicates are removed on order_id across all months, so",
        "  re-attaching last month's file cannot double-count it.",
    ]
    for i, line in enumerate(steps, start=3):
        rg.cell(row=i, column=1, value=line)
    widths(rg, {"A": 76})
    print_ready(rg)

    # ---------- Method ----------
    me = wb.create_sheet("Method")
    me["A1"] = "Method and honest limits (SAMPLE)"
    me["A1"].font = TITLE
    method = [
        "Transformations (identical in powerquery/*.pq and",
        "src/transform.py): header synonym mapping -> drop blank rows",
        "-> trim/case-normalise -> channel synonyms -> declared-format",
        "date parsing -> money-text parsing ('Rs 1,200', '(Rs 450)')",
        "-> qty parsing ('2 pcs') -> blank-category lookup fill ->",
        "derive missing unit price -> recompute amount = qty x price",
        "-> quarantine untrustworthy rows with reasons -> dedupe on",
        "order_id across the whole append.",
        "",
        "LIMITS, STATED PLAINLY:",
        "- The M code was NOT executed in Excel on the build machine",
        "  (no Excel there). It is written to spec; the Python +",
        "  SQLite twin ran the identical steps and produced every",
        "  number here. Verify on first real refresh (Refresh_Guide",
        "  step 9) before trusting it on client data.",
        "- SAMPLE data: Kohat General Traders is fictional; defects",
        "  were planted on purpose (seed 49). Never real client work.",
        "- Dedupe trusts order_id uniqueness. If a real exporter",
        "  reuses ids for different sales, dedupe must move to a",
        "  composite key - the quarantine/audit counts will show it.",
        "- Category fill trusts the product lookup; a new product",
        "  with a blank category is quarantined, not guessed.",
    ]
    for i, line in enumerate(method, start=3):
        me.cell(row=i, column=1, value=line)
    widths(me, {"A": 76})
    print_ready(me)

    order = ["ReadMe", "Dashboard", "Monthly_Trend", "Category_Pivot",
             "Channel_Pivot", "Clean_Data", "Data_Quality",
             "Refresh_Guide", "Method"]
    wb._sheets = [wb[name] for name in order]
    path = OUT / "powerquery_workbook_SAMPLE.xlsx"
    wb.save(path)
    print(f"wrote {path.relative_to(ROOT)} ({n} clean rows)")


if __name__ == "__main__":
    main()
