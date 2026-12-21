"""Audio and waveform for the player, built once per meeting and kept in its folder."""

from __future__ import annotations

import json
import wave
from pathlib import Path

import numpy as np

from meeting_agent.audio.recorder import SESSION_JSON, load_meta
from meeting_agent.cache import atomic_write_text
from meeting_agent.config import Settings
from meeting_agent.library import uploaded_copy

BARS = 600
PLAYBACK = "playback.wav"
WAVEFORM = "waveform.json"
RATE = 16000


def _read(path: Path) -> np.ndarray:
    with wave.open(str(path), "rb") as w:
        return np.frombuffer(w.readframes(w.getnframes()), dtype="<i2")


def playback_file(settings: Settings, session_dir: Path) -> Path | None:
    """The uploaded file, or both recorded channels mixed into one WAV."""
    if not (session_dir / SESSION_JSON).is_file():
        return uploaded_copy(settings, session_dir)
    out = session_dir / PLAYBACK
    if out.is_file():
        return out
    meta = load_meta(session_dir)
    # segments of the two channels do not end together, so mix by position on the clock
    parts = [
        (round(s.start * meta.sample_rate), session_dir / s.file)
        for ch in meta.channels.values()
        for s in ch.segments
        if (session_dir / s.file).is_file()
    ]
    if not parts:
        return None
    total = round(meta.duration * meta.sample_rate)
    step = 60 * meta.sample_rate
    tmp = out.with_suffix(".part")
    with wave.open(str(tmp), "wb") as w:
        w.setparams((1, 2, meta.sample_rate, 0, "NONE", ""))
        for begin in range(0, total, step):  # a minute at a time: memory stays flat
            size = min(step, total - begin)
            mix = np.zeros(size, dtype=np.int32)
            for start, file in parts:
                if start >= begin + size or start + _length(file) <= begin:
                    continue
                data = _read(file)
                a, b = max(start, begin), min(start + data.size, begin + size)
                mix[a - begin : b - begin] += data[a - start : b - start]
            w.writeframes(np.clip(mix, -32768, 32767).astype("<i2").tobytes())
    tmp.replace(out)
    return out


def _length(path: Path) -> int:
    with wave.open(str(path), "rb") as w:
        return w.getnframes()


class _Peaks:
    """Loudest sample per bar, fed piece by piece."""

    def __init__(self, seconds: float) -> None:
        self.bars = np.zeros(BARS, dtype=np.float32)
        self.per_bar = max(1.0, seconds * RATE / BARS)

    def add(self, start: int, samples: np.ndarray) -> None:
        if not samples.size:
            return
        index = np.minimum((np.arange(samples.size) + start) / self.per_bar, BARS - 1)
        np.maximum.at(self.bars, index.astype(np.int64), np.abs(samples.astype(np.float32)))

    def result(self, full_scale: float) -> list[float]:
        # each lane fills its own height so a quiet microphone stays readable, but the noise
        # of a silent one is not blown up
        top = max(float(self.bars.max()), 0.05 * full_scale)
        return [round(float(x), 3) for x in self.bars / top]


def waveform(settings: Settings, session_dir: Path, duration: float) -> dict[str, list[float]]:
    """Channel name -> bar heights 0-1. Uploads have one channel called "audio"."""
    cache = session_dir / WAVEFORM
    if cache.is_file():
        try:
            return json.loads(cache.read_text(encoding="utf-8"))
        except ValueError:
            pass  # rebuilt below
    lanes: dict[str, _Peaks] = {}
    full_scale = 32768.0
    if (session_dir / SESSION_JSON).is_file():
        meta = load_meta(session_dir)
        for name, ch in meta.channels.items():
            lanes[name] = _Peaks(meta.duration)
            for s in ch.segments:
                if (session_dir / s.file).is_file():
                    lanes[name].add(round(s.start * meta.sample_rate), _read(session_dir / s.file))
    elif source := uploaded_copy(settings, session_dir):
        from meeting_agent.transcribe.whisper import iter_audio_blocks

        full_scale = 1.0  # decoded as float
        lanes["audio"] = _Peaks(duration)
        at = 0
        for block in iter_audio_blocks(source, 60):
            lanes["audio"].add(at, block)
            at += block.size
    out = {name: p.result(full_scale) for name, p in lanes.items()}
    if out:
        atomic_write_text(cache, json.dumps(out))
    return out
