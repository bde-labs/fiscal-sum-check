"""The identity, cross, continuity and prior-year checks on merged rows."""
import calendar
from decimal import Decimal
from typing import Dict, List, Optional, Sequence

from fiscal_sum_check.layout import DATASETS, DEBT, PERIOD_NAMES, PERIODS, Row, Store
from fiscal_sum_check.model import Report, show

TOLERANCE = Decimal(1)
NOTE = "published columns disagree; revisions were not tested"
RECEIPT_LINES = ("20", "30", "50", "60", "70", "80", "90", "100", "110", "120")
CONTINUITY_COLUMN = {
    "mts_table_3": "rcpt_outly",
    "mts_table_4": "net_rcpt",
    "mts_table_5": "net_outly",
    "mts_table_9": "rcpt_outly",
}
SECOND_COLUMN = {"mts_table_4": "refunds", "mts_table_5": "applicable receipts"}
TOTAL_OUTLAYS = "Total Outlays"


def money(value: Decimal) -> str:
    return format(value, "f")


def differs(gap: Decimal) -> bool:
    return abs(gap) > TOLERANCE


def month_end(year: int, month: int) -> str:
    return "%04d-%02d-%02d" % (year, month, calendar.monthrange(year, month)[1])


def previous_month(date: str) -> Optional[str]:
    year, month = int(date[0:4]), int(date[5:7])
    if month == 1:
        year, month = year - 1, 12
    else:
        month -= 1
    return month_end(year, month) if year >= 1 else None


def year_before(date: str) -> Optional[str]:
    year, month = int(date[0:4]) - 1, int(date[5:7])
    return month_end(year, month) if year >= 1 else None


def by_line(release: Dict[str, Row]) -> List[Row]:
    return [release[k] for k in sorted(release, key=int)]


def lines_present(release: Dict[str, Row], lines: Sequence[str], name: str) -> Optional[List[Decimal]]:
    values = []
    for line in lines:
        row = release.get(line)
        value = None if row is None else row.value(name)
        if value is None:
            return None
        values.append(value)
    return values


def total_outlays(release: Dict[str, Row]) -> Optional[Row]:
    found = [row for row in release.values() if row.desc == TOTAL_OUTLAYS]
    return found[0] if len(found) == 1 else None


class Checker:
    def __init__(self, store: Store, report: Report) -> None:
        self.store = store
        self.report = report

    def identity(self, dataset: str, date: str, line: str, message: str) -> None:
        self.report.add(dataset, date, line, "identity", "error", message)

    def tested(self, key: str) -> None:
        self.report.counts[key] += 1

    def run(self) -> None:
        self.debt()
        for dataset in DATASETS[1:]:
            for date in sorted(self.store[dataset]):
                release = self.store[dataset][date]
                if dataset in SECOND_COLUMN:
                    self.gross_net(dataset, date, release)
                if dataset == "mts_table_3":
                    self.table3(date, release)
                if dataset == "mts_table_5":
                    self.detail_sum(date, release)
        self.cross()
        for dataset in DATASETS[1:]:
            self.continuity(dataset)
        for dataset in DATASETS[1:]:
            self.prior_year(dataset)

    def debt(self) -> None:
        for date in sorted(self.store[DEBT]):
            row = self.store[DEBT][date]["-"]
            total = row.value("tot_pub_debt_out_amt")
            public = row.value("debt_held_public_amt")
            intra = row.value("intragov_hold_amt")
            if total is None or public is None or intra is None:
                continue
            self.tested("identity-tested")
            if differs(public + intra - total):
                self.identity(DEBT, date, "-", "total %s but held by the public %s + intragovernmental %s = %s (gap %s)" % (
                    money(total), money(public), money(intra), money(public + intra),
                    money(public + intra - total)))

    def gross_net(self, dataset: str, date: str, release: Dict[str, Row]) -> None:
        gross_name, second_name, net_name = {
            "mts_table_4": ("gross_rcpt", "refund", "net_rcpt"),
            "mts_table_5": ("gross_outly", "app_rcpt", "net_outly"),
        }[dataset]
        for row in by_line(release):
            for period in PERIODS:
                gross = row.value("%s_%s_amt" % (period, gross_name))
                second = row.value("%s_%s_amt" % (period, second_name))
                net = row.value("%s_%s_amt" % (period, net_name))
                if gross is None or second is None or net is None:
                    continue
                self.tested("identity-tested")
                if differs(gross - second - net):
                    self.identity(dataset, date, row.line, "%s: %s: gross %s minus %s %s = %s but net is %s (gap %s)" % (
                        show(row.desc), PERIOD_NAMES[period], money(gross), SECOND_COLUMN[dataset],
                        money(second), money(gross - second), money(net), money(gross - second - net)))

    def table3(self, date: str, release: Dict[str, Row]) -> None:
        for period in PERIODS:
            name = "%s_rcpt_outly_amt" % period
            label = PERIOD_NAMES[period]
            values = lines_present(release, RECEIPT_LINES + ("130",), name)
            if values is not None:
                self.tested("identity-tested")
                parts, total = sum(values[:-1], Decimal("0.00")), values[-1]
                if differs(parts - total):
                    self.identity("mts_table_3", date, "130", "%s: lines 20 to 120 add to %s but line 130 is %s (gap %s)" % (
                        label, money(parts), money(total), money(parts - total)))
            for first, second, total_line in (("140", "150", "130"), ("500", "510", "490")):
                values = lines_present(release, (first, second, total_line), name)
                if values is None:
                    continue
                self.tested("identity-tested")
                gap = values[0] + values[1] - values[2]
                if differs(gap):
                    self.identity("mts_table_3", date, total_line, "%s: line %s %s + line %s %s = %s but line %s is %s (gap %s)" % (
                        label, first, money(values[0]), second, money(values[1]),
                        money(values[0] + values[1]), total_line, money(values[2]), money(gap)))
            values = lines_present(release, ("130", "490", "520"), name)
            if values is not None:
                self.tested("identity-tested")
                gap = values[0] - values[1] - values[2]
                if differs(gap):
                    self.identity("mts_table_3", date, "520", "%s: line 130 %s minus line 490 %s = %s but line 520 is %s (gap %s)" % (
                        label, money(values[0]), money(values[1]), money(values[0] - values[1]),
                        money(values[2]), money(gap)))

    def detail_sum(self, date: str, release: Dict[str, Row]) -> None:
        total_row = total_outlays(release)
        if total_row is None:
            return
        for period in PERIODS:
            name = "%s_net_outly_amt" % period
            total = total_row.value(name)
            if total is None:
                continue
            parts = [row.value(name) for row in release.values()
                     if row.kind == "D" and row is not total_row]
            present = [v for v in parts if v is not None]
            if not present:
                continue
            self.tested("identity-tested")
            added = sum(present, Decimal("0.00"))
            if differs(added - total):
                self.identity("mts_table_5", date, total_row.line, "%s: %d detail lines add to %s but Total Outlays is %s (gap %s; %d null detail values left out)" % (
                    PERIOD_NAMES[period], len(present), money(added), money(total),
                    money(added - total), len(parts) - len(present)))

    def cross(self) -> None:
        table5 = self.store["mts_table_5"]
        for date in sorted(self.store["mts_table_3"]):
            line490 = self.store["mts_table_3"][date].get("490")
            total_row = total_outlays(table5[date]) if date in table5 else None
            if line490 is None or total_row is None:
                continue
            for period in PERIODS:
                three = line490.value("%s_rcpt_outly_amt" % period)
                five = total_row.value("%s_net_outly_amt" % period)
                if three is None or five is None:
                    continue
                self.tested("cross-tested")
                if differs(three - five):
                    self.report.add("mts_table_3", date, "490", "cross", "warning",
                                    "%s: Table 3 Total Outlays %s but Table 5 Total Outlays %s (gap %s)" % (
                                        PERIOD_NAMES[period], money(three), money(five), money(three - five)))

    def partner(self, dataset: str, date: Optional[str], row: Row) -> Optional[Row]:
        if date is None or date not in self.store[dataset]:
            return None
        other = self.store[dataset][date].get(row.line)
        if other is None or other.desc != row.desc or other.kind != row.kind:
            return None
        return other

    def continuity(self, dataset: str) -> None:
        column = CONTINUITY_COLUMN[dataset]
        for date in sorted(self.store[dataset]):
            if date[5:7] == "10":
                continue
            before = previous_month(date)
            for row in by_line(self.store[dataset][date]):
                other = self.partner(dataset, before, row)
                if other is None:
                    continue
                month = row.value("current_month_%s_amt" % column)
                ytd = row.value("current_fytd_%s_amt" % column)
                ytd_before = other.value("current_fytd_%s_amt" % column)
                if month is None or ytd is None or ytd_before is None:
                    continue
                self.tested("continuity-tested")
                gap = ytd - ytd_before - month
                if differs(gap):
                    self.report.add(dataset, date, row.line, "continuity", "warning",
                                    "%s: month %s but year-to-date %s minus %s year-to-date %s = %s (gap %s); %s" % (
                                        show(row.desc), money(month), money(ytd), before, money(ytd_before),
                                        money(ytd - ytd_before), money(gap), NOTE))

    def prior_year(self, dataset: str) -> None:
        column = CONTINUITY_COLUMN[dataset]
        for date in sorted(self.store[dataset]):
            before = year_before(date)
            for row in by_line(self.store[dataset][date]):
                other = self.partner(dataset, before, row)
                if other is None:
                    continue
                prior = row.value("prior_fytd_%s_amt" % column)
                ytd_before = other.value("current_fytd_%s_amt" % column)
                if prior is None or ytd_before is None:
                    continue
                self.tested("prior-year-tested")
                gap = prior - ytd_before
                if differs(gap):
                    self.report.add(dataset, date, row.line, "prior-year", "warning",
                                    "%s: prior year-to-date %s but %s year-to-date %s (gap %s); %s" % (
                                        show(row.desc), money(prior), before, money(ytd_before), money(gap), NOTE))
