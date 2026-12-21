"""State, navigation and analysis helpers shared by the UI pages."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

import streamlit as st

from meeting_agent.config import Settings
from meeting_agent.export import duration_text, format_date, write_exports
from meeting_agent.i18n import t
from meeting_agent.logging_utils import Timings, get_logger
from meeting_agent.schemas import MeetingAnalysis, Transcript, WindowAnalysis, format_ts
from meeting_agent.store import Store
from meeting_agent.templates import GENERAL, TEMPLATES, apply_template
from meeting_agent.ui import components as ui
from meeting_agent.ui.sessions import SessionEntry

log = get_logger("ui")

PAGES = {
    "home": ":material/home:",
    "record": ":material/mic:",
    "upload": ":material/upload_file:",
    "meetings": ":material/folder_open:",
    "tasks": ":material/task_alt:",
}
LANGS = {"tr": "Türkçe", "en": "English"}


@dataclass
class LiveState:
    recorder: object
    worker: object | None
    backend: object
    session_dir: Path
    settings: Settings
    counts: dict[str, int] = field(default_factory=lambda: {"mic": 0, "system": 0})
    segments: list = field(default_factory=list)


def html(content: str) -> None:
    st.markdown(content, unsafe_allow_html=True)


def is_live() -> bool:
    return st.session_state.get("live") is not None


# --- navigation -------------------------------------------------------------------------


def current_page() -> str:
    ss = st.session_state
    if "page" not in ss:  # a reloaded or bookmarked tab opens on the same page
        wanted = st.query_params.get("page", "home")
        ss.page = wanted if wanted in PAGES else "home"
    return ss.page


def go(page: str, session: str | None = None) -> None:
    """Switch page (also used as a button callback); ``session`` opens that meeting."""
    st.session_state.page = page
    st.session_state.open_session = session
    st.query_params["page"] = page


def flash(kind: str, text: str) -> None:
    """Show a message on the next run (survives st.rerun and page changes)."""
    st.session_state.setdefault("flash", []).append((kind, text))


def show_flash() -> None:
    for kind, text in st.session_state.pop("flash", []):
        if kind == "success":
            st.toast(text, icon=":material/check_circle:")  # goes away by itself
        else:
            getattr(st, kind)(text)


# --- templates --------------------------------------------------------------------------


def template_picker(key: str, default: str = GENERAL) -> str:
    return st.pills(
        t("ui.template"),
        list(TEMPLATES),
        default=default,
        required=True,
        format_func=lambda k: f":material/{TEMPLATES[k].icon}: {t('tpl.' + k)}",
        help=t("ui.template_help"),
        key=f"{key}-{st.session_state.opt_lang}",
    )


def meeting_options(key: str) -> tuple[str, str]:
    """Template and vocabulary inputs shared by the record and upload pages."""
    template = template_picker(f"tpl-{key}")
    terms = st.text_input(
        t("ui.terms"), key=f"terms-{key}", placeholder=t("ui.terms_ph"), help=t("ui.terms_help")
    )
    return template, terms.strip()


def settings_for(settings: Settings, store: Store, session: str) -> Settings:
    """Settings with the template and terms chosen for this meeting."""
    info = store.meeting(session)
    return apply_template(settings, info.template, info.terms)


# --- analysis with live progress + streamed summary ---------------------------------------


def run_analysis(
    settings: Settings, transcript: Transcript, out_dir: Path, force: bool = False
) -> MeetingAnalysis | None:
    """Analyze and export; on failure queues a message and returns None."""
    from meeting_agent.analyze import AnalysisEvents, analyze_transcript
    from meeting_agent.analyze.llm import LLMError, OllamaClient

    client = OllamaClient(settings.llm)
    if not client.ping():
        flash("error", t("analyze.ollama_down", url=settings.llm.base_url))
        return None
    bar = st.progress(0.0, text=t("analyze.windows"))
    stage = st.empty()
    box = st.empty()
    state = {"total": 0, "done": 0, "summary": ""}

    def on_windows(n: int) -> None:
        state["total"] = n

    def on_window_done(wa: WindowAnalysis, cached: bool) -> None:
        state["done"] += 1
        n = max(1, state["total"])
        bar.progress(
            state["done"] / n,
            text=f"{t('analyze.windows')}: {state['done']}/{n} "
            f"({format_ts(wa.start)}-{format_ts(wa.end)})",
        )

    def on_token(piece: str) -> None:
        state["summary"] += piece
        box.markdown(ui.summary_box(state["summary"] + " ▌"), unsafe_allow_html=True)

    timings = Timings()
    try:
        analysis, _ = analyze_transcript(
            transcript,
            settings,
            client,
            out_dir,
            events=AnalysisEvents(
                on_windows=on_windows,
                on_window_done=on_window_done,
                on_stage=lambda name: stage.caption(t(f"analyze.{name}")),
                on_summary_token=on_token,
            ),
            timings=timings,
            force=force,
        )
    except LLMError as exc:
        log.error("analysis failed: %s", exc)
        flash("error", t("ui.llm_failed", error=str(exc)))
        return None
    finally:
        bar.empty()
        stage.empty()
        box.empty()
    write_exports(analysis, out_dir)
    st.session_state.setdefault("timings", {})[str(out_dir)] = timings.as_dict()
    return analysis


# --- small shared pieces ------------------------------------------------------------------


def left_text(due: date | None, today: date) -> str:
    """ "3 gün", "yarın", "2 gün geçti"."""
    if due is None:
        return ""
    n = (due - today).days
    if n < 0:
        return t("ui.left_late", n=-n)
    return {0: t("ui.left_today"), 1: t("ui.left_tomorrow")}.get(n) or t("ui.left_days", n=n)


def when_text(entry: SessionEntry, lang: str) -> str:
    text = format_date(entry.when, lang)
    # a day chosen by the user carries no time
    return text if entry.has_time else text.rsplit(",", 1)[0]


def meeting_rows(entries: list[SessionEntry], open_tasks: dict[str, int], ctx: str) -> None:
    lang = st.session_state.opt_lang
    for e in entries:
        sub = [when_text(e, lang)]
        if dur := duration_text(e.duration, lang):
            sub.append(dur)
        if n := open_tasks.get(e.name):
            sub.append(t("ui.n_tasks", n=n))
        state = ""
        if not e.has_transcript:
            state = t("ui.state_audio")
        elif not e.has_analysis:
            state = t("ui.state_new")
        with st.container(border=True, key=f"mrow-{ctx}-{e.name}"):
            info, button = st.columns([5, 1], vertical_alignment="center")
            with info:
                html(ui.meeting_row(e.title(lang), " · ".join(sub), e.info.tags, state))
            # Not a callback: inside a fragment that would redraw only the list.
            if button.button(t("ui.open"), key=f"open-{ctx}-{e.name}", width="stretch"):
                go("meetings", e.name)
                st.rerun()
