"""Session transcription: per-segment cached transcripts, live worker, final merge.

During recording, :class:`LiveTranscriber` transcribes each finished segment in a
background thread, so when the user stops only the last segment(s) remain.
:func:`build_session_transcript` then fills in anything missing (same per-segment cache),
releases Whisper, removes speaker echo and merges both channels.
"""

from __future__ import annotations

import queue
import threading
import time
from collections.abc import Callable
from concurrent.futures import Future
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, TypeVar

from meeting_agent.audio.recorder import load_meta
from meeting_agent.cache import cache_key, file_digest, load_model, save_model
from meeting_agent.config import Settings
from meeting_agent.logging_utils import Timings, get_logger
from meeting_agent.pipeline import TRANSCRIPT_JSON, TRANSCRIPT_TXT, transcript_cache_key
from meeting_agent.schemas import AudioSegmentInfo, ChannelInfo, SessionMeta, Transcript
from meeting_agent.transcribe.merge import drop_echo, merge_transcripts
from meeting_agent.transcribe.whisper import WhisperTranscriber

log = get_logger("session")
T = TypeVar("T")

TranscriberFactory = Callable[[], WhisperTranscriber]
SegmentDone = Callable[[str, AudioSegmentInfo, Transcript, bool], None]  # (ch, seg, tr, cached)


def segment_cache_path(session_dir: Path, channel: str, index: int) -> Path:
    return session_dir / "transcripts" / channel / f"{index:06d}.json"


def _segment_key(
    settings: Settings, wav: Path, compute_type: str, seg: AudioSegmentInfo, speaker: str
) -> str:
    base = transcript_cache_key(settings, [file_digest(wav)], compute_type)
    return cache_key("segment", base, seg.start, speaker, settings.audio.silence_peak)


@dataclass
class SegmentTranscriber:
    """Transcribes one segment at a time with a lazily loaded, shared Whisper model."""

    settings: Settings
    session_dir: Path
    factory: TranscriberFactory | None = None
    stats: list[dict] = field(default_factory=list)
    _tr: WhisperTranscriber | None = None

    @property
    def transcriber(self) -> WhisperTranscriber:
        if self._tr is None:
            self._tr = self.factory() if self.factory else WhisperTranscriber(self.settings.whisper)
        return self._tr

    def run(self, channel: ChannelInfo, seg: AudioSegmentInfo) -> tuple[Transcript, bool]:
        wav = self.session_dir / seg.file
        key = _segment_key(self.settings, wav, self.transcriber.compute_type, seg, channel.speaker)
        path = segment_cache_path(self.session_dir, channel.name, seg.index)
        if (cached := load_model(path, Transcript, key)) is not None:
            return cached, True
        t0 = time.perf_counter()
        if seg.peak < self.settings.audio.silence_peak:
            transcript = Transcript(duration=seg.duration, language=self.settings.whisper.language)
        else:
            result = self.transcriber.transcribe(
                wav, offset=seg.start, speaker=channel.speaker, channel=channel.name
            )
            transcript = result.transcript
        transcript = transcript.model_copy(update={"cache_key": key, "sources": [seg.file]})
        save_model(path, transcript)
        elapsed = time.perf_counter() - t0
        self.stats.append(
            {"channel": channel.name, "index": seg.index, "audio": seg.duration, "seconds": elapsed}
        )
        return transcript, False

    def close(self) -> None:
        if self._tr is not None:
            self._tr.close()


def build_session_transcript(
    session_dir: Path,
    settings: Settings,
    *,
    segmenter: SegmentTranscriber | None = None,
    factory: TranscriberFactory | None = None,
    on_segment: SegmentDone | None = None,
    timings: Timings | None = None,
) -> tuple[Transcript, int]:
    """Transcribe missing segments, release Whisper, merge channels.

    Returns (transcript, number of segments that had to be transcribed now).
    """
    timings = timings or Timings()
    meta: SessionMeta = load_meta(session_dir)
    seg_tr = segmenter or SegmentTranscriber(settings, session_dir, factory)
    parts: dict[str, list[Transcript]] = {}
    fresh = 0
    try:
        with timings.stage("transcribe_remaining"):
            for name, ch in meta.channels.items():
                for seg in ch.segments:
                    tr, cached = seg_tr.run(ch, seg)
                    fresh += not cached
                    parts.setdefault(name, []).append(tr)
                    if on_segment:
                        on_segment(name, seg, tr, cached)
    finally:
        with timings.stage("whisper_release"):
            seg_tr.close()  # free VRAM before any LLM work

    per_channel = {name: merge_transcripts(*trs) for name, trs in parts.items()}
    mic = per_channel.get("mic", Transcript())
    system = per_channel.get("system", Transcript())
    dropped = []
    if settings.audio.echo_filter and system.segments:
        kept, dropped = drop_echo(mic.segments, system.segments)
        mic = mic.model_copy(update={"segments": kept})
        if dropped:
            log.info("echo filter dropped %d mic segment(s)", len(dropped))
    merged = merge_transcripts(mic, system)
    keys = [t.cache_key for trs in parts.values() for t in trs]
    merged = merged.model_copy(
        update={
            "duration": meta.duration or merged.duration,
            "language": merged.language or settings.whisper.language,
            "cache_key": cache_key("session", keys, settings.audio.echo_filter),
            "sources": [session_dir.name],
            "model": settings.whisper.model_size,
        }
    )
    save_model(session_dir / TRANSCRIPT_JSON, merged)
    (session_dir / TRANSCRIPT_TXT).write_text(merged.render() + "\n", encoding="utf-8")
    return merged, fresh


class LiveTranscriber:
    """Background worker fed by the recorder's on_segment callback.

    All Whisper work (load, transcribe, final build, release) runs on this one thread:
    CTranslate2/cuBLAS state is per thread, and loading on one thread but releasing on
    another crashed the process at exit on the dev machine (0xC0000409).
    """

    def __init__(
        self,
        settings: Settings,
        session_dir: Path,
        factory: TranscriberFactory | None = None,
        on_segment: SegmentDone | None = None,
    ) -> None:
        self.segmenter = SegmentTranscriber(settings, session_dir, factory)
        self.session_dir = session_dir
        self.on_segment = on_segment
        self._q: queue.Queue[tuple[str, AudioSegmentInfo] | Future] = queue.Queue()
        self._thread = threading.Thread(target=self._run, name="live-transcriber", daemon=True)
        self._channels: dict[str, ChannelInfo] = {}
        self._final: Callable[[SegmentTranscriber], Any] | None = None
        self.done = 0
        self.errors: list[str] = []

    def start(self, channels: dict[str, ChannelInfo]) -> None:
        self._channels = channels
        self._thread.start()

    def submit(self, channel: str, seg: AudioSegmentInfo) -> None:
        self._q.put((channel, seg))

    @property
    def pending(self) -> int:
        return self._q.qsize()

    def _run(self) -> None:
        try:  # warm up while the first segment is still being recorded
            self.segmenter.transcriber.load()
        except Exception as exc:
            log.exception("whisper load failed")
            self.errors.append(f"load: {exc}")
        while True:
            item = self._q.get()
            if isinstance(item, Future):  # finish(): run the final step here, then exit
                try:
                    item.set_result(self._final(self.segmenter) if self._final else None)
                except BaseException as exc:
                    item.set_exception(exc)
                finally:
                    self.segmenter.close()
                return
            name, seg = item
            try:
                tr, cached = self.segmenter.run(self._channels[name], seg)
                self.done += 1
                if self.on_segment:
                    self.on_segment(name, seg, tr, cached)
            except Exception as exc:  # keep recording; the final build retries
                log.exception("live transcription failed for %s/%s", name, seg.index)
                self.errors.append(f"{name}/{seg.index}: {exc}")

    def finish(self, final: Callable[[SegmentTranscriber], T] | None = None) -> T | None:
        """Process everything queued, then run ``final(segmenter)`` on the worker thread
        (e.g. :func:`build_session_transcript`) and release Whisper there."""
        self._final = final
        fut: Future = Future()
        self._q.put(fut)
        self._thread.join()
        return fut.result()
