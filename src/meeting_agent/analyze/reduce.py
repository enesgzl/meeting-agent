"""Reduce step: deduplicate across windows, resolve contradictions, write the final summary."""

from __future__ import annotations

import json
import re

from pydantic import ValidationError
from rapidfuzz import fuzz, process

from meeting_agent.analyze.llm import LLMClient, LLMError, TokenFn
from meeting_agent.analyze.prompts import (
    DECISION_NOTE,
    SECTIONS_SYSTEM,
    SUMMARY_SYSTEM,
    SUMMARY_USER,
    SUPERSEDE_SYSTEM,
    TASK_NOTE,
    TITLE_SYSTEM,
    pick,
)
from meeting_agent.logging_utils import get_logger
from meeting_agent.schemas import (
    ActionItem,
    Decision,
    LLMSupersedeOutput,
    LLMTitle,
    SummarySection,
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


MAX_TITLE_CHARS = 70
MAX_NOTES = 40
# words that say nothing about the subject; a title made only of these is replaced
_GENERIC = {
    "toplantı", "toplantısı", "özet", "özeti", "gün", "sonu", "hafta", "haftalık", "durum",
    "durumu", "genel", "notları", "karar", "kararlar", "kararları", "konular", "konuları",
    "görev", "görevler", "plan", "planı", "ve", "ile", "için",
    "meeting", "summary", "notes", "weekly", "the", "and", "of", "status", "decisions",
    "discussion",
}  # fmt: skip


def _spoken(word: str, vocabulary: list[str]) -> bool:
    """The word, give or take a suffix, occurs in the transcript. Catches both invented
    topics and the garbled words small models produce ("erteşine")."""
    return process.extractOne(word, vocabulary, scorer=fuzz.ratio, score_cutoff=75) is not None


def _spoken_part(title: str, vocabulary: list[str]) -> str:
    """The title up to its first word nobody said, without a dangling "ve"/"kararı" at the
    end; "" when fewer than two subject words are left or the title is generic."""
    kept: list[str] = []
    for word in title.split():
        parts = normalize(word).split()
        if not all(w in _GENERIC or _spoken(w, vocabulary) for w in parts):
            break
        kept.append(word)
    if len(kept) < len(title.split()):
        while kept and set(normalize(kept[-1]).split()) <= _GENERIC:
            kept.pop()
    subject = [w for w in kept if not set(normalize(w).split()) <= _GENERIC]
    complete = len(kept) == len(title.split())
    return " ".join(kept).rstrip(",:;-") if len(subject) >= (1 if complete else 2) else ""


def write_title(
    summary: str, notes: list[str], spoken: str, client: LLMClient, lang: str
) -> tuple[str | None, list[str]]:
    """A short title and up to 3 tags, checked against the transcript text (``spoken``).

    A title is cut at the first word nobody said; if too little is left, or it is generic,
    one made from the tags is used. These are extras: any failure returns (None, [])
    and the analysis goes on.
    """
    source = "\n".join([summary, *(f"- {n}" for n in notes[:MAX_NOTES])]).strip()
    if not source:
        return None, []
    messages = [
        {"role": "system", "content": pick(TITLE_SYSTEM, lang)},
        {"role": "user", "content": source},
    ]
    try:
        resp = client.chat(messages, schema=LLMTitle.model_json_schema(), label="title")
        out = LLMTitle.model_validate_json(resp.text)
    except (LLMError, ValidationError) as exc:
        log.warning("no title/tags: %s", exc)
        return None, []
    vocabulary = sorted({w for w in normalize(spoken).split() if len(w) >= 3})
    tags: list[str] = []
    for raw in out.tags:
        words = normalize(raw.replace("_", " ")).split()
        if words and len(words) <= 2 and all(_spoken(w, vocabulary) for w in words):
            tag = "-".join(words)
            if tag not in tags and not set(words) <= _GENERIC:
                tags.append(tag)
    title = " ".join(out.title.replace("*", "").strip(" \"'“”.#").split())
    checked = _spoken_part(title, vocabulary)
    if checked != title:
        log.info("title %r not fully in the transcript; using %r", title, checked or tags)
        title = checked or ", ".join(x.replace("-", " ") for x in tags)
        title = title[:1].replace("i", "İ").upper() + title[1:]
    if len(title) > MAX_TITLE_CHARS:
        title = title[:MAX_TITLE_CHARS].rsplit(" ", 1)[0] + "…"
    return title or None, tags


def assign_sections(
    notes: list[str], sections: dict[str, str], client: LLMClient, lang: str
) -> list[SummarySection]:
    """Sort the notes under the template's headings. The model returns only a heading per
    note, so the text is always one that was extracted before."""
    notes = list(dict.fromkeys(notes))[:MAX_NOTES]
    if not notes or not sections:
        return []
    keys = [f"n{i}" for i in range(1, len(notes) + 1)]
    schema = {
        "type": "object",
        "properties": {k: {"type": "string", "enum": [*sections, "other"]} for k in keys},
        "required": keys,
    }
    headings = "\n".join(f"- {k}: {title}" for k, title in sections.items())
    messages = [
        {"role": "system", "content": pick(SECTIONS_SYSTEM, lang).format(sections=headings)},
        {
            "role": "user",
            "content": "\n".join(f"{k}: {n}" for k, n in zip(keys, notes, strict=True)),
        },
    ]
    try:
        chosen = json.loads(client.chat(messages, schema=schema, label="sections").text)
    except (LLMError, ValueError) as exc:
        log.warning("notes not sorted into sections: %s", exc)
        return []
    if not isinstance(chosen, dict):
        return []
    result = []
    for key, title in sections.items():
        items = [n for k, n in zip(keys, notes, strict=True) if chosen.get(k) == key]
        if items:
            result.append(SummarySection(title=title, items=items))
    return result
