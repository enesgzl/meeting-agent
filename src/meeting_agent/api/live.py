"""The running recording. It belongs to the server, not to a browser tab."""

from __future__ import annotations

import time
from collections.abc import Callable
from typing import Any

from meeting_agent.api.jobs import Hub, Job, JobFailed, analyze
from meeting_agent.audio.recorder import Recorder
from meeting_agent.config import Settings
from meeting_agent.schemas import Segment
from meeting_agent.transcribe.session import LiveTranscriber, build_session_transcript


class LiveSession:
    def __init__(
        self,
        settings: Settings,
        backend: Any,
        hub: Hub,
        factory: Callable | None = None,
    ) -> None:
        self.settings = settings  # fixed at the start; later changes do not apply
        self.backend = backend
        self.hub = hub
        self.segments: list[Segment] = []
        self.recorder = Recorder(settings, backend, on_segment=self._on_audio)
        self.name = self.recorder.session_dir.name
        self.worker = LiveTranscriber(
            settings, self.recorder.session_dir, factory, on_segment=self._on_text
        )
        self.devices: dict[str, str] = {}
        self._levels: dict[str, float] = {}
        self._levels_at = 0.0
        self.mic_peak = 0.0  # loudest so far: tells a dead microphone from a silent listener

    def _on_audio(self, channel: str, info: Any) -> None:
        self.worker.submit(channel, info)

    def _on_text(self, channel: str, seg: Any, transcript: Any, cached: bool) -> None:
        self.segments.extend(transcript.segments)
        self.hub.touch()

    def start(self) -> None:
        meta = self.recorder.start()
        self.devices = {name: ch.device for name, ch in meta.channels.items()}
        self.worker.start(meta.channels)

    def levels(self) -> dict[str, float]:
        """Shared by all open tabs: reading the recorder's meters resets them."""
        now = time.monotonic()
        if now - self._levels_at > 0.15:
            self._levels, self._levels_at = self.recorder.levels(), now
            self.mic_peak = max(self.mic_peak, self._levels.get("mic", 0.0))
        return self._levels

    def snapshot(self) -> dict:
        return {
            "session": self.name,
            "elapsed": round(self.recorder.elapsed(), 1),
            "levels": self.levels(),
            "mic_peak": self.mic_peak,
            "devices": self.devices,
            "segment_seconds": self.settings.audio.segment_seconds,
            "error": self.recorder.error is not None or bool(self.worker.errors),
        }

    def stop_audio(self) -> None:
        """Close the files at once; everything after this can take its time."""
        try:
            self.recorder.stop()
        finally:
            self.backend.close()

    def finish(self, job: Job) -> None:
        """Transcribe what is left, merge both channels, then analyze."""
        self.hub.update(job, stage="transcribing")
        transcript, _ = self.worker.finish(
            lambda seg: build_session_transcript(
                self.recorder.session_dir, self.settings, segmenter=seg
            )
        )
        if not transcript.segments:
            raise JobFailed("no_speech")
        analyze(self.hub, job, self.settings, transcript, self.recorder.session_dir)
