"""Per-window extraction: LLM structured output -> Pydantic validation -> grounding checks."""

from __future__ import annotations

import re

from pydantic import ValidationError

from meeting_agent.analyze.chunking import Window
from meeting_agent.analyze.evidence import match_evidence, mentioned_in, snap_to_text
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
from meeting_agent.text import clean_quote, find_due, is_negative, numbers_in, share_stem

log = get_logger("extract")
MAX_SUMMARY_BULLETS = 8
WINDOW_SCHEMA = LLMWindowOutput.model_json_schema()


def request_window(
    window: Window,
    client: LLMClient,
    lang: str,
    on_token: TokenFn | None = None,
) -> LLMWindowOutput:
    """Ask the LLM for one window; one bounded retry on schema failure."""
    from meeting_agent.schemas import format_ts

    messages = [
        {"role": "system", "content": pick(WINDOW_SYSTEM, lang)},
        {
            "role": "user",
            "content": pick(WINDOW_USER, lang).format(
                start=format_ts(window.start), end=format_ts(window.end), text=window.llm_text
            ),
        },
    ]
    label = f"window-{window.index}"
    resp = client.chat(messages, schema=WINDOW_SCHEMA, on_token=on_token, label=label)
    try:
        return LLMWindowOutput.model_validate_json(resp.text)
    except ValidationError as exc:
        log.warning(
            "window %d: invalid JSON from LLM (%s output tokens), retrying once: %.300s",
            window.index,
            resp.stats.output_tokens,
            resp.text,
            extra={"raw_output": resp.text[:4000], "error": str(exc)[:1000]},
        )
        # The broken answer is not sent back: when it is a repetition loop, showing it to
        # the model makes it continue the loop.
        messages += [
            {"role": "user", "content": pick(RETRY_USER, lang).format(error=str(exc)[:300])},
        ]
        resp = client.chat(
            messages, schema=WINDOW_SCHEMA, on_token=on_token, label=label + "-retry"
        )
        return LLMWindowOutput.model_validate_json(resp.text)


# How far from the evidence line an owner / due date may be stated. Deadlines are often
# settled a line or two later ("... cuma olsun"); owners are named on or next to the line.
OWNER_CONTEXT_LINES = 1
DUE_CONTEXT_LINES = 2
# The item text must share a word stem with its evidence: small models pair a real quote
# with an unrelated sentence (measured with qwen2.5:3b, mostly decisions). Decisions are
# self-contained statements, so only their own line counts; task commitments are often
# terse ("ben hallederim") with the subject on the neighbouring line.
RELATED_DECISION_LINES = 0
RELATED_ACTION_LINES = 1
LINE_MARKER = re.compile(r"^\[?L\d+\]?$", re.IGNORECASE)  # owner "L27" (model slip)
STEM = 4  # 4-char prefixes: "hataların" ~ "hatayı"


def _context(window: Window, index: int | None, radius: int) -> str:
    if index is None:
        return window.plain_text
    lo, hi = max(0, index - radius), index + radius + 1
    return "\n".join(s.text for s in window.segments[lo:hi])


def _number_warnings(item_text: str, window_text: str, lang: str) -> list[str]:
    missing = sorted(numbers_in(item_text) - numbers_in(window_text))
    return [t("analyze.number_warning", lang=lang, n=n) for n in missing]


def ground_window(
    window: Window, raw: LLMWindowOutput, min_score: float, lang: str
) -> WindowAnalysis:
    """Keep only items whose evidence is found in the window; null unsupported owner/due.

    - evidence_quote must fuzzy-match a transcript line (else the item is rejected);
      the timestamp comes from that line, never from the model
    - owner/due must appear near the evidence line (else set to null)
    - the "me" label is an owner only if that speaker said the evidence line; the
      "others" label is a group, never an owner
    - numbers in the item text that the window never mentions are flagged as warnings
    """
    result = WindowAnalysis(index=window.index, start=window.start, end=window.end)
    result.summary = [b.strip() for b in raw.summary if b.strip()][:MAX_SUMMARY_BULLETS]
    me, others = t("speaker.me", lang=lang), t("speaker.others", lang=lang)

    def reject(kind: str, reason: str, data: dict) -> None:
        result.rejected.append(RejectedItem(kind=kind, reason=reason, data=data))

    for d in raw.decisions:
        m = match_evidence(d.evidence_quote, window.segments)
        if not d.text.strip() or m.score < min_score or m.segment is None:
            reject("decision", f"evidence not found (score {m.score:.0f})", d.model_dump())
            continue
        if not share_stem(d.text, _context(window, m.index, RELATED_DECISION_LINES), STEM):
            reject("decision", "text unrelated to its evidence", d.model_dump())
            continue
        quote = clean_quote(d.evidence_quote)
        text = d.text.strip()
        if is_negative(quote) and not is_negative(text):
            # qwen2.5:3b turned "Karanlık modu bu sürüme almıyoruz" into "...alındı":
            # the quote itself is the only safe wording.
            reject("decision_text", "negation lost; quote used as text", d.model_dump())
            text = quote[:1].upper() + quote[1:]
        result.decisions.append(
            Decision(
                text=text,
                evidence_quote=clean_quote(d.evidence_quote),
                timestamp=m.segment.start,
                evidence_score=round(m.score, 1),
                window=window.index,
                warnings=_number_warnings(d.text, window.plain_text, lang),
            )
        )

    for a in raw.action_items:
        m = match_evidence(a.evidence_quote, window.segments)
        if not a.task.strip() or m.score < min_score or m.segment is None:
            reject("action_item", f"evidence not found (score {m.score:.0f})", a.model_dump())
            continue
        if not share_stem(a.task, _context(window, m.index, RELATED_ACTION_LINES), STEM):
            reject("action_item", "task unrelated to its evidence", a.model_dump())
            continue
        owner_ctx = _context(window, m.index, OWNER_CONTEXT_LINES)
        due_ctx = _context(window, m.index, DUE_CONTEXT_LINES)
        owner = (a.owner or "").strip() or None
        if owner is not None and LINE_MARKER.match(owner):
            reject("owner", "line marker instead of a name", a.model_dump())
            owner = None
        if owner is not None:
            low = owner.casefold()
            if low == others.casefold():
                reject("owner", "group label is not an owner", a.model_dump())
                owner = None
            elif low == me.casefold():
                if m.segment.speaker != me:
                    reject("owner", "'me' did not say the evidence line", a.model_dump())
                    owner = None
                else:
                    owner = me
            elif not mentioned_in(owner, owner_ctx, min_score):
                reject("owner", "owner not near the evidence", a.model_dump())
                owner = None
        due = (a.due or "").strip() or None
        if due and not mentioned_in(due, due_ctx, min_score):
            reject("due", "due not near the evidence", a.model_dump())
            due = None
        if due:
            due = snap_to_text(due, due_ctx, min_score)
        else:
            # the model often leaves due empty even when the commitment itself states it
            # ("28 Aralığa kadar bitireceğim"); take it from the evidence line, as spoken
            due = find_due(clean_quote(a.evidence_quote), lang) or find_due(m.segment.text, lang)
        if owner and owner != me:
            owner = snap_to_text(owner, owner_ctx, min_score)
        result.action_items.append(
            ActionItem(
                task=a.task.strip(),
                owner=owner,
                due=due,
                evidence_quote=clean_quote(a.evidence_quote),
                timestamp=m.segment.start,
                evidence_score=round(m.score, 1),
                window=window.index,
                warnings=_number_warnings(a.task, window.plain_text, lang),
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
