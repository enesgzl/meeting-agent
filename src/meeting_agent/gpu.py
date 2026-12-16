"""GPU memory measurement via NVML (nvidia-ml-py). Everything here is optional.

On Windows (WDDM) NVML usually cannot report per-process memory, so we measure
*device-wide* used memory and report the delta against a baseline taken before the
model is loaded. Other GPU users (e.g. an Ollama model kept alive) distort this, so
callers should check for them first.
"""

from __future__ import annotations

import threading
from types import TracebackType
from typing import Any


def _nvml() -> Any | None:
    try:
        import pynvml
    except ImportError:
        return None
    try:
        pynvml.nvmlInit()
    except Exception:  # NVML missing / no NVIDIA driver
        return None
    return pynvml


def device_used_mib(index: int = 0) -> float | None:
    nvml = _nvml()
    if nvml is None:
        return None
    handle = nvml.nvmlDeviceGetHandleByIndex(index)
    return nvml.nvmlDeviceGetMemoryInfo(handle).used / (1024 * 1024)


class VramSampler:
    """Polls device used memory in a background thread and records the peak."""

    def __init__(self, interval_s: float = 0.1, index: int = 0) -> None:
        self.interval_s = interval_s
        self.index = index
        self.baseline_mib: float | None = None
        self.peak_mib: float | None = None
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._nvml = _nvml()

    @property
    def available(self) -> bool:
        return self._nvml is not None

    def _read(self) -> float:
        handle = self._nvml.nvmlDeviceGetHandleByIndex(self.index)
        return self._nvml.nvmlDeviceGetMemoryInfo(handle).used / (1024 * 1024)

    def _run(self) -> None:
        while not self._stop.is_set():
            used = self._read()
            self.peak_mib = used if self.peak_mib is None else max(self.peak_mib, used)
            self._stop.wait(self.interval_s)

    def __enter__(self) -> VramSampler:
        if self.available:
            self.baseline_mib = self._read()
            self.peak_mib = self.baseline_mib
            self._thread = threading.Thread(target=self._run, daemon=True)
            self._thread.start()
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        self._stop.set()
        if self._thread:
            self._thread.join()

    @property
    def peak_delta_mib(self) -> float | None:
        if self.baseline_mib is None or self.peak_mib is None:
            return None
        return self.peak_mib - self.baseline_mib
