"""Pydantic data models shared across stages."""

from __future__ import annotations

import re
from itertools import pairwise

from pydantic import BaseModel, Field

_LINE_RE = re.compile(
    r"^\[(?P<ts>\d{1,2}:\d{2}(?::\d{2})?)\]\s*"
    r"(?:(?P<speaker>[^\d:\[\]][^:\[\]]{0,29}):\s+)?(?P<text>.*)$"
)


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

    @classmethod
    def from_text(cls, text: str, language: str | None = None) -> Transcript:
        """Parse the rendered format ``[HH:MM:SS] Speaker: text`` (speaker optional).

        Lines without a timestamp are appended to the previous segment. A segment ends where
        the next one starts (last one: +5 s).
        """
        segs: list[Segment] = []
        for raw in text.splitlines():
            line = raw.strip()
            if not line:
                continue
            m = _LINE_RE.match(line)
            if not m:
                if segs:
                    segs[-1].text += " " + line
                continue
            ts, speaker, body = m.group("ts"), m.group("speaker"), m.group("text")
            parts = [int(p) for p in ts.split(":")]
            start = (
                parts[0] * 60 + parts[1]
                if len(parts) == 2
                else (parts[0] * 3600 + parts[1] * 60 + parts[2])
            )
            segs.append(Segment(start=start, end=start, text=body.strip(), speaker=speaker))
        for cur, nxt in pairwise(segs):
            cur.end = max(cur.start, nxt.start)
        if segs:
            segs[-1].end = segs[-1].start + 5.0
        return cls(
            language=language,
            duration=segs[-1].end if segs else 0.0,
            segments=segs,
        )

    def window(self, start: float, end: float) -> Transcript:
        """Segments overlapping [start, end)."""
        segs = [s for s in self.segments if s.end > start and s.start < end]
        return self.model_copy(update={"segments": segs})


# ---------------------------------------------------------------------------
# LLM structured output (what the model must return per window). Kept flat and small
# because it is converted into a grammar for constrained decoding.
# ---------------------------------------------------------------------------


# Field order matters: constrained decoding follows it, so the model first points at a
# transcript line and copies the quote, and only then writes the item grounded on it.


class LLMDecision(BaseModel):
    line: int | None = None  # "L<n>" line number in the window shown to the model
    evidence_quote: str
    text: str


class LLMActionItem(BaseModel):
    line: int | None = None
    evidence_quote: str
    task: str
    owner: str | None = None
    due: str | None = None


class LLMWindowOutput(BaseModel):
    # maxItems ends up in the Ollama grammar: qwen2.5:3b was measured repeating the same
    # decision until num_predict ran out, which truncates the JSON. The caps are far above
    # what a 6-minute window holds, and small enough that a fully looped answer still fits
    # in num_predict=1024 (~30 tokens per decision, ~45 per action item).
    summary: list[str] = Field(default_factory=list, max_length=6)
    decisions: list[LLMDecision] = Field(default_factory=list, max_length=6)
    action_items: list[LLMActionItem] = Field(default_factory=list, max_length=10)


class LLMTitle(BaseModel):
    title: str
    tags: list[str] = Field(default_factory=list, max_length=3)


class LLMSupersede(BaseModel):
    old_id: int
    new_id: int
    reason: str


class LLMSupersedeOutput(BaseModel):
    superseded: list[LLMSupersede] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# Validated domain results
# ---------------------------------------------------------------------------


class Decision(BaseModel):
    text: str
    evidence_quote: str
    timestamp: float | None = None  # seconds on the session clock
    evidence_score: float | None = None
    window: int | None = None
    superseded_by: int | None = None  # index into MeetingAnalysis.decisions
    note: str | None = None
    warnings: list[str] = Field(default_factory=list)  # e.g. number not in transcript


class ActionItem(BaseModel):
    task: str
    owner: str | None = None
    due: str | None = None  # as spoken
    due_date: str | None = None  # ISO day; set from the task store on export
    status: str = "open"  # open | doing | done; the user's, never guessed by the model
    evidence_quote: str
    timestamp: float | None = None
    evidence_score: float | None = None
    window: int | None = None
    changes: list[str] = Field(default_factory=list)  # flagged owner/due changes
    warnings: list[str] = Field(default_factory=list)


class RejectedItem(BaseModel):
    kind: str  # "decision" | "action_item"
    reason: str
    data: dict


class WindowAnalysis(BaseModel):
    index: int
    start: float
    end: float
    summary: list[str] = Field(default_factory=list)
    decisions: list[Decision] = Field(default_factory=list)
    action_items: list[ActionItem] = Field(default_factory=list)
    rejected: list[RejectedItem] = Field(default_factory=list)
    error: str | None = None
    cache_key: str | None = None


class SummarySection(BaseModel):
    title: str
    items: list[str] = Field(default_factory=list)


class MeetingAnalysis(BaseModel):
    title: str | None = None
    tags: list[str] = Field(default_factory=list)
    template: str = "general"
    summary: str = ""
    sections: list[SummarySection] = Field(default_factory=list)  # template headings
    window_summaries: list[list[str]] = Field(default_factory=list)
    decisions: list[Decision] = Field(default_factory=list)
    action_items: list[ActionItem] = Field(default_factory=list)
    rejected_count: int = 0
    rejected: list[RejectedItem] = Field(default_factory=list)  # what grounding removed
    windows: int = 0
    llm_calls: int = 0
    model: str | None = None
    language: str = "tr"
    duration: float | None = None  # seconds of audio analysed
    cache_key: str | None = None


# ---------------------------------------------------------------------------
# Recording sessions
# ---------------------------------------------------------------------------


class AudioSegmentInfo(BaseModel):
    index: int
    file: str  # relative to the session directory
    start: float  # seconds on the session clock
    duration: float
    peak: float = 0.0  # max |sample| in [0, 1]; ~0 means silence


class ChannelInfo(BaseModel):
    name: str  # "mic" | "system"
    speaker: str  # label used in transcripts, e.g. "Ben" / "Diğerleri"
    device: str
    native_rate: int
    native_channels: int
    first_data_offset: float | None = None  # session seconds when first real audio arrived
    padded_seconds: float = 0.0  # silence inserted to keep the channel on the session clock
    segments: list[AudioSegmentInfo] = Field(default_factory=list)


class SessionMeta(BaseModel):
    id: str
    created: str  # ISO-8601 local time when recording started
    sample_rate: int = 16000
    segment_seconds: float = 30.0
    status: str = "recording"  # recording | stopped | recovered
    stopped: str | None = None
    duration: float = 0.0
    channels: dict[str, ChannelInfo] = Field(default_factory=dict)
