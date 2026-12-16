"""Merge per-channel transcripts into one time-ordered transcript."""

from __future__ import annotations

from rapidfuzz import fuzz

from meeting_agent.schemas import Segment, Transcript
from meeting_agent.text import normalize

ECHO_MIN_SCORE = 80.0
ECHO_MAX_SHIFT_S = 2.0


def drop_echo(
    mic: list[Segment], system: list[Segment], min_score: float = ECHO_MIN_SCORE
) -> tuple[list[Segment], list[Segment]]:
    """Remove mic segments that repeat what the system channel said at the same time.

    Without headphones the microphone also picks up the speakers (measured on the dev
    machine), so remote speech would appear twice: once as "Diğerleri", once as "Ben".
    Returns (kept_mic, dropped_mic).
    """
    kept: list[Segment] = []
    dropped: list[Segment] = []
    for m in mic:
        nm = normalize(m.text)
        if len(nm) < 8:
            kept.append(m)
            continue
        # Segmentation differs between channels: one mic segment often spans two system
        # segments, so compare against the joined system text around the same time.
        near = [
            normalize(s.text)
            for s in system
            if s.start - ECHO_MAX_SHIFT_S < m.end and m.start < s.end + ECHO_MAX_SHIFT_S
        ]
        echo = bool(near) and fuzz.partial_ratio(nm, " ".join(near)) >= min_score
        (dropped if echo else kept).append(m)
    return kept, dropped


def merge_transcripts(*parts: Transcript) -> Transcript:
    """Merge transcripts whose segment times share the same clock (session time).

    Ties are broken by end time so that a short interjection stays before a long turn
    that started at the same moment.
    """
    segments: list[Segment] = [s for p in parts for s in p.segments]
    segments.sort(key=lambda s: (s.start, s.end))
    languages = {p.language for p in parts if p.language}
    return Transcript(
        language=languages.pop() if len(languages) == 1 else None,
        duration=max((p.duration for p in parts), default=0.0),
        segments=segments,
        model=next((p.model for p in parts if p.model), None),
        sources=[src for p in parts for src in p.sources],
    )
