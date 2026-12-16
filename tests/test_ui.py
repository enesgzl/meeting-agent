from __future__ import annotations

from pathlib import Path

import pytest

pytest.importorskip("streamlit")

from streamlit.testing.v1 import AppTest

from meeting_agent.cache import save_model
from meeting_agent.config import load_settings
from meeting_agent.export import write_exports
from meeting_agent.pipeline import TRANSCRIPT_JSON
from meeting_agent.schemas import (
    ActionItem,
    Decision,
    MeetingAnalysis,
    Segment,
    Transcript,
)
from meeting_agent.ui.sessions import list_sessions

APP = Path(__file__).parents[1] / "src" / "meeting_agent" / "ui" / "app.py"


@pytest.fixture
def data_dir(tmp_path, monkeypatch) -> Path:
    d = tmp_path / "data"
    monkeypatch.setenv("MEETING_AGENT_DATA_DIR", str(d))
    # no Ollama in tests: point at a closed local port so calls fail fast
    monkeypatch.setenv("MEETING_AGENT_LLM__BASE_URL", "http://127.0.0.1:9")
    monkeypatch.chdir(tmp_path)
    return d


def make_done_session(data_dir: Path, name: str = "toplanti-1") -> Path:
    sess = data_dir / "sessions" / name
    tr = Transcript(
        duration=120,
        segments=[
            Segment(start=0, end=5, text="Yayını salı yapalım.", speaker="Diğerleri"),
            Segment(start=6, end=9, text="Raporu ben hazırlarım.", speaker="Ben"),
        ],
    )
    save_model(sess / TRANSCRIPT_JSON, tr)
    analysis = MeetingAnalysis(
        summary="Yayın salıya alındı.",
        decisions=[Decision(text="Yayın salı", evidence_quote="Yayını salı yapalım", timestamp=0)],
        action_items=[
            ActionItem(task="Raporu hazırla", owner="Ben", evidence_quote="Raporu ben hazırlarım")
        ],
        windows=1,
        llm_calls=3,
        model="qwen2.5:3b",
    )
    save_model(sess / "analysis.json", analysis)
    write_exports(analysis, sess)
    return sess


def test_list_sessions(data_dir):
    make_done_session(data_dir)
    (data_dir / "sessions" / "empty-dir").mkdir()
    entries = list_sessions(load_settings())
    assert [e.name for e in entries] == ["toplanti-1"]
    e = entries[0]
    assert e.has_transcript and e.has_analysis and not e.recorded
    assert e.duration == 120


def test_app_renders_and_shows_session(data_dir):
    make_done_session(data_dir)
    at = AppTest.from_file(str(APP), default_timeout=30).run()
    assert not at.exception
    assert "Toplantı Asistanı" in at.title[0].value
    md = "\n".join(m.value for m in at.markdown)
    assert "Yayın salıya alındı." in md
    assert "Raporu hazırla" in md
    labels = [b.label for b in at.get("download_button")]
    assert any("Markdown" in x for x in labels) and any("JSON" in x for x in labels)


def test_record_requires_consent(data_dir):
    at = AppTest.from_file(str(APP), default_timeout=30).run()
    start = next(b for b in at.button if "Kaydı başlat" in b.label)
    assert start.disabled
    at.checkbox[0].check().run()
    start = next(b for b in at.button if "Kaydı başlat" in b.label)
    assert not start.disabled


def test_app_english(data_dir, monkeypatch):
    monkeypatch.setenv("MEETING_AGENT_UI_LANGUAGE", "en")
    at = AppTest.from_file(str(APP), default_timeout=30).run()
    assert not at.exception
    assert "Meeting Agent" in at.title[0].value
    assert any("Start recording" in b.label for b in at.button)
