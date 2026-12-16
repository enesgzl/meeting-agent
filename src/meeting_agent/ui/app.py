"""Streamlit UI: record (live transcription), process a file, browse sessions, export.

Start with ``meeting-agent ui`` (binds to 127.0.0.1 and disables Streamlit usage stats).
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from pathlib import Path

import streamlit as st

from meeting_agent.config import Settings, load_settings
from meeting_agent.export import to_markdown, write_exports
from meeting_agent.i18n import set_language, t
from meeting_agent.logging_utils import Timings, setup_logging
from meeting_agent.schemas import MeetingAnalysis, Transcript, WindowAnalysis, format_ts
from meeting_agent.ui.sessions import list_sessions, load_analysis, load_transcript

WHISPER_SIZES = ["tiny", "base", "small", "medium", "large-v3-turbo"]
AUDIO_TYPES = ["wav", "mp3", "m4a", "flac", "ogg", "webm", "mp4"]


@dataclass
class LiveState:
    recorder: object
    worker: object | None
    backend: object
    session_dir: Path
    counts: dict[str, int] = field(default_factory=lambda: {"mic": 0, "system": 0})
    lines: list[str] = field(default_factory=list)


# --- settings -----------------------------------------------------------------------


def current_settings() -> Settings:
    if "base_settings" not in st.session_state:
        st.session_state.base_settings = load_settings()
        s = st.session_state.base_settings
        setup_logging(s.log_level, s.data_dir / "logs" / "meeting_agent.jsonl")
    base: Settings = st.session_state.base_settings
    s = base.model_copy(deep=True)
    ov = st.session_state.get("overrides", {})
    if "ui_language" in ov:
        s.ui_language = ov["ui_language"]
    if "whisper_model" in ov:
        s.whisper.model_size = ov["whisper_model"]
    if "llm_model" in ov:
        s.llm.model = ov["llm_model"]
    set_language(s.ui_language)
    return s


def sidebar(settings: Settings) -> None:
    from meeting_agent.analyze.llm import OllamaClient

    ov = st.session_state.setdefault("overrides", {})
    busy = st.session_state.get("live") is not None
    with st.sidebar:
        st.header(t("ui.settings"))
        lang = st.radio(
            t("ui.language"),
            ["tr", "en"],
            index=["tr", "en"].index(settings.ui_language),
            horizontal=True,
            disabled=busy,
        )
        sizes = (
            WHISPER_SIZES
            if settings.whisper.model_size in WHISPER_SIZES
            else [settings.whisper.model_size, *WHISPER_SIZES]
        )
        wm = st.selectbox(
            t("ui.whisper_model"),
            sizes,
            index=sizes.index(settings.whisper.model_size),
            disabled=busy,
        )
        models = _ollama_models(OllamaClient(settings.llm))
        if settings.llm.model not in models:
            models = [settings.llm.model, *models]
        lm = st.selectbox(
            t("ui.llm_model"), models, index=models.index(settings.llm.model), disabled=busy
        )
        if (lang, wm, lm) != (
            settings.ui_language,
            settings.whisper.model_size,
            settings.llm.model,
        ):
            ov.update(ui_language=lang, whisper_model=wm, llm_model=lm)
            st.rerun()
        st.divider()
        st.caption(t("ui.privacy", path=str(settings.data_dir)))


def _ollama_models(client) -> list[str]:
    try:
        import httpx

        with httpx.Client(base_url=client.settings.base_url, timeout=2) as c:
            return sorted(m["name"] for m in c.get("/api/tags").json().get("models", []))
    except Exception:
        return []


# --- analysis with live progress + streamed summary -----------------------------------


def run_analysis(settings: Settings, transcript: Transcript, out_dir: Path) -> MeetingAnalysis:
    from meeting_agent.analyze import AnalysisEvents, analyze_transcript
    from meeting_agent.analyze.llm import OllamaClient

    client = OllamaClient(settings.llm)
    if not client.ping():
        st.error(t("analyze.ollama_down", url=settings.llm.base_url))
        st.stop()
    bar = st.progress(0.0, text=t("analyze.windows"))
    stage = st.empty()
    st.subheader(t("md.summary"))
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
        box.markdown(state["summary"] + "▌")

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
    )
    write_exports(analysis, out_dir)
    bar.empty()
    stage.empty()
    box.empty()
    st.session_state.last_timings = timings.as_dict()
    return analysis


def show_results(session_dir: Path) -> None:
    analysis = load_analysis(session_dir)
    transcript = load_transcript(session_dir)
    if analysis is not None:
        st.markdown(to_markdown(analysis, title=session_dir.name))
        c1, c2 = st.columns(2)
        md = session_dir / "summary.md"
        js = session_dir / "summary.json"
        if md.is_file():
            c1.download_button(
                t("ui.download_md"),
                md.read_bytes(),
                f"{session_dir.name}.md",
                "text/markdown",
                key=f"md-{session_dir.name}",
            )
        if js.is_file():
            c2.download_button(
                t("ui.download_json"),
                js.read_bytes(),
                f"{session_dir.name}.json",
                "application/json",
                key=f"js-{session_dir.name}",
            )
    if transcript is not None:
        with st.expander(t("ui.transcript"), expanded=analysis is None):
            st.text(transcript.render() or "-")
            st.download_button(
                t("ui.download_txt"),
                transcript.render().encode("utf-8"),
                f"{session_dir.name}.txt",
                "text/plain",
                key=f"tx-{session_dir.name}",
            )
    timings = st.session_state.get("last_timings")
    if timings:
        with st.expander(t("timings.title")):
            st.table({"stage": list(timings), "seconds": [f"{v:.2f}" for v in timings.values()]})


# --- tabs ---------------------------------------------------------------------------


def record_tab(settings: Settings) -> None:
    live: LiveState | None = st.session_state.get("live")
    if live is None:
        st.info(t("ui.record_intro"))
        consent = st.checkbox(t("ui.consent"))
        if st.button(t("ui.start"), type="primary", disabled=not consent):
            start_recording(settings)
            st.rerun()
        last = st.session_state.get("last_session")
        if last:
            st.divider()
            show_results(Path(last))
        return

    st.error("🔴 " + t("recording.started"))
    live_panel(live)
    if st.button(t("ui.stop"), type="primary"):
        stop_recording(settings, live)
        st.rerun()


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
        holder["s"].lines.extend(s.render() for s in tr.segments)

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
    c1, c2, c3, c4 = st.columns(4)
    c1.metric(t("ui.elapsed"), format_ts(rec.elapsed()))
    c2.metric(t("ui.segments"), f"{live.counts['mic']} / {live.counts['system']}")
    c3.metric(t("ui.transcribed"), worker.done if worker else "-")
    c4.metric(t("ui.queued"), worker.pending if worker else "-")
    st.caption(t("ui.live_preview"))
    st.code("\n".join(live.lines[-12:]) or "…", language=None)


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
    st.session_state.last_timings = {
        "stop_to_transcript": ready,
        "stop_to_summary": time.perf_counter() - stopped_at,
        **st.session_state.get("last_timings", {}),
    }
    st.session_state.last_session = str(live.session_dir)


def file_tab(settings: Settings) -> None:
    from meeting_agent.pipeline import transcribe_file

    up = st.file_uploader(t("ui.upload"), type=AUDIO_TYPES)
    if up is None:
        return
    if not st.button(t("ui.process"), type="primary"):
        return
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
    st.session_state.last_file_session = str(out_dir)
    show_results(out_dir)


def sessions_tab(settings: Settings) -> None:
    entries = list_sessions(settings)
    if not entries:
        st.info(t("ui.no_sessions"))
        return
    labels = {e.label: e for e in entries}
    choice = st.selectbox(t("ui.pick_session"), list(labels))
    entry = labels[choice]
    if entry.has_transcript and st.button(t("ui.reanalyze")):
        tr = load_transcript(entry.path)
        if tr is not None:
            run_analysis(settings, tr, entry.path)
    elif entry.recorded and not entry.has_transcript and st.button(t("ui.transcribe_session")):
        from meeting_agent.transcribe.session import build_session_transcript

        with st.spinner(t("transcribe.progress")):
            build_session_transcript(entry.path, settings)
        st.rerun()
    show_results(entry.path)


def main() -> None:
    st.set_page_config(page_title="Meeting Agent", page_icon="🎙️", layout="wide")
    settings = current_settings()
    sidebar(settings)
    st.title(t("ui.title"))
    tabs = st.tabs([t("ui.tab_record"), t("ui.tab_file"), t("ui.tab_sessions")])
    with tabs[0]:
        record_tab(settings)
    with tabs[1]:
        file_tab(settings)
    with tabs[2]:
        sessions_tab(settings)


main()
