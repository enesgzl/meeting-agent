"""State shared by the routes: preferences, the task store, the GPU hub, the recording."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any, Literal

from fastapi import HTTPException
from pydantic import BaseModel, ValidationError

from meeting_agent.api.jobs import Hub
from meeting_agent.api.live import LiveSession
from meeting_agent.cache import atomic_write_text
from meeting_agent.config import Settings
from meeting_agent.i18n import set_language
from meeting_agent.library import SessionEntry, list_sessions, sync_store
from meeting_agent.store import Store

WHISPER_SIZES = ["tiny", "base", "small", "medium", "large-v3-turbo"]


class Preferences(BaseModel):
    """Chosen in the UI, kept in ``data_dir/preferences.json``; they win over the TOML file."""

    ui_language: Literal["tr", "en"] | None = None
    whisper_model: str | None = None
    llm_model: str | None = None
    mic_device: str | None = None  # "" = system default


def error(status: int, code: str, detail: str = "") -> HTTPException:
    """The UI translates ``code``; ``detail`` is shown as it is."""
    return HTTPException(status, {"code": code, "detail": detail})


class State:
    def __init__(self, base: Settings, backend_factory: Callable | None, whisper: Any) -> None:
        self.base = base
        self.store = Store.open(base)
        self.hub = Hub()
        self.live: LiveSession | None = None
        self.backend_factory = backend_factory
        self.whisper = whisper  # transcriber factory, replaced in tests
        self._path = base.data_dir / "preferences.json"
        try:
            self.prefs = Preferences.model_validate_json(self._path.read_text(encoding="utf-8"))
        except (OSError, ValidationError):
            self.prefs = Preferences()
        set_language(self.settings().ui_language)

    def save_prefs(self, changes: Preferences) -> None:
        self.prefs = self.prefs.model_copy(update=changes.model_dump(exclude_unset=True))
        atomic_write_text(self._path, self.prefs.model_dump_json(indent=2))
        set_language(self.settings().ui_language)

    def settings(self) -> Settings:
        s = self.base.model_copy(deep=True)
        p = self.prefs
        s.ui_language = p.ui_language or s.ui_language
        s.whisper.model_size = p.whisper_model or s.whisper.model_size
        s.llm.model = p.llm_model or s.llm.model
        if p.mic_device is not None:
            s.audio.mic_device = p.mic_device or None
        return s

    def entries(self) -> list[SessionEntry]:
        """Finished meetings; the one being recorded is not listed yet."""
        settings = self.settings()
        sync_store(settings, self.store)
        live = self.live.name if self.live else None
        return [e for e in list_sessions(settings, self.store) if e.name != live]

    def entry(self, name: str) -> SessionEntry:
        found = next((e for e in self.entries() if e.name == name), None)
        if found is None:
            raise error(404, "not_found")
        return found

    def titles(self) -> dict[str, str]:
        lang = self.settings().ui_language
        return {e.name: e.title(lang) for e in self.entries()}

    def open_backend(self) -> Any:
        if self.backend_factory:
            return self.backend_factory()
        from meeting_agent.audio.devices import PyAudioBackend

        return PyAudioBackend()


def ollama_models(base_url: str) -> list[str] | None:
    """Installed chat models, or None when Ollama does not answer."""
    import httpx

    try:
        with httpx.Client(base_url=base_url, timeout=2) as c:
            models = c.get("/api/tags").json().get("models", [])
    except (httpx.HTTPError, ValueError):
        return None
    return sorted(m["name"] for m in models if "embedding" not in (m.get("capabilities") or []))


def whisper_cached(settings: Settings) -> bool:
    """Whether the chosen model is on disk; False also when faster-whisper is missing."""
    try:
        from faster_whisper.utils import download_model
    except ImportError:
        return False
    root = settings.whisper.download_root
    try:
        path = download_model(
            settings.whisper.model_size,
            local_files_only=True,
            cache_dir=str(root) if root else None,
        )
    except Exception:  # huggingface_hub raises several types for "not in the cache"
        return False
    return (Path(path) / "model.bin").is_file()
