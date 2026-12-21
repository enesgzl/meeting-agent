"""High-level stage functions used by the CLI and UI, with per-session caching."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from meeting_agent.cache import cache_key, file_digest, load_model, save_model
from meeting_agent.config import Settings
from meeting_agent.logging_utils import Timings, get_logger
from meeting_agent.schemas import Transcript
from meeting_agent.transcribe.merge import merge_transcripts
from meeting_agent.transcribe.whisper import (
    SAMPLE_RATE,
    ProgressFn,
    WhisperTranscriber,
    audio_duration,
    iter_audio_blocks,
)

log = get_logger("pipeline")

TRANSCRIPT_JSON = "transcript.json"
TRANSCRIPT_TXT = "transcript.txt"
LONG_FILE_SECONDS = 600.0  # longer uploads are decoded and transcribed block by block
BLOCK_SECONDS = 300.0

# Whisper settings that change the transcript (device/threads do not).
_TRANSCRIPT_FIELDS = {
    "model_size",
    "compute_type",
    "language",
    "beam_size",
    "vad_filter",
    "vad_min_silence_ms",
    "condition_on_previous_text",
    "word_timestamps",
}


def session_dir_for_file(settings: Settings, audio: Path) -> Path:
    digest = file_digest(audio)[:8]
    return settings.sessions_dir / f"{audio.stem}-{digest}"


def transcript_cache_key(settings: Settings, digests: list[str], compute_type: str) -> str:
    w = settings.whisper.model_dump(include=_TRANSCRIPT_FIELDS)
    w["compute_type"] = compute_type
    if settings.whisper.hotwords:  # only when set, so older transcripts stay cached
        w["hotwords"] = settings.whisper.hotwords
    return cache_key("transcript", digests, w)


def transcribe_long(
    transcriber: WhisperTranscriber,
    audio: Path,
    *,
    speaker: str | None = None,
    progress: ProgressFn | None = None,
) -> Transcript:
    """Transcribe a file of any length, holding only one block of it in memory."""
    total = audio_duration(audio)
    if total is None or total <= LONG_FILE_SECONDS:
        return transcriber.transcribe(audio, speaker=speaker, progress=progress).transcript
    parts: list[Transcript] = []
    offset = 0.0
    for block in iter_audio_blocks(audio, BLOCK_SECONDS):

        def on_progress(done: float, _: float, start: float = offset) -> None:
            if progress:
                progress(min(total, start + done), total)

        result = transcriber.transcribe(block, offset=offset, speaker=speaker, progress=on_progress)
        parts.append(result.transcript)
        offset += len(block) / SAMPLE_RATE
    merged = merge_transcripts(*parts)
    return merged.model_copy(update={"duration": offset, "sources": [str(audio)]})


def transcribe_file(
    audio: Path,
    settings: Settings,
    out_dir: Path | None = None,
    *,
    speaker: str | None = None,
    force: bool = False,
    progress: ProgressFn | None = None,
    timings: Timings | None = None,
    transcriber_factory: Callable[[], WhisperTranscriber] | None = None,
) -> tuple[Transcript, Path, bool]:
    """Transcribe one file. Returns (transcript, output_dir, from_cache)."""
    out_dir = out_dir or session_dir_for_file(settings, audio)
    timings = timings or Timings()
    transcriber = (
        transcriber_factory() if transcriber_factory else WhisperTranscriber(settings.whisper)
    )
    key = transcript_cache_key(settings, [file_digest(audio)], transcriber.compute_type)
    json_path = out_dir / TRANSCRIPT_JSON
    if not force and (cached := load_model(json_path, Transcript, key)) is not None:
        log.info("transcript cache hit: %s", json_path)
        return cached, out_dir, True

    try:
        with timings.stage("whisper_load"):
            transcriber.load()
        with timings.stage("transcribe"):
            transcript = transcribe_long(transcriber, audio, speaker=speaker, progress=progress)
    finally:
        with timings.stage("whisper_release"):
            transcriber.close()

    transcript = transcript.model_copy(update={"cache_key": key})
    save_model(json_path, transcript)
    (out_dir / TRANSCRIPT_TXT).write_text(transcript.render() + "\n", encoding="utf-8")
    return transcript, out_dir, False
