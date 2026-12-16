"""Split a transcript into overlapping time windows for per-window LLM extraction."""

from __future__ import annotations

from dataclasses import dataclass

from meeting_agent.schemas import Segment, Transcript, format_ts

# Conservative characters-per-token used only to *cap* window size before sending; the real
# token count reported by Ollama is logged and checked after each call.
CHARS_PER_TOKEN_FLOOR = 2.0


@dataclass
class Window:
    index: int
    start: float
    end: float
    segments: list[Segment]

    @property
    def text(self) -> str:
        return "\n".join(s.render() for s in self.segments)

    @property
    def plain_text(self) -> str:
        """Spoken text only (no timestamps/labels) for grounding checks: digits from
        timestamps must never "confirm" a number the model invented."""
        return "\n".join(s.text for s in self.segments)

    @property
    def llm_text(self) -> str:
        """Numbered lines for the model ("L3 Ben: ..."); timestamps are derived from the
        line number afterwards, so the model never has to copy them."""
        return "\n".join(
            f"L{i} {s.speaker + ': ' if s.speaker else ''}{s.text.strip()}"
            for i, s in enumerate(self.segments, start=1)
        )

    @property
    def label(self) -> str:
        return f"{format_ts(self.start)}-{format_ts(self.end)}"


def max_window_chars(num_ctx: int, num_predict: int, prompt_overhead_tokens: int = 700) -> int:
    budget_tokens = num_ctx - num_predict - prompt_overhead_tokens
    return max(1000, int(budget_tokens * CHARS_PER_TOKEN_FLOOR))


def make_windows(
    transcript: Transcript,
    window_minutes: float,
    overlap_seconds: float,
    max_chars: int | None = None,
) -> list[Window]:
    """Time windows of ``window_minutes`` that overlap by ``overlap_seconds``.

    A segment belongs to every window it overlaps. Windows whose text exceeds ``max_chars``
    are split further by segment count so a dense stretch never overflows the context.
    """
    segs = sorted(transcript.segments, key=lambda s: (s.start, s.end))
    if not segs:
        return []
    size = window_minutes * 60.0
    step = max(1.0, size - overlap_seconds)
    end_time = max(s.end for s in segs)
    raw: list[tuple[float, float, list[Segment]]] = []
    start = 0.0
    while start < end_time:
        stop = start + size
        members = [s for s in segs if s.end > start and s.start < stop]
        if members:
            raw.append((start, min(stop, end_time), members))
        if stop >= end_time:
            break
        start += step

    windows: list[Window] = []
    for w_start, w_end, members in raw:
        for part in _split_by_chars(members, max_chars):
            p_start = max(w_start, part[0].start)
            p_end = min(w_end, part[-1].end) if len(part) < len(members) else w_end
            windows.append(Window(len(windows), p_start, p_end, part))
    return windows


def _split_by_chars(segs: list[Segment], max_chars: int | None) -> list[list[Segment]]:
    if max_chars is None:
        return [segs]
    parts: list[list[Segment]] = [[]]
    size = 0
    for s in segs:
        line = len(s.render()) + 1
        if parts[-1] and size + line > max_chars:
            parts.append([])
            size = 0
        parts[-1].append(s)
        size += line
    return parts
