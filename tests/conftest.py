from __future__ import annotations

import os
import wave
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import pytest

from meeting_agent.config import Settings, load_settings


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch):
    for key in list(os.environ):
        if key.startswith("MEETING_AGENT_"):
            monkeypatch.delenv(key)


@pytest.fixture
def settings(tmp_path, monkeypatch) -> Settings:
    monkeypatch.chdir(tmp_path)
    return load_settings(data_dir=tmp_path / "data", whisper={"device": "cpu"})


def write_wav(path: Path, seconds: float, sr: int = 16000, freq: float = 440.0) -> Path:
    t = np.arange(int(seconds * sr)) / sr
    pcm = (0.2 * np.sin(2 * np.pi * freq * t) * 32767).astype("<i2")
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes(pcm.tobytes())
    return path


@pytest.fixture
def wav_file(tmp_path) -> Path:
    return write_wav(tmp_path / "sample.wav", 10.0)


@dataclass
class FakeSeg:
    start: float
    end: float
    text: str
    avg_logprob: float = -0.2
    no_speech_prob: float = 0.01
    words: list | None = None


@dataclass
class FakeInfo:
    language: str = "tr"
    duration: float = 10.0


@dataclass
class FakeWhisperModel:
    """Stands in for faster_whisper.WhisperModel; records calls."""

    size: str
    kwargs: dict
    segments: list[FakeSeg] = field(
        default_factory=lambda: [
            FakeSeg(0.0, 3.0, " Merhaba, toplantıya hoş geldiniz."),
            FakeSeg(3.0, 4.0, "   "),
            FakeSeg(4.0, 9.5, " Ayşe raporu cuma gününe kadar hazırlayacak."),
        ]
    )
    calls: list[dict] = field(default_factory=list)
    unloaded: bool = False

    def __post_init__(self):
        self.model = self  # mimic WhisperModel.model (ctranslate2 object)

    def unload_model(self):
        self.unloaded = True

    def transcribe(self, audio, **kwargs):
        self.calls.append({"n_samples": len(audio), **kwargs})
        return iter(self.segments), FakeInfo()


@pytest.fixture
def fake_factory():
    created: list[FakeWhisperModel] = []

    def factory(size, **kwargs):
        m = FakeWhisperModel(size, kwargs)
        created.append(m)
        return m

    factory.created = created  # type: ignore[attr-defined]
    return factory
