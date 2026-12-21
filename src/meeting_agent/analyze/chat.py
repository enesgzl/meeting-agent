"""Questions about one meeting, answered from its transcript."""

from __future__ import annotations

from collections.abc import Iterator

from meeting_agent.analyze.chunking import max_window_chars
from meeting_agent.analyze.llm import OllamaClient
from meeting_agent.analyze.prompts import CHAT_SYSTEM, pick
from meeting_agent.config import Settings
from meeting_agent.export import short_ts
from meeting_agent.schemas import MeetingAnalysis, Segment, Transcript
from meeting_agent.text import normalize, stems

HISTORY_MESSAGES = 4
NEIGHBOURS = 2  # lines kept around a match: the answer often follows the matching line


def _line(s: Segment) -> str:
    return f"[{short_ts(s.start)}] {s.speaker + ': ' if s.speaker else ''}{s.text.strip()}"


def select_lines(segments: list[Segment], question: str, max_chars: int) -> list[str]:
    """The whole transcript if it fits, else the lines that share words with the question
    (with their neighbours), best matches first, returned in spoken order."""
    lines = [_line(s) for s in segments]
    if sum(len(x) + 1 for x in lines) <= max_chars:
        return lines
    wanted = stems(question, 4)
    scores = [len(wanted & stems(s.text, 4)) for s in segments]
    if not any(scores):  # nothing to go by ("ne konuşuldu?"): spread over the meeting
        step = max(1, sum(len(x) + 1 for x in lines) // max_chars + 1)
        order = list(range(0, len(lines), step))
    else:
        order = []
        for i in sorted((i for i, n in enumerate(scores) if n), key=lambda i: -scores[i]):
            order += range(max(0, i - NEIGHBOURS), min(len(lines), i + NEIGHBOURS + 1))
    picked: set[int] = set()
    size = 0
    for i in order:
        if i in picked:
            continue
        size += len(lines[i]) + 1
        if size > max_chars:
            break
        picked.add(i)
    return [lines[i] for i in sorted(picked)]


def build_messages(
    question: str,
    history: list[dict[str, str]],
    transcript: Transcript,
    analysis: MeetingAnalysis | None,
    settings: Settings,
) -> list[dict[str, str]]:
    notes = []
    if analysis:
        notes = [
            analysis.summary,
            *(f"- {d.text}" for d in analysis.decisions if d.superseded_by is None),
            *(
                f"- {' / '.join(x for x in (a.task, a.owner, a.due) if x)}"
                for a in analysis.action_items
            ),
        ]
    history = history[-HISTORY_MESSAGES:]
    used = sum(map(len, notes)) + sum(len(m["content"]) for m in history) + len(question)
    room = max(1000, max_window_chars(settings.llm.num_ctx, settings.llm.num_predict) - used)
    lines = select_lines(transcript.segments, normalize(question), room)
    context = "\n".join([*(n for n in notes if n), "", *lines]).strip()
    return [
        {
            "role": "system",
            "content": pick(CHAT_SYSTEM, settings.ui_language).format(context=context),
        },
        *history,
        {"role": "user", "content": question},
    ]


def ask(
    question: str,
    history: list[dict[str, str]],
    transcript: Transcript,
    analysis: MeetingAnalysis | None,
    settings: Settings,
) -> Iterator[str]:
    messages = build_messages(question, history, transcript, analysis, settings)
    return OllamaClient(settings.llm).stream(messages, label="chat")
