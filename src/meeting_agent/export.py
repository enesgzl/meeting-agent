"""Export analysis results to Markdown and JSON."""

from __future__ import annotations

from pathlib import Path

from meeting_agent.cache import atomic_write_text
from meeting_agent.i18n import t
from meeting_agent.schemas import MeetingAnalysis, format_ts


def _ts(v: float | None) -> str:
    return f"[{format_ts(v)}] " if v is not None else ""


def to_markdown(analysis: MeetingAnalysis, title: str | None = None) -> str:
    lang = analysis.language
    lines = [f"# {title or t('md.title', lang=lang)}", ""]
    lines += [f"## {t('md.summary', lang=lang)}", "", analysis.summary or "-", ""]

    lines += [f"## {t('md.decisions', lang=lang)}", ""]
    if not analysis.decisions:
        lines.append("-")
    for i, d in enumerate(analysis.decisions):
        text = f"~~{d.text}~~" if d.superseded_by is not None else d.text
        lines.append(f"{i + 1}. {_ts(d.timestamp)}{text}")
        if d.superseded_by is not None:
            note = f": {d.note}" if d.note else ""
            changed = t("md.superseded", lang=lang, n=d.superseded_by + 1)
            lines.append(f"   - ⚠️ {changed}{note}")
        for w in d.warnings:
            lines.append(f"   - ⚠️ {w}")
        lines.append(f'   - > "{d.evidence_quote}"')
    lines.append("")

    lines += [f"## {t('md.actions', lang=lang)}", ""]
    if not analysis.action_items:
        lines.append("-")
    else:
        unknown = t("md.unknown", lang=lang)
        lines.append(
            f"| # | {t('md.task', lang=lang)} | {t('md.owner', lang=lang)} | "
            f"{t('md.due', lang=lang)} | {t('md.time', lang=lang)} |"
        )
        lines.append("|---|---|---|---|---|")
        for i, a in enumerate(analysis.action_items):
            task = a.task.replace("|", "\\|")
            if a.changes or a.warnings:
                task += " ⚠️ " + "; ".join([*a.changes, *a.warnings])
            lines.append(
                f"| {i + 1} | {task} | {a.owner or unknown} | {a.due or unknown} | "
                f"{format_ts(a.timestamp) if a.timestamp is not None else '-'} |"
            )
        lines.append("")
        lines.append(f"### {t('md.evidence', lang=lang)}")
        lines.append("")
        for i, a in enumerate(analysis.action_items):
            lines.append(f'{i + 1}. {_ts(a.timestamp)}"{a.evidence_quote}"')
    lines.append("")
    footer = t(
        "md.footer",
        lang=lang,
        model=analysis.model or "-",
        windows=analysis.windows,
        calls=analysis.llm_calls,
        rejected=analysis.rejected_count,
    )
    lines.append(f"<sub>{footer}</sub>")
    return "\n".join(lines) + "\n"


def write_exports(
    analysis: MeetingAnalysis, out_dir: Path, stem: str = "summary"
) -> dict[str, Path]:
    md = out_dir / f"{stem}.md"
    js = out_dir / f"{stem}.json"
    atomic_write_text(md, to_markdown(analysis))
    atomic_write_text(js, analysis.model_dump_json(indent=2))
    return {"markdown": md, "json": js}
