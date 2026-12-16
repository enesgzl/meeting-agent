"""Streamlit UI: record (live transcription), process a file, browse meetings, export.

Start with ``meeting-agent ui`` (binds to 127.0.0.1 and disables Streamlit usage stats).
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from pathlib import Path

import streamlit as st

from meeting_agent.config import Settings, load_settings
from meeting_agent.export import (
    duration_text,
    format_date,
    session_started,
    session_title,
    short_ts,
    write_exports,
)
from meeting_agent.i18n import set_language, t
from meeting_agent.logging_utils import Timings, setup_logging
from meeting_agent.schemas import MeetingAnalysis, Transcript, WindowAnalysis, format_ts
from meeting_agent.ui import components as ui
from meeting_agent.ui.sessions import list_sessions, load_analysis, load_transcript

WHISPER_SIZES = ["tiny", "base", "small", "medium", "large-v3-turbo"]
AUDIO_TYPES = ["wav", "mp3", "m4a", "flac", "ogg", "webm", "mp4"]
LANGS = {"tr": "Türkçe", "en": "English"}


@dataclass
class LiveState:
    recorder: object
    worker: object | None
    backend: object
    session_dir: Path
    counts: dict[str, int] = field(default_factory=lambda: {"mic": 0, "system": 0})
    segments: list = field(default_factory=list)


# --- settings -----------------------------------------------------------------------
# The sidebar widgets own their values through fixed session-state keys. Settings are
# rebuilt from those keys at the top of every run, so a change applies on the run the
# widget triggers: no st.rerun() and no widget whose identity depends on the language.


def current_settings() -> Settings:
    ss = st.session_state
    if "base_settings" not in ss:
        base = load_settings()
        ss.base_settings = base
        setup_logging(base.log_level, base.data_dir / "logs" / "meeting_agent.jsonl")
        ss.opt_lang = base.ui_language
        ss.opt_whisper = base.whisper.model_size
        ss.opt_llm = base.llm.model
    s: Settings = ss.base_settings.model_copy(deep=True)
    s.ui_language = ss.opt_lang
    s.whisper.model_size = ss.opt_whisper
    s.llm.model = ss.opt_llm
    set_language(s.ui_language)
    return s


@st.cache_data(ttl=15, show_spinner=False)
def ollama_models(base_url: str) -> list[str] | None:
    """Installed models, or None when Ollama is not reachable (localhost only)."""
    import httpx

    try:
        with httpx.Client(base_url=base_url, timeout=2) as c:
            return sorted(m["name"] for m in c.get("/api/tags").json().get("models", []))
    except Exception:
        return None


def sidebar(settings: Settings) -> None:
    busy = st.session_state.get("live") is not None
    models = ollama_models(settings.llm.base_url)
    with st.sidebar:
        status = (
            ui.status_row(t("ui.ollama_ok"), True, t("ui.n_models", n=len(models)))
            if models is not None
            else ui.status_row(t("ui.ollama_off"), False, t("ui.ollama_hint"))
        )
        st.markdown(
            ui.sidebar_brand(t("ui.title"), t("ui.brand_sub"))
            + ui.side_label(t("ui.status"))
            + status
            + ui.side_label(t("ui.settings")),
            unsafe_allow_html=True,
        )
        st.radio(
            "Dil · Language",
            list(LANGS),
            format_func=LANGS.__getitem__,
            horizontal=True,
            key="opt_lang",
            disabled=busy,
        )
        sizes = list(dict.fromkeys([*WHISPER_SIZES, st.session_state.opt_whisper]))
        st.selectbox(t("ui.whisper_model"), sizes, key="opt_whisper", disabled=busy)
        llms = list(dict.fromkeys([*(models or []), st.session_state.opt_llm]))
        st.selectbox(t("ui.llm_model"), llms, key="opt_llm", disabled=busy)
        st.markdown(
            ui.privacy_note(t("ui.privacy", path=str(settings.data_dir))),
            unsafe_allow_html=True,
        )


# --- analysis with live progress + streamed summary -----------------------------------


def run_analysis(
    settings: Settings, transcript: Transcript, out_dir: Path, force: bool = False
) -> MeetingAnalysis | None:
    from meeting_agent.analyze import AnalysisEvents, analyze_transcript
    from meeting_agent.analyze.llm import OllamaClient

    client = OllamaClient(settings.llm)
    if not client.ping():
        st.error(t("analyze.ollama_down", url=settings.llm.base_url))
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

    def on_stage(name: str) -> None:
        stage.caption(t(f"analyze.{name}"))

    def on_token(piece: str) -> None:
        state["summary"] += piece
        box.markdown(ui.summary_box(state["summary"] + " ▌"), unsafe_allow_html=True)

    timings = Timings()
    analysis, _ = analyze_transcript(
        transcript,
        settings,
        client,
        out_dir,
        events=AnalysisEvents(
            on_windows=on_windows,
            on_window_done=on_window_done,
            on_stage=on_stage,
            on_summary_token=on_token,
        ),
        timings=timings,
        force=force,
    )
    write_exports(analysis, out_dir)
    bar.empty()
    stage.empty()
    box.empty()
    st.session_state.setdefault("timings", {})[str(out_dir)] = timings.as_dict()
    return analysis


# --- meeting view ---------------------------------------------------------------------


def show_meeting(session_dir: Path, ctx: str, settings: Settings) -> None:
    """Results of one meeting. ``ctx`` keeps widget keys unique when the same meeting is
    shown in more than one tab of the same run."""
    lang = settings.ui_language
    analysis = load_analysis(session_dir)
    transcript = load_transcript(session_dir)
    key = f"{ctx}-{session_dir.name}"
    duration = (analysis.duration if analysis else None) or (
        transcript.duration if transcript else None
    )

    head, actions = st.columns([5, 2], vertical_alignment="bottom")
    sub = [format_date(session_started(session_dir), lang)]
    if dur := duration_text(duration, lang):
        sub.append(dur)
    head.markdown(
        ui.meeting_header(session_title(session_dir, lang), " · ".join(sub)),
        unsafe_allow_html=True,
    )
    with actions.popover(t("ui.export"), icon=":material/download:", use_container_width=True):
        for fname, label, mime, suffix in (
            ("summary.md", t("ui.download_md"), "text/markdown", "md"),
            ("summary.json", t("ui.download_json"), "application/json", "json"),
            ("transcript.txt", t("ui.download_txt"), "text/plain", "txt"),
        ):
            path = session_dir / fname
            if path.is_file():
                st.download_button(
                    label,
                    path.read_bytes(),
                    f"{session_dir.name}.{suffix}",
                    mime,
                    key=f"dl-{suffix}-{key}",
                    use_container_width=True,
                )

    n_lines = len(transcript.segments) if transcript else 0
    st.markdown(
        ui.stats(
            [
                (
                    t("ui.metric_duration"),
                    duration_text(duration, lang) or "—",
                    "clock",
                    "violet",
                ),
                (
                    t("ui.metric_decisions"),
                    str(len(analysis.decisions)) if analysis else "—",
                    "check-circle",
                    "emerald",
                ),
                (
                    t("ui.metric_actions"),
                    str(len(analysis.action_items)) if analysis else "—",
                    "list",
                    "amber",
                ),
                (t("ui.metric_lines"), str(n_lines) if transcript else "—", "lines", "sky"),
            ]
        ),
        unsafe_allow_html=True,
    )

    n_act = len(analysis.action_items) if analysis else 0
    n_dec = len(analysis.decisions) if analysis else 0
    tabs = st.tabs(
        [
            t("ui.tab_overview"),
            f"{t('md.actions')} ({n_act})",
            f"{t('md.decisions')} ({n_dec})",
            t("ui.transcript"),
            t("ui.tab_details"),
        ]
    )
    with tabs[0]:
        if analysis is None:
            st.markdown(ui.empty(t("ui.not_analyzed")), unsafe_allow_html=True)
            clicked = transcript is not None and st.button(
                t("ui.analyze"), type="primary", key=f"an-{key}"
            )
            if clicked and run_analysis(settings, transcript, session_dir):
                st.rerun()
        else:
            st.markdown(ui.summary_box(analysis.summary, t("md.summary")), unsafe_allow_html=True)
            left, right = st.columns(2, gap="large")
            with left:
                rows = [
                    (short_ts(d.timestamp), d.text)
                    for d in analysis.decisions
                    if d.superseded_by is None
                ]
                st.markdown(
                    ui.section_title(t("md.decisions"), "check-circle", len(rows))
                    + (ui.compact_list(rows) if rows else ui.empty(t("md.none"))),
                    unsafe_allow_html=True,
                )
            with right:
                rows = [
                    (short_ts(a.timestamp), a.task, a.owner or "") for a in analysis.action_items
                ]
                st.markdown(
                    ui.section_title(t("md.actions"), "list", len(rows))
                    + (ui.compact_list(rows) if rows else ui.empty(t("md.none"))),
                    unsafe_allow_html=True,
                )
    with tabs[1]:
        if analysis and analysis.action_items:
            html = "".join(
                ui.action_card(i, a, lang) for i, a in enumerate(analysis.action_items, 1)
            )
            st.markdown(html, unsafe_allow_html=True)
        else:
            st.markdown(ui.empty(t("md.none")), unsafe_allow_html=True)
    with tabs[2]:
        if analysis and analysis.decisions:
            html = "".join(
                ui.decision_card(i, d, lang) for i, d in enumerate(analysis.decisions, 1)
            )
            st.markdown(html, unsafe_allow_html=True)
        else:
            st.markdown(ui.empty(t("md.none")), unsafe_allow_html=True)
    with tabs[3]:
        if transcript is None:
            st.markdown(ui.empty(t("md.none")), unsafe_allow_html=True)
        else:
            query = st.text_input(
                t("ui.search"),
                key=f"q-{key}",
                placeholder="🔍 " + t("ui.search"),
                label_visibility="collapsed",
            )
            html = ui.transcript_html(transcript.segments, query)
            st.markdown(html or ui.empty(t("ui.no_match")), unsafe_allow_html=True)
    with tabs[4]:
        details_tab(session_dir, analysis, transcript, key, settings)


def details_tab(
    session_dir: Path,
    analysis: MeetingAnalysis | None,
    transcript: Transcript | None,
    key: str,
    settings: Settings,
) -> None:
    if analysis is not None:
        st.markdown(
            ui.stats(
                [
                    (t("ui.detail_model"), analysis.model or "—", "cpu", "violet"),
                    (t("ui.detail_windows"), str(analysis.windows), "layers", "sky"),
                    (t("ui.detail_calls"), str(analysis.llm_calls), "zap", "amber"),
                    (
                        t("ui.detail_language"),
                        LANGS.get(analysis.language, analysis.language),
                        "globe",
                        "emerald",
                    ),
                ]
            ),
            unsafe_allow_html=True,
        )
        if analysis.rejected:
            st.markdown(f"**{t('ui.rejected_title')}** ({analysis.rejected_count})")
            st.caption(t("ui.rejected_help"))
            st.dataframe(
                ui.rejected_rows(analysis.rejected, settings.ui_language),
                hide_index=True,
                use_container_width=True,
            )
    timings = st.session_state.get("timings", {}).get(str(session_dir))
    if timings:
        st.markdown(f"**{t('timings.title')}**")
        st.dataframe(
            [{"stage": k, "s": round(v, 2)} for k, v in timings.items()],
            hide_index=True,
        )
    st.caption(f"📁 {session_dir}")
    clicked = transcript is not None and st.button(
        t("ui.reanalyze"), icon=":material/refresh:", key=f"re-{key}"
    )
    if clicked and run_analysis(settings, transcript, session_dir, force=True):
        st.rerun()


# --- tabs ---------------------------------------------------------------------------


def record_tab(settings: Settings) -> None:
    live: LiveState | None = st.session_state.get("live")
    if live is not None:
        live_panel(live)
        if st.button(t("ui.stop"), type="primary", icon=":material/stop_circle:"):
            stop_recording(settings, live)
            st.rerun()
        return

    left, right = st.columns([3, 2], gap="large")
    with left:
        st.markdown(ui.steps([t("ui.step1"), t("ui.step2"), t("ui.step3")]), unsafe_allow_html=True)
        consent = st.checkbox(t("ui.consent"))
        if st.button(
            t("ui.start"),
            type="primary",
            disabled=not consent,
            icon=":material/radio_button_checked:",
        ):
            start_recording(settings)
            st.rerun()
    with right:
        st.markdown(ui.info_card(t("ui.record_intro")), unsafe_allow_html=True)
    last = st.session_state.get("last_session")
    if last and Path(last).is_dir():
        st.divider()
        show_meeting(Path(last), "rec", settings)


def start_recording(settings: Settings) -> None:
    from meeting_agent.analyze.llm import OllamaClient
    from meeting_agent.audio.devices import AudioDeviceError, PyAudioBackend
    from meeting_agent.audio.recorder import Recorder
    from meeting_agent.transcribe.session import LiveTranscriber

    llm = OllamaClient(settings.llm)
    if llm.loaded_models():  # 4 GB VRAM: Whisper will sit on the GPU while recording
        llm.unload()
    try:
        backend = PyAudioBackend()
    except AudioDeviceError as exc:
        st.error(t("record.no_device", error=str(exc)))
        st.stop()
    holder: dict[str, LiveState] = {}

    def on_audio(ch: str, info) -> None:
        state = holder["s"]
        state.counts[ch] += 1
        if state.worker is not None:
            state.worker.submit(ch, info)

    def on_text(ch, seg, tr, cached) -> None:
        holder["s"].segments.extend(tr.segments)

    rec = Recorder(settings, backend, on_segment=on_audio)
    worker = LiveTranscriber(settings, rec.session_dir, on_segment=on_text)
    holder["s"] = LiveState(rec, worker, backend, rec.session_dir)
    try:
        meta = rec.start()
    except AudioDeviceError as exc:
        backend.close()
        st.error(t("record.no_device", error=str(exc)))
        st.stop()
    worker.start(meta.channels)
    st.session_state.live = holder["s"]


@st.fragment(run_every=1.0)
def live_panel(live: LiveState) -> None:
    rec, worker = live.recorder, live.worker
    st.markdown(
        ui.recording_badge(t("ui.recording_badge"), format_ts(rec.elapsed())),
        unsafe_allow_html=True,
    )
    st.markdown(
        ui.stats(
            [
                (t("ui.elapsed"), format_ts(rec.elapsed()), "clock", "rose"),
                (
                    t("ui.segments"),
                    f"{live.counts['mic']} / {live.counts['system']}",
                    "headphones",
                    "violet",
                ),
                (t("ui.transcribed"), str(worker.done) if worker else "—", "lines", "emerald"),
                (t("ui.queued"), str(worker.pending) if worker else "—", "layers", "amber"),
            ]
        ),
        unsafe_allow_html=True,
    )
    st.caption(t("ui.live_preview"))
    segs = sorted(live.segments, key=lambda s: s.start)[-14:]
    st.markdown(
        ui.transcript_html(segs) or ui.empty("…"),
        unsafe_allow_html=True,
    )


def stop_recording(settings: Settings, live: LiveState) -> None:
    from meeting_agent.transcribe.session import build_session_transcript

    stopped_at = time.perf_counter()
    meta = live.recorder.stop()
    live.backend.close()
    st.session_state.live = None
    if meta.channels["system"].first_data_offset is None:
        st.warning(t("record.silent_system"))
    with st.status(t("ui.finishing"), expanded=False) as status:
        transcript, _ = live.worker.finish(
            lambda seg: build_session_transcript(live.session_dir, settings, segmenter=seg)
        )
        ready = time.perf_counter() - stopped_at
        status.update(label=t("record.ready", seconds=ready), state="complete")
    run_analysis(settings, transcript, live.session_dir)
    timings = st.session_state.setdefault("timings", {})
    timings[str(live.session_dir)] = {
        "stop_to_transcript": ready,
        "stop_to_summary": time.perf_counter() - stopped_at,
        **timings.get(str(live.session_dir), {}),
    }
    st.session_state.last_session = str(live.session_dir)


def file_tab(settings: Settings) -> None:
    from meeting_agent.pipeline import transcribe_file

    up = st.file_uploader(t("ui.upload"), type=AUDIO_TYPES, help=t("ui.file_hint"))
    if up is not None and st.button(
        t("ui.process"), type="primary", icon=":material/auto_awesome:"
    ):
        upload_dir = settings.data_dir / "uploads"
        upload_dir.mkdir(parents=True, exist_ok=True)
        path = upload_dir / Path(up.name).name
        path.write_bytes(up.getbuffer())
        bar = st.progress(0.0, text=t("transcribe.progress"))

        def on_progress(done: float, total: float) -> None:
            bar.progress(
                min(1.0, done / total) if total else 0.0,
                text=f"{t('transcribe.progress')}: {done:.0f}/{total:.0f} s",
            )

        transcript, out_dir, _ = transcribe_file(path, settings, progress=on_progress)
        bar.empty()
        run_analysis(settings, transcript, out_dir)
        st.session_state.file_session = str(out_dir)
    last = st.session_state.get("file_session")
    if last and Path(last).is_dir():
        st.divider()
        show_meeting(Path(last), "file", settings)


def sessions_tab(settings: Settings) -> None:
    entries = list_sessions(settings)
    if not entries:
        st.markdown(ui.empty(t("ui.no_sessions")), unsafe_allow_html=True)
        return
    lang = settings.ui_language
    by_name = {e.name: e for e in entries}
    names = list(by_name)
    picked = st.session_state.get("picked_session")
    # The option labels are language-dependent and the browser keeps a widget's rendered
    # labels, so the widget key carries the language; the choice itself lives in
    # ``picked_session`` and survives a language switch.
    choice = st.selectbox(
        t("ui.pick_session"),
        names,
        index=names.index(picked) if picked in names else 0,
        format_func=lambda name: by_name[name].label(lang),
        key=f"pick_session-{lang}",
    )
    st.session_state.picked_session = choice
    entry = by_name[choice]
    if entry.recorded and not entry.has_transcript:
        if st.button(t("ui.transcribe_session"), type="primary"):
            from meeting_agent.transcribe.session import build_session_transcript

            with st.spinner(t("transcribe.progress")):
                build_session_transcript(entry.path, settings)
            st.rerun()
        return
    show_meeting(entry.path, "hist", settings)


def main() -> None:
    st.set_page_config(page_title="Meeting Agent", page_icon=":material/graphic_eq:", layout="wide")
    settings = current_settings()
    st.markdown(ui.CSS, unsafe_allow_html=True)
    sidebar(settings)
    ollama_up = ollama_models(settings.llm.base_url) is not None
    chips = [
        ui.pill(t("ui.offline"), "", "lock"),
        ui.pill(f"Whisper {settings.whisper.model_size}", "", "mic"),
        ui.pill(settings.llm.model, "", "cpu"),
        ui.status_pill("Ollama", ollama_up),
    ]
    st.markdown(ui.hero(t("ui.title"), t("ui.tagline"), chips), unsafe_allow_html=True)
    tabs = st.tabs(
        [
            f":material/mic: {t('ui.tab_record')}",
            f":material/upload_file: {t('ui.tab_file')}",
            f":material/folder_open: {t('ui.tab_sessions')}",
        ]
    )
    with tabs[0]:
        record_tab(settings)
    with tabs[1]:
        file_tab(settings)
    with tabs[2]:
        sessions_tab(settings)


main()
