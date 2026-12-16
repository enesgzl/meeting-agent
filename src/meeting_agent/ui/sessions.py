"""Session listing/loading helpers for the UI (pure functions, unit-testable)."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from meeting_agent.analyze.analyzer import ANALYSIS_JSON
from meeting_agent.audio.recorder import SESSION_JSON, load_meta
from meeting_agent.cache import load_model
from meeting_agent.config import Settings
from meeting_agent.export import duration_text, format_date, session_started, session_title
from meeting_agent.pipeline import TRANSCRIPT_JSON
from meeting_agent.schemas import MeetingAnalysis, Transcript


@dataclass
class SessionEntry:
    path: Path
    name: str
    recorded: bool  # created by `record` (has session.json)
    status: str | None
    duration: float | None
    has_transcript: bool
    has_analysis: bool

    def label(self, lang: str) -> str:
        """ "Toplanti karisik · 16 Aralık 2026, 16:56 · 1 dk 51 sn" (+ status mark)."""
        parts = [
            session_title(self.path, lang),
            format_date(session_started(self.path), lang),
        ]
        if dur := duration_text(self.duration, lang):
            parts.append(dur)
        mark = "" if self.has_analysis else ("  ⏳" if not self.has_transcript else "  📝")
        return " · ".join(parts) + mark


def list_sessions(settings: Settings) -> list[SessionEntry]:
    root = settings.sessions_dir
    if not root.is_dir():
        return []
    entries = []
    for d in root.iterdir():
        if not d.is_dir():
            continue
        recorded = (d / SESSION_JSON).is_file()
        status = duration = None
        if recorded:
            try:
                meta = load_meta(d)
                status, duration = meta.status, meta.duration
            except ValueError:
                status = "corrupt"
        has_tr = (d / TRANSCRIPT_JSON).is_file()
        if not (recorded or has_tr):
            continue
        if duration is None and has_tr:
            tr = load_model(d / TRANSCRIPT_JSON, Transcript)
            duration = tr.duration if tr else None
        entries.append(
            SessionEntry(
                path=d,
                name=d.name,
                recorded=recorded,
                status=status,
                duration=duration,
                has_transcript=has_tr,
                has_analysis=(d / ANALYSIS_JSON).is_file(),
            )
        )
    return sorted(entries, key=lambda e: e.path.stat().st_mtime, reverse=True)


def load_transcript(session_dir: Path) -> Transcript | None:
    return load_model(session_dir / TRANSCRIPT_JSON, Transcript)


def load_analysis(session_dir: Path) -> MeetingAnalysis | None:
    return load_model(session_dir / ANALYSIS_JSON, MeetingAnalysis)
