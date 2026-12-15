# P49 — Excel Power Query Automation Pack: six messy monthly files, one refresh

**Client (SAMPLE):** Kohat General Traders — fictional Pakistani
general store · **Period:** Jun–Nov 2026 (6 monthly files) ·
**Status: SAMPLE delivery on DEMO data**
**Tools:** Excel Power Query (M code) · Python + SQLite (working
proof) · Excel live formulas · reportlab · matplotlib
**Deliverable:** `powerquery/*.pq` (5 queries) +
`outputs/powerquery_workbook_SAMPLE.xlsx` (dashboard, live
SUMIFS pivots, refresh guide) +
`outputs/powerquery_report_SAMPLE.pdf` + 4 charts + cleaned /
quarantine / monthly CSVs

> ⚠️ **What this is and is not.** Kohat General Traders is a
> fictional business and the 1,513 input rows are demo data,
> generated (seed 49) with planted mess: six different column
> layouts, six date formats, money as text, duplicates, negative
> returns, blank categories and broken rows. No real business,
> person, phone or email is involved, and this is never claimed
> as real client work. The method — declare formats, map headers,
> quarantine with reasons, dedupe across the append, audit every
> refresh — is the product.
>
> ⚠️ **Power Query honesty note.** The M code in `powerquery/`
> was written to spec but **NOT executed in Excel** on the build
> machine — there is no Excel there. The identical
> transformations were implemented in Python + SQLite
> (`src/transform.py`) as the working proof, and every number
> below comes from that proof, independently recomputed by
> `src/checks.py`. On the first real Excel refresh, compare the
> DataQuality audit with this pack before trusting it.

## Business question it answers

> "Every month the sales export arrives in a different shape and
> someone spends hours copy-pasting it into one sheet. Can one
> Refresh button do it — safely?"

Yes: drop the new file in the folder, Refresh All, check the
audit. In this SAMPLE: **1,513 rows in → 1,427 clean order lines
out, net revenue PKR 2,197,715** over 6 months, **187 defects
handled**, 24 untrustworthy rows refused with reasons.

## Findings (computed from the SAMPLE data)

- **The mess, measured.** 6 files, 6 header layouts (e.g. June
  `Order ID / Qty / Unit Price (Rs)`, July reordered
  `amount_pkr / qty_sold / invoice_no`, September with an extra
  `Notes` column), 6 date formats (ISO, DD/MM/YYYY, DD-Mon-YYYY,
  MM/DD/YYYY, DD.MM.YYYY, DD Mon YYYY), money as `Rs 1,200`,
  `PKR 1,200.00`, `(Rs 450)` for returns, quantities as `2 pcs`.
- **187 defects handled, nothing silently deleted:** 44 duplicate
  rows dropped (36 exact re-exports + 8 October rows the November
  file re-sent — dedupe on `order_id` across the whole append
  catches both), 55 blank categories filled from the
  product→category lookup, 24 rows quarantined with reasons
  (6 missing order_id, 6 unparseable date, 6 zero qty, 6 unknown
  product with blank category), 18 blank rows dropped, 23 unit
  prices derived from amount/qty, 23 stated amounts corrected by
  recomputing `qty × unit_price`. Reconciliation:
  1,513 = 1,427 + 18 + 44 + 24.
- **Money:** gross PKR 2,241,930, returns PKR -44,215 (43 return
  lines, kept negative so net is always honest), **net
  PKR 2,197,715**, average sale line PKR 1,620.
- **Monthly net:** Jun 310,175 · Jul 323,675 · Aug 329,555 ·
  Sep 358,700 · Oct 377,750 · Nov 497,860. (SAMPLE pattern —
  the point is the pipeline, not the trend.)
- **Category mix:** Grocery PKR 946,350 (43.1% of net), Beverages
  366,910 (16.7%), Household 281,605 (12.8%), Personal Care
  233,470 (10.6%), Dairy 193,580 (8.8%), Snacks 175,800 (8.0%).
  Top product: Rice 5kg, PKR 395,860 net.
- **Channel mix:** In-store PKR 1,291,745 (58.8%, 868 lines),
  WhatsApp 585,240 (26.6%, 362 lines), Online 320,730 (14.6%,
  197 lines) — after mapping Counter/Walk-in/Shop/Retail, WA and
  Web/E-store synonyms to one canonical name each.
- **Date formats are declared, never guessed.** September's file
  is MM/DD/YYYY while July's is DD/MM/YYYY; a guessed parse would
  silently swap day and month on every ambiguous row. The
  manifest (`data/raw/data_manifest.json`, mirrored in
  `SalesFolderCombine.pq`) declares each file's format.

## The method (plainly stated)

**Folder combine** (`SalesFolderCombine.pq`): every CSV in the
folder, joined to a manifest declaring its date format.
**Per-file clean** (`fnCleanMonth.pq`): header-synonym mapping to
canonical names, extra columns dropped, blank rows dropped,
trim/case-normalise, channel synonyms, declared-format date
parsing, money-text and qty-text parsing, blank-category lookup
fill, missing-price derivation, amount recomputed as
`qty × unit_price`. **Quarantine split** (`SalesQuarantine.pq`):
rows that cannot be trusted are refused with a named reason,
never deleted silently and never guessed into totals.
**Dedupe** (`SalesClean.pq`): `Table.Distinct` on `order_id`
across the whole append, so re-attaching last month's file cannot
double-count it. **Audit** (`DataQuality.pq`): files/rows in,
quarantined, duplicates dropped, rows out, net revenue — compare
every refresh; a sudden jump means the export changed shape.
(Note: the Excel audit's `rows_combined` counts rows after blank
rows are dropped — 1,495 in this SAMPLE — while the Python
proof's `rows_in` counts every row including blanks, 1,513.
Compare like with like.)
**Proof:** `src/transform.py` runs the identical steps;
`src/checks.py` recomputes everything from the raw files with its
own parser and cross-checks the CSVs, SQLite views, the
LibreOffice-recalculated workbook, the PDF and this README.

**Refusal rules (never silent):** garbage money/qty text, a zero
or negative unit price, an unknown channel, and a stated category
that contradicts the product lookup all quarantine the row with a
named reason — only *blank* price/amount cells are derived, never
garbage ones. A CSV dropped in the folder without a manifest row
(or a renamed column) fails the refresh loudly instead of
silently dropping a month or quarantining every row. A duplicate
whose values conflict with the kept row is counted separately in
the audit (`duplicate_conflicts`; 0 in this SAMPLE).

**Limits, stated upfront:** the M code was NOT executed in Excel
here (see honesty note above); SAMPLE data, one fictional store;
dedupe trusts `order_id` uniqueness — if a real exporter reuses
ids for different sales, dedupe must move to a composite key and
the audit counts will show it; category fill trusts the product
lookup — a new product with a blank category is quarantined, not
guessed; a brand-new header spelling or date format needs one
line added to the map/manifest (Refresh_Guide step 7), it is not
magic.

## What is inside

| File | What it does |
|---|---|
| `powerquery/fnCleanMonth.pq` | Function query: clean one monthly file (header map, money/qty/date parsing, lookups) |
| `powerquery/SalesFolderCombine.pq` | Folder combine + per-file date-format manifest + month/is_return columns |
| `powerquery/SalesClean.pq` | Trustworthy rows only, deduped on `order_id` — the dashboard's table |
| `powerquery/SalesQuarantine.pq` | Refused rows with reasons — nothing silently deleted |
| `powerquery/DataQuality.pq` | One-row refresh audit (rows in/out, duplicates, quarantine, net) |
| `outputs/powerquery_workbook_SAMPLE.xlsx` | The deliverable: ReadMe + Dashboard (live KPIs) + Monthly_Trend / Category_Pivot / Channel_Pivot (live SUMIFS) + Clean_Data (1,427 rows) + Data_Quality + Refresh_Guide + Method |
| `outputs/powerquery_report_SAMPLE.pdf` | The deliverable: report — headlines, monthly/category/channel tables, defects ledger, refresh steps, honest limits |
| `outputs/monthly_revenue.png` / `category_revenue.png` / `channel_revenue.png` / `defects_fixed.png` | 4 charts: monthly gross vs net, category and channel mix, defects handled |
| `outputs/cleaned_sales_SAMPLE.csv` | 1,427 cleaned order lines (the proven output) |
| `outputs/quarantine_SAMPLE.csv` | 24 refused rows with reasons |
| `outputs/monthly_summary_SAMPLE.csv` | Monthly lines/gross/returns/net + MoM % |
| `outputs/powerquery_summary.json` | Machine-readable headline numbers — every other file reads it |
| `docs/method.md` | Run-book: transformation spec, quarantine rules, refresh checklist, limits |
| `data/raw/sales_2026-*.csv` + `data_manifest.json` | SAMPLE messy monthly files + declared formats (see `data/README.md`) |
| `data/processed/sales.db` | Built database (SQLite — generated locally; NOT stored in the repo) |
| `data/schema.sql` | `sales_clean` + `quarantine` DDL, monthly/category/channel views |
| `sql/analysis_queries.sql` | 8 queries over the views (KPIs, trend, mix, returns, reconciliation) |
| `src/generate_data.py` | Makes the SAMPLE files (seed 49; NOT run on real client data) |
| `src/transform.py` | The cleaning steps in Python — executable twin of the M code |
| `src/build_db.py` / `analysis.py` | Schema → validated load; aggregates → summary JSON + CSVs |
| `src/build_charts.py` / `build_workbook.py` / `build_report.py` | 4 charts; workbook with live formulas; PDF report |
| `src/recalc.py` | Recalculates the workbook in LibreOffice (headless) |
| `src/checks.py` | Verification suite — independent recompute incl. workbook recalc, PDF, README |
| `src/run_all.py` | One-command rebuild + checks |
| `requirements.txt` | Pinned: `openpyxl==3.1.2`, `reportlab==5.0.1`, `matplotlib==3.8.4`, `numpy==1.26.4` (Python 3.12) |

## How it fits together

```
monthly CSVs ──▶ folder combine ──▶ fnCleanMonth (per file) ──▶ append
                                                                      │
              dashboard ◀── SalesClean (dedupe) ◀── quarantine split ─┘
              audit     ◀── DataQuality          └─▶ SalesQuarantine
              proof     ◀── src/transform.py (identical steps, executed)
```

## Refresh in Excel (step by step)

One-time setup (~10 min): put the monthly CSVs in one folder;
Data → Get Data → Blank Query, paste each `powerquery/*.pq` file
and name the query exactly as the file; create a text parameter
`FolderPath` with the folder path; Close & Load `SalesClean` to a
table (point the workbook's Clean_Data formulas at it), and
`SalesQuarantine` / `DataQuality` to their own sheets.

Every month (~2 min): save the new export into the folder (do not
rename columns or delete rows); if it uses a new date format or
header spelling, add one line to the manifest / HeaderMap;
Data → Refresh All; check DataQuality and the quarantine reasons
before reporting; Dashboard and pivots update themselves. Full
steps are on the workbook's Refresh_Guide sheet.

## Rebuild (Python proof)

```
python3 src/run_all.py            # regenerates the SAMPLE data (seed 49)
python3 src/run_all.py --skip-generate   # client files already in data/raw
```

Never run the default rebuild on real client data: the first step
regenerates the SAMPLE CSVs and would overwrite them.
