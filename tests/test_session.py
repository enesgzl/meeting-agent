from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest

from conftest import write_wav
from meeting_agent.audio.recorder import save_meta
from meeting_agent.pipeline import TRANSCRIPT_JSON
from meeting_agent.schemas import AudioSegmentInfo, ChannelInfo, Segment, SessionMeta
from meeting_agent.transcribe.merge import drop_echo
from meeting_agent.transcribe.session import (
    LiveTranscriber,
    SegmentTranscriber,
    build_session_transcript,
)
from meeting_agent.transcribe.whisper import WhisperTranscriber


def make_session(root: Path, silent_system_first: bool = True) -> Path:
    """Two channels x two 10 s segments; system segment 0 is silence."""
    sess = root / "20261216-100000"
    channels = {}
    for name, speaker in (("mic", "Ben"), ("system", "Diğerleri")):
        segs = []
        for i in range(2):
            rel = f"{name}/{i:06d}.wav"
            silent = silent_system_first and name == "system" and i == 0
            path = write_wav(sess / rel, 10.0)
            if silent:
                path.write_bytes(path.read_bytes()[:44] + bytes(len(path.read_bytes()) - 44))
            segs.append(
                AudioSegmentInfo(
                    index=i, file=rel, start=i * 10.0, duration=10.0, peak=0.0 if silent else 0.2
                )
            )
        channels[name] = ChannelInfo(
            name=name,
            speaker=speaker,
            device="fake",
            native_rate=48000,
            native_channels=2,
            segments=segs,
        )
    save_meta(
        sess,
        SessionMeta(
            id=sess.name,
            created="2026-12-16T10:00:00",
            status="stopped",
            duration=20.0,
            channels=channels,
        ),
    )
    return sess


@pytest.fixture
def session_dir(tmp_path):
    return make_session(tmp_path)


def test_build_session_transcript(settings, session_dir, fake_factory):
    settings.audio.echo_filter = False

    def factory():
        return WhisperTranscriber(settings.whisper, model_factory=fake_factory)

    tr, fresh = build_session_transcript(session_dir, settings, factory=factory)
    assert fresh == 4
    # fake model returns 2 non-empty segments per call; silent system/0 never transcribed
    assert len(tr.segments) == 3 * 2
    assert len(fake_factory.created) == 1 and len(fake_factory.created[0].calls) == 3
    starts = [s.start for s in tr.segments]
    assert starts == sorted(starts)
    assert {(s.speaker, s.channel) for s in tr.segments} == {
        ("Ben", "mic"),
        ("Diğerleri", "system"),
    }
    assert any(s.start == 10.0 and s.channel == "mic" for s in tr.segments)  # offset applied
    assert fake_factory.created[0].unloaded  # Whisper released at the end
    assert (session_dir / TRANSCRIPT_JSON).exists()
    assert tr.duration == 20.0

    # second run: everything cached, no model is even created
    tr2, fresh2 = build_session_transcript(session_dir, settings, factory=factory)
    assert fresh2 == 0 and len(fake_factory.created) == 1
    assert tr2.segments == tr.segments


def test_live_worker_then_finish_only_does_the_rest(settings, session_dir, fake_factory):
    from meeting_agent.audio.recorder import load_meta

    meta = load_meta(session_dir)

    def factory():
        return WhisperTranscriber(settings.whisper, model_factory=fake_factory)

    done = []
    worker = LiveTranscriber(
        settings,
        session_dir,
        factory,
        on_segment=lambda ch, seg, tr, c: done.append((ch, seg.index)),
    )
    worker.start(meta.channels)
    worker.submit("mic", meta.channels["mic"].segments[0])
    worker.submit("system", meta.channels["system"].segments[0])

    threads: list[str] = []

    def final(segmenter):
        import threading

        threads.append(threading.current_thread().name)
        assert sorted(done) == [("mic", 0), ("system", 0)]  # queue drained first
        assert not fake_factory.created[0].unloaded  # still loaded for the rest
        return build_session_transcript(session_dir, settings, segmenter=segmenter)

    _tr, fresh = worker.finish(final)
    assert worker.errors == []
    assert threads == ["live-transcriber"]  # all Whisper work on one thread
    assert fresh == 2  # only mic/1 and system/1
    assert len(fake_factory.created) == 1  # same model reused
    assert fake_factory.created[0].unloaded


def test_live_worker_finish_propagates_errors_and_releases(settings, session_dir, fake_factory):
    from meeting_agent.audio.recorder import load_meta

    worker = LiveTranscriber(
        settings,
        session_dir,
        lambda: WhisperTranscriber(settings.whisper, model_factory=fake_factory),
    )
    worker.start(load_meta(session_dir).channels)

    def boom(_):
        raise RuntimeError("merge failed")

    with pytest.raises(RuntimeError, match="merge failed"):
        worker.finish(boom)
    assert fake_factory.created[0].unloaded


def test_segment_cache_invalidated_by_model_change(settings, session_dir, fake_factory):
    def factory():
        return WhisperTranscriber(settings.whisper, model_factory=fake_factory)

    build_session_transcript(session_dir, settings, factory=factory)
    settings.whisper.model_size = "medium"
    _, fresh = build_session_transcript(session_dir, settings, factory=factory)
    assert fresh == 4


def test_drop_echo():
    system = [Segment(start=10, end=14, text="Yayını salı gününe alalım, testler bitmedi.")]
    mic = [
        Segment(start=10.5, end=14.2, text="yayını salı gününe alalım testler bitmedi"),  # bleed
        Segment(start=15, end=17, text="Tamam, o zaman salı yapalım."),  # real reply
        Segment(start=40, end=44, text="Yayını salı gününe alalım, testler bitmedi."),  # later
        Segment(start=11, end=12, text="Evet."),  # too short to judge
    ]
    kept, dropped = drop_echo(mic, system)
    assert [s.start for s in dropped] == [10.5]
    assert [s.start for s in kept] == [15, 40, 11]


def test_drop_echo_spanning_two_system_segments():
    # measured case: mic segmentation straddles two system segments
    system = [
        Segment(start=17, end=20, text="Ayşe, hataların düzeltilmesini takip edebilir misin?"),
        Segment(start=21, end=24, text="Tamam Ayşe bu iki hatayı çarşamba gününe kadar kapatacak."),
    ]
    mic = [
        Segment(start=20, end=24, text="takip edebilir misin? Tamam. Ayşe bu iki hatayı çarşamba")
    ]
    kept, dropped = drop_echo(mic, system)
    assert kept == [] and len(dropped) == 1


def test_echo_filter_applied_in_session(settings, tmp_path, fake_factory):
    sess = make_session(tmp_path, silent_system_first=False)

    def factory():
        return WhisperTranscriber(settings.whisper, model_factory=fake_factory)

    # fake model gives identical text on both channels at identical times -> all mic = echo
    tr, _ = build_session_transcript(sess, settings, factory=factory)
    assert {s.channel for s in tr.segments} == {"system"}
    settings.audio.echo_filter = False
    tr2, _ = build_session_transcript(sess, settings, factory=factory)
    assert {s.channel for s in tr2.segments} == {"mic", "system"}


def test_segment_transcriber_skips_silence_without_loading(settings, session_dir, fake_factory):
    from meeting_agent.audio.recorder import load_meta

    meta = load_meta(session_dir)
    st = SegmentTranscriber(
        settings,
        session_dir,
        lambda: WhisperTranscriber(settings.whisper, model_factory=fake_factory),
    )
    tr, cached = st.run(meta.channels["system"], meta.channels["system"].segments[0])
    assert tr.segments == [] and not cached
    assert fake_factory.created == []  # model never loaded for silence
    assert np.isclose(tr.duration, 10.0)
