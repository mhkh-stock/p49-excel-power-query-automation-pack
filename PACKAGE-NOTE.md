# P49 — Package Note (Fiverr-ready)

**Gig title:** I will automate your messy monthly Excel files with Power Query — drop the file in a folder, press Refresh, get a clean dashboard

**What the client gets:** a one-refresh monthly reporting system
instead of hours of copy-paste: Power Query folder combine that
reads every monthly export in a folder; per-file cleaning that
maps renamed/reordered columns to one standard layout, parses
each file's declared date format (never guessed — DD/MM vs MM/DD
is where silent corruption happens), turns money text
("Rs 1,200", "(Rs 450)") and quantity text ("2 pcs") into
numbers, normalises channel/category spellings, fills blank
categories from a product lookup, derives missing prices and
recomputes amounts; a quarantine list that refuses untrustworthy
rows with named reasons instead of silently deleting them;
dedupe on order_id across all months so re-attaching last
month's file cannot double-count it; a data-quality audit to
check after every refresh; and a live-formula dashboard
(monthly trend, category and channel pivots) that updates
itself. Delivered as the .pq query files, an Excel workbook with
refresh guide, a PDF report, charts and cleaned CSVs.

**Honest note (in the repo, stated plainly):** this is a sample
delivery on synthetic data — Kohat General Traders, a fictional
store, 6 monthly files, 1,513 rows in, with the mess planted on
purpose (six layouts, six date formats, duplicates, returns,
blank categories, broken rows). The skill and the method are
real, the business is not. The sample proves the method works:
1,427 clean lines out, net revenue PKR 2,197,715, 187 defects
handled, 24 rows quarantined with reasons. One more honest
limit, stated in the repo: the M code was written to spec but
not executed in Excel on the build machine (no Excel there);
the identical transformations ran in Python + SQLite as the
working proof, and the first real refresh is verified against
the audit counts. On a client order the queries are built and
refreshed against the client's own files, so that verification
is part of delivery.

## Tiers (Hashir's band)

| Tier | Price | Delivery | Includes |
|---|---|---|---|
| Basic | $20 | 2 days | Power Query clean-up for one recurring file shape: header mapping, type/date/money parsing, dedupe, quarantine list, cleaned table + simple dashboard |
| Standard | $65 | 4 days | Everything in Basic + folder combine for monthly files with per-file format manifest, category/channel lookups, data-quality audit, monthly/category/channel live pivots, refresh guide, PDF summary |
| Premium | $140 | 6 days | Everything in Standard + a second data source combined (e.g. returns or expenses), Python + SQL twin pipeline they can rerun, charts, documented method, and 1 revision round |

**What's NOT included:** fixing data at the source system (the
exporter's settings are the client's step — the queries handle
the mess, they do not reconfigure the POS); guessing rules for
rows with no trustworthy key (they are quarantined with reasons
for the client to rule on, never invented into totals);
Power BI publishing or scheduled cloud refresh (quoted
separately); guaranteeing a new export shape works untouched —
a new column spelling or date format needs a one-line map
update, which the refresh guide shows.

**Delivery time note:** counts from the day the client shares
2–3 real monthly exports (so every layout/format variant is
seen) plus the product→category list if they have one — not
from order placement. If only one month is shared, the pack is
built for that shape and the limit is stated in the delivery
note, not hidden.

**Proof this service works:** this repo's SAMPLE — six
differently-shaped monthly files combined by one specification,
1,513 rows in → 1,427 clean lines, net PKR 2,197,715, 187
defects handled (44 duplicates incl. a re-sent month caught by
cross-append dedupe, 55 blank categories filled, 24 rows
quarantined with reasons), live SUMIFS dashboard verified by
LibreOffice recalculation, and a verification suite that
recomputes every number independently from the raw files.
