// fnCleanMonth -- clean ONE monthly sales file (P49, SAMPLE spec).
// Paste into Power Query: Home > Advanced Editor, name the query
// fnCleanMonth. It is a function: fnCleanMonth(fileContent, dateFormat).
//
// HONEST NOTE: this M code was written to spec and reviewed against
// the Python twin (src/transform.py), but it was NOT executed in
// Excel on the build machine (no Excel there). The Python twin ran
// the identical steps and produced every number in this pack.
// First refresh in real Excel: check the quarantine query is empty
// of surprises before trusting the dashboard.
//
// dateFormat examples: "yyyy-MM-dd", "dd/MM/yyyy", "dd-MMM-yyyy",
// "MM/dd/yyyy", "dd.MM.yyyy", "dd MMM yyyy". The format is declared
// per file in the manifest table -- never guessed, because
// 03/04/2026 means different days in the DD/MM and MM/DD files.
(fileContent as binary, dateFormat as text) as table =>
let
    // Header synonyms seen across the six monthly exports.
    // Left: canonical name. Right: every spelling a month used.
    HeaderMap = [
        order_id   = {"Order ID", "invoice_no", "Bill No", "order_id",
                      "Invoice", "ID"},
        sale_date  = {"Date", "sale_dt", "Bill Date", "txn_date",
                      "Dated", "Sale Date"},
        product    = {"Item", "product_name", "Product", "sku_name",
                      "Item Name", "Product Name"},
        category   = {"Category", "cat", "Dept", "category", "Group"},
        channel    = {"Channel", "channel_name", "Sale Type",
                      "channel", "Medium"},
        qty        = {"Qty", "qty_sold", "Quantity", "units",
                      "Qty (pcs)", "Quantity Sold"},
        unit_price = {"Unit Price (Rs)", "unit_price", "Rate",
                      "price_pkr", "Price", "Unit Price PKR"},
        amount     = {"Amount", "amount_pkr", "Total (Rs)",
                      "line_total_pkr", "Net Amount", "Amount PKR"}
    ],
    Canonical = Record.FieldNames(HeaderMap),

    Source = Csv.Document(fileContent,
        [Delimiter = ",", Encoding = 65001, QuoteStyle = QuoteStyle.Csv]),
    Promoted = Table.PromoteHeaders(Source, [PromoteAllScalars = true]),

    // Rename whichever synonym this file used to the canonical name.
    Renames = List.Select(
        List.Transform(Canonical, (c) =>
            let present = List.Select(Record.Field(HeaderMap, c),
                              (h) => List.Contains(Table.ColumnNames(Promoted), h))
            in if List.IsEmpty(present) then null else {present{0}, c}),
        (x) => x <> null),
    Renamed = Table.RenameColumns(Promoted, Renames, MissingField.Ignore),
    // Extra columns (e.g. September's Notes) are dropped here.
    Selected = Table.SelectColumns(Renamed, Canonical, MissingField.UseNull),

    // Everything arrives as text; trim before any parsing.
    Trimmed = Table.TransformColumns(Selected,
        List.Transform(Canonical, (c) =>
            {c, (v) => if v = null then null else Text.Trim(Text.From(v)),
             type nullable text})),
    NoBlankRows = Table.SelectRows(Trimmed,
        (r) => List.AnyTrue(List.Transform(Canonical,
                    (c) => Record.Field(r, c) <> null
                           and Record.Field(r, c) <> ""))),

    // Money text -> number: "(Rs 450)" is a negative (return),
    // "Rs 1,200" / "PKR 1,200.00" / "Rs. 1,200.00" all parse.
    ParseMoney = (t as nullable text) as nullable number =>
        if t = null or t = "" then null else
        let
            paren = Text.StartsWith(t, "(") and Text.EndsWith(t, ")"),
            inner = if paren then Text.Trim(Text.BetweenDelimiters(t, "(", ")"))
                    else t,
            neg   = paren or Text.StartsWith(inner, "-"),
            bare  = Text.Trim(Text.Replace(
                        Text.Replace(
                            Text.Replace(
                                Text.Replace(inner, "PKR", ""),
                            "Rs.", ""), "Rs", ""), ",", "")),
            value = try Number.FromText(Text.Trim(
                        if Text.StartsWith(bare, "-")
                        then Text.AfterDelimiter(bare, "-") else bare))
                    otherwise null
        in if value = null then null else if neg then -value else value,

    // Qty text -> integer: "2 pcs" and "-1" both parse.
    ParseQty = (t as nullable text) as nullable number =>
        if t = null or t = "" then null
        else try Number.FromText(Text.Trim(Text.Replace(
                 Text.Lower(t), "pcs", ""))) otherwise null,

    Typed = Table.TransformColumns(NoBlankRows, {
        {"sale_date",  (t) => try Date.FromText(t,
                            [Format = dateFormat, Culture = "en-GB"])
                          otherwise null, type nullable date},
        {"qty",        ParseQty,   type nullable number},
        {"unit_price", ParseMoney, type nullable number},
        {"amount",     ParseMoney, type nullable number}
    }),

    // Channel synonyms -> canonical (case-insensitive).
    ChannelMap = [counter = "In-store", #"walk-in" = "In-store",
                  shop = "In-store", #"in-store" = "In-store",
                  retail = "In-store", whatsapp = "WhatsApp",
                  wa = "WhatsApp", #"whatsapp order" = "WhatsApp",
                  online = "Online", web = "Online",
                  #"e-store" = "Online"],
    WithChannel = Table.TransformColumns(Typed, {
        {"channel", (t) => if t = null then null
                           else Record.FieldOrDefault(ChannelMap,
                                    Text.Lower(t), null),
         type nullable text},
        {"category", (t) => if t = null or t = "" then null
                            else Text.Proper(t), type nullable text}
    }),

    // Blank category filled from the product lookup (merge, not guess).
    ProductCategory = Table.FromRecords({
        [product = "Atta 10kg", category_fill = "Grocery"],
        [product = "Rice 5kg", category_fill = "Grocery"],
        [product = "Sugar 1kg", category_fill = "Grocery"],
        [product = "Cooking Oil 1L", category_fill = "Grocery"],
        [product = "Daal Chana 1kg", category_fill = "Grocery"],
        [product = "Tea 950g", category_fill = "Beverages"],
        [product = "Soft Drink 1.5L", category_fill = "Beverages"],
        [product = "Juice 1L", category_fill = "Beverages"],
        [product = "Detergent 1kg", category_fill = "Household"],
        [product = "Soap 3-pack", category_fill = "Household"],
        [product = "Dishwash Liquid", category_fill = "Household"],
        [product = "Shampoo 340ml", category_fill = "Personal Care"],
        [product = "Toothpaste", category_fill = "Personal Care"],
        [product = "Hand Wash", category_fill = "Personal Care"],
        [product = "Biscuits Family Pack", category_fill = "Snacks"],
        [product = "Chips Large", category_fill = "Snacks"],
        [product = "Namkeen 400g", category_fill = "Snacks"],
        [product = "Milk 1L", category_fill = "Dairy"],
        [product = "Yogurt 500g", category_fill = "Dairy"],
        [product = "Butter 200g", category_fill = "Dairy"]
    }),
    Merged = Table.NestedJoin(WithChannel, {"product"},
                 ProductCategory, {"product"}, "lookup", JoinKind.LeftOuter),
    Expanded = Table.ExpandTableColumn(Merged, "lookup",
                   {"category_fill"}, {"category_fill"}),
    Filled = Table.TransformColumns(Expanded, {
        {"category", (t) => t, type nullable text}}),
    WithCategory = Table.AddColumn(Filled, "category_final",
        (r) => if r[category] <> null then r[category]
               else r[category_fill], type nullable text),
    Dropped = Table.RemoveColumns(WithCategory,
                  {"category", "category_fill"}),
    RenamedBack = Table.RenameColumns(Dropped,
                      {{"category_final", "category"}}),

    // Missing unit price derived from amount/qty; amount then
    // recomputed as qty * unit_price so stated totals that
    // disagreed are corrected, never trusted.
    WithPrice = Table.AddColumn(RenamedBack, "unit_price_final",
        (r) => if r[unit_price] <> null then r[unit_price]
               else if r[qty] <> null and r[qty] <> 0 and r[amount] <> null
                    then Number.Round(Number.Abs(r[amount])
                                      / Number.Abs(r[qty]), 2)
                    else null, type nullable number),
    WithAmount = Table.AddColumn(WithPrice, "amount_final",
        (r) => if r[qty] = null or r[unit_price_final] = null then null
               else Number.Round(r[qty] * r[unit_price_final], 2),
        type nullable number),
    Clean = Table.RenameColumns(
        Table.RemoveColumns(WithAmount, {"unit_price", "amount"}),
        {{"unit_price_final", "unit_price"},
         {"amount_final", "amount"}})
in
    Clean
