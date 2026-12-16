from __future__ import annotations

import wave
from pathlib import Path

import numpy as np
import pytest

pytest.importorskip("soxr")

from meeting_agent.audio.channel import ChannelProcessor
from meeting_agent.audio.devices import DeviceInfo
from meeting_agent.audio.recorder import (
    SESSION_JSON,
    Recorder,
    load_meta,
    recover_session,
)
from meeting_agent.audio.writer import SegmentWriter, repair_wav

SR = 16000


def wav_frames(path: Path) -> np.ndarray:
    with wave.open(str(path), "rb") as w:
        assert (w.getnchannels(), w.getsampwidth(), w.getframerate()) == (1, 2, SR)
        return np.frombuffer(w.readframes(w.getnframes()), dtype="<i2")


def stereo_chunk(seconds: float, rate: int = 48000, amp: float = 0.3) -> bytes:
    n = int(seconds * rate)
    t = np.arange(n) / rate
    mono = (amp * np.sin(2 * np.pi * 300 * t) * 32767).astype("<i2")
    return np.repeat(mono[:, None], 2, axis=1).tobytes()


def crash(writer: SegmentWriter) -> None:
    """Simulate a process crash: the OS closes the file, wave never finalizes."""
    if writer._wav is not None:
        writer._wav._file = None  # stop Wave_write.__del__ from touching the file
    if writer._fh is not None:
        writer._fh.close()


# --- writer -----------------------------------------------------------------------


def test_writer_rolls_segments_and_reports(tmp_path):
    closed = []
    w = SegmentWriter(tmp_path / "mic", tmp_path, SR, 1.0, on_closed=closed.append)
    w.write(np.full(int(2.5 * SR), 1000, dtype="<i2"))
    w.close()
    assert [c.index for c in closed] == [0, 1, 2]
    assert [c.start for c in closed] == [0.0, 1.0, 2.0]
    assert closed[2].duration == pytest.approx(0.5)
    assert closed[0].file == "mic/000000.wav"
    assert closed[0].peak == pytest.approx(1000 / 32768, abs=1e-3)
    assert len(wav_frames(tmp_path / "mic" / "000001.wav")) == SR
    assert not list((tmp_path / "mic").glob("*.part"))


def test_writer_cuts_at_first_quiet_frame(tmp_path):
    closed = []
    w = SegmentWriter(tmp_path / "m", tmp_path, SR, 1.0, closed.append, max_extra_seconds=2.0)
    loud = np.full(int(1.3 * SR), 3000, dtype="<i2")  # speech running past the 1 s mark
    quiet = np.zeros(SR, dtype="<i2")
    w.write(np.concatenate([loud, quiet]))
    w.close()
    # first segment ends 20 ms into the pause, not in the middle of the "word"
    assert closed[0].duration == pytest.approx(1.32, abs=0.001)
    assert closed[1].start == closed[0].duration


def test_writer_extension_is_capped(tmp_path):
    closed = []
    w = SegmentWriter(tmp_path / "m", tmp_path, SR, 1.0, closed.append, max_extra_seconds=0.5)
    w.write(np.full(3 * SR, 3000, dtype="<i2"))  # never quiet
    w.close()
    assert [c.duration for c in closed] == pytest.approx([1.5, 1.5])


def test_writer_silence_cuts_exactly_on_time(tmp_path):
    closed = []
    w = SegmentWriter(tmp_path / "m", tmp_path, SR, 1.0, closed.append, max_extra_seconds=5.0)
    w.pad_to(int(2.5 * SR))
    w.close()
    assert [c.duration for c in closed] == pytest.approx([1.02, 1.02, 0.46])


def test_writer_part_file_is_valid_while_open(tmp_path):
    w = SegmentWriter(tmp_path / "mic", tmp_path, SR, 10.0)
    w.write(np.ones(SR, dtype="<i2"))
    part = tmp_path / "mic" / "000000.wav.part"
    assert part.exists()
    # header already patched + flushed: readable as-is (simulates a crash here)
    assert len(wav_frames(part)) == SR
    w.close()


def test_writer_pad_and_empty_close(tmp_path):
    closed = []
    w = SegmentWriter(tmp_path / "s", tmp_path, SR, 1.0, on_closed=closed.append)
    assert w.pad_to(SR) == SR
    assert closed[0].peak == 0.0
    w.close()  # no open segment
    assert len(closed) == 1


def test_repair_wav_fixes_header(tmp_path):
    w = SegmentWriter(tmp_path / "m", tmp_path, SR, 10.0)
    w.write(np.ones(SR // 2, dtype="<i2"))
    part = tmp_path / "m" / "000000.wav.part"
    crash(w)
    with part.open("r+b") as f:  # corrupt sizes as if header was never patched
        f.seek(40)
        f.write(b"\x00\x00\x00\x00")
    assert repair_wav(part) == pytest.approx(0.5)
    assert len(wav_frames(part)) == SR // 2


# --- channel processor ---------------------------------------------------------------


def make_proc(tmp_path, rate=48000, ch=2, seg=5.0):
    closed = []
    writer = SegmentWriter(tmp_path / "c", tmp_path, SR, seg, on_closed=closed.append)
    return ChannelProcessor(writer, rate, ch, SR), closed


def test_channel_resamples_and_downmixes(tmp_path):
    proc, closed = make_proc(tmp_path)
    t = 0.0
    for _ in range(100):  # 100 x 20 ms = 2 s
        t += 0.02
        proc.feed(stereo_chunk(0.02), t)
    proc.finish(2.0)
    total = sum(c.duration for c in closed)
    assert total == pytest.approx(2.0, abs=0.01)
    assert proc.padded_seconds < 0.05
    audio = wav_frames(tmp_path / "c" / "000000.wav")
    assert np.abs(audio[SR // 2 : SR]).max() > 5000  # signal survived (not silence)


def test_channel_fills_gaps_on_session_clock(tmp_path):
    """Loopback sends nothing during silence; output must stay on the session clock."""
    proc, _ = make_proc(tmp_path)
    proc.feed(stereo_chunk(0.5), 1.5)  # first audio arrives at 1.5 s (covers 1.0-1.5)
    proc.feed(stereo_chunk(0.5), 4.5)  # then a 2.5 s gap
    proc.finish(5.0)
    assert proc.first_data_offset == pytest.approx(1.0)
    audio = wav_frames(tmp_path / "c" / "000000.wav")
    assert len(audio) == pytest.approx(5 * SR, abs=20)
    seg = lambda a, b: np.abs(audio[int(a * SR) : int(b * SR)]).max()  # noqa: E731
    assert seg(0.0, 0.95) < 50  # leading silence
    assert seg(1.1, 1.4) > 5000  # first burst where it happened
    assert seg(1.6, 3.95) < 50  # gap
    assert seg(4.1, 4.4) > 5000  # second burst at 4.0-4.5
    assert proc.padded_seconds == pytest.approx(1.0 + 2.5 + 0.5, abs=0.01)


def test_channel_tick_pads_during_silence(tmp_path):
    proc, closed = make_proc(tmp_path, seg=1.0)
    proc.tick(3.6)  # nothing arrived; pads to 3.6 - 0.5 = 3.1 s
    assert [c.index for c in closed] == [0, 1, 2]
    proc.tick(3.7)  # below tolerance: no-op
    assert proc.in_time == pytest.approx(3.1)


def test_channel_jitter_is_not_padded(tmp_path):
    proc, _ = make_proc(tmp_path, rate=16000, ch=1)
    mono = (np.ones(320) * 1000).astype("<i2").tobytes()  # 20 ms
    for i in range(50):
        late = 0.05 if i % 10 == 0 else 0.0  # occasional 50 ms late arrival, then on time
        proc.feed(mono, (i + 1) * 0.02 + late)
    assert proc.padded_seconds == 0.0


# --- recorder with a fake backend ----------------------------------------------------


class FakeClock:
    def __init__(self) -> None:
        self.now = 100.0

    def __call__(self) -> float:
        return self.now


class FakeStream:
    def __init__(self) -> None:
        self.started = self.stopped = False

    def start(self):
        self.started = True

    def stop(self):
        self.stopped = True


class FakeBackend:
    def __init__(self) -> None:
        self.callbacks: dict[str, object] = {}
        self.streams: dict[str, FakeStream] = {}

    def find_mic(self, name):
        return DeviceInfo(1, "Fake Mic", 48000, 2)

    def find_loopback(self, name):
        return DeviceInfo(2, "Fake Speakers [Loopback]", 48000, 2, loopback=True)

    def list_devices(self):
        return [self.find_mic(None), self.find_loopback(None)]

    def open(self, device, on_data):
        key = "system" if device.loopback else "mic"
        self.callbacks[key] = on_data
        self.streams[key] = FakeStream()
        return self.streams[key]

    def close(self):
        pass


def test_recorder_two_aligned_channels(settings, tmp_path):
    settings.audio.segment_seconds = 1.0
    settings.audio.segment_max_extra_seconds = 0.0
    clock = FakeClock()
    backend = FakeBackend()
    events = []
    rec = Recorder(
        settings,
        backend,
        session_dir=tmp_path / "sess",
        on_segment=lambda ch, info: events.append((ch, info.index)),
        clock=clock,
    )
    meta = rec.start()
    assert meta.channels["mic"].speaker == "Ben"
    assert meta.channels["system"].speaker == "Diğerleri"
    assert all(s.started for s in backend.streams.values())
    # 2.5 s of mic audio; system audio only during 1.0-1.5 s
    for i in range(125):
        clock.now += 0.02
        backend.callbacks["mic"](stereo_chunk(0.02))
        if 50 <= i < 75:
            backend.callbacks["system"](stereo_chunk(0.02))
    import time as _time

    _time.sleep(0.3)  # let the worker drain the queue
    meta = rec.stop()

    assert meta.status == "stopped"
    assert meta.duration == pytest.approx(2.5)
    mic, system = meta.channels["mic"], meta.channels["system"]
    assert [s.index for s in mic.segments] == [0, 1, 2]
    assert [s.index for s in system.segments] == [0, 1, 2]
    for a, b in zip(mic.segments, system.segments, strict=True):
        assert a.start == b.start and a.duration == pytest.approx(b.duration, abs=0.01)
    assert system.first_data_offset == pytest.approx(1.0, abs=0.03)
    assert system.padded_seconds > 1.9
    assert system.segments[0].peak < 0.01 < system.segments[1].peak
    assert sorted(events) == [(c, i) for c in ("mic", "system") for i in range(3)]
    assert load_meta(tmp_path / "sess") == meta
    assert all(s.stopped for s in backend.streams.values())


def test_recover_session_after_crash(settings, tmp_path):
    settings.audio.segment_seconds = 1.0
    settings.audio.segment_max_extra_seconds = 0.0
    clock = FakeClock()
    backend = FakeBackend()
    rec = Recorder(settings, backend, session_dir=tmp_path / "s", clock=clock)
    rec.start()
    for _ in range(75):  # 1.5 s
        clock.now += 0.02
        backend.callbacks["mic"](stereo_chunk(0.02))
    import time as _time

    _time.sleep(0.3)
    # "crash": never call stop(); close the open file handle like the OS would
    rec._stop.set()
    rec._worker.join()
    for proc in rec._procs.values():
        crash(proc.writer)
    meta = recover_session(tmp_path / "s")
    assert meta.status == "recovered"
    mic = meta.channels["mic"]
    assert [s.index for s in mic.segments] == [0, 1]
    assert mic.segments[1].duration == pytest.approx(0.5, abs=0.05)
    assert not list((tmp_path / "s" / "mic").glob("*.part"))
    assert (tmp_path / "s" / SESSION_JSON).exists()
