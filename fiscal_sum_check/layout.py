"""The five layouts, row validation and merging rows from several files."""
import calendar
import re
from dataclasses import dataclass
from decimal import Decimal
from typing import Any, Dict, List, Optional, Tuple

DEBT = "debt_to_penny"
DATASETS = (DEBT, "mts_table_3", "mts_table_4", "mts_table_5", "mts_table_9")
PERIODS = ("current_month", "current_fytd", "prior_fytd")
PERIOD_NAMES = {
    "current_month": "month",
    "current_fytd": "year-to-date",
    "prior_fytd": "prior year-to-date",
}
GROUPS = {
    "mts_table_3": ("rcpt_outly",),
    "mts_table_4": ("gross_rcpt", "refund", "net_rcpt"),
    "mts_table_5": ("gross_outly", "app_rcpt", "net_outly"),
    "mts_table_9": ("rcpt_outly",),
}
DEBT_AMOUNTS = ("tot_pub_debt_out_amt", "debt_held_public_amt", "intragov_hold_amt")
TEXT_FIELDS = ("line_code_nbr", "classification_desc", "data_type_cd")

AMOUNT_RE = re.compile(r"-?(0|[1-9][0-9]{0,17})\.[0-9]{2}")
DATE_RE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")
LINE_RE = re.compile(r"[1-9][0-9]{0,8}")
KIND_RE = re.compile(r"[A-Z]{1,3}")
MAX_DESC = 1000

Values = Dict[str, Optional[Decimal]]


@dataclass(frozen=True)
class Row:
    date: str
    line: str
    desc: str
    kind: str
    values: Values

    def value(self, name: str) -> Optional[Decimal]:
        return self.values[name]


def amount_fields(dataset: str) -> Tuple[str, ...]:
    if dataset == DEBT:
        return DEBT_AMOUNTS
    return tuple("%s_%s_amt" % (p, g) for p in PERIODS for g in GROUPS[dataset])


def detect(row: Any) -> Optional[str]:
    """Pick the dataset from the field names; None when none of the five fits."""
    if not isinstance(row, dict):
        return None
    if "tot_pub_debt_out_amt" in row:
        return DEBT
    table = row.get("table_nbr")
    if isinstance(table, str) and "mts_table_" + table in DATASETS:
        return "mts_table_" + table
    return None


def _date_problem(text: str, month_end: bool) -> Optional[str]:
    if DATE_RE.fullmatch(text) is None:
        return "record_date is not a YYYY-MM-DD date"
    year, month, day = int(text[0:4]), int(text[5:7]), int(text[8:10])
    if year < 1 or not 1 <= month <= 12 or not 1 <= day <= calendar.monthrange(year, month)[1]:
        return "record_date is not a YYYY-MM-DD date"
    if month_end and day != calendar.monthrange(year, month)[1]:
        return "record_date is not the last day of a month"
    return None


def check_row(dataset: str, row: Any) -> Tuple[Optional[Row], Optional[str]]:
    """Return (row, None) for a usable row, else (None, reason)."""
    if not isinstance(row, dict):
        return None, "is not an object"
    if detect(row) != dataset:
        return None, "does not have the %s field names" % dataset
    names = ("record_date",) + amount_fields(dataset)
    if dataset != DEBT:
        names = names + TEXT_FIELDS
    for name in names:
        if name not in row:
            return None, "has no %s" % name
        if not isinstance(row[name], str):
            return None, "%s is not a JSON string" % name
    problem = _date_problem(row["record_date"], dataset != DEBT)
    if problem is not None:
        return None, problem
    values: Values = {}
    for name in amount_fields(dataset):
        text = row[name]
        if text == "null":
            values[name] = None
        elif AMOUNT_RE.fullmatch(text) is not None:
            values[name] = Decimal(text)
        else:
            return None, '%s is not a decimal with 2 places or "null"' % name
    if dataset == DEBT:
        return Row(row["record_date"], "-", "", "", values), None
    if LINE_RE.fullmatch(row["line_code_nbr"]) is None:
        return None, "line_code_nbr is not 1 to 9 digits without a leading zero"
    if KIND_RE.fullmatch(row["data_type_cd"]) is None:
        return None, "data_type_cd is not 1 to 3 capital letters"
    desc = row["classification_desc"]
    if not 1 <= len(desc) <= MAX_DESC:
        return None, "classification_desc is not 1 to 1000 characters"
    return Row(row["record_date"], row["line_code_nbr"], desc,
               row["data_type_cd"], values), None


# dataset -> record_date -> line -> Row
Store = Dict[str, Dict[str, Dict[str, Row]]]


def new_store() -> Store:
    return {name: {} for name in DATASETS}


def merge(store: Store, dataset: str, row: Row) -> Optional[bool]:
    """Add a row. None: added; True: identical repeat; False: a different row with the same key."""
    release = store[dataset].setdefault(row.date, {})
    old = release.get(row.line)
    if old is None:
        release[row.line] = row
        return None
    return old == row
