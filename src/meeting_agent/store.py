"""SQLite store for what the user can edit: tasks across all meetings, titles, tags.

``analysis.json`` stays the immutable output of the analysis. This database is synced from
it and then belongs to the user: re-analysing a meeting replaces untouched tasks only, so
edited, finished or deleted ones never come back or get lost.
"""

from __future__ import annotations

import json
import sqlite3
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Any

from meeting_agent.config import Settings
from meeting_agent.dates import resolve_due
from meeting_agent.logging_utils import get_logger
from meeting_agent.schemas import ActionItem, MeetingAnalysis
from meeting_agent.text import normalize

log = get_logger("store")

STATUSES = ("open", "doing", "done")
_EDITABLE = {"task", "person", "due_date", "status"}

_SCHEMA = """
CREATE TABLE IF NOT EXISTS meetings (
    session TEXT PRIMARY KEY,
    stamp TEXT,                -- analysis version already synced
    title TEXT, tags TEXT,     -- from the LLM
    user_title TEXT, user_tags TEXT,  -- set by the user; win over the LLM's
    meeting_date TEXT, template TEXT, terms TEXT
);
CREATE TABLE IF NOT EXISTS tasks (
    id INTEGER PRIMARY KEY,
    uid TEXT NOT NULL UNIQUE,
    session TEXT,              -- NULL: added by hand, not tied to a meeting
    origin TEXT,               -- which extracted item this is; NULL: added by hand
    task TEXT NOT NULL,
    person TEXT, due_text TEXT, due_date TEXT,
    status TEXT NOT NULL DEFAULT 'open',
    evidence TEXT, timestamp REAL,
    edited INTEGER NOT NULL DEFAULT 0,
    deleted INTEGER NOT NULL DEFAULT 0,
    UNIQUE (session, origin)
);
"""


@dataclass
class Task:
    id: int
    uid: str
    session: str | None
    task: str
    person: str | None = None
    due_text: str | None = None
    due_date: date | None = None
    status: str = "open"
    evidence: str | None = None
    timestamp: float | None = None

    def to_action_item(self) -> ActionItem:
        return ActionItem(
            task=self.task,
            owner=self.person,
            due=self.due_text or (self.due_date.isoformat() if self.due_date else None),
            due_date=self.due_date.isoformat() if self.due_date else None,
            status=self.status,
            evidence_quote=self.evidence or "",
            timestamp=self.timestamp,
        )


@dataclass
class MeetingInfo:
    session: str
    title: str | None = None
    tags: list[str] = field(default_factory=list)
    meeting_date: date | None = None
    template: str | None = None
    terms: str | None = None


def clean_tags(raw: str | list[str]) -> list[str]:
    """ "#Bütçe, kvkk  sprint" → ["bütçe", "kvkk", "sprint"]; order kept, no duplicates."""
    parts = raw.replace(",", " ").split() if isinstance(raw, str) else raw
    tags = ["-".join(normalize(p).replace("_", " ").split()) for p in parts]
    return [x for x in dict.fromkeys(tags) if x]


def _day(value: str | None) -> date | None:
    return date.fromisoformat(value) if value else None


def _origins(items: list[ActionItem]) -> list[str]:
    """Identity of each extracted task: its quote, plus a counter when one sentence holds
    two tasks. The wording is not used, because the model rephrases it on every run."""
    seen: dict[str, int] = {}
    out = []
    for a in items:
        quote = normalize(a.evidence_quote) or normalize(a.task)
        seen[quote] = seen.get(quote, 0) + 1
        out.append(f"{quote}#{seen[quote]}")
    return out


class Store:
    def __init__(self, path: Path) -> None:
        self.path = path
        path.parent.mkdir(parents=True, exist_ok=True)
        with self._db() as db:
            db.executescript(_SCHEMA)

    @classmethod
    def open(cls, settings: Settings) -> Store:
        return cls(settings.data_dir / "meetings.db")

    @contextmanager
    def _db(self) -> Iterator[sqlite3.Connection]:
        """One short connection per operation: requests are served from different threads."""
        db = sqlite3.connect(self.path, timeout=10)
        db.row_factory = sqlite3.Row
        try:
            with db:  # commit, or roll back on error
                yield db
        finally:
            db.close()

    # --- meetings -------------------------------------------------------------------

    def meetings(self) -> dict[str, MeetingInfo]:
        with self._db() as db:
            rows = db.execute("SELECT * FROM meetings").fetchall()
        return {
            r["session"]: MeetingInfo(
                session=r["session"],
                title=r["user_title"] or r["title"],
                tags=json.loads(r["user_tags"] or r["tags"] or "[]"),
                meeting_date=_day(r["meeting_date"]),
                template=r["template"],
                terms=r["terms"],
            )
            for r in rows
        }

    def meeting(self, session: str) -> MeetingInfo:
        return self.meetings().get(session) or MeetingInfo(session)

    def set_meeting(self, session: str, **fields: Any) -> None:
        """Set any of: user_title, user_tags (list), meeting_date (date), template, terms."""
        allowed = {"user_title", "user_tags", "meeting_date", "template", "terms"}
        if unknown := set(fields) - allowed:
            raise ValueError(f"unknown meeting field(s): {sorted(unknown)}")
        if "user_tags" in fields:
            fields["user_tags"] = json.dumps(clean_tags(fields["user_tags"]), ensure_ascii=False)
        if isinstance(fields.get("meeting_date"), date):
            fields["meeting_date"] = fields["meeting_date"].isoformat()
        with self._db() as db:
            db.execute("INSERT OR IGNORE INTO meetings (session) VALUES (?)", (session,))
            for name, value in fields.items():
                db.execute(f"UPDATE meetings SET {name} = ? WHERE session = ?", (value, session))
            if "meeting_date" in fields:  # "cuma" now means another day
                self._redate(db, session, _day(fields["meeting_date"]))

    def _redate(self, db: sqlite3.Connection, session: str, ref: date | None) -> None:
        if ref is None:
            return
        for r in db.execute(
            "SELECT id, due_text FROM tasks WHERE session = ? AND edited = 0", (session,)
        ).fetchall():
            due = resolve_due(r["due_text"], ref)
            db.execute(
                "UPDATE tasks SET due_date = ? WHERE id = ?",
                (due.isoformat() if due else None, r["id"]),
            )

    def delete_meeting(self, session: str) -> None:
        with self._db() as db:
            db.execute("DELETE FROM tasks WHERE session = ?", (session,))
            db.execute("DELETE FROM meetings WHERE session = ?", (session,))

    # --- sync from analysis ----------------------------------------------------------

    def stamps(self) -> dict[str, str | None]:
        with self._db() as db:
            return {r[0]: r[1] for r in db.execute("SELECT session, stamp FROM meetings")}

    def sync_analysis(self, session: str, analysis: MeetingAnalysis, stamp: str, ref: date) -> None:
        """Bring the meeting's tasks in line with a new analysis; user edits are kept.

        ``ref`` is the meeting date used for relative deadlines unless the user set one.
        """
        origins = _origins(analysis.action_items)
        with self._db() as db:
            db.execute("INSERT OR IGNORE INTO meetings (session) VALUES (?)", (session,))
            db.execute(
                "UPDATE meetings SET stamp = ?, title = ?, tags = ?, "
                "template = COALESCE(template, ?) WHERE session = ?",
                (
                    stamp,
                    analysis.title,
                    json.dumps(analysis.tags, ensure_ascii=False),
                    analysis.template,
                    session,
                ),
            )
            row = db.execute(
                "SELECT meeting_date FROM meetings WHERE session = ?", (session,)
            ).fetchone()
            ref = _day(row["meeting_date"]) or ref
            db.execute(
                "DELETE FROM tasks WHERE session = ? AND origin IS NOT NULL "
                "AND edited = 0 AND deleted = 0",
                (session,),
            )
            for origin, a in zip(origins, analysis.action_items, strict=True):
                due = resolve_due(a.due, ref)
                db.execute(
                    "INSERT OR IGNORE INTO tasks (uid, session, origin, task, person, due_text, "
                    "due_date, evidence, timestamp) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (
                        # derived, so a calendar entry keeps its identity after re-analysis
                        uuid.uuid5(uuid.NAMESPACE_URL, f"{session}/{origin}").hex,
                        session,
                        origin,
                        a.task,
                        a.owner,
                        a.due,
                        due.isoformat() if due else None,
                        a.evidence_quote,
                        a.timestamp,
                    ),
                )

    # --- tasks ------------------------------------------------------------------------

    def tasks(self, session: str | None = None) -> list[Task]:
        """All tasks (or one meeting's), soonest deadline first, undated last."""
        where, args = ("AND session = ?", (session,)) if session else ("", ())
        with self._db() as db:
            rows = db.execute(
                f"SELECT * FROM tasks WHERE deleted = 0 {where} "
                "ORDER BY due_date IS NULL, due_date, session, timestamp, id",
                args,
            ).fetchall()
        return [
            Task(
                id=r["id"],
                uid=r["uid"],
                session=r["session"],
                task=r["task"],
                person=r["person"],
                due_text=r["due_text"],
                due_date=_day(r["due_date"]),
                status=r["status"],
                evidence=r["evidence"],
                timestamp=r["timestamp"],
            )
            for r in rows
        ]

    def update_task(self, task_id: int, **fields: Any) -> None:
        if unknown := set(fields) - _EDITABLE:
            raise ValueError(f"unknown task field(s): {sorted(unknown)}")
        if fields.get("status", "open") not in STATUSES:
            raise ValueError(f"unknown status: {fields['status']!r}")
        if "task" in fields and not (fields["task"] or "").strip():
            fields.pop("task")  # clearing the text is not a deletion
        if "due_date" in fields:
            due = fields["due_date"]
            fields["due_date"] = str(due)[:10] if due else None
            fields["due_text"] = None  # the spoken deadline no longer applies
        if "person" in fields:
            fields["person"] = (fields["person"] or "").strip() or None
        with self._db() as db:
            for name, value in fields.items():
                db.execute(f"UPDATE tasks SET {name} = ? WHERE id = ?", (value, task_id))
            if fields:
                db.execute("UPDATE tasks SET edited = 1 WHERE id = ?", (task_id,))

    def add_task(
        self,
        task: str,
        person: str | None = None,
        due_date: date | None = None,
        session: str | None = None,
    ) -> int:
        if not task.strip():
            raise ValueError("task text is empty")
        with self._db() as db:
            cur = db.execute(
                "INSERT INTO tasks (uid, session, task, person, due_date, edited) "
                "VALUES (?, ?, ?, ?, ?, 1)",
                (
                    uuid.uuid4().hex,
                    session,
                    task.strip(),
                    (person or "").strip() or None,
                    due_date.isoformat() if due_date else None,
                ),
            )
            return int(cur.lastrowid or 0)

    def delete_task(self, task_id: int) -> None:
        """Hidden rather than removed, so a re-analysis does not bring it back."""
        with self._db() as db:
            db.execute("UPDATE tasks SET deleted = 1 WHERE id = ?", (task_id,))

    def restore_task(self, task_id: int) -> None:
        with self._db() as db:
            db.execute("UPDATE tasks SET deleted = 0 WHERE id = ?", (task_id,))
