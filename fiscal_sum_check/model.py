"""Findings, the report that collects them, and safe display of text."""
from dataclasses import dataclass, field
from typing import Dict, List

COUNT_KEYS = (
    "files",
    "rows",
    "duplicates",
    "identity-tested",
    "cross-tested",
    "continuity-tested",
    "prior-year-tested",
)


@dataclass(frozen=True)
class Finding:
    where: str
    date: str
    line: str
    check: str
    severity: str
    message: str

    def text(self) -> str:
        return "%s %s %s %s %s: %s" % (
            self.where, self.date, self.line, self.check, self.severity, self.message)

    def as_dict(self) -> Dict[str, str]:
        return {
            "where": self.where,
            "date": self.date,
            "line": self.line,
            "check": self.check,
            "severity": self.severity,
            "message": self.message,
        }


@dataclass
class Report:
    findings: List[Finding] = field(default_factory=list)
    counts: Dict[str, int] = field(default_factory=lambda: {k: 0 for k in COUNT_KEYS})
    unreadable: bool = False

    def add(self, where: str, date: str, line: str, check: str,
            severity: str, message: str) -> None:
        self.findings.append(Finding(where, date, line, check, severity, message))

    def total(self, severity: str) -> int:
        return sum(1 for f in self.findings if f.severity == severity)


def show(text: str, keep_space: bool = True) -> str:
    """Return text with every character outside printable ASCII escaped.

    A backslash becomes two backslashes. With keep_space False a space is
    escaped too, so a file path stays one column of a finding line.
    """
    out = []
    for ch in text:
        code = ord(ch)
        if ch == "\\":
            out.append("\\\\")
        elif ch == " " and keep_space:
            out.append(ch)
        elif 0x21 <= code <= 0x7E:
            out.append(ch)
        elif code < 0x100:
            out.append("\\x%02x" % code)
        elif code < 0x10000:
            out.append("\\u%04x" % code)
        else:
            out.append("\\U%08x" % code)
    return "".join(out)
