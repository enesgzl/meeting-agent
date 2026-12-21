"""iCalendar (.ics) export of dated tasks. Pure text (RFC 5545): no account, no API key.

Tasks become all-day events rather than VTODO, because Google Calendar ignores VTODO.
"""

from __future__ import annotations

from collections.abc import Iterable
from datetime import UTC, datetime, timedelta

from meeting_agent.store import Task


def _escape(text: str) -> str:
    text = text.replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,")
    return text.replace("\r\n", "\\n").replace("\n", "\\n")


def _fold(line: str) -> str:
    """Lines are limited to 75 octets; continuation lines start with a space."""
    parts, cur, size = [], "", 0
    for ch in line:
        n = len(ch.encode("utf-8"))
        if size + n > 74:
            parts.append(cur)
            cur, size = "", 0
        cur += ch
        size += n
    return "\r\n ".join([*parts, cur])


def calendar_tasks(tasks: Iterable[Task]) -> list[Task]:
    return [x for x in tasks if x.due_date and x.status != "done"]


def to_ics(tasks: Iterable[Task], titles: dict[str, str] | None = None) -> str:
    """Open, dated tasks as one calendar. ``titles`` maps session -> meeting title."""
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//meeting-agent//tasks//TR"]
    for x in calendar_tasks(tasks):
        assert x.due_date is not None
        summary = f"{x.task} ({x.person})" if x.person else x.task
        notes = [(titles or {}).get(x.session or "", ""), f"“{x.evidence}”" if x.evidence else ""]
        lines += [
            "BEGIN:VEVENT",
            f"UID:{x.uid}@meeting-agent",  # stable: importing again updates, not duplicates
            f"DTSTAMP:{stamp}",
            f"DTSTART;VALUE=DATE:{x.due_date:%Y%m%d}",
            f"DTEND;VALUE=DATE:{x.due_date + timedelta(days=1):%Y%m%d}",
            f"SUMMARY:{_escape(summary)}",
            f"DESCRIPTION:{_escape(chr(10).join(n for n in notes if n))}",
            "TRANSP:TRANSPARENT",
            "END:VEVENT",
        ]
    lines.append("END:VCALENDAR")
    return "\r\n".join(_fold(x) for x in lines) + "\r\n"
