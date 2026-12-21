"""Two-channel recorder: microphone ("Ben") + system audio loopback ("Diğerleri").

Audio callbacks only enqueue raw bytes with their arrival time; one worker thread does all
processing (downmix, resample, gap filling, WAV writing), so the PortAudio threads never
block. Both channels are kept on one session clock (silence is padded), and every segment
records its start time on that clock. Segments close after ``segment_seconds`` at the next
quiet moment (at most ``segment_max_extra_seconds`` later).
"""

from __future__ import annotations

import queue
import threading
import time
from collections.abc import Callable
from datetime import datetime
from pathlib import Path

from meeting_agent.audio.channel import ChannelProcessor
from meeting_agent.audio.devices import AudioBackend, DeviceInfo, Stream
from meeting_agent.audio.writer import SegmentWriter, repair_wav
from meeting_agent.cache import atomic_write_text
from meeting_agent.config import Settings
from meeting_agent.i18n import t
from meeting_agent.logging_utils import get_logger
from meeting_agent.power import keep_awake
from meeting_agent.schemas import AudioSegmentInfo, ChannelInfo, SessionMeta

log = get_logger("audio")

SESSION_JSON = "session.json"
CHANNELS = ("mic", "system")
SegmentCallback = Callable[[str, AudioSegmentInfo], None]


def save_meta(session_dir: Path, meta: SessionMeta) -> None:
    atomic_write_text(session_dir / SESSION_JSON, meta.model_dump_json(indent=2))


def load_meta(session_dir: Path) -> SessionMeta:
    return SessionMeta.model_validate_json((session_dir / SESSION_JSON).read_text(encoding="utf-8"))


def new_session_dir(settings: Settings, now: datetime | None = None) -> Path:
    stamp = (now or datetime.now()).strftime("%Y%m%d-%H%M%S")
    path = settings.sessions_dir / stamp
    n = 1
    while path.exists():
        n += 1
        path = settings.sessions_dir / f"{stamp}-{n}"
    return path


class Recorder:
    def __init__(
        self,
        settings: Settings,
        backend: AudioBackend,
        session_dir: Path | None = None,
        on_segment: SegmentCallback | None = None,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self.settings = settings
        self.backend = backend
        self.session_dir = session_dir or new_session_dir(settings)
        self.on_segment = on_segment
        self.clock = clock
        self.meta: SessionMeta | None = None
        self._q: queue.Queue[tuple[str, float, bytes]] = queue.Queue()
        self._streams: dict[str, Stream] = {}
        self._procs: dict[str, ChannelProcessor] = {}
        self._worker: threading.Thread | None = None
        self._stop = threading.Event()
        self._meta_lock = threading.Lock()
        self._t0 = 0.0
        self.error: BaseException | None = None
        self._awake = keep_awake(display=True)

    # -- lifecycle -------------------------------------------------------------------

    def start(self) -> SessionMeta:
        a = self.settings.audio
        devices: dict[str, DeviceInfo] = {
            "mic": self.backend.find_mic(a.mic_device),
            "system": self.backend.find_loopback(a.loopback_device),
        }
        lang = self.settings.ui_language
        speakers = {"mic": t("speaker.me", lang=lang), "system": t("speaker.others", lang=lang)}
        self.session_dir.mkdir(parents=True, exist_ok=False)
        self.meta = SessionMeta(
            id=self.session_dir.name,
            created=datetime.now().isoformat(timespec="seconds"),
            sample_rate=a.sample_rate,
            segment_seconds=a.segment_seconds,
            channels={
                name: ChannelInfo(
                    name=name,
                    speaker=speakers[name],
                    device=dev.name,
                    native_rate=dev.rate,
                    native_channels=dev.channels,
                )
                for name, dev in devices.items()
            },
        )
        save_meta(self.session_dir, self.meta)
        for name, dev in devices.items():
            writer = SegmentWriter(
                self.session_dir / name,
                self.session_dir,
                a.sample_rate,
                a.segment_seconds,
                on_closed=lambda info, n=name: self._segment_closed(n, info),
                max_extra_seconds=a.segment_max_extra_seconds,
            )
            self._procs[name] = ChannelProcessor(writer, dev.rate, dev.channels, a.sample_rate)
            self._streams[name] = self.backend.open(
                dev, lambda data, n=name: self._q.put((n, self.clock(), data))
            )
        self._worker = threading.Thread(target=self._run, name="recorder", daemon=True)
        self._t0 = self.clock()
        self._worker.start()
        for s in self._streams.values():
            s.start()
        self._awake.__enter__()  # until stop(): people talk without touching the keyboard
        log.info(
            "recording started: %s",
            self.session_dir,
            extra={
                "stage": "record",
                "event": "start",
                "devices": {k: v.name for k, v in devices.items()},
            },
        )
        return self.meta

    def elapsed(self) -> float:
        return self.clock() - self._t0 if self._t0 else 0.0

    def levels(self) -> dict[str, float]:
        """Loudest sample (0-1) per channel since the previous call, for level meters."""
        return {name: round(proc.take_level(), 4) for name, proc in self._procs.items()}

    def stop(self) -> SessionMeta:
        assert self.meta is not None, "not started"
        stop_time = self.elapsed()
        for s in self._streams.values():
            try:
                s.stop()
            except Exception as exc:  # device may have vanished
                log.warning("stream stop failed: %s", exc)
        self._awake.__exit__(None, None, None)
        self._stop.set()
        if self._worker:
            self._worker.join()
        for name, proc in self._procs.items():
            proc.finish(stop_time)
            ch = self.meta.channels[name]
            ch.first_data_offset = proc.first_data_offset
            ch.padded_seconds = round(proc.padded_seconds, 3)
        with self._meta_lock:
            self.meta.status = "stopped"
            self.meta.stopped = datetime.now().isoformat(timespec="seconds")
            self.meta.duration = round(stop_time, 3)
            save_meta(self.session_dir, self.meta)
        log.info(
            "recording stopped after %.1f s",
            stop_time,
            extra={"stage": "record", "event": "stop", "seconds": round(stop_time, 3)},
        )
        if self.error:
            raise RuntimeError("recorder worker failed") from self.error
        return self.meta

    # -- worker ----------------------------------------------------------------------

    def _run(self) -> None:
        try:
            while True:
                try:
                    name, arrival, data = self._q.get(timeout=0.1)
                except queue.Empty:
                    if self._stop.is_set():
                        return
                    # Only pad when nothing is pending, so padding never jumps ahead of
                    # real audio still waiting in the queue.
                    now = self.elapsed()
                    for proc in self._procs.values():
                        proc.tick(now)
                    continue
                self._procs[name].feed(data, arrival - self._t0)
        except BaseException as exc:  # surface in stop()
            log.exception("recorder worker crashed")
            self.error = exc

    def _segment_closed(self, channel: str, info: AudioSegmentInfo) -> None:
        assert self.meta is not None
        with self._meta_lock:
            self.meta.channels[channel].segments.append(info)
            self.meta.duration = max(self.meta.duration, info.start + info.duration)
            save_meta(self.session_dir, self.meta)
        if self.on_segment:
            self.on_segment(channel, info)


def recover_session(session_dir: Path) -> SessionMeta:
    """Repair a session left by a crash: fix/rename ``.part`` files, re-index segments."""
    meta = load_meta(session_dir)
    for name, ch in meta.channels.items():
        known = {s.file for s in ch.segments}
        cdir = session_dir / name
        for part in sorted(cdir.glob("*.wav.part")):
            final = part.with_suffix("")
            try:
                repair_wav(part)
            except ValueError as exc:
                log.warning("unrecoverable segment %s: %s", part, exc)
                continue
            part.replace(final)
        # Segments are contiguous on the session clock: start = sum of previous durations.
        by_file = {s.file: s for s in ch.segments}
        rebuilt: list[AudioSegmentInfo] = []
        start = 0.0
        for wav in sorted(cdir.glob("*.wav")):
            rel = wav.relative_to(session_dir).as_posix()
            if rel in known:
                seg = by_file[rel]
            else:
                duration = repair_wav(wav)
                if duration <= 0:
                    continue
                seg = AudioSegmentInfo(
                    index=int(wav.stem), file=rel, start=start, duration=duration
                )
            rebuilt.append(seg)
            start = seg.start + seg.duration
        ch.segments = rebuilt
    meta.duration = max(
        (s.start + s.duration for ch in meta.channels.values() for s in ch.segments), default=0.0
    )
    if meta.status == "recording":
        meta.status = "recovered"
    save_meta(session_dir, meta)
    return meta
