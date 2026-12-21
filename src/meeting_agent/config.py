"""Application settings.

Precedence (highest first): explicit overrides > environment variables (``MEETING_AGENT_*``,
nested with ``__``, e.g. ``MEETING_AGENT_LLM__MODEL``) > ``.env`` > TOML file > defaults.

The TOML file defaults to ``./meeting_agent.toml`` and can be pointed elsewhere with the
``MEETING_AGENT_CONFIG`` environment variable or ``load_settings(config_path=...)``.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path
from typing import Any, ClassVar, Literal
from urllib.parse import urlparse

from pydantic import BaseModel, Field, field_validator
from pydantic_settings import (
    BaseSettings,
    PydanticBaseSettingsSource,
    SettingsConfigDict,
    TomlConfigSettingsSource,
)

DEFAULT_CONFIG_FILE = "meeting_agent.toml"
LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1"}

Language = Literal["tr", "en"]


def default_data_dir() -> Path:
    if sys.platform == "win32" and os.environ.get("LOCALAPPDATA"):
        return Path(os.environ["LOCALAPPDATA"]) / "meeting-agent"
    return Path.home() / ".local" / "share" / "meeting-agent"


class WhisperSettings(BaseModel):
    model_size: str = "large-v3-turbo"
    device: Literal["auto", "cuda", "cpu"] = "auto"
    # None = pick per device: int8_float16 on CUDA, int8 on CPU.
    compute_type: str | None = None
    language: str | None = "tr"
    beam_size: int = Field(default=1, ge=1, le=10)
    vad_filter: bool = True
    vad_min_silence_ms: int = Field(default=500, ge=0)
    condition_on_previous_text: bool = False
    word_timestamps: bool = False
    # Words Whisper should expect (names, products, jargon), comma separated. Templates add
    # their own list. Biases decoding only.
    hotwords: str | None = None
    cpu_threads: int = Field(default=0, ge=0)  # 0 = library default
    download_root: Path | None = None
    # Download a missing model from Hugging Face (one-time). Cached models never touch
    # the network. Set false for strictly offline machines.
    allow_download: bool = True


class LLMSettings(BaseModel):
    base_url: str = "http://localhost:11434"
    model: str = "qwen2.5:3b"
    num_ctx: int = Field(default=8192, ge=1024)
    num_predict: int = Field(default=1024, ge=64)
    temperature: float = Field(default=0.1, ge=0.0, le=2.0)
    seed: int | None = 42  # fixed seed: same input -> same output (reproducible eval)
    keep_alive: str = "5m"
    request_timeout_s: float = Field(default=300.0, gt=0)
    max_calls_per_run: int = Field(default=60, ge=1)

    @field_validator("base_url")
    @classmethod
    def _must_be_local(cls, v: str) -> str:
        host = urlparse(v).hostname
        if host not in LOCAL_HOSTS:
            raise ValueError(
                f"LLM base_url must point to localhost (privacy: no remote calls), got {host!r}"
            )
        return v.rstrip("/")


class AudioSettings(BaseModel):
    sample_rate: int = 16000
    segment_seconds: float = Field(default=30.0, ge=1.0, le=600.0)
    # After segment_seconds, close at the first quiet moment, at most this much later.
    segment_max_extra_seconds: float = Field(default=5.0, ge=0.0, le=30.0)
    # Drop mic segments that repeat system audio (speaker bleed when not using headphones).
    echo_filter: bool = True
    # Segments whose peak is below this (0-1) are treated as silence and not transcribed.
    silence_peak: float = Field(default=0.003, ge=0.0, le=1.0)
    mic_device: str | None = None  # substring of device name; None = default input
    loopback_device: str | None = None  # substring; None = loopback of default output


class AnalysisSettings(BaseModel):
    window_minutes: float = Field(default=6.0, ge=1.0, le=30.0)
    overlap_seconds: float = Field(default=30.0, ge=0.0, le=300.0)
    evidence_min_score: float = Field(default=80.0, ge=0.0, le=100.0)
    template: str = "general"  # see templates.py: general | sprint | client | legal


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="MEETING_AGENT_",
        env_nested_delimiter="__",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    _toml_path: ClassVar[Path | None] = None

    ui_language: Language = "tr"
    data_dir: Path = Field(default_factory=default_data_dir)
    log_level: str = "INFO"
    whisper: WhisperSettings = Field(default_factory=WhisperSettings)
    llm: LLMSettings = Field(default_factory=LLMSettings)
    audio: AudioSettings = Field(default_factory=AudioSettings)
    analysis: AnalysisSettings = Field(default_factory=AnalysisSettings)

    @classmethod
    def settings_customise_sources(
        cls,
        settings_cls: type[BaseSettings],
        init_settings: PydanticBaseSettingsSource,
        env_settings: PydanticBaseSettingsSource,
        dotenv_settings: PydanticBaseSettingsSource,
        file_secret_settings: PydanticBaseSettingsSource,
    ) -> tuple[PydanticBaseSettingsSource, ...]:
        sources: list[PydanticBaseSettingsSource] = [init_settings, env_settings, dotenv_settings]
        toml_path = cls._toml_path
        if toml_path is not None and toml_path.is_file():
            sources.append(TomlConfigSettingsSource(settings_cls, toml_file=toml_path))
        return tuple(sources)

    @property
    def sessions_dir(self) -> Path:
        return self.data_dir / "sessions"


def load_settings(config_path: Path | str | None = None, **overrides: Any) -> Settings:
    """Build settings; ``config_path`` (or ``MEETING_AGENT_CONFIG``) selects the TOML file."""
    path = config_path or os.environ.get("MEETING_AGENT_CONFIG") or DEFAULT_CONFIG_FILE
    Settings._toml_path = Path(path)
    try:
        return Settings(**overrides)
    finally:
        Settings._toml_path = None
