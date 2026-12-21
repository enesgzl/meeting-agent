"""Map-reduce analysis of a transcript with per-window and final result caching."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from meeting_agent.analyze.chunking import Window, make_windows, max_window_chars
from meeting_agent.analyze.extract import analyze_window
from meeting_agent.analyze.llm import LLMClient, TokenFn
from meeting_agent.analyze.prompts import PROMPT_VERSION
from meeting_agent.analyze.reduce import (
    assign_sections,
    dedupe_actions,
    dedupe_decisions,
    drop_decision_copies,
    resolve_superseded,
    write_summary,
    write_title,
)
from meeting_agent.cache import cache_key, load_model, save_model
from meeting_agent.config import Settings
from meeting_agent.logging_utils import Timings, get_logger
from meeting_agent.schemas import MeetingAnalysis, RejectedItem, Transcript, WindowAnalysis
from meeting_agent.templates import get_template

log = get_logger("analyze")

ANALYSIS_JSON = "analysis.json"
ANALYSIS_FORMAT = 2  # 2: title, tags, template sections


@dataclass
class AnalysisEvents:
    """Optional callbacks so the CLI/UI can show progress and stream tokens."""

    on_windows: Callable[[int], None] | None = None  # total windows
    on_window_done: Callable[[WindowAnalysis, bool], None] | None = None  # (result, cached)
    on_window_token: TokenFn | None = None
    on_stage: Callable[[str], None] | None = None  # "supersede" | "summary" | "title"
    on_summary_token: TokenFn | None = None


def _llm_fingerprint(settings: Settings, lang: str) -> dict:
    s = settings.llm
    return {
        "prompt": PROMPT_VERSION,
        "model": s.model,
        "num_ctx": s.num_ctx,
        "num_predict": s.num_predict,
        "temperature": s.temperature,
        "seed": s.seed,
        "lang": lang,
        "min_score": settings.analysis.evidence_min_score,
    }


def window_cache_key(window: Window, settings: Settings, lang: str) -> str:
    return cache_key("window", _llm_fingerprint(settings, lang), window.text)


def analyze_transcript(
    transcript: Transcript,
    settings: Settings,
    client: LLMClient,
    out_dir: Path,
    *,
    events: AnalysisEvents | None = None,
    timings: Timings | None = None,
    force: bool = False,
) -> tuple[MeetingAnalysis, bool]:
    """Analyze a transcript. Returns (analysis, fully_from_cache)."""
    ev = events or AnalysisEvents()
    timings = timings or Timings()
    lang = settings.ui_language
    a = settings.analysis
    template = get_template(a.template)
    windows = make_windows(
        transcript,
        a.window_minutes,
        a.overlap_seconds,
        max_chars=max_window_chars(settings.llm.num_ctx, settings.llm.num_predict),
    )
    keys = [window_cache_key(w, settings, lang) for w in windows]
    final_key = cache_key(
        "analysis", ANALYSIS_FORMAT, template.key, keys, _llm_fingerprint(settings, lang)
    )
    final_path = out_dir / ANALYSIS_JSON
    if not force and (cached := load_model(final_path, MeetingAnalysis, final_key)):
        log.info("analysis cache hit: %s", final_path)
        return cached, True

    if ev.on_windows:
        ev.on_windows(len(windows))
    results: list[WindowAnalysis] = []
    win_dir = out_dir / "windows"
    with timings.stage("analyze_windows", windows=len(windows)):
        for w, key in zip(windows, keys, strict=True):
            path = win_dir / f"{w.index:03d}.json"
            wa = None if force else load_model(path, WindowAnalysis, key)
            cached = wa is not None
            if wa is None:
                wa = analyze_window(
                    w,
                    client,
                    min_score=a.evidence_min_score,
                    lang=lang,
                    on_token=ev.on_window_token,
                )
                wa.cache_key = key
                if wa.error is None:  # never cache failures
                    save_model(path, wa)
            results.append(wa)
            if ev.on_window_done:
                ev.on_window_done(wa, cached)

    with timings.stage("reduce"):
        decisions = dedupe_decisions([d for r in results for d in r.decisions])
        actions = dedupe_actions([x for r in results for x in r.action_items])
        actions, copies = drop_decision_copies(decisions, actions)
        if ev.on_stage:
            ev.on_stage("supersede")
        decisions = resolve_superseded(decisions, client, lang)
    with timings.stage("summary"):
        if ev.on_stage:
            ev.on_stage("summary")
        summary = write_summary(results, decisions, actions, client, lang, ev.on_summary_token)

    with timings.stage("title"):
        if ev.on_stage:
            ev.on_stage("title")
        notes = [b for r in results for b in r.summary]
        points = notes + [d.text for d in decisions if d.superseded_by is None]
        sections = assign_sections(points, template.sections.get(lang, {}), client, lang)
        title, tags = write_title(
            summary, notes, " ".join(x.text for x in transcript.segments), client, lang
        )

    analysis = MeetingAnalysis(
        title=title,
        tags=tags,
        template=template.key,
        sections=sections,
        summary=summary,
        window_summaries=[r.summary for r in results],
        decisions=decisions,
        action_items=actions,
        rejected_count=sum(len(r.rejected) for r in results) + len(copies),
        rejected=[x for r in results for x in r.rejected]
        + [
            RejectedItem(
                kind="action_item", reason="same sentence as a decision", data=a.model_dump()
            )
            for a in copies
        ],
        windows=len(windows),
        llm_calls=len(client.calls),
        model=settings.llm.model,
        language=lang,
        duration=transcript.duration or None,
        cache_key=final_key,
    )
    if not any(r.error for r in results):
        save_model(final_path, analysis)
    return analysis, False
