"""Grounding checks: every extracted item must be backed by text in its transcript window."""

from __future__ import annotations

import re
from dataclasses import dataclass

from rapidfuzz import fuzz

from meeting_agent.schemas import Segment
from meeting_agent.text import clean_quote, normalize

__all__ = ["EvidenceMatch", "match_evidence", "mentioned_in", "normalize", "parse_ts"]

_TS_RE = re.compile(r"^\s*\[?(\d{1,2}):(\d{2})(?::(\d{2}))?\]?\s*$")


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
    index: int | None = None  # its position in the searched list


def match_evidence(quote: str, segments: list[Segment]) -> EvidenceMatch:
    """Fuzzy-match ``quote`` against single segments and adjacent pairs (quotes can span a
    segment boundary). Score is rapidfuzz ``partial_ratio`` on normalized text (0-100).
    Line markers, timestamps and speaker labels copied into the quote are ignored."""
    q = normalize(clean_quote(quote))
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
            best = EvidenceMatch(s, seg, i)
    for i in range(len(segments) - 1):
        s, start = score(f"{norm[i]} {norm[i + 1]}")
        if s > best.score:
            # attribute to the segment where the matched span begins
            j = i if start < len(norm[i]) else i + 1
            best = EvidenceMatch(s, segments[j], j)
    return best


def mentioned_in(value: str, text: str, min_score: float) -> bool:
    """Whether every word of ``value`` (an owner or due phrase) occurs in ``text``.

    Word-based, not substring-based: "yarın" must not be found inside "açıklamalarını".
    Turkish suffixes are tolerated by prefix matching ("cuma" ~ "cumaya", "pazartesiye" ~
    "pazartesi"); long words (6+ chars) may also match fuzzily (ASR spelling variants).
    """
    tokens = normalize(value).split()
    words = normalize(text).split()
    if not tokens or not words:
        return False

    def found(tok: str) -> bool:
        for w in words:
            if w.startswith(tok) or (len(w) >= 4 and tok.startswith(w)):
                return True
            if len(tok) >= 6 and fuzz.ratio(tok, w[: len(tok)]) >= min_score:
                return True
        return False

    return all(found(tok) for tok in tokens)


def snap_to_text(value: str, text: str, min_score: float) -> str:
    """Replace words of ``value`` that only *fuzzily* match ``text`` with the transcript's
    own word: the model wrote "28 Aralığı" where the speaker said "28 Aralığa".

    Exact and prefix matches ("Pazartesi" ~ "pazartesiye") keep the model's wording, which
    is usually the cleaner base form.
    """
    originals = [w.strip(".,;:!?\"'“”‘’()") for w in text.split()]
    candidates = [(normalize(w), w) for w in originals if w]
    out = []
    for raw in value.split():
        tok = normalize(raw)
        if not tok or any(
            w.startswith(tok) or (len(w) >= 4 and tok.startswith(w)) for w, _ in candidates
        ):
            out.append(raw)
            continue
        best = max(
            ((fuzz.ratio(tok, w[: len(tok)]), orig) for w, orig in candidates if w),
            default=(0.0, raw),
        )
        out.append(best[1] if len(tok) >= 6 and best[0] >= min_score else raw)
    return " ".join(out)
