"""Reduce step: deduplicate across windows, resolve contradictions, write the final summary."""

from __future__ import annotations

import re

from pydantic import ValidationError
from rapidfuzz import fuzz

from meeting_agent.analyze.llm import LLMClient, TokenFn
from meeting_agent.analyze.prompts import (
    DECISION_NOTE,
    SUMMARY_SYSTEM,
    SUMMARY_USER,
    SUPERSEDE_SYSTEM,
    TASK_NOTE,
    pick,
)
from meeting_agent.logging_utils import get_logger
from meeting_agent.schemas import (
    ActionItem,
    Decision,
    LLMSupersedeOutput,
    WindowAnalysis,
    format_ts,
)
from meeting_agent.text import normalize, share_stem

log = get_logger("reduce")

SAME_TEXT = 85.0  # token_sort_ratio for "same task"
SAME_EVIDENCE = 90.0  # same quote => same statement (window overlap duplicate)
SAME_MOMENT_S = 20.0  # timestamps this close are one statement, not a later change


def _ts(x: float | None) -> float:
    return x if x is not None else float("inf")


def _same_quote(a: str, b: str) -> bool:
    na, nb = normalize(a), normalize(b)
    if fuzz.ratio(na, nb) >= SAME_EVIDENCE:
        return True
    # one quote is a sub-span of the other (overlapping windows quoting the same line)
    return min(len(na), len(nb)) >= 15 and fuzz.partial_ratio(na, nb) >= 95


def _close(a_ts: float | None, b_ts: float | None) -> bool:
    return a_ts is not None and b_ts is not None and abs(a_ts - b_ts) <= SAME_MOMENT_S


def _same_statement(a_quote: str, a_ts: float | None, b_quote: str, b_ts: float | None) -> bool:
    """Same utterance: the quotes match and (if known) the timestamps are close."""
    if not _same_quote(a_quote, b_quote):
        return False
    return a_ts is None or b_ts is None or _close(a_ts, b_ts)


def dedupe_decisions(items: list[Decision]) -> list[Decision]:
    """Drop duplicates of the *same statement* (window overlap) or near-identical wording.

    Deliberately stricter than action items: a later decision with similar words may be a
    reversal ("erteleyelim" vs "ertelemeyelim"), which the supersede step must see.
    """
    kept: list[Decision] = []
    for d in sorted(items, key=lambda x: _ts(x.timestamp)):
        dup = next(
            (
                k
                for k in kept
                if _same_statement(k.evidence_quote, k.timestamp, d.evidence_quote, d.timestamp)
                or fuzz.ratio(normalize(k.text), normalize(d.text)) >= 95
            ),
            None,
        )
        if dup is None:
            kept.append(d.model_copy())
    return kept


def dedupe_actions(items: list[ActionItem]) -> list[ActionItem]:
    """Merge duplicates. Later statements win for owner/due; real changes are flagged."""
    kept: list[ActionItem] = []
    for a in sorted(items, key=lambda x: _ts(x.timestamp)):
        dup = next(
            (
                k
                for k in kept
                if fuzz.token_sort_ratio(normalize(k.task), normalize(a.task)) >= SAME_TEXT
                or _same_quote(k.evidence_quote, a.evidence_quote)
            ),
            None,
        )
        if dup is None:
            kept.append(a.model_copy(update={"changes": list(a.changes)}))
            continue
        # Disagreement about the same moment is model noise, not a change in the meeting.
        same_moment = _same_quote(dup.evidence_quote, a.evidence_quote) or _close(
            dup.timestamp, a.timestamp
        )
        for field in ("owner", "due"):
            old, new = getattr(dup, field), getattr(a, field)
            if new is None or new == old:
                continue
            if old is None:
                setattr(dup, field, new)  # adds information, not a contradiction
            elif not same_moment:
                setattr(dup, field, new)  # latest statement wins, but flag it
                dup.changes.append(f"{field}: {old} → {new} ({format_ts(a.timestamp or 0)})")
                dup.timestamp = a.timestamp
                dup.evidence_quote = a.evidence_quote
    return kept


def share_topic(a: str, b: str) -> bool:
    """At least one content word stem in common (same subject)."""
    return share_stem(a, b, length=5)


def resolve_superseded(decisions: list[Decision], client: LLMClient, lang: str) -> list[Decision]:
    """One bounded LLM call to flag decisions changed later in the meeting."""
    if len(decisions) < 2:
        return decisions
    listing = "\n".join(
        f"{i}. [{format_ts(d.timestamp or 0)}] {d.text}" for i, d in enumerate(decisions)
    )
    messages = [
        {"role": "system", "content": pick(SUPERSEDE_SYSTEM, lang)},
        {"role": "user", "content": listing},
    ]
    resp = client.chat(messages, schema=LLMSupersedeOutput.model_json_schema(), label="supersede")
    try:
        out = LLMSupersedeOutput.model_validate_json(resp.text)
    except ValidationError:
        log.warning("supersede output invalid; skipping contradiction resolution")
        return decisions
    for s in out.superseded:
        valid = 0 <= s.old_id < s.new_id < len(decisions)
        if not valid or decisions[s.old_id].superseded_by is not None:
            log.info("ignoring invalid supersede pair %s", s.model_dump())
            continue
        if not share_topic(decisions[s.old_id].text, decisions[s.new_id].text):
            # Small models pair unrelated decisions; a change must be about the same thing.
            log.info("ignoring supersede pair without shared topic %s", s.model_dump())
            continue
        decisions[s.old_id].superseded_by = s.new_id
        decisions[s.old_id].note = s.reason.strip() or None
    return decisions


def write_summary(
    windows: list[WindowAnalysis],
    decisions: list[Decision],
    actions: list[ActionItem],
    client: LLMClient,
    lang: str,
    on_token: TokenFn | None = None,
) -> str:
    # Topic notes and decisions only: the tasks are listed in their own section, and with
    # them in the notes the model spent the summary re-listing them.
    notes = [b for w in windows for b in w.summary]
    notes += [
        pick(DECISION_NOTE, lang).format(text=d.text) for d in decisions if d.superseded_by is None
    ]
    if not notes and actions:
        notes = [pick(TASK_NOTE, lang).format(text=a.task) for a in actions]
    if not notes:
        return ""
    messages = [
        {"role": "system", "content": pick(SUMMARY_SYSTEM, lang)},
        {
            "role": "user",
            "content": pick(SUMMARY_USER, lang).format(notes="\n".join(f"- {n}" for n in notes)),
        },
    ]
    return clean_summary(client.chat(messages, on_token=on_token, label="summary").text)


_LABEL_LINE = re.compile(r"^\s*(?:#+\s*)?\**[^\s*][^:*]{0,40}:?\**\s*:?\s*$")


def drop_decision_copies(
    decisions: list[Decision], actions: list[ActionItem]
) -> tuple[list[ActionItem], list[ActionItem]]:
    """Remove action items that are a decision restated as a task.

    The prompt forbids it, but qwen2.5:3b still turned "yayın tarihini ocağın ilk haftası
    olarak planlayalım" into both a decision and a task. An action item without owner or
    due date, grounded on the same sentence as a decision, adds nothing.
    """
    kept: list[ActionItem] = []
    dropped: list[ActionItem] = []
    for a in actions:
        copy = (
            a.owner is None
            and a.due is None
            and any(
                d.timestamp == a.timestamp
                and fuzz.ratio(normalize(d.evidence_quote), normalize(a.evidence_quote))
                >= SAME_EVIDENCE - 5
                for d in decisions
            )
        )
        (dropped if copy else kept).append(a)
    return kept, dropped


MAX_SUMMARY_SENTENCES = 4
_SENTENCE_END = re.compile(r"(?<=[.!?…])\s+")
_BULLET = re.compile(r"^\s*(?:[-*•]|\d+[.)])\s+")
_BOLD_LABEL = re.compile(r"^\**[^*:]{1,40}:\**\s*")


def clean_summary(text: str) -> str:
    """Turn whatever the model wrote into one plain paragraph.

    Small models sometimes answer with headings ("**Kararlar:**") and bullet lists even
    when told not to; the headings are dropped and the bullets joined into sentences.
    """
    sentences: list[str] = []
    for raw in text.strip().splitlines():
        line = raw.strip()
        if not line:
            continue
        if line.startswith("#") or line.rstrip("*").endswith(":"):
            continue  # a heading such as "Kararlar:" / "**Görevler:**" / "## Özet"
        line = _BULLET.sub("", line)
        if line.startswith("**"):
            line = _BOLD_LABEL.sub("", line)  # "**Konuşulanlar:** ..." -> "..."
        line = line.replace("**", "").strip()
        if not line:
            continue
        if line[-1] not in ".!?…":
            line += "."
        sentences += [s for s in _SENTENCE_END.split(line) if s]
    # drop repeated sentences (small models often end by restating the first one) and cap
    # the length: decisions and tasks have their own sections
    kept: list[str] = []
    for s in sentences:
        s = s[:1].upper() + s[1:]
        if all(fuzz.token_set_ratio(normalize(s), normalize(k)) < 80 for k in kept):
            kept.append(s)
    return " ".join(kept[:MAX_SUMMARY_SENTENCES])
