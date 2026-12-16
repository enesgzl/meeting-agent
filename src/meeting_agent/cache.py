"""Content-addressed cache helpers so re-running never repeats finished work."""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
from typing import Any, TypeVar

from pydantic import BaseModel

M = TypeVar("M", bound=BaseModel)


def file_digest(path: Path, chunk: int = 1 << 20) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        while block := f.read(chunk):
            h.update(block)
    return h.hexdigest()


def cache_key(*parts: Any) -> str:
    """Stable short key from JSON-serialisable parts (settings dumps, digests, ...)."""
    blob = json.dumps(parts, sort_keys=True, ensure_ascii=False, default=str)
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()[:16]


def atomic_write_text(path: Path, text: str) -> None:
    """Write via a temp file + rename so a crash never leaves a half-written file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    os.replace(tmp, path)


def save_model(path: Path, model: BaseModel) -> None:
    atomic_write_text(path, model.model_dump_json(indent=2))


def load_model(path: Path, cls: type[M], key: str | None = None) -> M | None:
    """Load a cached model; return None if missing, corrupt, or its cache_key differs."""
    if not path.is_file():
        return None
    try:
        obj = cls.model_validate_json(path.read_text(encoding="utf-8"))
    except ValueError:
        return None
    if key is not None and getattr(obj, "cache_key", None) != key:
        return None
    return obj
