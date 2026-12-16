"""Benchmark Whisper model sizes on a sample file.

Each model runs in a fresh subprocess so load time, peak VRAM and release behaviour are
measured cleanly and one model's allocator cache cannot pollute the next measurement.
Only measured values are reported; anything not measurable is ``None``.
"""

from __future__ import annotations

import multiprocessing as mp
import time
import traceback
from pathlib import Path
from typing import Any

from pydantic import BaseModel

from meeting_agent.config import WhisperSettings
from meeting_agent.text import normalize as normalize_text


class BenchmarkResult(BaseModel):
    model_size: str
    device: str | None = None
    compute_type: str | None = None
    audio_seconds: float | None = None
    download_seconds: float | None = None  # model fetch/cache check, not part of load
    load_seconds: float | None = None
    transcribe_seconds: float | None = None
    rtf: float | None = None
    peak_vram_delta_mib: float | None = None
    vram_after_release_delta_mib: float | None = None
    segments: int | None = None
    wer: float | None = None
    text: str | None = None
    error: str | None = None


def _worker(settings_json: str, audio: str, queue: Any) -> None:
    """Runs in a child process."""
    from meeting_agent.gpu import VramSampler, device_used_mib
    from meeting_agent.transcribe.whisper import WhisperTranscriber, load_audio

    settings = WhisperSettings.model_validate_json(settings_json)
    out: dict[str, Any] = {"model_size": settings.model_size}
    try:
        from faster_whisper.utils import download_model

        # Download (if needed) outside the timed region so load_seconds is a pure load.
        t_dl = time.perf_counter()
        try:
            download_model(
                settings.model_size, local_files_only=True, cache_dir=settings.download_root
            )
        except Exception:
            download_model(settings.model_size, cache_dir=settings.download_root)
        out["download_seconds"] = round(time.perf_counter() - t_dl, 2)
        samples = load_audio(audio)  # decode outside the timed region too
        with VramSampler() as sampler:
            tr = WhisperTranscriber(settings)
            out.update(device=tr.device, compute_type=tr.compute_type)
            tr.load()
            result = tr.transcribe(samples)
            tr.close()
        time.sleep(0.5)  # let the driver settle before reading post-release usage
        after = device_used_mib()
        out.update(
            audio_seconds=round(result.audio_seconds, 2),
            load_seconds=round(tr.load_seconds or 0.0, 2),
            transcribe_seconds=round(result.elapsed_seconds, 2),
            rtf=round(result.rtf, 4),
            segments=len(result.transcript.segments),
            text=" ".join(s.text for s in result.transcript.segments),
        )
        if sampler.peak_delta_mib is not None:
            out["peak_vram_delta_mib"] = round(sampler.peak_delta_mib)
        if after is not None and sampler.baseline_mib is not None:
            out["vram_after_release_delta_mib"] = round(after - sampler.baseline_mib)
    except Exception:
        out["error"] = traceback.format_exc(limit=3)
    queue.put(out)


def run_one(settings: WhisperSettings, audio: Path, timeout_s: float = 3600) -> BenchmarkResult:
    ctx = mp.get_context("spawn")
    queue = ctx.Queue()
    proc = ctx.Process(target=_worker, args=(settings.model_dump_json(), str(audio), queue))
    proc.start()
    try:
        data = queue.get(timeout=timeout_s)
    except Exception:
        data = {"model_size": settings.model_size, "error": "timed out or crashed"}
    proc.join(timeout=30)
    if proc.is_alive():
        proc.kill()
    return BenchmarkResult.model_validate(data)


def word_error_rate(reference: str, hypothesis: str) -> float | None:
    try:
        import jiwer
    except ImportError:
        return None
    return float(jiwer.wer(normalize_text(reference), normalize_text(hypothesis)))
