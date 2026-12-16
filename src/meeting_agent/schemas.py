"""Pydantic data models shared across stages."""

from __future__ import annotations

from pydantic import BaseModel, Field


def format_ts(seconds: float) -> str:
    seconds = max(0, int(seconds))
    h, rem = divmod(seconds, 3600)
    m, s = divmod(rem, 60)
    return f"{h:02d}:{m:02d}:{s:02d}"


class Word(BaseModel):
    start: float
    end: float
    word: str
    probability: float | None = None


class Segment(BaseModel):
    start: float = Field(ge=0)
    end: float = Field(ge=0)
    text: str
    speaker: str | None = None
    channel: str | None = None  # "mic" | "system" | None for single-file input
    avg_logprob: float | None = None
    no_speech_prob: float | None = None
    words: list[Word] | None = None

    def render(self) -> str:
        who = f"{self.speaker}: " if self.speaker else ""
        return f"[{format_ts(self.start)}] {who}{self.text.strip()}"


class Transcript(BaseModel):
    language: str | None = None
    duration: float = 0.0  # seconds of audio covered
    segments: list[Segment] = Field(default_factory=list)
    model: str | None = None
    cache_key: str | None = None
    sources: list[str] = Field(default_factory=list)

    def render(self) -> str:
        return "\n".join(s.render() for s in self.segments)

    def window(self, start: float, end: float) -> Transcript:
        """Segments overlapping [start, end)."""
        segs = [s for s in self.segments if s.end > start and s.start < end]
        return self.model_copy(update={"segments": segs})
