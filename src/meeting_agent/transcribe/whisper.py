"""faster-whisper wrapper.

The model is loaded lazily and released explicitly with :meth:`WhisperTranscriber.close`
(or by leaving the ``with`` block) so the GPU is free before the LLM stage.
"""

from __future__ import annotations

import gc
import os
import sys
import time
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np

from meeting_agent.config import WhisperSettings
from meeting_agent.logging_utils import get_logger
from meeting_agent.schemas import Segment, Transcript, Word

log = get_logger("transcribe")
SAMPLE_RATE = 16000

ProgressFn = Callable[[float, float], None]  # (processed_seconds, total_seconds)
ModelFactory = Callable[..., Any]

_dll_dirs_registered = False


def register_cuda_dlls() -> None:
    """Make pip-installed NVIDIA DLLs (cuBLAS, cuDNN) visible to CTranslate2 on Windows."""
    global _dll_dirs_registered
    if _dll_dirs_registered or sys.platform != "win32":
        return
    _dll_dirs_registered = True
    try:
        import nvidia  # namespace package from nvidia-*-cu12 wheels
    except ImportError:
        return
    for root in getattr(nvidia, "__path__", []):
        for sub in ("cublas", "cudnn", "cuda_nvrtc"):
            bin_dir = Path(root) / sub / "bin"
            if bin_dir.is_dir():
                os.add_dll_directory(str(bin_dir))
                os.environ["PATH"] = f"{bin_dir}{os.pathsep}{os.environ.get('PATH', '')}"


def cuda_available() -> bool:
    try:
        import ctranslate2
    except ImportError:
        return False
    try:
        return ctranslate2.get_cuda_device_count() > 0
    except RuntimeError:
        return False


def resolve_device(settings: WhisperSettings) -> tuple[str, str]:
    """Return (device, compute_type) after resolving ``auto`` and defaults."""
    device = settings.device
    if device == "auto":
        register_cuda_dlls()
        device = "cuda" if cuda_available() else "cpu"
    compute = settings.compute_type or ("int8_float16" if device == "cuda" else "int8")
    return device, compute


def load_audio(audio: str | Path | np.ndarray) -> np.ndarray:
    """Decode any FFmpeg/PyAV-readable file to 16 kHz mono float32."""
    if isinstance(audio, np.ndarray):
        return audio.astype(np.float32, copy=False)
    pcm = _read_pcm16_wav(Path(audio))
    if pcm is not None:
        return pcm
    return _decode_with_av(Path(audio))


def _decode_with_av(path: Path) -> np.ndarray:
    """Decode with PyAV directly.

    faster_whisper.decode_audio passes ``metadata_errors=`` to ``av.open``, which
    PyAV 19 removed, so mp3/m4a/... uploads crashed. This is the same decode
    without that argument.
    """
    chunks = list(_iter_av(path))
    if not chunks:
        return np.zeros(0, dtype=np.float32)
    return np.concatenate(chunks).astype(np.float32) / 32768.0


def _iter_av(path: Path) -> Iterator[np.ndarray]:
    """Decoded int16 mono 16 kHz chunks, one per codec frame."""
    import av

    resampler = av.AudioResampler(format="s16", layout="mono", rate=SAMPLE_RATE)
    with av.open(str(path), mode="r") as container:
        if not container.streams.audio:
            raise ValueError(f"no audio stream in {path.name}")
        stream = container.streams.audio[0]
        # packet by packet: an error inside container.decode() ends that generator, which
        # would silently drop everything after one corrupt packet
        for packet in container.demux(stream):
            try:
                frames = packet.decode()
            except av.error.InvalidDataError:
                continue
            for frame in frames:
                frame.pts = None
                for out in resampler.resample(frame):
                    yield out.to_ndarray().reshape(-1)
        for out in resampler.resample(None):
            yield out.to_ndarray().reshape(-1)


def audio_duration(path: Path) -> float | None:
    """Length in seconds from the container header; None when it does not say."""
    try:
        import av

        with av.open(str(path), mode="r") as container:
            return container.duration / 1_000_000 if container.duration else None
    except (ImportError, OSError, ValueError):  # av errors derive from these
        return None


def iter_audio_blocks(
    path: Path, seconds: float, search_seconds: float = 10.0
) -> Iterator[np.ndarray]:
    """Decode a file in blocks of about ``seconds``, cut at the quietest moment of the last
    ``search_seconds`` so that no word is split. Memory use does not grow with the file."""
    size, search = int(seconds * SAMPLE_RATE), int(search_seconds * SAMPLE_RATE)
    pending: list[np.ndarray] = []
    held = 0
    for chunk in _iter_av(path):
        pending.append(chunk)
        held += len(chunk)
        while held >= size:
            samples = np.concatenate(pending)
            cut = _quiet_cut(samples[:size], search)
            yield samples[:cut].astype(np.float32) / 32768.0
            pending, held = [samples[cut:]], len(samples) - cut
    if held:
        yield np.concatenate(pending).astype(np.float32) / 32768.0


def _quiet_cut(samples: np.ndarray, search: int, frame: int = SAMPLE_RATE // 5) -> int:
    """Index in the middle of the quietest 0.2 s within the last ``search`` samples."""
    n = min(search, len(samples) // 2) // frame
    if n < 1:
        return len(samples)
    start = len(samples) - n * frame
    level = np.abs(samples[start:].astype(np.float32)).reshape(n, frame).mean(axis=1)
    return start + int(level.argmin()) * frame + frame // 2


def _read_pcm16_wav(path: Path) -> np.ndarray | None:
    """Fast path for our own 16 kHz mono 16-bit WAV segments; None for anything else."""
    if path.suffix.lower() != ".wav":
        return None
    import wave

    try:
        with wave.open(str(path), "rb") as w:
            if (w.getframerate(), w.getnchannels(), w.getsampwidth()) != (SAMPLE_RATE, 1, 2):
                return None
            frames = w.readframes(w.getnframes())
    except (wave.Error, EOFError):
        return None
    return np.frombuffer(frames, dtype="<i2").astype(np.float32) / 32768.0


def vocabulary_prompt(words: str | None, language: str | None) -> str | None:
    """Expected words as a punctuated sentence. A bare list ("sprint, backlog, deploy")
    was measured to make Whisper drop full stops, because it imitates its prompt's style."""
    if not words:
        return None
    if language == "tr":
        return f"Merhaba, toplantıya başlayalım. Konular: {words}."
    return f"Hello, let's start the meeting. Topics: {words}."


@dataclass
class TranscriptionResult:
    transcript: Transcript
    audio_seconds: float
    elapsed_seconds: float

    @property
    def rtf(self) -> float:
        """Real-time factor: processing seconds per audio second (lower is faster)."""
        return self.elapsed_seconds / self.audio_seconds if self.audio_seconds else 0.0


class WhisperTranscriber:
    def __init__(
        self, settings: WhisperSettings, model_factory: ModelFactory | None = None
    ) -> None:
        self.settings = settings
        self._factory = model_factory
        self._model: Any = None
        self.device, self.compute_type = resolve_device(settings)
        self.load_seconds: float | None = None

    @property
    def loaded(self) -> bool:
        return self._model is not None

    def load(self) -> None:
        if self._model is not None:
            return
        kwargs: dict[str, Any] = {"device": self.device, "compute_type": self.compute_type}
        if self.settings.cpu_threads:
            kwargs["cpu_threads"] = self.settings.cpu_threads
        if self.settings.download_root:
            kwargs["download_root"] = str(self.settings.download_root)
        t0 = time.perf_counter()
        if self._factory is not None:
            self._model = self._factory(self.settings.model_size, **kwargs)
        else:
            self._model = self._load_real(kwargs)
        self.load_seconds = time.perf_counter() - t0
        log.info(
            "whisper loaded: %s on %s/%s in %.2f s",
            self.settings.model_size,
            self.device,
            self.compute_type,
            self.load_seconds,
            extra={"model": self.settings.model_size, "seconds": round(self.load_seconds, 3)},
        )

    def _load_real(self, kwargs: dict[str, Any]) -> Any:
        """Load from the local cache only; never contact the Hub when the model is present.

        Without ``local_files_only`` faster-whisper asks Hugging Face for the latest revision
        on every load, i.e. a network call at runtime. Download happens only when the model is
        missing and ``allow_download`` is on (one-time setup).
        """
        register_cuda_dlls()
        os.environ.setdefault("HF_HUB_DISABLE_TELEMETRY", "1")
        from faster_whisper import WhisperModel

        try:
            return WhisperModel(self.settings.model_size, local_files_only=True, **kwargs)
        except Exception as exc:  # huggingface_hub raises various "not cached" errors
            if not self.settings.allow_download:
                raise RuntimeError(
                    f"Whisper model {self.settings.model_size!r} is not in the local cache and "
                    "whisper.allow_download is false"
                ) from exc
            log.warning("model %s not cached; downloading once", self.settings.model_size)
            return WhisperModel(self.settings.model_size, **kwargs)

    def close(self) -> None:
        """Release the model (and its VRAM)."""
        if self._model is None:
            return
        inner = getattr(self._model, "model", None)
        unload = getattr(inner, "unload_model", None)
        if callable(unload):
            unload()
        self._model = None
        gc.collect()
        log.info("whisper released")

    def __enter__(self) -> WhisperTranscriber:
        self.load()
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()

    def transcribe(
        self,
        audio: str | Path | np.ndarray,
        *,
        offset: float = 0.0,
        speaker: str | None = None,
        channel: str | None = None,
        progress: ProgressFn | None = None,
    ) -> TranscriptionResult:
        """Transcribe audio; segment times are shifted by ``offset`` (session clock)."""
        self.load()
        s = self.settings
        samples = load_audio(audio)
        audio_seconds = len(samples) / SAMPLE_RATE
        t0 = time.perf_counter()
        seg_iter, info = self._model.transcribe(
            samples,
            language=s.language,
            beam_size=s.beam_size,
            vad_filter=s.vad_filter,
            vad_parameters={"min_silence_duration_ms": s.vad_min_silence_ms},
            condition_on_previous_text=s.condition_on_previous_text,
            word_timestamps=s.word_timestamps,
            hotwords=vocabulary_prompt(s.hotwords, s.language),
        )
        segments: list[Segment] = []
        for seg in seg_iter:  # generator: decoding happens while iterating
            text = seg.text.strip()
            if text:
                words = None
                if s.word_timestamps and getattr(seg, "words", None):
                    words = [
                        Word(
                            start=w.start + offset,
                            end=w.end + offset,
                            word=w.word,
                            probability=w.probability,
                        )
                        for w in seg.words
                    ]
                segments.append(
                    Segment(
                        start=seg.start + offset,
                        end=seg.end + offset,
                        text=text,
                        speaker=speaker,
                        channel=channel,
                        avg_logprob=getattr(seg, "avg_logprob", None),
                        no_speech_prob=getattr(seg, "no_speech_prob", None),
                        words=words,
                    )
                )
            if progress:
                progress(min(seg.end, audio_seconds), audio_seconds)
        elapsed = time.perf_counter() - t0
        if progress:
            progress(audio_seconds, audio_seconds)
        transcript = Transcript(
            language=getattr(info, "language", None) or s.language,
            duration=audio_seconds,
            segments=segments,
            model=s.model_size,
            sources=[str(audio)] if not isinstance(audio, np.ndarray) else [],
        )
        result = TranscriptionResult(transcript, audio_seconds, elapsed)
        log.info(
            "transcribed %.1f s audio in %.2f s (RTF %.3f)",
            audio_seconds,
            elapsed,
            result.rtf,
            extra={
                "stage": "transcribe",
                "audio_seconds": round(audio_seconds, 3),
                "seconds": round(elapsed, 3),
                "rtf": round(result.rtf, 4),
            },
        )
        return result
