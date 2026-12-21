import sys
import threading

import pytest

from meeting_agent import power


@pytest.fixture
def calls(monkeypatch):
    seen = []
    monkeypatch.setattr(power.sys, "platform", "win32")
    monkeypatch.setattr(
        power,
        "_set_execution_state",
        lambda flags: seen.append((flags, threading.get_ident())) or True,
    )
    return seen


def test_keep_awake_is_released_on_the_thread_that_asked(calls):
    with pytest.raises(ValueError), power.keep_awake(display=True):
        raise ValueError
    (on, asked), (off, released) = calls
    assert on == 0x80000003 and off == 0x80000000
    assert asked == released != threading.get_ident()


def test_a_job_does_not_keep_the_screen_on(calls):
    with power.keep_awake():
        pass
    assert calls[0][0] == 0x80000001


def test_other_platforms_do_nothing(calls, monkeypatch):
    monkeypatch.setattr(power.sys, "platform", "linux")
    with power.keep_awake():
        assert not power.full_speed()
    assert calls == []


@pytest.mark.skipif(sys.platform != "win32", reason="Windows API")
def test_windows_accepts_the_requests():
    assert power.full_speed()
    assert power._set_execution_state(0x80000000)
