"""Tests for fiscal_sum_check. All data is made up and built in memory; no file is written."""
import io
import json
import unittest
from decimal import Decimal
from typing import Dict, List, Optional, Tuple

from fiscal_sum_check.cli import USAGE, main

PERIODS = ("current_month", "current_fytd", "prior_fytd")
RELEASES = ("2024-09-30", "2024-10-31", "2024-11-30", "2024-12-31", "2025-12-31")
RECEIPTS = ("20", "30", "50", "60", "70", "80", "90", "100", "110", "120")


def fiscal(date: str) -> Tuple[int, int]:
    """Fiscal year and fiscal month (October is month 1)."""
    year, month = int(date[0:4]), int(date[5:7])
    return (year + 1, month - 9) if month >= 10 else (year, month + 3)


def base(seed: int, fy: int, k: int) -> Decimal:
    return Decimal(1000 * seed + 10 * k + fy % 10) + Decimal("0.25")


def periods(seed: int, date: str) -> Dict[str, Decimal]:
    fy, k = fiscal(date)
    return {
        "current_month": base(seed, fy, k),
        "current_fytd": sum((base(seed, fy, j) for j in range(1, k + 1)), Decimal(0)),
        "prior_fytd": sum((base(seed, fy - 1, j) for j in range(1, k + 1)), Decimal(0)),
    }


def text(value: Optional[Decimal]) -> str:
    return "null" if value is None else format(value, "f")


def mts_row(table: str, date: str, line: str, desc: str, kind: str,
            values: Dict[str, Optional[Decimal]]) -> Dict[str, str]:
    row = {"record_date": date, "table_nbr": table, "line_code_nbr": line,
           "classification_desc": desc, "data_type_cd": kind, "src_line_nbr": "1"}
    for name, value in values.items():
        row[name] = text(value)
    return row


def table3(date: str) -> List[Dict[str, str]]:
    seeds = {line: n + 1 for n, line in enumerate(RECEIPTS + ("170", "180"))}
    rows = [mts_row("3", date, "10", "Budget Receipts", "S",
                    {"%s_rcpt_outly_amt" % p: None for p in PERIODS})]
    per = {line: periods(seed, date) for line, seed in seeds.items()}
    for p in PERIODS:
        per.setdefault("130", {})[p] = sum((per[x][p] for x in RECEIPTS), Decimal(0))
        per.setdefault("150", {})[p] = per["50"][p]
        per.setdefault("140", {})[p] = per["130"][p] - per["150"][p]
        per.setdefault("490", {})[p] = per["170"][p] + per["180"][p]
        per.setdefault("510", {})[p] = per["180"][p]
        per.setdefault("500", {})[p] = per["490"][p] - per["510"][p]
        per.setdefault("520", {})[p] = per["130"][p] - per["490"][p]
    names = {"130": "Total Receipts", "140": "(On-Budget)", "150": "(Off-Budget)",
             "490": "Total Outlays", "500": "(On-Budget)", "510": "(Off-Budget)",
             "520": "Surplus (+) or Deficit (-)", "170": "Legislative Branch", "180": "Judicial Branch"}
    for line in sorted(per, key=int):
        kind = "D" if line in seeds else "T"
        rows.append(mts_row("3", date, line, names.get(line, "Receipt line " + line), kind,
                            {"%s_rcpt_outly_amt" % p: per[line][p] for p in PERIODS}))
    return rows


def table4(date: str) -> List[Dict[str, str]]:
    gross, refund = periods(21, date), periods(22, date)
    plain = periods(23, date)
    rows = [mts_row("4", date, "20", "Individual Income Taxes", "D", dict(
        [("%s_gross_rcpt_amt" % p, gross[p]) for p in PERIODS]
        + [("%s_refund_amt" % p, refund[p]) for p in PERIODS]
        + [("%s_net_rcpt_amt" % p, gross[p] - refund[p]) for p in PERIODS]))]
    rows.append(mts_row("4", date, "30", "Customs Duties", "D", dict(
        [("%s_gross_rcpt_amt" % p, plain[p]) for p in PERIODS]
        + [("%s_refund_amt" % p, None) for p in PERIODS]
        + [("%s_net_rcpt_amt" % p, plain[p]) for p in PERIODS])))
    return rows


def table5(date: str) -> List[Dict[str, str]]:
    one, two, receipts = periods(11, date), periods(12, date), periods(31, date)

    def values(gross: Dict[str, Decimal], app: Optional[Dict[str, Decimal]],
               net: Dict[str, Decimal]) -> Dict[str, Optional[Decimal]]:
        out: Dict[str, Optional[Decimal]] = {}
        for p in PERIODS:
            out["%s_gross_outly_amt" % p] = gross[p]
            out["%s_app_rcpt_amt" % p] = None if app is None else app[p]
            out["%s_net_outly_amt" % p] = net[p]
        return out

    gross_one = {p: one[p] + receipts[p] for p in PERIODS}
    total_net = {p: one[p] + two[p] for p in PERIODS}
    total_gross = {p: gross_one[p] + two[p] for p in PERIODS}
    return [
        mts_row("5", date, "1000", "Legislative Branch", "D", values(gross_one, receipts, one)),
        mts_row("5", date, "1010", "Judicial Branch", "D", values(two, None, two)),
        mts_row("5", date, "1020", "Total Outlays", "T", values(total_gross, receipts, total_net)),
    ]


def table9(date: str) -> List[Dict[str, str]]:
    return [mts_row("9", date, line, desc, "D",
                    {"%s_rcpt_outly_amt" % p: v for p, v in periods(seed, date).items()})
            for line, desc, seed in (("20", "Individual Income Taxes", 41), ("140", "National Defense", 42))]


def debt() -> List[Dict[str, str]]:
    rows = [{"record_date": "2025-08-01", "tot_pub_debt_out_amt": "300.50",
             "debt_held_public_amt": "null", "intragov_hold_amt": "null", "src_line_nbr": "1"}]
    for date, public, intra in (("2025-08-04", "200.25", "100.50"), ("2025-08-05", "201.00", "100.00")):
        rows.append({"record_date": date, "tot_pub_debt_out_amt": text(Decimal(public) + Decimal(intra)),
                     "debt_held_public_amt": public, "intragov_hold_amt": intra, "src_line_nbr": "1"})
    return rows


def dataset(name: str) -> List[Dict[str, str]]:
    if name == "debt":
        return debt()
    build = {"t3": table3, "t4": table4, "t5": table5, "t9": table9}[name]
    return [row for date in RELEASES for row in build(date)]


NAMES = ("debt", "t3", "t4", "t5", "t9")


def files(changes: Optional[Dict[str, List[Dict[str, str]]]] = None) -> Dict[str, object]:
    data: Dict[str, object] = {}
    for name in NAMES:
        rows = changes[name] if changes and name in changes else dataset(name)
        data[name + ".json"] = json.dumps({"data": rows, "meta": {}}).encode("utf-8")
    return data


def change(name: str, date: str, line: str, field: str, delta: str) -> Dict[str, List[Dict[str, str]]]:
    rows = dataset(name)
    hits = 0
    for row in rows:
        if row["record_date"] == date and row.get("line_code_nbr", "-") == line:
            row[field] = text(Decimal(row[field]) + Decimal(delta))
            hits += 1
    assert hits == 1, (name, date, line, field)
    return {name: rows}


def run(argv: List[str], data: Dict[str, object]) -> Tuple[int, str, str]:
    def read(path: str, limit: int) -> bytes:
        if path not in data:
            raise OSError("missing")
        value = data[path]
        if isinstance(value, Exception):
            raise value
        return value  # type: ignore[return-value]

    out, err = io.StringIO(), io.StringIO()
    code = main(argv, out, err, read)
    return code, out.getvalue(), err.getvalue()


ALL = [name + ".json" for name in NAMES]
FOOTER = ("not checked: whether any published number is right, which disagreements are "
          "Treasury revisions, October month against year-to-date, Table 9 sums, "
          "other tables and datasets")
NOTE = "; published columns disagree; revisions were not tested"
DEC = ' is not a decimal with 2 places or "null"'
CLEAN_INFO = [
    "debt.json - - layout info: dataset=debt_to_penny rows=3 first=2025-08-01 last=2025-08-05",
    "t3.json - - layout info: dataset=mts_table_3 rows=100 first=2024-09-30 last=2025-12-31",
    "t4.json - - layout info: dataset=mts_table_4 rows=10 first=2024-09-30 last=2025-12-31",
    "t5.json - - layout info: dataset=mts_table_5 rows=15 first=2024-09-30 last=2025-12-31",
    "t9.json - - layout info: dataset=mts_table_9 rows=10 first=2024-09-30 last=2025-12-31",
]
CLEAN_COUNTS = ("counts files=5 rows=138 duplicates=0 identity-tested=122 cross-tested=15 "
                "continuity-tested=52 prior-year-tested=26")


def findings(out: str) -> List[str]:
    """Finding lines other than the per-file layout info lines."""
    lines = out.splitlines()[:-3]
    return [line for line in lines if " layout info: " not in line]


class CheckTests(unittest.TestCase):
    def test_clean_data_only_info(self) -> None:
        code, out, err = run(ALL, files())
        self.assertEqual((code, err), (0, ""))
        self.assertEqual(out, "\n".join(CLEAN_INFO + [CLEAN_COUNTS, "result errors=0 warnings=0", FOOTER]) + "\n")

    def test_debt_identity(self) -> None:
        code, out, _ = run(ALL, files(change("debt", "2025-08-04", "-", "tot_pub_debt_out_amt", "-10000000000")))
        self.assertEqual(code, 1)
        self.assertEqual(findings(out), [
            "debt_to_penny 2025-08-04 - identity error: total -9999999699.25 but held by the public 200.25"
            " + intragovernmental 100.50 = 300.75 (gap 10000000000.00)"])

    def test_gross_minus_net_identity(self) -> None:
        code, out, _ = run(ALL, files(change("t4", "2024-09-30", "20", "current_month_net_rcpt_amt", "2")))
        self.assertEqual(code, 1)
        self.assertEqual(findings(out), [
            "mts_table_4 2024-09-30 20 identity error: Individual Income Taxes: month: gross 21124.25"
            " minus refunds 22124.25 = -1000.00 but net is -998.00 (gap -2.00)"])
        code, out, _ = run(ALL, files(change("t4", "2024-09-30", "20", "current_month_net_rcpt_amt", "1")))
        self.assertEqual((code, findings(out)), (0, []))

    def test_table3_identities(self) -> None:
        cases = (
            ("20", "mts_table_3 2024-09-30 130 identity error: month: lines 20 to 120 add to 56237.50"
                   " but line 130 is 56242.50 (gap -5.00)"),
            ("150", "mts_table_3 2024-09-30 130 identity error: month: line 140 53118.25 + line 150"
                    " 3119.25 = 56237.50 but line 130 is 56242.50 (gap -5.00)"),
            ("510", "mts_table_3 2024-09-30 490 identity error: month: line 500 11124.25 + line 510"
                    " 12119.25 = 23243.50 but line 490 is 23248.50 (gap -5.00)"),
            ("520", "mts_table_3 2024-09-30 520 identity error: month: line 130 56242.50 minus line 490"
                    " 23248.50 = 32994.00 but line 520 is 32989.00 (gap 5.00)"),
        )
        for line, expected in cases:
            with self.subTest(line=line):
                code, out, _ = run(ALL, files(change("t3", "2024-09-30", line, "current_month_rcpt_outly_amt", "-5")))
                self.assertEqual(code, 1)
                self.assertEqual(findings(out), [expected])

    def test_detail_sum_identity(self) -> None:
        rows = change("t5", "2024-09-30", "1010", "current_month_gross_outly_amt", "7")["t5"]
        for row in rows:
            if row["record_date"] == "2024-09-30" and row["line_code_nbr"] == "1010":
                row["current_month_net_outly_amt"] = text(Decimal(row["current_month_net_outly_amt"]) + 7)
        code, out, _ = run(ALL, files({"t5": rows}))
        self.assertEqual(code, 1)
        self.assertEqual(findings(out), [
            "mts_table_5 2024-09-30 1020 identity error: month: 2 detail lines add to 23255.50 but"
            " Total Outlays is 23248.50 (gap 7.00; 0 null detail values left out)"])
        rows = dataset("t5")
        for row in rows:
            if row["record_date"] == "2024-09-30" and row["line_code_nbr"] == "1010":
                row["current_month_gross_outly_amt"] = "null"
                row["current_month_net_outly_amt"] = "null"
        code, out, _ = run(ALL, files({"t5": rows}))
        self.assertEqual(code, 1)
        self.assertEqual(findings(out), [
            "mts_table_5 2024-09-30 1020 identity error: month: 1 detail lines add to 11124.25 but"
            " Total Outlays is 23248.50 (gap -12124.25; 1 null detail values left out)"])
        rows = dataset("t5")
        for row in rows:
            if row["record_date"] == "2024-09-30" and row["line_code_nbr"] == "1010":
                row["current_month_gross_outly_amt"] = "0.00"
                row["current_month_net_outly_amt"] = "0.00"
        code, out, _ = run(ALL, files({"t5": rows}))
        self.assertEqual(findings(out), [
            "mts_table_5 2024-09-30 1020 identity error: month: 2 detail lines add to 11124.25 but"
            " Total Outlays is 23248.50 (gap -12124.25; 0 null detail values left out)"])
        heading = mts_row("5", "2024-09-30", "990", "Legislative Branch:", "S",
                          {"%s_%s_amt" % (p, g): Decimal("9.00") for p in PERIODS
                           for g in ("gross_outly", "app_rcpt", "net_outly")})
        heading["current_month_app_rcpt_amt"] = "0.00"
        heading["current_fytd_app_rcpt_amt"] = "0.00"
        heading["prior_fytd_app_rcpt_amt"] = "0.00"
        subtotal = dict(heading, line_code_nbr="995", classification_desc="Subtotal", data_type_cd="T")
        code, out, _ = run(ALL, files({"t5": [heading, subtotal] + dataset("t5")}))
        self.assertEqual((code, findings(out)), (0, []))
        self.assertIn(" identity-tested=128 cross-tested=15 ", out)
        rows = dataset("t5")
        for row in rows:
            if row["record_date"] == "2024-09-30" and row["data_type_cd"] == "D":
                row["current_month_net_outly_amt"] = "null"
        code, out, _ = run(ALL, files({"t5": rows}))
        self.assertEqual((code, findings(out)), (0, []))
        self.assertIn(" identity-tested=120 ", out)
        rows = dataset("t5")
        for row in rows:
            if row["record_date"] == "2024-09-30" and row["line_code_nbr"] == "1020":
                row["data_type_cd"] = "D"
        code, out, _ = run(ALL, files({"t5": rows}))
        self.assertEqual((code, findings(out)), (0, []))
        second_total = mts_row("5", "2024-09-30", "980", "Total Outlays", "T",
                               {"%s_%s_amt" % (p, g): Decimal("1.00") for p in PERIODS
                                for g in ("gross_outly", "app_rcpt")})
        second_total.update({"%s_net_outly_amt" % p: "0.00" for p in PERIODS})
        code, out, _ = run(ALL, files({"t5": [second_total] + dataset("t5")}))
        self.assertEqual((code, findings(out)), (0, []))
        self.assertIn(" identity-tested=122 cross-tested=12 ", out)

    def test_cross(self) -> None:
        rows = change("t5", "2024-09-30", "1020", "current_month_net_outly_amt", "5")["t5"]
        for row in rows:
            if row["record_date"] == "2024-09-30" and row["line_code_nbr"] == "1020":
                row["current_month_gross_outly_amt"] = text(Decimal(row["current_month_gross_outly_amt"]) + 5)
        code, out, _ = run(ALL, files({"t5": rows}))
        self.assertEqual(code, 1)
        self.assertEqual(findings(out), [
            "mts_table_5 2024-09-30 1020 identity error: month: 2 detail lines add to 23248.50 but"
            " Total Outlays is 23253.50 (gap -5.00; 0 null detail values left out)",
            "mts_table_3 2024-09-30 490 cross warning: month: Table 3 Total Outlays 23248.50 but"
            " Table 5 Total Outlays 23253.50 (gap -5.00)"])

    def test_continuity(self) -> None:
        code, out, _ = run(ALL, files(change("t9", "2024-11-30", "140", "current_fytd_rcpt_outly_amt", "1000")))
        self.assertEqual(code, 0)
        self.assertEqual(findings(out), [
            "mts_table_9 2024-11-30 140 continuity warning: National Defense: month 42025.25 but"
            " year-to-date 85040.50 minus 2024-10-31 year-to-date 42015.25 = 43025.25 (gap 1000.00)" + NOTE,
            "mts_table_9 2024-12-31 140 continuity warning: National Defense: month 42035.25 but"
            " year-to-date 126075.75 minus 2024-11-30 year-to-date 85040.50 = 41035.25 (gap -1000.00)" + NOTE])
        for field, value in (("classification_desc", "Defense"), ("data_type_cd", "T")):
            with self.subTest(field=field):
                rows = change("t9", "2024-11-30", "140", "current_fytd_rcpt_outly_amt", "1000")["t9"]
                for row in rows:
                    if row["record_date"] == "2024-11-30" and row["line_code_nbr"] == "140":
                        row[field] = value
                code, out, _ = run(ALL, files({"t9": rows}))
                self.assertEqual((code, findings(out)), (0, []))
                self.assertIn(" continuity-tested=50 ", out)
        rows = table9("2024-12-31") + table9("2025-01-31")
        code, out, _ = run(["j.json"], {"j.json": json.dumps({"data": rows}).encode()})
        self.assertEqual((code, findings(out)), (0, []))
        self.assertIn(" continuity-tested=2 ", out)

    def test_prior_year(self) -> None:
        code, out, _ = run(ALL, files(change("t9", "2025-12-31", "20", "prior_fytd_rcpt_outly_amt", "3")))
        self.assertEqual(code, 0)
        self.assertEqual(findings(out), [
            "mts_table_9 2025-12-31 20 prior-year warning: Individual Income Taxes: prior year-to-date"
            " 123078.75 but 2024-12-31 year-to-date 123075.75 (gap 3.00)" + NOTE])

    def test_null_is_skipped_not_zero(self) -> None:
        rows = dataset("debt")
        rows[1]["intragov_hold_amt"] = "null"
        t4 = dataset("t4")
        for row in t4:
            if row["line_code_nbr"] == "30":
                row["current_month_gross_rcpt_amt"] = text(Decimal(row["current_month_gross_rcpt_amt"]) + 50)
        code, out, _ = run(ALL, files({"debt": rows, "t4": t4}))
        self.assertEqual(code, 0)
        self.assertEqual(findings(out), [])
        self.assertIn(" identity-tested=121 ", out)


class InputTests(unittest.TestCase):
    def test_layout_errors(self) -> None:
        good = dataset("t9")
        cases = (
            (b'{"meta": {}}', 2, "x.json - - layout error: the file has no data array"),
            (b'[1, 2]', 2, "x.json - - layout error: the file has no data array"),
            (b'{"data": {}}', 2, "x.json - - layout error: the file has no data array"),
            (b'{"data": []}', 1, "x.json - - layout error: the data array is empty"),
            (json.dumps({"data": [{"record_date": "2024-09-30", "table_nbr": "6"}]}).encode(), 1,
             "x.json - - layout error: the field names match none of the five layouts"),
        )
        for raw, want, line in cases:
            with self.subTest(raw=raw):
                code, out, _ = run(["x.json"], {"x.json": raw})
                self.assertEqual(code, want)
                self.assertEqual(out.splitlines()[0], line)
        bad_rows = (
            ("current_month_rcpt_outly_amt", "1,000.00", "current_month_rcpt_outly_amt" + DEC),
            ("current_month_rcpt_outly_amt", "1e3", "current_month_rcpt_outly_amt" + DEC),
            ("current_month_rcpt_outly_amt", "", "current_month_rcpt_outly_amt" + DEC),
            ("current_month_rcpt_outly_amt", 12, "current_month_rcpt_outly_amt is not a JSON string"),
            ("record_date", "2024-11-29", "record_date is not the last day of a month"),
            ("record_date", "2024-02-30", "record_date is not a YYYY-MM-DD date"),
            ("record_date", "0000-12-31", "record_date is not a YYYY-MM-DD date"),
            ("line_code_nbr", "020", "line_code_nbr is not 1 to 9 digits without a leading zero"),
            ("data_type_cd", "d", "data_type_cd is not 1 to 3 capital letters"),
            ("classification_desc", "", "classification_desc is not 1 to 1000 characters"),
            ("table_nbr", "3", "does not have the mts_table_9 field names"),
            ("prior_fytd_rcpt_outly_amt", None, "has no prior_fytd_rcpt_outly_amt"),
            ("line_code_nbr", None, "has no line_code_nbr"),
            ("current_fytd_rcpt_outly_amt", "1.5", "current_fytd_rcpt_outly_amt" + DEC),
            ("current_fytd_rcpt_outly_amt", "01.50", "current_fytd_rcpt_outly_amt" + DEC),
        )
        for field, value, reason in bad_rows:
            with self.subTest(field=field, value=value):
                rows = [dict(row) for row in good]
                if value is None:
                    del rows[3][field]
                else:
                    rows[3][field] = value
                code, out, _ = run(["x.json"], {"x.json": json.dumps({"data": rows}).encode()})
                self.assertEqual(code, 1)
                self.assertEqual(out.splitlines()[:2], [
                    "x.json - - layout error: 1 rows are not used; the first is data[3] " + reason,
                    "x.json - - layout info: dataset=mts_table_9 rows=9 first=2024-09-30 last=2025-12-31"])
        rows = [dict(row) for row in good]
        rows[3]["data_type_cd"] = "x"
        rows[5] = []
        code, out, _ = run(["x.json"], {"x.json": json.dumps({"data": rows}).encode()})
        self.assertEqual(out.splitlines()[0], "x.json - - layout error: 2 rows are not used; the first is"
                         " data[3] data_type_cd is not 1 to 3 capital letters")
        rows = dataset("debt")
        del rows[1]["debt_held_public_amt"]
        code, out, _ = run(["d.json"], {"d.json": json.dumps({"data": rows}).encode()})
        self.assertEqual(out.splitlines()[0], "d.json - - layout error: 1 rows are not used; the first is"
                         " data[1] has no debt_held_public_amt")

    def test_input_and_json_errors(self) -> None:
        cases = (
            (OSError("no"), "input error: cannot read the file"),
            (b"\xff{}", "json error: the file is not UTF-8"),
            (b'{"data": [], "data": []}', "json error: the file is not valid JSON without repeated keys"),
            (b'{"data": [NaN]}', "json error: the file is not valid JSON without repeated keys"),
            (b'\xef\xbb\xbf{"data": []}', "json error: the file is not valid JSON without repeated keys"),
            (b"[" * 100000, "json error: the file is not valid JSON without repeated keys"),
        )
        for value, message in cases:
            with self.subTest(value=repr(value)[:30]):
                data = files()
                data["bad.json"] = value
                code, out, _ = run(["bad.json", "t9.json"], data)
                self.assertEqual(code, 2)
                lines = out.splitlines()
                self.assertEqual(lines[0], "bad.json - - " + message)
                self.assertEqual(lines[1], CLEAN_INFO[4])
        code, out, _ = run(["gone.json"], {})
        self.assertEqual((code, out.splitlines()[0]), (2, "gone.json - - input error: cannot read the file"))

    def test_duplicates(self) -> None:
        code, out, _ = run(["t9.json", "t9.json"], files())
        self.assertEqual(code, 0)
        self.assertIn("counts files=2 rows=20 duplicates=10 ", out)
        self.assertEqual(findings(out), [])
        other = change("t9", "2024-11-30", "20", "current_month_rcpt_outly_amt", "1")["t9"]
        other[0]["data_type_cd"] = "x"
        data = files()
        data["other.json"] = json.dumps({"data": other}).encode()
        code, out, _ = run(["t9.json", "other.json"], data)
        self.assertEqual(code, 1)
        self.assertEqual(findings(out), [
            "other.json - - layout error: 1 rows are not used; the first is data[0] data_type_cd"
            " is not 1 to 3 capital letters",
            "mts_table_9 2024-11-30 20 duplicate error: data[4] in other.json repeats a row with"
            " different values; it is ignored"])


class CliTests(unittest.TestCase):
    def test_usage_errors(self) -> None:
        for argv, problem in (([], "no FILE given"), (["--json"], "no FILE given"),
                              (["--json", "--json", "a"], "--json given twice"),
                              (["-x", "a"], "unknown option -x"), (["a", "-"], "unknown option -")):
            with self.subTest(argv=argv):
                self.assertEqual(run(argv, files()), (2, "", "error: %s\n%s\n" % (problem, USAGE)))

    def test_json_output(self) -> None:
        code, out, err = run(["--json"] + ALL, files(change("debt", "2025-08-04", "-", "tot_pub_debt_out_amt", "5")))
        self.assertEqual((code, err), (1, ""))
        document = json.loads(out)
        self.assertEqual(sorted(document), ["counts", "findings", "not_checked", "result"])
        self.assertEqual(document["result"], {"errors": 1, "warnings": 0})
        self.assertEqual(document["counts"]["identity-tested"], 122)
        self.assertEqual(document["findings"][-1], {
            "where": "debt_to_penny", "date": "2025-08-04", "line": "-", "check": "identity",
            "severity": "error",
            "message": "total 305.75 but held by the public 200.25 + intragovernmental 100.50 = 300.75 (gap -5.00)"})
        self.assertEqual(document["not_checked"], FOOTER[len("not checked: "):])

    def test_display_is_sanitized(self) -> None:
        rows = change("t9", "2024-11-30", "140", "current_fytd_rcpt_outly_amt", "1000")["t9"]
        for row in rows:
            if row["line_code_nbr"] == "140":
                row["classification_desc"] = "Defense\x1b[31m é\\"
        name = "odd \x07name.json"
        code, out, _ = run([name], {name: json.dumps({"data": rows}).encode()})
        self.assertEqual(code, 0)
        self.assertTrue(out.isascii())
        self.assertEqual(out.splitlines()[0],
                         "odd\\x20\\x07name.json - - layout info: dataset=mts_table_9 rows=10 first=2024-09-30 last=2025-12-31")
        self.assertTrue(out.splitlines()[1].startswith(
            "mts_table_9 2024-11-30 140 continuity warning: Defense\\x1b[31m \\xe9\\\\: month "))


if __name__ == "__main__":
    unittest.main()
