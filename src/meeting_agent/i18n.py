"""Minimal i18n layer for user-facing strings.

All UI/CLI strings go through :func:`t`. Turkish is the primary language; English is kept
complete so it can be switched on with ``ui_language = "en"``. LLM prompts live next to the
analysis code but are keyed by the same language codes.
"""

from __future__ import annotations

from typing import Final

DEFAULT_LANG: Final = "tr"
FALLBACK_LANG: Final = "en"

MESSAGES: dict[str, dict[str, str]] = {
    "tr": {
        "speaker.me": "Ben",
        "speaker.others": "Diğerleri",
        "recording.started": (
            "KAYIT BAŞLADI. Mikrofon ve sistem sesi kaydediliyor. "
            "Toplantıdaki herkesin kayda onay verdiğinden emin olun."
        ),
        "recording.stopped": "Kayıt durduruldu.",
        "stage.started": "{stage} başladı",
        "stage.finished": "{stage} bitti ({seconds:.1f} sn)",
        "doctor.ok": "TAMAM",
        "doctor.missing": "EKSİK",
        "doctor.title": "Ortam kontrolü",
        "config.title": "Geçerli ayarlar",
        "transcribe.progress": "Yazıya dökülüyor",
        "transcribe.cached": "Önbellekten yüklendi (yeniden işlenmedi): {path}",
        "transcribe.saved": "Transkript kaydedildi: {path}",
        "timings.title": "Ölçülen süreler (sn)",
        "benchmark.title": "Whisper benchmark (ölçülen değerler)",
        "benchmark.running": "Model test ediliyor: {model}",
        "benchmark.ollama_loaded": (
            "Uyarı: Ollama'da yüklü model(ler) var ({models}); VRAM ölçümü bozulabilir. "
            "`ollama stop <model>` ile boşaltabilirsiniz."
        ),
        "benchmark.saved": "Sonuçlar kaydedildi: {path}",
        "file.missing": "Dosya bulunamadı: {path}",
    },
    "en": {
        "speaker.me": "Me",
        "speaker.others": "Others",
        "recording.started": (
            "RECORDING STARTED. Microphone and system audio are being recorded. "
            "Make sure everyone in the meeting has consented to the recording."
        ),
        "recording.stopped": "Recording stopped.",
        "stage.started": "{stage} started",
        "stage.finished": "{stage} finished ({seconds:.1f} s)",
        "doctor.ok": "OK",
        "doctor.missing": "MISSING",
        "doctor.title": "Environment check",
        "config.title": "Effective settings",
        "transcribe.progress": "Transcribing",
        "transcribe.cached": "Loaded from cache (not reprocessed): {path}",
        "transcribe.saved": "Transcript saved: {path}",
        "timings.title": "Measured timings (s)",
        "benchmark.title": "Whisper benchmark (measured values)",
        "benchmark.running": "Testing model: {model}",
        "benchmark.ollama_loaded": (
            "Warning: Ollama has model(s) loaded ({models}); VRAM measurement may be skewed. "
            "Free them with `ollama stop <model>`."
        ),
        "benchmark.saved": "Results saved: {path}",
        "file.missing": "File not found: {path}",
    },
}

_current_lang: str = DEFAULT_LANG


def set_language(lang: str) -> None:
    global _current_lang
    if lang not in MESSAGES:
        raise ValueError(f"Unsupported language {lang!r}; available: {sorted(MESSAGES)}")
    _current_lang = lang


def get_language() -> str:
    return _current_lang


def t(key: str, lang: str | None = None, **kwargs: object) -> str:
    """Translate ``key``; falls back to English, then to the key itself."""
    lang = lang or _current_lang
    template = MESSAGES.get(lang, {}).get(key) or MESSAGES[FALLBACK_LANG].get(key) or key
    return template.format(**kwargs) if kwargs else template
