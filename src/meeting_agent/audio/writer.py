"""Crash-safe segmented WAV writer (16-bit mono).

Each segment is written to ``NNNNNN.wav.part`` and renamed to ``NNNNNN.wav`` once complete.
The stdlib ``wave`` writer patches the RIFF header after every write and we flush the file,
so even a ``.part`` left by a crash is a valid WAV up to the last flushed block;
:func:`repair_wav` additionally fixes the header from the file size if needed.
"""

from __future__ import annotations

import os
import struct
import wave
from collections.abc import Callable
from pathlib import Path
from typing import BinaryIO

import numpy as np

from meeting_agent.schemas import AudioSegmentInfo

SegmentClosed = Callable[[AudioSegmentInfo], None]


class SegmentWriter:
    def __init__(
        self,
        directory: Path,
        rel_root: Path,
        sample_rate: int,
        segment_seconds: float,
        on_closed: SegmentClosed | None = None,
    ) -> None:
        self.dir = directory
        self.rel_root = rel_root  # session dir; segment paths are stored relative to it
        self.sr = sample_rate
        self.seg_len = int(segment_seconds * sample_rate)
        self.on_closed = on_closed
        self.position = 0  # total samples written
        self._index = 0
        self._in_seg = 0
        self._peak = 0
        self._fh: BinaryIO | None = None
        self._wav: wave.Wave_write | None = None
        self.dir.mkdir(parents=True, exist_ok=True)

    def _part_path(self, index: int) -> Path:
        return self.dir / f"{index:06d}.wav.part"

    def _open(self) -> None:
        # Kept open across writes on purpose; closed in _close_segment/close.
        self._fh = self._part_path(self._index).open("wb")
        self._wav = wave.open(self._fh, "wb")  # noqa: SIM115
        self._wav.setnchannels(1)
        self._wav.setsampwidth(2)
        self._wav.setframerate(self.sr)
        self._in_seg = 0
        self._peak = 0

    def _close_segment(self) -> None:
        if self._wav is None or self._fh is None:
            return
        self._wav.close()
        self._fh.close()
        part = self._part_path(self._index)
        final = part.with_suffix("")  # strip ".part"
        os.replace(part, final)
        info = AudioSegmentInfo(
            index=self._index,
            file=final.relative_to(self.rel_root).as_posix(),
            start=(self.position - self._in_seg) / self.sr,
            duration=self._in_seg / self.sr,
            peak=round(self._peak / 32768.0, 4),
        )
        self._wav = None
        self._fh = None
        self._index += 1
        if self.on_closed:
            self.on_closed(info)

    def write(self, samples: np.ndarray) -> None:
        """Append int16 mono samples, rolling over to new segments at boundaries."""
        data = np.asarray(samples, dtype="<i2")
        while data.size:
            if self._wav is None:
                self._open()
            room = self.seg_len - self._in_seg
            take, data = data[:room], data[room:]
            self._wav.writeframes(take.tobytes())  # type: ignore[union-attr]
            self._fh.flush()  # type: ignore[union-attr]
            if take.size:
                self._peak = max(self._peak, int(np.abs(take.astype(np.int32)).max()))
            self._in_seg += take.size
            self.position += take.size
            if self._in_seg >= self.seg_len:
                self._close_segment()

    def pad_to(self, target_samples: int) -> int:
        """Write silence until ``position == target_samples``. Returns samples padded."""
        missing = target_samples - self.position
        if missing <= 0:
            return 0
        block = np.zeros(min(missing, self.sr), dtype="<i2")
        left = missing
        while left > 0:
            n = min(left, block.size)
            self.write(block[:n])
            left -= n
        return missing

    def close(self) -> None:
        if self._wav is not None and self._in_seg > 0:
            self._close_segment()
        elif self._wav is not None:  # empty segment: drop it
            self._wav.close()
            self._fh.close()  # type: ignore[union-attr]
            self._part_path(self._index).unlink(missing_ok=True)
            self._wav = None


def repair_wav(path: Path) -> float:
    """Fix RIFF/data sizes of a 16-bit PCM WAV from its file size (after a crash).

    Assumes the canonical 44-byte header written by ``wave``. Returns duration in seconds.
    """
    size = path.stat().st_size
    if size < 44:
        raise ValueError(f"{path} too small to be a WAV")
    with path.open("r+b") as f:
        header = f.read(44)
        if header[:4] != b"RIFF" or header[8:12] != b"WAVE" or header[36:40] != b"data":
            raise ValueError(f"{path}: unexpected WAV header")
        (rate,) = struct.unpack("<I", header[24:28])
        (block_align,) = struct.unpack("<H", header[32:34])
        data_len = (size - 44) // block_align * block_align
        f.seek(4)
        f.write(struct.pack("<I", 36 + data_len))
        f.seek(40)
        f.write(struct.pack("<I", data_len))
    return data_len / block_align / rate
