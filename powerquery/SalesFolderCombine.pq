// SalesFolderCombine -- combine every monthly file in a folder (P49).
// Paste into Power Query as a blank query named SalesFolderCombine.
// Requires: fnCleanMonth (function query) and a parameter/text cell
// named FolderPath pointing at the folder holding the monthly CSVs,
// plus a small manifest table (FileManifest) declaring each file's
// date format -- formats are declared, never guessed.
//
// HONEST NOTE: written to spec, NOT executed in Excel on the build
// machine. src/transform.py ran the identical steps as the proof.
let
    // Manifest: one row per monthly file with its declared format.
    // In the workbook this is the FileManifest table on Refresh_Guide;
    // Table.FromRecords below mirrors the SAMPLE so the query is
    // self-contained. Replace with Excel.CurrentWorkbook(){[Name=
    // "FileManifest"]}[Content] to drive it from the sheet.
    Manifest = Table.FromRecords({
        [file = "sales_2026-06_SAMPLE.csv", date_format = "yyyy-MM-dd"],
        [file = "sales_2026-07_SAMPLE.csv", date_format = "dd/MM/yyyy"],
        [file = "sales_2026-08_SAMPLE.csv", date_format = "dd-MMM-yyyy"],
        [file = "sales_2026-09_SAMPLE.csv", date_format = "MM/dd/yyyy"],
        [file = "sales_2026-10_SAMPLE.csv", date_format = "dd.MM.yyyy"],
        [file = "sales_2026-11_SAMPLE.csv", date_format = "dd MMM yyyy"]
    }),

    Files = Folder.Files(FolderPath),
    CsvOnly = Table.SelectRows(Files,
        (r) => Text.Lower(r[Extension]) = ".csv"),
    Joined = Table.NestedJoin(CsvOnly, {"Name"}, Manifest, {"file"},
                 "manifest", JoinKind.Inner),
    // A CSV in the folder with no manifest row (or a manifest row
    // with no file) must fail loudly: silently skipping it would
    // drop a month of sales, and guessing its date format is how
    // day/month swaps happen.
    Checked = if Table.RowCount(Joined) <> Table.RowCount(Manifest)
                 or Table.RowCount(Joined) <> Table.RowCount(CsvOnly)
              then error Error.Record(
                  "Manifest mismatch",
                  "Every CSV in the folder needs one manifest row "
                  & "with its declared date format, and every "
                  & "manifest row needs its file. Check both.")
              else Joined,
    Expanded = Table.ExpandTableColumn(Checked, "manifest",
                   {"date_format"}, {"date_format"}),

    // Clean each file with the shared function, keep the source name.
    Cleaned = Table.AddColumn(Expanded, "cleaned",
        (r) => Table.AddColumn(
                   fnCleanMonth(r[Content], r[date_format]),
                   "source_file", (x) => r[Name], type text)),
    Combined = Table.Combine(Cleaned[cleaned]),

    // Helper columns the dashboard formulas use.
    WithMonth = Table.AddColumn(Combined, "month",
        (r) => if r[sale_date] = null then null
               else Date.ToText(r[sale_date], [Format = "yyyy-MM"]),
        type nullable text),
    WithReturn = Table.AddColumn(WithMonth, "is_return",
        (r) => if r[qty] <> null and r[qty] < 0 then 1 else 0,
        type number),
    Sorted = Table.Sort(WithReturn, {{"sale_date", Order.Ascending},
                                     {"order_id", Order.Ascending}})
in
    Sorted
