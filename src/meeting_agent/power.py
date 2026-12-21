"""Windows power management: keep the computer awake and the process at full speed.

Without this a laptop goes to sleep while everybody is just talking, and the recording
stops with it. Everything here is a no-op on other platforms.
"""

from __future__ import annotations

import sys
import threading
from collections.abc import Iterator
from contextlib import contextmanager

from meeting_agent.logging_utils import get_logger

log = get_logger("power")

_CONTINUOUS = 0x80000000
_SYSTEM_REQUIRED = 0x00000001
_DISPLAY_REQUIRED = 0x00000002


def _set_execution_state(flags: int) -> bool:
    import ctypes

    call = ctypes.windll.kernel32.SetThreadExecutionState
    call.argtypes, call.restype = [ctypes.c_uint32], ctypes.c_uint32
    return bool(call(flags))


@contextmanager
def keep_awake(*, display: bool = False) -> Iterator[None]:
    """Block idle sleep inside the ``with`` body.

    ``display`` also keeps the screen on. Laptops with Modern Standby may sleep soon after
    the screen turns off, so a recording asks for it. The request belongs to a thread and
    ends with it, hence the helper thread: the caller may enter and leave on different ones.
    """
    if sys.platform != "win32":
        yield
        return
    done = threading.Event()
    flags = _CONTINUOUS | _SYSTEM_REQUIRED | (_DISPLAY_REQUIRED if display else 0)

    def hold() -> None:
        if not _set_execution_state(flags):
            log.warning("could not block sleep")
        done.wait()
        _set_execution_state(_CONTINUOUS)

    thread = threading.Thread(target=hold, name="keep-awake", daemon=True)
    thread.start()
    try:
        yield
    finally:
        done.set()
        thread.join(2)


def full_speed() -> bool:
    """Opt out of Windows power throttling, which slows down processes without a window."""
    if sys.platform != "win32":
        return False
    import ctypes
    from ctypes import wintypes

    class State(ctypes.Structure):
        _fields_ = [
            ("Version", wintypes.ULONG),
            ("ControlMask", wintypes.ULONG),
            ("StateMask", wintypes.ULONG),
        ]

    execution_speed, power_throttling = 0x1, 4
    state = State(1, execution_speed, 0)  # controlled by us, and off
    kernel = ctypes.windll.kernel32
    kernel.GetCurrentProcess.restype = wintypes.HANDLE
    kernel.SetProcessInformation.argtypes = [
        wintypes.HANDLE,
        ctypes.c_int,
        ctypes.c_void_p,
        wintypes.DWORD,
    ]
    return bool(
        kernel.SetProcessInformation(
            kernel.GetCurrentProcess(), power_throttling, ctypes.byref(state), ctypes.sizeof(state)
        )
    )
