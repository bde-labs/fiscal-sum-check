"""Command line: read files, merge rows, run the checks, print findings."""
import json
from typing import Callable, List, TextIO, Tuple

from fiscal_sum_check import reader
from fiscal_sum_check.checks import Checker
from fiscal_sum_check.layout import Store, check_row, detect, merge, new_store
from fiscal_sum_check.model import COUNT_KEYS, Report, show

USAGE = "usage: python3 -B -m fiscal_sum_check [--json] FILE..."
FOOTER = ("not checked: whether any published number is right, which disagreements are "
          "Treasury revisions, October month against year-to-date, Table 9 sums, "
          "other tables and datasets")

Read = Callable[[str, int], bytes]


class UsageError(Exception):
    pass


def parse_args(argv: List[str]) -> Tuple[bool, List[str]]:
    as_json = False
    files: List[str] = []
    for arg in argv:
        if arg == "--json":
            if as_json:
                raise UsageError("--json given twice")
            as_json = True
        elif arg.startswith("-"):
            raise UsageError("unknown option " + show(arg))
        else:
            files.append(arg)
    if not files:
        raise UsageError("no FILE given")
    return as_json, files


def load_file(path: str, read: Read, store: Store, report: Report) -> None:
    where = show(path, keep_space=False)
    try:
        data = read(path, reader.MAX_BYTES + 1)
    except OSError:
        report.add(where, "-", "-", "input", "error", "cannot read the file")
        report.unreadable = True
        return
    try:
        document = reader.parse(data)
    except reader.StopError as stop:
        report.add(where, "-", "-", stop.check, "error", stop.message)
        report.unreadable = True
        return
    if not isinstance(document, dict) or not isinstance(document.get("data"), list):
        report.add(where, "-", "-", "layout", "error", "the file has no data array")
        report.unreadable = True
        return
    rows = document["data"]
    if not rows:
        report.add(where, "-", "-", "layout", "error", "the data array is empty")
        return
    dataset = None
    for item in rows:
        dataset = detect(item)
        if dataset is not None:
            break
    if dataset is None:
        report.add(where, "-", "-", "layout", "error",
                   "the field names match none of the five layouts")
        return
    bad = 0
    first_bad = ""
    dates = []
    conflicts = []
    for index, item in enumerate(rows):
        row, reason = check_row(dataset, item)
        if row is None:
            if bad == 0:
                first_bad = "data[%d] %s" % (index, reason)
            bad += 1
            continue
        dates.append(row.date)
        report.counts["rows"] += 1
        outcome = merge(store, dataset, row)
        if outcome is True:
            report.counts["duplicates"] += 1
        elif outcome is False:
            conflicts.append((row, index))
    if bad:
        report.add(where, "-", "-", "layout", "error",
                   "%d rows are not used; the first is %s" % (bad, first_bad))
    for row, index in conflicts:
        report.add(dataset, row.date, row.line, "duplicate", "error",
                   "data[%d] in %s repeats a row with different values; it is ignored" % (index, where))
    report.add(where, "-", "-", "layout", "info", "dataset=%s rows=%d first=%s last=%s" % (
        dataset, len(dates), min(dates) if dates else "-", max(dates) if dates else "-"))


def run(files: List[str], read: Read) -> Report:
    report = Report()
    store = new_store()
    report.counts["files"] = len(files)
    for path in files:
        load_file(path, read, store, report)
    Checker(store, report).run()
    return report


def write_text(report: Report, out: TextIO) -> None:
    for finding in report.findings:
        out.write(finding.text() + "\n")
    out.write("counts " + " ".join("%s=%d" % (k, report.counts[k]) for k in COUNT_KEYS) + "\n")
    out.write("result errors=%d warnings=%d\n" % (report.total("error"), report.total("warning")))
    out.write(FOOTER + "\n")


def write_json(report: Report, out: TextIO) -> None:
    document = {
        "findings": [f.as_dict() for f in report.findings],
        "counts": {k: report.counts[k] for k in COUNT_KEYS},
        "result": {"errors": report.total("error"), "warnings": report.total("warning")},
        "not_checked": FOOTER[len("not checked: "):],
    }
    out.write(json.dumps(document, ensure_ascii=True) + "\n")


def main(argv: List[str], stdout: TextIO, stderr: TextIO, read: Read = reader.read_file) -> int:
    try:
        as_json, files = parse_args(argv)
    except UsageError as problem:
        stderr.write("error: %s\n%s\n" % (problem, USAGE))
        return 2
    report = run(files, read)
    if as_json:
        write_json(report, stdout)
    else:
        write_text(report, stdout)
    if report.unreadable:
        return 2
    return 1 if report.total("error") else 0
