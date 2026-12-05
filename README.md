# fiscal-sum-check

[![Checks](https://github.com/bde-labs/fiscal-sum-check/actions/workflows/checks.yml/badge.svg)](https://github.com/bde-labs/fiscal-sum-check/actions/workflows/checks.yml) ![Python 3.9+](https://img.shields.io/badge/python-3.9%2B-blue) ![Zero Dependencies](https://img.shields.io/badge/dependencies-none-brightgreen) ![MIT License](https://img.shields.io/badge/license-MIT-green)

An offline checker for saved U.S. Treasury Fiscal Data API files: the Monthly Treasury Statement (Tables 3, 4, 5 and 9) and Debt to the Penny. Each of these tables prints totals next to their parts, and a month next to a year-to-date figure. This tool adds the published numbers up again and prints every place where they do not agree: the table, the date, the line, the numbers and the gap.

It checks the published numbers against each other only. A file that passes can still be wrong. It does not say which of two disagreeing numbers is right, and it does not separate Treasury revisions of earlier months from errors. It reads saved files only, never uses the network, writes nothing and never changes a file. Python 3.9 or later, standard library only.

## Run

```
python3 -B -m fiscal_sum_check [--json] FILE...
```

Each `FILE` is one saved API response: a JSON object with a `data` array of row objects whose values are strings. The API writes a missing value as the string `"null"`; such a value is skipped and never read as zero. The dataset is chosen from the field names, so files of different datasets can be given together. Rows from several files of one dataset are merged by `record_date` and line, so give every page of a paged download; a release split across pages and only partly loaded can show false sum errors.

Each finding is one line: `<where> <record_date> <line> <check> <severity>: <message>`. `<where>` is the dataset, or the file for `layout`, `input` and `json` lines. `<line>` is the `line_code_nbr`, or `-`. Characters outside printable ASCII print as Python backslash escapes, for example `\x1b`; in a file name a space prints as `\x20`. Then a counts line, `result errors=<n> warnings=<n>` and a `not checked:` line. `--json` prints the same as one JSON object instead.

Exit code: 2 when a file cannot be read (a FIFO or other file that is not a regular file included), is larger than 400,000,000 bytes, is not UTF-8 JSON without repeated keys, or has no `data` array; else 1 when there is any error; else 0.

## Layouts

| Dataset | Endpoint | Fields used |
|---|---|---|
| `debt_to_penny` | `v2/accounting/od/debt_to_penny` | `record_date`, `tot_pub_debt_out_amt`, `debt_held_public_amt`, `intragov_hold_amt` |
| `mts_table_3`, `mts_table_9` | `v1/accounting/mts/mts_table_3`, `mts_table_9` | `record_date`, `table_nbr`, `line_code_nbr`, `classification_desc`, `data_type_cd`, `current_month_rcpt_outly_amt`, `current_fytd_rcpt_outly_amt`, `prior_fytd_rcpt_outly_amt` |
| `mts_table_4` | `v1/accounting/mts/mts_table_4` | the same text fields, and `gross_rcpt`, `refund` and `net_rcpt` amounts for `current_month`, `current_fytd` and `prior_fytd` |
| `mts_table_5` | `v1/accounting/mts/mts_table_5` | the same text fields, and `gross_outly`, `app_rcpt` and `net_outly` amounts for the same three periods |

A row with `tot_pub_debt_out_amt` is Debt to the Penny; a row whose `table_nbr` is `3`, `4`, `5` or `9` is that Monthly Treasury Statement table. Other fields are ignored. A row is used only when every field it needs is a JSON string and: `record_date` is a real `YYYY-MM-DD` date (the last day of a month for the statement tables); each amount is `"null"` or a decimal with exactly 2 places and no leading zero, for example `-1431000.00`; `line_code_nbr` is 1 to 9 digits without a leading zero; `data_type_cd` is 1 to 3 capital letters; `classification_desc` is 1 to 1000 characters. Other rows are counted in one `layout` error per file and not used.

A row of a statement table is known by its `record_date` and `line_code_nbr`; Debt to the Penny by its `record_date`. A repeated row with the same values is counted once. A repeated row with different values is a `duplicate` error and is ignored. Across releases a line is the same line only when `line_code_nbr`, `classification_desc` and `data_type_cd` all match. (`classification_id` changes in every release, so it is not used.)

## Checks

Two numbers agree when they differ by $1 or less.

| Check | Severity | When |
|---|---|---|
| `identity` | error | Debt to the Penny: the total is not held by the public plus intragovernmental holdings (only when all three are present). |
| `identity` | error | Tables 4 and 5, for each of the month, year-to-date and prior year-to-date columns: gross minus refunds (Table 4) or applicable receipts (Table 5) is not net (only when all three are present). |
| `identity` | error | Table 3, for each of the three columns: lines 20, 30, 50, 60, 70, 80, 90, 100, 110 and 120 do not add to line 130; line 140 plus line 150 is not line 130; line 500 plus line 510 is not line 490; line 130 minus line 490 is not line 520 (only when every line is present and not `"null"`). |
| `identity` | error | Table 5, for each of the three net columns: the detail lines (`data_type_cd` `D`) do not add to the one `Total Outlays` line. A `"null"` detail value is left out of the sum and counted in the message; when every detail value is `"null"`, or `Total Outlays` is missing or appears twice, the sum is not tested. |
| `cross` | warning | Table 3 line 490 differs from the Table 5 `Total Outlays` net value of the same release, for any of the three columns. |
| `continuity` | warning | For a release that is not October and a line also in the previous month's release: this year-to-date minus the previous year-to-date is not the month value. |
| `prior-year` | warning | For a line also in the release of the same month a year earlier: the prior year-to-date value is not that release's year-to-date value. |
| `layout` | error, info | No `data` array; an empty one; field names that match no layout; rows that are not used. One info line per file gives the dataset, the number of rows that pass the row rules (repeats included) and their date range. |
| `duplicate`, `input`, `json` | error | A repeated row with different values; a file that cannot be read; a file that is not JSON. |

`continuity` and `prior-year` compare different releases, so a later release that restates an earlier month also shows up here. Their messages end "published columns disagree; revisions were not tested". They use the `rcpt_outly` column for Tables 3 and 9 and the net column for Tables 4 and 5.

The line numbers, the $1 tolerance and the field names are from the layout read in December 2026.

## Not checked

Whether any published number is right; which disagreements are Treasury revisions; October's month value against its year-to-date value; the sums inside Table 9; Tables 1, 2, 6, 7 and 8 and every other dataset. The tool never fetches data and never repairs a file.

## Quickstart

Run directly with `uvx` or install with `pipx` / `pip` (Python 3.9+, zero dependencies):

```sh
# Run without installing on your own saved Treasury JSON export
uvx --from git+https://github.com/bde-labs/fiscal-sum-check fiscal-sum-check path/to/treasury-export.json

# Or install as a CLI command
pipx install git+https://github.com/bde-labs/fiscal-sum-check
fiscal-sum-check path/to/treasury-export.json

# Or clone the repository and run on a bundled sample
git clone https://github.com/bde-labs/fiscal-sum-check.git && cd fiscal-sum-check
python3 -B -m fiscal_sum_check samples/debt-ok.json
```

## Contributing

Bug reports, sanitized edge-case fixtures, and rule ideas are welcome. Open an [issue](https://github.com/bde-labs/fiscal-sum-check/issues) or start a [discussion](https://github.com/bde-labs/fiscal-sum-check/discussions). Run `bash check` from the repository root to verify all tests offline.
