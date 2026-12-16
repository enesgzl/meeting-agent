"""Structured logging and per-stage timing.

Console output is human-readable (Rich); an optional JSON-lines file handler records the
same events with their structured fields (stage, seconds, ...) for later inspection.
"""

from __future__ import annotations

import json
import logging
import time
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

LOGGER_NAME = "meeting_agent"
_RESERVED = set(logging.makeLogRecord({}).__dict__) | {"message", "asctime"}


def get_logger(name: str | None = None) -> logging.Logger:
    return logging.getLogger(f"{LOGGER_NAME}.{name}" if name else LOGGER_NAME)


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "ts": datetime.fromtimestamp(record.created, UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "msg": record.getMessage(),
        }
        payload.update({k: v for k, v in record.__dict__.items() if k not in _RESERVED})
        if record.exc_info:
            payload["exc"] = self.formatException(record.exc_info)
        return json.dumps(payload, ensure_ascii=False, default=str)


def setup_logging(level: str = "INFO", json_file: Path | None = None) -> None:
    """``level`` applies to the console only; the JSON file always records INFO and above
    so stage timings and LLM call stats are kept even when the console is quiet."""
    from rich.logging import RichHandler

    console_level = logging.getLevelName(level.upper())
    root = get_logger()
    root.handlers.clear()
    root.propagate = False
    console = RichHandler(show_path=False, rich_tracebacks=True, markup=False)
    console.setFormatter(logging.Formatter("%(message)s"))
    console.setLevel(console_level)
    root.addHandler(console)
    file_level = logging.INFO
    if json_file is not None:
        json_file.parent.mkdir(parents=True, exist_ok=True)
        fh = logging.FileHandler(json_file, encoding="utf-8")
        fh.setFormatter(JsonFormatter())
        fh.setLevel(file_level)
        root.addHandler(fh)
    root.setLevel(min(console_level, file_level) if json_file else console_level)


@dataclass
class Timings:
    """Collects measured wall-clock seconds per stage (only measured values, never estimates)."""

    stages: dict[str, float] = field(default_factory=dict)

    @contextmanager
    def stage(
        self, name: str, logger: logging.Logger | None = None, **fields: Any
    ) -> Iterator[None]:
        log = logger or get_logger()
        log.info("stage start: %s", name, extra={"stage": name, "event": "start", **fields})
        t0 = time.perf_counter()
        try:
            yield
        finally:
            elapsed = time.perf_counter() - t0
            self.stages[name] = self.stages.get(name, 0.0) + elapsed
            log.info(
                "stage end: %s (%.2f s)",
                name,
                elapsed,
                extra={"stage": name, "event": "end", "seconds": round(elapsed, 3), **fields},
            )

    def as_dict(self) -> dict[str, float]:
        return {k: round(v, 3) for k, v in self.stages.items()}
