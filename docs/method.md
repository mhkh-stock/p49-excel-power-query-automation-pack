# P49 method — transformation spec and refresh run-book (SAMPLE)

## The one rule above all: declare, never guess

Date formats and header spellings are declared per file
(manifest + HeaderMap). A guessed date parse silently swaps day
and month (July is DD/MM/YYYY, September is MM/DD/YYYY in this
SAMPLE); a guessed category invents revenue mix. Anything the
spec cannot handle is quarantined with a reason for a human to
rule on.

## Transformation steps (M and Python twin, same order)

1. **Folder combine** — every CSV in the folder, joined to the
   manifest for its declared date format; `source_file` kept on
   every row for traceability. A CSV with no manifest row (or a
   manifest row with no file) fails the refresh loudly — silently
   skipping it would drop a month of sales.
2. **Header mapping** — each file's synonym headers renamed to
   canonical (`order_id, sale_date, product, category, channel,
   qty, unit_price, amount`); extra columns (September's
   `Notes`) dropped. A declared header missing from the file
   (renamed column) fails loudly in the Python proof instead of
   quarantining every row; a canonical column absent from the
   map becomes blank and fails quarantine checks downstream.
3. **Blank rows dropped** — fully empty export rows.
4. **Text normalisation** — trim; category title-case; channel
   synonyms mapped (Counter/Walk-in/Shop/Retail → In-store,
   WA/WhatsApp Order → WhatsApp, Web/E-store → Online).
   An unmapped channel quarantines the row.
5. **Date parsing** — with the file's declared format only.
   Unparseable → quarantine (`unparseable date`).
6. **Money parsing** — `Rs 1,200`, `Rs. 1,200.00`,
   `PKR 1,200.00`, plain `1,200.00`, `1,200 Rs`, and `(Rs 450)` /
   `-Rs 450` as negatives (returns).
7. **Qty parsing** — `2 pcs` → 2; negative qty is a return and
   stays negative everywhere, so net revenue always includes
   returns. Zero qty → quarantine.
8. **Blank category fill** — product→category lookup merge
   (product match is case-insensitive). Unknown product + blank
   category → quarantine, never guessed. A stated category that
   contradicts the lookup for a known product → quarantine
   (`category contradicts product lookup`), never reported under
   both.
9. **Missing unit price / amount** — a *blank* unit price is
   derived as `|amount| / |qty|`; a *blank* amount is derived as
   `qty × unit_price`. Garbage (non-blank, unparseable) price or
   amount text quarantines, as does a stated unit price of zero
   or less — only blanks are ever derived.
10. **Amount recomputed** — `amount = qty × unit_price`; stated
    totals that disagreed are corrected and counted in the audit.
11. **Quarantine split** — missing `order_id`, unparseable date,
    zero/unparseable qty, unparseable/non-positive unit price,
    unparseable amount, unknown product, category contradicting
    the lookup, unknown channel. Every refused row keeps its raw
    values and a named reason.
12. **Dedupe** — first row per `order_id` across the whole
    append (sorted by date first, so the original month wins
    over a re-sent copy). A dropped duplicate whose product, qty,
    price or stated amount conflicts with the kept row is counted
    in the audit as `duplicate_conflicts`, never silent.

## Refresh checklist (every month)

1. Save the new export into the folder untouched.
2. New date format or header spelling? Add one line to the
   manifest / HeaderMap first.
3. Data → Refresh All.
4. Read the audit: rows in grew by ~one month? quarantine
   small? duplicates plausible? A jump = export changed shape;
   read quarantine reasons before reporting. (Excel's
   `rows_combined` excludes blank rows; the Python proof's
   `rows_in` includes them — SAMPLE: 1,495 vs 1,513.)
5. Dashboard/pivots are live formulas — no manual step.

## Honest limits

- The M code was **NOT executed in Excel** on the build machine
  (no Excel there). `src/transform.py` executed the identical
  steps as the proof; `src/checks.py` recomputed every headline
  from the raw files with an independent parser, and verified
  the workbook by LibreOffice recalculation. First real refresh:
  compare audit counts before trusting.
- SAMPLE data: Kohat General Traders is fictional; defects were
  planted (seed 49). Never real client work.
- Dedupe trusts `order_id` uniqueness. Reused ids in a real
  exporter require a composite key; the audit (duplicates vs
  rows in) is the early-warning signal.
- The product lookup must be maintained: new products with
  blank categories quarantine until added — by design.
