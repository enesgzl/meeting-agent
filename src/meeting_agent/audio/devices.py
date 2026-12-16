"""Audio device discovery and stream backend (pyaudiowpatch, WASAPI).

Why pyaudiowpatch: it is a PortAudio fork that exposes WASAPI loopback devices directly
(``get_default_wasapi_loopback``), ships Windows wheels for current Python versions, and
uses PortAudio's callback API, so mic and loopback run on the same, well-tested stack.
Verified on the dev machine: default mic and default speaker loopback both captured
(48 kHz stereo). ``soundcard`` was also evaluated but adds a second, cffi-based audio
stack for no gain here.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, Protocol

DataCallback = Callable[[bytes], None]


@dataclass
class DeviceInfo:
    index: int
    name: str
    rate: int
    channels: int
    loopback: bool = False


class Stream(Protocol):
    def start(self) -> None: ...
    def stop(self) -> None: ...


class AudioBackend(Protocol):
    def find_mic(self, name: str | None) -> DeviceInfo: ...
    def find_loopback(self, name: str | None) -> DeviceInfo: ...
    def list_devices(self) -> list[DeviceInfo]: ...
    def open(self, device: DeviceInfo, on_data: DataCallback) -> Stream: ...
    def close(self) -> None: ...


class AudioDeviceError(RuntimeError):
    pass


class _PaStream:
    def __init__(self, stream: Any) -> None:
        self._s = stream

    def start(self) -> None:
        self._s.start_stream()

    def stop(self) -> None:
        try:
            self._s.stop_stream()
        finally:
            self._s.close()


class PyAudioBackend:
    FRAMES_PER_BUFFER = 1024

    def __init__(self) -> None:
        try:
            import pyaudiowpatch as pa
        except ImportError as exc:  # pragma: no cover - platform dependent
            raise AudioDeviceError(
                "pyaudiowpatch is not installed: pip install -e .[audio]"
            ) from exc
        self._pa_mod = pa
        self._pa = pa.PyAudio()
        try:
            self._wasapi = self._pa.get_host_api_info_by_type(pa.paWASAPI)
        except OSError as exc:  # pragma: no cover
            raise AudioDeviceError("WASAPI host API not available") from exc

    def _info(self, raw: dict, loopback: bool = False) -> DeviceInfo:
        return DeviceInfo(
            index=int(raw["index"]),
            name=str(raw["name"]),
            rate=int(raw["defaultSampleRate"]),
            channels=max(1, int(raw["maxInputChannels"])),
            loopback=loopback or bool(raw.get("isLoopbackDevice")),
        )

    def list_devices(self) -> list[DeviceInfo]:
        out = []
        for i in range(self._pa.get_device_count()):
            raw = self._pa.get_device_info_by_index(i)
            if raw["hostApi"] == self._wasapi["index"] and raw["maxInputChannels"] > 0:
                out.append(self._info(raw))
        return out

    def find_mic(self, name: str | None) -> DeviceInfo:
        if name is None:
            idx = self._wasapi["defaultInputDevice"]
            if idx < 0:
                raise AudioDeviceError("no default microphone")
            return self._info(self._pa.get_device_info_by_index(idx))
        for d in self.list_devices():
            if not d.loopback and name.lower() in d.name.lower():
                return d
        raise AudioDeviceError(f"microphone matching {name!r} not found")

    def find_loopback(self, name: str | None) -> DeviceInfo:
        if name is None:
            try:
                return self._info(self._pa.get_default_wasapi_loopback(), loopback=True)
            except (OSError, LookupError) as exc:
                raise AudioDeviceError("no default loopback device") from exc
        for raw in self._pa.get_loopback_device_info_generator():
            if name.lower() in str(raw["name"]).lower():
                return self._info(raw, loopback=True)
        raise AudioDeviceError(f"loopback device matching {name!r} not found")

    def open(self, device: DeviceInfo, on_data: DataCallback) -> Stream:
        pa = self._pa_mod

        def callback(in_data, frame_count, time_info, status):  # PortAudio thread
            on_data(in_data)
            return (None, pa.paContinue)

        stream = self._pa.open(
            format=pa.paInt16,
            channels=device.channels,
            rate=device.rate,
            input=True,
            input_device_index=device.index,
            frames_per_buffer=self.FRAMES_PER_BUFFER,
            stream_callback=callback,
            start=False,
        )
        return _PaStream(stream)

    def close(self) -> None:
        self._pa.terminate()
