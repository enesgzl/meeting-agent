from __future__ import annotations

import numpy as np
import pytest

from meeting_agent.config import WhisperSettings
from meeting_agent.pipeline import TRANSCRIPT_TXT, transcribe_file
from meeting_agent.schemas import Segment, Transcript
from meeting_agent.transcribe import WhisperTranscriber, merge_transcripts
from meeting_agent.transcribe.benchmark import normalize_text
from meeting_agent.transcribe.whisper import load_audio, resolve_device


def test_resolve_device_cpu_defaults_to_int8():
    assert resolve_device(WhisperSettings(device="cpu")) == ("cpu", "int8")
    assert resolve_device(WhisperSettings(device="cuda")) == ("cuda", "int8_float16")
    assert resolve_device(WhisperSettings(device="cpu", compute_type="float32"))[1] == "float32"


def test_load_wav_fast_path(wav_file):
    samples = load_audio(wav_file)
    assert samples.dtype == np.float32
    assert len(samples) == 160000
    assert np.abs(samples).max() <= 1.0


@pytest.mark.parametrize("codec,ext", [("mp3", "mp3"), ("aac", "m4a")])
def test_load_compressed_audio(wav_file, tmp_path, codec, ext):
    """mp3/m4a go through PyAV; faster_whisper.decode_audio crashed on PyAV 19
    (``metadata_errors`` keyword), so load_audio must not depend on it."""
    av = pytest.importorskip("av")
    path = tmp_path / f"clip.{ext}"
    with av.open(str(wav_file)) as src, av.open(str(path), "w") as dst:
        stream = dst.add_stream(codec, rate=16000)
        stream.codec_context.layout = "mono"
        for frame in src.decode(audio=0):
            frame.pts = None
            for packet in stream.encode(frame):
                dst.mux(packet)
        for packet in stream.encode(None):
            dst.mux(packet)
    samples = load_audio(path)
    assert samples.dtype == np.float32
    assert abs(len(samples) - 160000) < 16000 * 0.2  # encoder padding only
    assert np.abs(samples).max() <= 1.0


def test_transcriber_passes_speed_and_safety_options(fake_factory, wav_file):
    settings = WhisperSettings(device="cpu", model_size="small", beam_size=1)
    tr = WhisperTranscriber(settings, model_factory=fake_factory)
    tr.transcribe(wav_file)
    model = fake_factory.created[0]
    assert model.size == "small"
    assert model.kwargs == {"device": "cpu", "compute_type": "int8"}
    call = model.calls[0]
    assert call["vad_filter"] is True
    assert call["condition_on_previous_text"] is False
    assert call["language"] == "tr"
    assert call["beam_size"] == 1


def test_transcriber_offset_speaker_and_empty_segments(fake_factory, wav_file):
    tr = WhisperTranscriber(WhisperSettings(device="cpu"), model_factory=fake_factory)
    progress: list[tuple[float, float]] = []
    res = tr.transcribe(
        wav_file,
        offset=60.0,
        speaker="Ben",
        channel="mic",
        progress=lambda d, t: progress.append((d, t)),
    )
    segs = res.transcript.segments
    assert len(segs) == 2  # whitespace-only segment dropped
    assert segs[0].start == 60.0 and segs[1].end == 69.5
    assert all(s.speaker == "Ben" and s.channel == "mic" for s in segs)
    assert res.audio_seconds == pytest.approx(10.0)
    assert res.rtf >= 0.0
    assert progress[-1] == (10.0, 10.0)


def test_close_releases_model(fake_factory, wav_file):
    with WhisperTranscriber(WhisperSettings(device="cpu"), model_factory=fake_factory) as tr:
        assert tr.loaded
    assert not tr.loaded
    assert fake_factory.created[0].unloaded


def test_pipeline_caches_transcript(settings, fake_factory, wav_file):
    def make():
        return WhisperTranscriber(settings.whisper, model_factory=fake_factory)

    t1, out_dir, cached1 = transcribe_file(wav_file, settings, transcriber_factory=make)
    t2, _, cached2 = transcribe_file(wav_file, settings, transcriber_factory=make)
    assert (cached1, cached2) == (False, True)
    assert len(fake_factory.created) == 1  # second run never loaded a model
    assert t1.segments == t2.segments
    assert (out_dir / TRANSCRIPT_TXT).read_text(encoding="utf-8").startswith("[00:00:00]")
    assert out_dir.parent == settings.sessions_dir


def test_pipeline_cache_invalidated_by_model_change(settings, fake_factory, wav_file):
    def make():
        return WhisperTranscriber(settings.whisper, model_factory=fake_factory)

    transcribe_file(wav_file, settings, transcriber_factory=make)
    settings.whisper.model_size = "medium"
    _, _, cached = transcribe_file(wav_file, settings, transcriber_factory=make)
    assert cached is False
    assert len(fake_factory.created) == 2


def test_pipeline_releases_model_even_on_error(settings, wav_file):
    class Boom:
        def __init__(self, *a, **k):
            self.model = self
            self.unloaded = False

        def unload_model(self):
            self.unloaded = True

        def transcribe(self, *a, **k):
            raise RuntimeError("decode failed")

    holder: list[WhisperTranscriber] = []

    def make():
        tr = WhisperTranscriber(settings.whisper, model_factory=Boom)
        holder.append(tr)
        return tr

    with pytest.raises(RuntimeError):
        transcribe_file(wav_file, settings, transcriber_factory=make)
    assert not holder[0].loaded


def test_merge_orders_by_time():
    mic = Transcript(
        duration=20,
        segments=[
            Segment(start=0, end=2, text="a", speaker="Ben"),
            Segment(start=10, end=12, text="c", speaker="Ben"),
        ],
    )
    sysa = Transcript(
        duration=25,
        segments=[Segment(start=5, end=8, text="b", speaker="Diğerleri")],
    )
    merged = merge_transcripts(mic, sysa)
    assert [s.text for s in merged.segments] == ["a", "b", "c"]
    assert merged.duration == 25


def test_transcript_window_and_render():
    tr = Transcript(
        segments=[
            Segment(start=0, end=5, text="x"),
            Segment(start=65, end=70, text="y", speaker="Ben"),
        ]
    )
    assert [s.text for s in tr.window(60, 120).segments] == ["y"]
    assert tr.render().splitlines()[1] == "[00:01:05] Ben: y"


def test_normalize_text_turkish():
    assert normalize_text("İstanbul'da IŞIK, Ağaç!") == "istanbul da ışık ağaç"
