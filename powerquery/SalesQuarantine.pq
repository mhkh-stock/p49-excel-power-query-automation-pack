// SalesQuarantine -- rows refused by the clean table, with reasons (P49).
// Paste as a blank query named SalesQuarantine; load to a worksheet
// so a human sees exactly what was refused and why. Nothing is
// silently deleted: every rejected row lands here.
//
// HONEST NOTE: written to spec, NOT executed in Excel on the build
// machine. src/transform.py ran the identical steps as the proof.
let
    Source = SalesFolderCombine,
    WithReason = Table.AddColumn(Source, "reason", (r) =>
        if r[order_id] = null or r[order_id] = "" then "missing order_id"
        else if r[sale_date] = null then "unparseable date"
        else if r[qty] = null then "unparseable qty"
        else if r[qty] = 0 then "zero qty"
        else if r[price_unparseable] then "unparseable unit price"
        else if r[unit_price] <> null and r[unit_price] <= 0
            then "non-positive unit price"
        else if r[amount_unparseable] or r[amount] = null
            then "unparseable amount"
        else if r[category] = null then "unknown product, blank category"
        else if r[lookup_category] <> null
                and r[lookup_category] <> r[category]
            then "category contradicts product lookup"
        else if r[channel] = null then "unknown channel"
        else null, type nullable text),
    Rejected = Table.SelectRows(WithReason, (r) => r[reason] <> null)
in
    Rejected
