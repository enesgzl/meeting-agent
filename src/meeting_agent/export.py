"""Export analysis results to Markdown and JSON."""

from __future__ import annotations

import re
from datetime import datetime
from pathlib import Path

from meeting_agent.cache import atomic_write_text
from meeting_agent.i18n import t
from meeting_agent.schemas import ActionItem, MeetingAnalysis, format_ts

DASH = "—"
_MONTHS = {
    "tr": "Ocak Şubat Mart Nisan Mayıs Haziran Temmuz Ağustos Eylül Ekim Kasım Aralık",
    "en": "January February March April May June July August September October November December",
}
_RECORDED = re.compile(r"^(\d{8}-\d{6})(?:-\d+)?$")  # new_session_dir(): 20261216-153000[-2]
_HASHED = re.compile(r"^(?P<stem>.+)-[0-9a-f]{8}$")  # session_dir_for_file(): <stem>-<hash>


def session_started(session_dir: Path) -> datetime:
    """When the meeting happened: from the folder name for recordings, else file time."""
    m = _RECORDED.match(session_dir.name)
    if m:
        return datetime.strptime(m.group(1), "%Y%m%d-%H%M%S")
    st = session_dir.stat()
    # creation time on Windows; mtime changes whenever the meeting is re-analyzed
    return datetime.fromtimestamp(min(st.st_ctime, st.st_mtime))


def session_title(session_dir: Path, lang: str) -> str:
    """``20261216-153000`` → "Kayıt 15:30"; ``toplanti_karisik-46d4f9e9`` → "Toplanti karisik"."""
    if _RECORDED.match(session_dir.name):
        return t("md.recording_title", lang=lang, time=f"{session_started(session_dir):%H:%M}")
    m = _HASHED.match(session_dir.name)
    stem = (m.group("stem") if m else session_dir.name).replace("_", " ").replace("-", " ")
    stem = " ".join(stem.split())
    return stem[:1].upper() + stem[1:] if stem else session_dir.name


def format_date(when: datetime, lang: str) -> str:
    month = _MONTHS.get(lang, _MONTHS["en"]).split()[when.month - 1]
    return f"{when.day} {month} {when.year}, {when:%H:%M}"


def short_ts(seconds: float | None) -> str:
    """``00:01:39`` → ``01:39`` for meetings under an hour."""
    if seconds is None:
        return DASH
    ts = format_ts(seconds)
    return ts[3:] if ts.startswith("00:") else ts


def duration_text(seconds: float | None, lang: str) -> str | None:
    if not seconds:
        return None
    minutes, secs = divmod(round(seconds), 60)
    if minutes == 0:
        return t("md.seconds", lang=lang, s=secs)
    return t("md.minutes", lang=lang, m=minutes, s=secs)


def format_day(day: str, lang: str) -> str:
    """ISO day → "28 Aralık"."""
    d = datetime.fromisoformat(day)
    return f"{d.day} {_MONTHS.get(lang, _MONTHS['en']).split()[d.month - 1]}"


def due_text(a: ActionItem, lang: str) -> str:
    """The deadline as spoken plus the day it resolves to: "cuma (18 Aralık)"."""
    if not a.due_date:
        return a.due or DASH
    day = format_day(a.due_date, lang)
    return f"{a.due} ({day})" if a.due and a.due != a.due_date else day


def _cell(text: str) -> str:
    return " ".join(text.replace("|", "\\|").split())


def to_markdown(
    analysis: MeetingAnalysis, title: str | None = None, date: str | None = None
) -> str:
    lang = analysis.language
    out = [f"# {title or t('md.title', lang=lang)}", ""]

    facts = []
    if date:
        facts.append(f"📅 {date}")
    if dur := duration_text(analysis.duration, lang):
        facts.append(f"⏱️ {dur}")
    facts.append(f"✅ {t('md.n_decisions', lang=lang, n=len(analysis.decisions))}")
    facts.append(f"📌 {t('md.n_actions', lang=lang, n=len(analysis.action_items))}")
    if analysis.tags:
        facts.append(" ".join(f"#{x}" for x in analysis.tags))
    out += [" · ".join(facts), ""]

    out += [f"## {t('md.summary', lang=lang)}", "", analysis.summary or DASH, ""]

    for sec in analysis.sections:
        out += [f"### {sec.title}", "", *(f"- {x}" for x in sec.items), ""]

    out += [f"## {t('md.decisions', lang=lang)}", ""]
    if not analysis.decisions:
        out += [f"_{t('md.none', lang=lang)}_", ""]
    for i, d in enumerate(analysis.decisions, 1):
        text = f"~~{d.text}~~" if d.superseded_by is not None else f"**{d.text}**"
        out.append(f"{i}. {text} `{short_ts(d.timestamp)}`")
        if d.superseded_by is not None:
            note = f": {d.note}" if d.note else ""
            changed = t("md.superseded", lang=lang, n=d.superseded_by + 1)
            out.append(f"   - ⚠️ {changed}{note}")
        out += [f"   - ⚠️ {w}" for w in d.warnings]
        out.append(f"   > “{d.evidence_quote}”")
        out.append("")

    out += [f"## {t('md.actions', lang=lang)}", ""]
    if not analysis.action_items:
        out += [f"_{t('md.none', lang=lang)}_", ""]
    else:
        out.append(
            f"| # | {t('md.task', lang=lang)} | {t('md.owner', lang=lang)} | "
            f"{t('md.due', lang=lang)} | {t('md.time', lang=lang)} |"
        )
        out.append("|:-:|---|---|---|:-:|")
        for i, a in enumerate(analysis.action_items, 1):
            task = _cell(a.task)
            if a.status == "done":
                task = f"~~{task}~~ ✅"
            notes = [*a.changes, *a.warnings]
            if notes:
                task += " ⚠️ _" + _cell("; ".join(notes)) + "_"
            out.append(
                f"| {i} | {task} | {_cell(a.owner or DASH)} | {_cell(due_text(a, lang))} | "
                f"{short_ts(a.timestamp)} |"
            )
        out += ["", f"**{t('md.evidence', lang=lang)}**", ""]
        for i, a in enumerate(analysis.action_items, 1):
            if a.evidence_quote:  # tasks added by hand have none
                out.append(f"{i}. `{short_ts(a.timestamp)}` “{a.evidence_quote}”")
        out.append("")

    footer = t(
        "md.footer",
        lang=lang,
        model=analysis.model or DASH,
        windows=analysis.windows,
        calls=analysis.llm_calls,
        rejected=analysis.rejected_count,
    )
    out += ["---", "", f"<sub>{footer}</sub>"]
    return "\n".join(out) + "\n"


def write_exports(
    analysis: MeetingAnalysis,
    out_dir: Path,
    stem: str = "summary",
    title: str | None = None,
    date: str | None = None,
) -> dict[str, Path]:
    md = out_dir / f"{stem}.md"
    js = out_dir / f"{stem}.json"
    lang = analysis.language
    if out_dir.is_dir():
        title = title or analysis.title or session_title(out_dir, lang)
        date = date or format_date(session_started(out_dir), lang)
    atomic_write_text(md, to_markdown(analysis, title=title, date=date))
    atomic_write_text(js, analysis.model_dump_json(indent=2))
    return {"markdown": md, "json": js}
