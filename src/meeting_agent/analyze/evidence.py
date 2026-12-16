"""Grounding checks: every extracted item must be backed by text in its transcript window."""

from __future__ import annotations

import re
from dataclasses import dataclass

from rapidfuzz import fuzz

from meeting_agent.schemas import Segment

_TS_RE = re.compile(r"^\s*\[?(\d{1,2}):(\d{2})(?::(\d{2}))?\]?\s*$")


def normalize(text: str) -> str:
    """Turkish-aware lowercasing (I→ı, İ→i), punctuation stripped, whitespace collapsed."""
    text = text.replace("I", "ı").replace("İ", "i").lower()
    text = re.sub(r"[^\w\s]", " ", text)
    return " ".join(text.split())


def parse_ts(value: str | None) -> float | None:
    if not value:
        return None
    m = _TS_RE.match(value)
    if not m:
        return None
    a, b, c = m.groups()
    if c is None:  # MM:SS
        return int(a) * 60 + int(b)
    return int(a) * 3600 + int(b) * 60 + int(c)


@dataclass
class EvidenceMatch:
    score: float
    segment: Segment | None  # best-matching segment (for timestamp), if any


def match_evidence(quote: str, segments: list[Segment]) -> EvidenceMatch:
    """Fuzzy-match ``quote`` against single segments and adjacent pairs (quotes can span a
    segment boundary). Score is rapidfuzz ``partial_ratio`` on normalized text (0-100)."""
    q = normalize(quote)
    if len(q) < 4 or not segments:
        return EvidenceMatch(0.0, None)
    norm = [normalize(s.text) for s in segments]

    def score(cand: str) -> tuple[float, int]:
        # partial_ratio scores the shorter string against the best substring of the longer
        # one. Only use it when the quote is the shorter side; otherwise a short segment
        # fully contained in a long invented quote would score 100.
        if len(q) <= len(cand):
            al = fuzz.partial_ratio_alignment(q, cand)
            return (al.score, al.dest_start) if al else (0.0, 0)
        return fuzz.ratio(q, cand), 0

    # Single segments first; a pair (quote spanning a boundary) must do strictly better.
    best = EvidenceMatch(0.0, None)
    for i, seg in enumerate(segments):
        s, _ = score(norm[i])
        if s > best.score:
            best = EvidenceMatch(s, seg)
    for i in range(len(segments) - 1):
        s, start = score(f"{norm[i]} {norm[i + 1]}")
        if s > best.score:
            # attribute to the segment where the matched span begins
            seg = segments[i] if start < len(norm[i]) else segments[i + 1]
            best = EvidenceMatch(s, seg)
    return best


def mentioned_in(value: str, text: str, min_score: float) -> bool:
    """Whether ``value`` (an owner or due phrase) appears in ``text`` (fuzzy)."""
    v = normalize(value)
    if not v:
        return False
    return fuzz.partial_ratio(v, normalize(text)) >= min_score
