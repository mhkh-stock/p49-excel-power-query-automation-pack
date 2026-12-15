// SalesClean -- the table the dashboard reads (P49).
// Paste as a blank query named SalesClean; load to a worksheet
// table also named SalesClean. Requires SalesFolderCombine.
//
// Two rules, in this order:
//  1. quarantine split -- rows that cannot be trusted never reach
//     the dashboard (see SalesQuarantine.pq for the other half);
//  2. dedupe on order_id across the WHOLE append, so exact
//     re-exported blocks and a month re-sending last month's rows
//     (November re-sent 8 October rows in the SAMPLE) count once.
//
// HONEST NOTE: written to spec, NOT executed in Excel on the build
// machine. src/transform.py ran the identical steps as the proof.
let
    Source = SalesFolderCombine,
    Trustworthy = Table.SelectRows(Source, (r) =>
        r[order_id] <> null and r[order_id] <> ""
        and r[sale_date] <> null
        and r[qty] <> null and r[qty] <> 0
        and r[unit_price] <> null and r[unit_price] > 0
        and r[amount] <> null
        and not r[price_unparseable] and not r[amount_unparseable]
        and r[category] <> null and r[channel] <> null
        and (r[lookup_category] = null
             or r[lookup_category] = r[category])),
    // Table.Distinct keeps the first row per order_id; the combine
    // step sorted by date, so the original month wins over a
    // re-sent copy.
    Deduped = Table.Distinct(Trustworthy, {"order_id"}),
    Typed = Table.TransformColumnTypes(Deduped, {
        {"order_id", type text}, {"sale_date", type date},
        {"month", type text}, {"product", type text},
        {"category", type text}, {"channel", type text},
        {"qty", Int64.Type}, {"unit_price", type number},
        {"amount", type number}, {"is_return", Int64.Type},
        {"source_file", type text}})
in
    Typed
