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
