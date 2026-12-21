"""What the UI receives: plain dicts built from the session files and the task store."""

from __future__ import annotations

from collections import Counter
from datetime import date

from meeting_agent.audio.recorder import SESSION_JSON
from meeting_agent.config import Settings
from meeting_agent.i18n import t
from meeting_agent.library import (
    SessionEntry,
    edited_analysis,
    load_analysis,
    load_transcript,
    uploaded_copy,
)
from meeting_agent.schemas import MeetingAnalysis, RejectedItem, Segment
from meeting_agent.store import Store, Task
from meeting_agent.templates import get_template

# reason strings written by extract.ground_window / analyzer -> i18n keys (prefix match)
_REASONS = [
    ("evidence not found", "reject.evidence"),
    ("text unrelated", "reject.unrelated"),
    ("task unrelated", "reject.unrelated"),
    ("negation lost", "reject.negation"),
    ("line marker", "reject.line_marker"),
    ("owner not near", "reject.owner_far"),
    ("due not near", "reject.due_far"),
    ("group label", "reject.group"),
    ("'me' did not", "reject.me"),
    ("same sentence", "reject.copy"),
]


def open_tasks(store: Store) -> Counter[str]:
    return Counter(x.session or "" for x in store.tasks() if x.status != "done")


def line(s: Segment) -> dict:
    return {
        "start": s.start,
        "end": s.end,
        "speaker": s.speaker,
        "channel": s.channel,
        "text": s.text,
    }


def meeting_row(e: SessionEntry, lang: str, n_open: int) -> dict:
    return {
        "id": e.name,
        "title": e.title(lang),
        "when": e.when.isoformat(timespec="minutes"),
        "has_time": e.has_time,
        "duration": e.duration,
        "tags": e.info.tags,
        "state": "ready" if e.has_analysis else "transcript" if e.has_transcript else "audio",
        "open_tasks": n_open,
    }


def task_row(task: Task, titles: dict[str, str]) -> dict:
    return {
        "id": task.id,
        "session": task.session,
        "meeting": titles.get(task.session or ""),
        "task": task.task,
        "person": task.person,
        "due_text": task.due_text,
        "due_date": task.due_date.isoformat() if task.due_date else None,
        "status": task.status,
        "evidence": task.evidence,
        "timestamp": task.timestamp,
    }


def meeting_detail(e: SessionEntry, settings: Settings, store: Store) -> dict:
    lang = settings.ui_language
    title = e.title(lang)
    tasks = store.tasks(e.name)
    raw = load_analysis(e.path) if e.has_analysis else None
    transcript = load_transcript(e.path) if e.has_transcript else None
    recorded = (e.path / SESSION_JSON).is_file()
    return {
        **meeting_row(e, lang, sum(x.status != "done" for x in tasks)),
        "template": get_template(e.info.template).key,
        "terms": e.info.terms or "",
        "has_audio": recorded or uploaded_copy(settings, e.path) is not None,
        "whisper": transcript.model if transcript else None,
        "segments": [line(s) for s in transcript.segments] if transcript else [],
        "tasks": [task_row(x, {e.name: title}) for x in tasks],
        "analysis": _analysis(edited_analysis(raw, e.info, store), lang) if raw else None,
    }


def _analysis(a: MeetingAnalysis, lang: str) -> dict:
    return {
        "summary": a.summary,
        "sections": [s.model_dump() for s in a.sections],
        "decisions": [
            {
                "text": d.text,
                "evidence": d.evidence_quote,
                "timestamp": d.timestamp,
                "superseded_by": d.superseded_by,
                "warnings": d.warnings,
            }
            for d in a.decisions
        ],
        "rejected": rejected_rows(a.rejected, lang),
        "model": a.model,
        "windows": a.windows,
        "llm_calls": a.llm_calls,
    }


def rejected_rows(rejected: list[RejectedItem], lang: str) -> list[dict[str, str]]:
    """What grounding removed: translated, without repeats."""
    rows: dict[tuple[str, str, str], None] = {}
    for r in rejected:
        key = next((k for prefix, k in _REASONS if r.reason.startswith(prefix)), None)
        reason = t(key, lang=lang) if key else r.reason
        kind = t(f"reject.kind.{r.kind}", lang=lang)
        d = r.data
        if r.kind in ("owner", "due"):
            content = f"{d.get(r.kind) or ''} ({d.get('task', '')})"
        else:
            content = d.get("task") or d.get("text") or d.get("evidence_quote") or ""
        rows[(r.kind if kind.startswith("reject.kind.") else kind, content, reason)] = None
    return [{"kind": k, "content": c, "reason": r} for k, c, r in rows]


def parse_day(value: str | None) -> date | None:
    return date.fromisoformat(value) if value else None
