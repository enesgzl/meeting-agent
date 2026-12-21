"""Resolve a spoken deadline ("cuma", "28 Aralığa kadar", "by Friday") to a calendar date.

Deterministic on purpose: the LLM only quotes the deadline as spoken, and this module does
the arithmetic relative to the meeting date. Phrases without one clear day ("yakında",
"gelecek ay") return None instead of a guess.
"""

from __future__ import annotations

import re
from calendar import monthrange
from datetime import date, timedelta

from meeting_agent.text import normalize

# Stems, matched at the start of a word so case endings are covered ("cumaya", "ocağın").
# "cumartesi" / "pazartesi" come before "cuma" / "pazar".
_DAYS: list[tuple[str, int]] = [
    ("pazartesi", 0), ("salı", 1), ("çarşamba", 2), ("perşembe", 3), ("cumartesi", 5),
    ("cuma", 4), ("monday", 0), ("tuesday", 1), ("wednesday", 2), ("thursday", 3),
    ("friday", 4), ("saturday", 5), ("sunday", 6),
]  # fmt: skip
_MONTHS: list[tuple[str, int]] = [
    ("oca[kğ]", 1), ("şubat", 2), ("mart", 3), ("nisan", 4), ("mayıs", 5), ("haziran", 6),
    ("temmuz", 7), ("ağustos", 8), ("eylül", 9), ("ekim", 10), ("kasım", 11),
    ("aralı[kğ]", 12), ("january", 1), ("february", 2), ("march", 3), ("april", 4),
    ("may", 5), ("june", 6), ("july", 7), ("august", 8), ("september", 9), ("october", 10),
    ("november", 11), ("december", 12),
]  # fmt: skip
_MONTH = "|".join(m for m, _ in _MONTHS)
_ISO = re.compile(r"\b(\d{4})-(\d{2})-(\d{2})\b")
_NUMERIC = re.compile(r"\b(\d{1,2})[./](\d{1,2})(?:[./](\d{4}))?\b")
_DAY_MONTH = re.compile(rf"\b(\d{{1,2}})(?: of)? ({_MONTH})\w*(?: (\d{{4}}))?")
_MONTH_DAY = re.compile(rf"\b({_MONTH}) (\d{{1,2}})(?:st|nd|rd|th)?\b(?: (\d{{4}}))?")
_IN_DAYS = re.compile(
    r"\b(\d{1,2}) (gün|hafta) (?:sonra|içinde)|\b(?:[iı]n|within) (\d{1,2}) (day|week)"
)
_NEXT_WEEK = re.compile(r"\bhaftaya\b|\b(?:gelecek|önümüzdeki|next) (?:hafta|week)")


def _safe(year: int, month: int, day: int) -> date | None:
    try:
        return date(year, month, day)
    except ValueError:
        return None


def _month_number(word: str) -> int:
    return next(n for stem, n in _MONTHS if re.match(stem, word))


def _with_year(day: int, month: int, year: str | None, ref: date) -> date | None:
    if year:
        return _safe(int(year), month, day)
    found = _safe(ref.year, month, day)
    # "3 Ocak" said in December is next year's; a day just gone by is left in this year
    if found and (ref - found).days > 60:
        return _safe(ref.year + 1, month, day)
    return found


def resolve_due(text: str | None, ref: date) -> date | None:
    """The calendar day ``text`` refers to when said on ``ref``; None when unclear."""
    if not text:
        return None
    if m := _ISO.search(text):
        return _safe(int(m[1]), int(m[2]), int(m[3]))
    if m := _NUMERIC.search(text):
        return _with_year(int(m[1]), int(m[2]), m[3], ref) if int(m[2]) <= 12 else None
    s = normalize(text)
    if m := _DAY_MONTH.search(s):
        return _with_year(int(m[1]), _month_number(m[2]), m[3], ref)
    if m := _MONTH_DAY.search(s):
        return _with_year(int(m[2]), _month_number(m[1]), m[3], ref)
    if m := _IN_DAYS.search(s):
        n, unit = int(m[1] or m[3]), m[2] or m[4]
        return ref + timedelta(days=n * (7 if unit in ("hafta", "week") else 1))
    if re.search(r"\b(?:öbür gün|yarından sonra|day after tomorrow)", s):
        return ref + timedelta(days=2)
    if re.search(r"\b(?:yarın|tomorrow)", s):
        return ref + timedelta(days=1)
    if re.search(r"\b(?:bugün|bu akşam|today|tonight)", s):
        return ref
    if re.search(r"\bay sonu|\bayın sonu|\bend of (?:the |this )?month", s):
        return ref.replace(day=monthrange(ref.year, ref.month)[1])
    if re.search(r"\bhafta sonu|\bweekend", s):
        return ref + timedelta(days=(5 - ref.weekday()) % 7)
    next_week = bool(_NEXT_WEEK.search(s))
    weekday = next((n for stem, n in _DAYS if re.search(rf"\b{stem}", s)), None)
    if weekday is None and re.search(r"\bpazar\b|\bpazara\b", s):
        weekday = 6
    if weekday is not None:
        if next_week:  # that day in the calendar week after this one
            monday = ref - timedelta(days=ref.weekday())
            return monday + timedelta(days=7 + weekday)
        return ref + timedelta(days=(weekday - ref.weekday()) % 7 or 7)
    return None
