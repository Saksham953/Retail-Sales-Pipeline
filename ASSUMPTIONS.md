# Assumptions

## Source
- **Source file:** The Excel downloads I tried each held one sheet with 1,048,575 rows. That is Excel's row limit (1,048,576 including the header), so the data was truncated. I used `online_retail_II.csv`, which contains all 1,067,371 rows.
- **Encoding:** Read as UTF-8 (the first attempt succeeded) with no type conversion. Customer IDs are stored as text with a `.0` suffix and are normalised in R3.

## Reference data
- **Non-product codes (R4):** Matched on an uppercase key, because MySQL's default collation is case-insensitive and `M` and `m` would otherwise collide. The raw code is kept beside the key. The `m` row was merged into `M`, leaving 11 codes from 12 rows.
- **FX calendar (R7):** Rates are filled forward over every calendar day from the first rate (2009-10-30) to the last rate (2012-01-31), giving 824 days. The calendar runs past the invoice period, which is harmless because lookups only use dates in the data. Each day stores the date of the rate used (`rate_source_date`).

## R1: Duplicates
R1 (duplicates): A row is a duplicate when all eight source fields (Invoice, StockCode, Description, Quantity, InvoiceDate, Price, Customer ID, Country) match an earlier row exactly. Comparison is case-sensitive, does not ignore spaces, and treats blanks as equal to other blanks. The first occurrence is kept. Each removed row is logged with its source line number. Checked in MySQL with a binary-collation DISTINCT: removed 34,335 rows, leaving 1,033,036.

## R2: Cancellations
R2 (cancellations and write-offs), applied after R1: Classification runs on the 1,033,036 lines that survive deduplication. There are 19,104 lines on cancellation invoices (invoice starts with C). Of these, 19,103 have negative quantity and 1 has positive quantity (source row 76801, invoice C496350, stock code M), which is flagged cancel_sign_anomaly. There are 3,393 write-off lines (normal invoice, negative quantity). Before R1 the counts were 19,494 and 3,457, and the difference is the duplicates R1 removed. R2 removes nothing. The anomaly is excluded from revenue, and R4 also excludes it.

## R3: Blank customer IDs
R3 (blank customer IDs): Checked in MySQL before writing the rule. All 1,067,371 lines are either blank (243,007) or a whole-number float stored as text, such as 13085.0 (824,364). No other formats occur. Blank IDs are kept and mapped to placeholder customer 0, and are excluded from per-customer metrics. Float IDs are converted to integers by stripping the .0 suffix.

R3 (customer count): The fact table holds 5,943 distinct customer keys. One is the placeholder for blank-ID cash sales, so 5,942 identified customers. Placeholder lines: 235,146, which is 243,007 blank-ID lines before R1 less 7,861 blank-ID duplicates removed by R1.

## R4: Non-product codes
R4 (non-product codes): Exclusion follows non_product_codes.csv only, as the brief specifies. Codes are matched on an uppercase, trimmed key, so m matches M (5 lowercase lines). Before R1, 5,786 lines match. After R1 removes duplicates, 5,674 lines are flagged and excluded from product revenue. Five codes are not in the file but their descriptions show they are non-product: CRUK (CRUK Commission, 16 lines), B (Adjust bad debt, 6 lines), and ADJUST2 (Adjustment by Peter, 3 lines). These 25 lines are not flagged, because the file is the stated source of truth. Excluding them would change product revenue, so their effect is reported as a sensitivity figure in RESULTS.md. C3 and GIFT have no description and are left unflagged as unresolved.

## R5: Odd prices
R5 (odd prices): Zero-price lines are flagged and kept. They contribute £0 to revenue, because revenue is quantity × price. Before R1 there are 6,202 zero-price lines. After R1, 6,014 remain. The brief calls them free samples, but the data shows three groups: stock write-offs (negative quantity, 3,457 lines before R1, the same rows as R2's write-offs), positive-quantity lines with no customer that look like samples, and a few with adjustment descriptions such as "damaged", "missing" and "check". The audit log records the sub-type of each. 92 lines described only as "?" are unresolved. Five negative-price lines, all bad-debt adjustments (code B, -£11,062 to -£53,594, no customer), are rejected and logged, as the brief specifies. Their invoice numbers are unique, so R1 removes none of them.

## R6: Line totals
R6 (line totals): gross_gbp is quantity × price, computed with Decimal from the text values. Floats are never used. The product of a whole-number quantity and a two-decimal price is exact, so no rounding is needed at this step. The fact table will store the exact value. Rounding to 2 decimal places happens only when a figure is reported, using round-half-up, after all conversions are complete. Both quantity and price passed a format check in MySQL before the rule was written (0 malformed values in either column).

## R7: Currency conversion
R7 input checks: invoice_date is stored as ISO text (2009-12-01 07:46:00). All 1,067,371 values convert to DATETIME, with 0 unparsed. The first invoice is 1 Dec 2009 and the last is 9 Dec 2011, both within the FX calendar (30 Oct 2009 to 31 Jan 2012). No invoice precedes the first rate, so R7 logs no pre-rate lines.

## R8: Country and region
R8 (country and region): Country is mapped through country_region.csv on its exact raw value. Two raw values map to Unknown rather than to a real country: Unspecified (756 lines) and European Community (61 lines), 817 lines in total before R1. Both are kept as Unknown, not dropped or guessed. Every other staged country has a mapping, so no line falls through to NULL. European Community is a trading bloc rather than a country, and Unspecified has no country at all, so Unknown is the honest label for both.