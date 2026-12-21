"""Per-channel processing: downmix, resample to 16 kHz, keep on the session clock.

WASAPI loopback delivers *no data at all* while nothing is playing (measured on the dev
machine: 0 callbacks during silence). To keep the microphone and system channels aligned,
each chunk's start time on the session clock is derived from its arrival time; gaps larger
than ``gap_tolerance`` are filled with silence, and :meth:`tick` pads during long silences
so segments still close on time.
"""

from __future__ import annotations

import numpy as np

from meeting_agent.audio.writer import SegmentWriter


class ChannelProcessor:
    def __init__(
        self,
        writer: SegmentWriter,
        native_rate: int,
        native_channels: int,
        target_rate: int = 16000,
        gap_tolerance: float = 0.25,
        tick_margin: float = 0.5,
    ) -> None:
        import soxr

        self.writer = writer
        self.native_rate = native_rate
        self.native_channels = native_channels
        self.target_rate = target_rate
        self.gap_tolerance = gap_tolerance
        self.tick_margin = tick_margin
        self._resampler = (
            soxr.ResampleStream(native_rate, target_rate, 1, dtype="float32", quality="HQ")
            if native_rate != target_rate
            else None
        )
        self.in_time = 0.0  # session seconds covered by input fed so far
        self.first_data_offset: float | None = None
        self.padded_seconds = 0.0
        self.finished = False
        self.level = 0.0  # loudest sample since the last take_level()

    def take_level(self) -> float:
        level, self.level = self.level, 0.0
        return level

    def _push(self, mono: np.ndarray, last: bool = False) -> None:
        out = self._resampler.resample_chunk(mono, last=last) if self._resampler else mono
        if out.size:
            pcm = np.clip(out * 32768.0, -32768, 32767).astype("<i2")
            self.writer.write(pcm)

    def _silence(self, seconds: float) -> None:
        """Feed ``seconds`` of silence and advance the channel clock."""
        n = round(seconds * self.native_rate)
        if n <= 0:
            return
        self.padded_seconds += n / self.native_rate
        self.in_time += n / self.native_rate
        step = self.native_rate  # 1 s blocks
        while n > 0:
            k = min(n, step)
            self._push(np.zeros(k, dtype=np.float32))
            n -= k

    def feed(self, data: bytes, session_time: float) -> None:
        """``data`` is interleaved int16 PCM; ``session_time`` = arrival time on the session
        clock (seconds since recording start)."""
        if self.finished:
            return
        frames = np.frombuffer(data, dtype="<i2")
        if self.native_channels > 1:
            usable = frames.size - frames.size % self.native_channels
            frames = frames[:usable].reshape(-1, self.native_channels)
            mono = frames.astype(np.float32).mean(axis=1) / 32768.0
        else:
            mono = frames.astype(np.float32) / 32768.0
        if mono.size == 0:
            return
        self.level = max(self.level, float(np.abs(mono).max()))
        dur = mono.size / self.native_rate
        chunk_start = max(0.0, session_time - dur)
        if self.first_data_offset is None:
            self.first_data_offset = round(chunk_start, 3)
        gap = chunk_start - self.in_time
        if gap > self.gap_tolerance:
            self._silence(gap)
        self._push(mono)
        self.in_time += dur

    def tick(self, session_time: float) -> None:
        """Pad silence up to ``session_time - tick_margin`` when no data has arrived."""
        if self.finished:
            return
        target = session_time - self.tick_margin
        gap = target - self.in_time
        if gap > self.gap_tolerance:
            self._silence(gap)

    def finish(self, session_time: float) -> None:
        """Pad to the stop time, flush the resampler and close the last segment."""
        if self.finished:
            return
        gap = session_time - self.in_time
        if gap > 0:
            self._silence(gap)
        if self._resampler is not None:
            self._push(np.zeros(0, dtype=np.float32), last=True)
        # Pad so both channels end together (overshoot: at most the resampler tail).
        self.writer.pad_to(round(session_time * self.target_rate))
        self.writer.close()
        self.finished = True
