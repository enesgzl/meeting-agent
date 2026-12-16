"""Per-window extraction: LLM structured output -> Pydantic validation -> grounding checks."""

from __future__ import annotations

from pydantic import ValidationError

from meeting_agent.analyze.chunking import Window
from meeting_agent.analyze.evidence import match_evidence, mentioned_in, parse_ts
from meeting_agent.analyze.llm import LLMClient, TokenFn
from meeting_agent.analyze.prompts import RETRY_USER, WINDOW_SYSTEM, WINDOW_USER, pick
from meeting_agent.i18n import t
from meeting_agent.logging_utils import get_logger
from meeting_agent.schemas import (
    ActionItem,
    Decision,
    LLMWindowOutput,
    RejectedItem,
    WindowAnalysis,
)

log = get_logger("extract")
MAX_SUMMARY_BULLETS = 8
WINDOW_SCHEMA = LLMWindowOutput.model_json_schema()


def _speaker_labels(lang: str) -> set[str]:
    return {t("speaker.me", lang=lang), t("speaker.others", lang=lang)}


def request_window(
    window: Window, client: LLMClient, lang: str, on_token: TokenFn | None = None
) -> LLMWindowOutput:
    """Ask the LLM for one window; one bounded retry on schema failure."""
    from meeting_agent.schemas import format_ts

    messages = [
        {"role": "system", "content": pick(WINDOW_SYSTEM, lang)},
        {
            "role": "user",
            "content": pick(WINDOW_USER, lang).format(
                start=format_ts(window.start), end=format_ts(window.end), text=window.text
            ),
        },
    ]
    label = f"window-{window.index}"
    resp = client.chat(messages, schema=WINDOW_SCHEMA, on_token=on_token, label=label)
    try:
        return LLMWindowOutput.model_validate_json(resp.text)
    except ValidationError as exc:
        log.warning("window %d: invalid JSON from LLM, retrying once", window.index)
        messages += [
            {"role": "assistant", "content": resp.text},
            {"role": "user", "content": pick(RETRY_USER, lang).format(error=str(exc)[:500])},
        ]
        resp = client.chat(
            messages, schema=WINDOW_SCHEMA, on_token=on_token, label=label + "-retry"
        )
        return LLMWindowOutput.model_validate_json(resp.text)


def ground_window(
    window: Window, raw: LLMWindowOutput, min_score: float, lang: str
) -> WindowAnalysis:
    """Keep only items whose evidence is found in the window; null unsupported owner/due."""
    result = WindowAnalysis(index=window.index, start=window.start, end=window.end)
    result.summary = [b.strip() for b in raw.summary if b.strip()][:MAX_SUMMARY_BULLETS]
    text = window.text
    speakers = _speaker_labels(lang)

    for d in raw.decisions:
        m = match_evidence(d.evidence_quote, window.segments)
        if not d.text.strip() or m.score < min_score:
            result.rejected.append(
                RejectedItem(
                    kind="decision",
                    reason=f"evidence not found (score {m.score:.0f})",
                    data=d.model_dump(),
                )
            )
            continue
        result.decisions.append(
            Decision(
                text=d.text.strip(),
                evidence_quote=d.evidence_quote.strip(),
                timestamp=m.segment.start if m.segment else parse_ts(d.timestamp),
                evidence_score=round(m.score, 1),
                window=window.index,
            )
        )

    for a in raw.action_items:
        m = match_evidence(a.evidence_quote, window.segments)
        if not a.task.strip() or m.score < min_score:
            result.rejected.append(
                RejectedItem(
                    kind="action_item",
                    reason=f"evidence not found (score {m.score:.0f})",
                    data=a.model_dump(),
                )
            )
            continue
        owner = (a.owner or "").strip() or None
        if owner and owner not in speakers and not mentioned_in(owner, text, min_score):
            result.rejected.append(
                RejectedItem(kind="owner", reason="owner not in transcript", data=a.model_dump())
            )
            owner = None
        due = (a.due or "").strip() or None
        if due and not mentioned_in(due, text, min_score):
            result.rejected.append(
                RejectedItem(kind="due", reason="due not in transcript", data=a.model_dump())
            )
            due = None
        result.action_items.append(
            ActionItem(
                task=a.task.strip(),
                owner=owner,
                due=due,
                evidence_quote=a.evidence_quote.strip(),
                timestamp=m.segment.start if m.segment else parse_ts(a.timestamp),
                evidence_score=round(m.score, 1),
                window=window.index,
            )
        )
    if result.rejected:
        log.info(
            "window %d: %d item(s)/field(s) rejected by grounding",
            window.index,
            len(result.rejected),
            extra={"rejected": [r.model_dump() for r in result.rejected]},
        )
    return result


def analyze_window(
    window: Window,
    client: LLMClient,
    *,
    min_score: float,
    lang: str,
    on_token: TokenFn | None = None,
) -> WindowAnalysis:
    try:
        raw = request_window(window, client, lang, on_token)
    except ValidationError as exc:
        log.error("window %d: LLM output invalid after retry", window.index)
        return WindowAnalysis(
            index=window.index, start=window.start, end=window.end, error=f"invalid output: {exc}"
        )
    return ground_window(window, raw, min_score, lang)
