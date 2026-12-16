"""Merge per-channel transcripts into one time-ordered transcript."""

from __future__ import annotations

from meeting_agent.schemas import Segment, Transcript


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
