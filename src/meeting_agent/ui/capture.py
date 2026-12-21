"""Record and upload pages."""

from __future__ import annotations

import time
from datetime import date
from pathlib import Path

import streamlit as st

from meeting_agent.config import Settings
from meeting_agent.i18n import t
from meeting_agent.schemas import format_ts
from meeting_agent.store import Store
from meeting_agent.templates import apply_template
from meeting_agent.ui import components as ui
from meeting_agent.ui.common import (
    LiveState,
    flash,
    go,
    html,
    is_live,
    log,
    meeting_options,
    run_analysis,
)

AUDIO_TYPES = ["wav", "mp3", "m4a", "flac", "ogg", "webm", "mp4"]


def _free_gpu(settings: Settings) -> None:
    """4 GB VRAM: the LLM leaves the GPU before Whisper is loaded."""
    from meeting_agent.analyze.llm import OllamaClient

    llm = OllamaClient(settings.llm)
    if llm.loaded_models():
        llm.unload()


def record_page(settings: Settings, store: Store) -> None:
    live: LiveState | None = st.session_state.get("live")
    if live is not None:
        live_panel(live)
        if st.button(t("ui.stop"), type="primary", icon=":material/stop_circle:"):
            stop_recording(live)
            go("meetings", live.session_dir.name)
            st.rerun()
        return

    left, right = st.columns([3, 2], gap="large")
    with left, st.container(border=True, key="panel-record"):
        template, terms = meeting_options("record")
        consent = st.checkbox(t("ui.consent"))
        if st.button(
            t("ui.start"),
            type="primary",
            disabled=not consent,
            icon=":material/radio_button_checked:",
        ):
            start_recording(apply_template(settings, template, terms))
            session = st.session_state.live.session_dir.name
            store.set_meeting(session, template=template, terms=terms or None)
            st.rerun()
    with right:
        html(ui.steps([t("ui.step1"), t("ui.step2"), t("ui.step3")]))
        html(ui.info_card(t("ui.record_intro")))


def start_recording(settings: Settings) -> None:
    from meeting_agent.audio.devices import AudioDeviceError, PyAudioBackend
    from meeting_agent.audio.recorder import Recorder
    from meeting_agent.transcribe.session import LiveTranscriber

    _free_gpu(settings)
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
    holder["s"] = LiveState(rec, worker, backend, rec.session_dir, settings)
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
    html(ui.recording_badge(t("ui.recording_badge"), format_ts(rec.elapsed())))
    html(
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
        )
    )
    st.caption(t("ui.live_preview"))
    segs = sorted(live.segments, key=lambda s: s.start)[-14:]
    html(ui.transcript_html(segs) or ui.empty("…", "lines"))


def stop_recording(live: LiveState) -> None:
    """Stop, finish the transcript, analyze; with the settings the recording began with."""
    from meeting_agent.transcribe.session import build_session_transcript

    settings = live.settings
    stopped_at = time.perf_counter()
    meta = live.recorder.stop()
    live.backend.close()
    st.session_state.live = None
    if meta.channels["system"].first_data_offset is None:
        flash("warning", t("record.silent_system"))
    with st.status(t("ui.finishing"), expanded=False) as status:
        transcript, _ = live.worker.finish(
            lambda seg: build_session_transcript(live.session_dir, settings, segmenter=seg)
        )
        ready = time.perf_counter() - stopped_at
        status.update(label=t("record.ready", seconds=ready), state="complete")
    if run_analysis(settings, transcript, live.session_dir):
        flash("success", t("ui.done"))
    timings = st.session_state.setdefault("timings", {})
    timings[str(live.session_dir)] = {
        "stop_to_transcript": ready,
        "stop_to_summary": time.perf_counter() - stopped_at,
        **timings.get(str(live.session_dir), {}),
    }


def upload_page(settings: Settings, store: Store) -> None:
    left, right = st.columns([3, 2], gap="large")
    with left:
        up = st.file_uploader(t("ui.upload"), type=AUDIO_TYPES, help=t("ui.file_hint"))
    with right, st.container(border=True, key="panel-upload"):
        template, terms = meeting_options("upload")
        day = st.date_input(
            t("ui.meeting_date"),
            value=date.today(),
            max_value=date.today(),
            format="DD.MM.YYYY",
            help=t("ui.date_help"),
        )
    if is_live():
        left.info(t("ui.live_busy"), icon=":material/mic:")
        return
    if up is None:
        return
    with left:
        if st.button(t("ui.process"), type="primary", icon=":material/auto_awesome:"):
            session = process_upload(up, apply_template(settings, template, terms))
            if session:
                store.set_meeting(session, template=template, terms=terms or None, meeting_date=day)
                go("meetings", session)
                st.rerun()


def process_upload(up, settings: Settings) -> str | None:
    """Transcribe and analyze an uploaded file; returns the session name."""
    from meeting_agent.pipeline import transcribe_file

    st.caption(t("ui.keep_open"))
    upload_dir = settings.data_dir / "uploads"
    upload_dir.mkdir(parents=True, exist_ok=True)
    path = upload_dir / Path(up.name).name
    path.write_bytes(up.getbuffer())
    bar = st.progress(0.0, text=t("transcribe.progress"))

    def on_progress(done: float, total: float) -> None:
        bar.progress(
            min(1.0, done / total) if total else 0.0,
            text=f"{t('transcribe.progress')}: {format_ts(done)} / {format_ts(total)}",
        )

    _free_gpu(settings)
    try:
        transcript, out_dir, _ = transcribe_file(path, settings, progress=on_progress)
    except (OSError, ValueError, RuntimeError) as exc:  # unreadable file, missing model...
        log.exception("upload failed")
        st.error(t("ui.file_failed", error=str(exc)))
        return None
    finally:
        bar.empty()
    if run_analysis(settings, transcript, out_dir):
        flash("success", t("ui.done"))
    return out_dir.name
