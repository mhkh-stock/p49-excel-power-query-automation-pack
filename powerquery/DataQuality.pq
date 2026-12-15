// DataQuality -- one-row audit of what the refresh did (P49).
// Paste as a blank query named DataQuality. Compare its numbers
// with last month's: a sudden jump in duplicates or quarantine
// means the new export changed shape -- investigate before
// reporting. (Defects fixed inside fnCleanMonth -- blank
// categories filled, prices derived, amounts corrected -- are
// counted in the Python proof's audit; in Excel, add a
// Table.AddColumn flag inside fnCleanMonth if you need them live.)
//
// HONEST NOTE: written to spec, NOT executed in Excel on the build
// machine. src/transform.py ran the identical steps as the proof.
let
    Combined = SalesFolderCombine,
    Clean = SalesClean,
    Quarantine = SalesQuarantine,
    Audit = Table.FromRecords({[
        files_read = List.Count(List.Distinct(Combined[source_file])),
        rows_combined = Table.RowCount(Combined),
        rows_quarantined = Table.RowCount(Quarantine),
        rows_clean = Table.RowCount(Clean),
        duplicates_dropped = Table.RowCount(Combined)
            - Table.RowCount(Quarantine) - Table.RowCount(Clean),
        return_lines = List.Sum(Clean[is_return]),
        net_revenue_pkr = List.Sum(Clean[amount])
    ]})
in
    Audit
