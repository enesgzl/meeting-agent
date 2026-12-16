import json
import logging

from meeting_agent.logging_utils import JsonFormatter, Timings


def test_timings_accumulate():
    timings = Timings()
    with timings.stage("a"):
        pass
    with timings.stage("a"):
        pass
    assert set(timings.as_dict()) == {"a"}
    assert timings.as_dict()["a"] >= 0.0


def test_json_formatter_includes_extra_fields():
    rec = logging.makeLogRecord({"msg": "hi", "levelname": "INFO", "name": "x"})
    rec.stage = "transcribe"
    rec.seconds = 1.25
    data = json.loads(JsonFormatter().format(rec))
    assert data["msg"] == "hi"
    assert data["stage"] == "transcribe"
    assert data["seconds"] == 1.25
