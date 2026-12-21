"""Session listing/loading helpers for the UI (no Streamlit here, unit-testable)."""

from __future__ import annotations

import shutil
from dataclasses import dataclass, field
from datetime import datetime, time
from pathlib import Path

from meeting_agent.analyze.analyzer import ANALYSIS_JSON
from meeting_agent.audio.recorder import SESSION_JSON, load_meta
from meeting_agent.cache import file_digest, load_model
from meeting_agent.config import Settings
from meeting_agent.export import session_started, session_title
from meeting_agent.pipeline import TRANSCRIPT_JSON
from meeting_agent.schemas import MeetingAnalysis, Transcript
from meeting_agent.store import MeetingInfo, Store


@dataclass
class SessionEntry:
    path: Path
    name: str
    recorded: bool  # created by `record` (has session.json)
    status: str | None
    duration: float | None
    has_transcript: bool
    has_analysis: bool
    info: MeetingInfo = field(default_factory=lambda: MeetingInfo(""))

    def title(self, lang: str) -> str:
        return self.info.title or session_title(self.path, lang)

    @property
    def has_time(self) -> bool:
        """False when the user picked another day: then only the day is known."""
        chosen = self.info.meeting_date
        return chosen is None or chosen == session_started(self.path).date()

    @property
    def when(self) -> datetime:
        if not self.has_time and self.info.meeting_date:
            return datetime.combine(self.info.meeting_date, time())
        return session_started(self.path)


def list_sessions(settings: Settings, store: Store | None = None) -> list[SessionEntry]:
    """All meetings, most recent first."""
    root = settings.sessions_dir
    if not root.is_dir():
        return []
    infos = store.meetings() if store else {}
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
            tr = load_transcript(d)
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
                info=infos.get(d.name) or MeetingInfo(d.name),
            )
        )
    return sorted(entries, key=lambda e: (e.when, e.name), reverse=True)


def filter_sessions(
    entries: list[SessionEntry], query: str, tags: list[str], lang: str
) -> list[SessionEntry]:
    """Title or tag contains ``query``, and every selected tag is present."""
    q = query.strip().lstrip("#").casefold()
    return [
        e
        for e in entries
        if set(tags) <= set(e.info.tags)
        and (not q or q in e.title(lang).casefold() or any(q in x for x in e.info.tags))
    ]


def sync_store(settings: Settings, store: Store) -> None:
    """Import new or re-run analyses (from the UI or the CLI) into the task store.

    Cheap when nothing changed: it compares one file time per meeting."""
    root = settings.sessions_dir
    if not root.is_dir():
        return
    stamps = store.stamps()
    for d in root.iterdir():
        path = d / ANALYSIS_JSON
        if not path.is_file():
            continue
        stamp = str(path.stat().st_mtime_ns)
        if stamps.get(d.name) != stamp and (analysis := load_analysis(d)):
            store.sync_analysis(d.name, analysis, stamp, session_started(d).date())


def edited_analysis(analysis: MeetingAnalysis, info: MeetingInfo, store: Store) -> MeetingAnalysis:
    """The analysis with the user's title, tags and task edits applied (for view/export)."""
    original = {a.evidence_quote: a for a in analysis.action_items}
    items = []
    for task in store.tasks(info.session):
        item = task.to_action_item()
        if source := original.get(item.evidence_quote):
            item.changes, item.warnings = source.changes, source.warnings
        items.append(item)
    return analysis.model_copy(
        update={
            "title": info.title or analysis.title,
            "tags": info.tags,
            "action_items": sorted(items, key=lambda a: a.timestamp or 0.0),
        }
    )


def uploaded_copy(settings: Settings, session_dir: Path) -> Path | None:
    """The audio kept in ``uploads/`` for this meeting. The folder name ends with the hash
    of the audio, so a different file that reused the name is never matched."""
    stem, _, digest = session_dir.name.rpartition("-")
    folder = settings.data_dir / "uploads"
    if not stem or not folder.is_dir():
        return None
    for f in folder.iterdir():
        if f.is_file() and f.stem == stem and file_digest(f)[:8] == digest:
            return f
    return None


def delete_session(settings: Settings, store: Store, name: str) -> None:
    """Delete a meeting for good: recording, transcript, analysis, tasks, uploaded audio."""
    root = settings.sessions_dir.resolve()
    path = (root / name).resolve()
    if path.parent != root or not path.is_dir():
        raise ValueError(f"not a session folder: {name!r}")
    copy = uploaded_copy(settings, path)
    shutil.rmtree(path)
    if copy:
        copy.unlink(missing_ok=True)
    store.delete_meeting(name)


def load_transcript(session_dir: Path) -> Transcript | None:
    return load_model(session_dir / TRANSCRIPT_JSON, Transcript)


def load_analysis(session_dir: Path) -> MeetingAnalysis | None:
    return load_model(session_dir / ANALYSIS_JSON, MeetingAnalysis)
