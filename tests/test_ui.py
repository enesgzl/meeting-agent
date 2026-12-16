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


def page_text(at: AppTest) -> str:
    return "\n".join(m.value for m in at.markdown)


def test_app_renders_and_shows_session(data_dir):
    make_done_session(data_dir)
    at = AppTest.from_file(str(APP), default_timeout=30).run()
    assert not at.exception
    assert "Toplantı Asistanı" in page_text(at)
    md = page_text(at)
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
    assert "Meeting Agent" in page_text(at)
    assert any("Start recording" in b.label for b in at.button)


def test_language_switch_applies_in_one_run(data_dir):
    make_done_session(data_dir)
    at = AppTest.from_file(str(APP), default_timeout=30).run()
    assert any("Kaydı başlat" in b.label for b in at.button)
    at.radio(key="opt_lang").set_value("en").run()
    assert not at.exception
    assert any("Start recording" in b.label for b in at.button)
    assert "Meeting Agent" in page_text(at)
    at.radio(key="opt_lang").set_value("tr").run()
    assert not at.exception
    assert any("Kaydı başlat" in b.label for b in at.button)
    assert at.radio(key="opt_lang").value == "tr"


def test_same_meeting_in_two_tabs_has_unique_keys(data_dir):
    # regression: StreamlitDuplicateElementKey when the last recording was also the
    # meeting selected in the meetings tab
    sess = make_done_session(data_dir)
    at = AppTest.from_file(str(APP), default_timeout=30)
    at.session_state["last_session"] = str(sess)
    at.session_state["file_session"] = str(sess)
    at.run()
    assert not at.exception
    keys = [b.key for b in at.get("download_button")]
    assert len(keys) == len(set(keys)) and len(keys) >= 6


def test_components_escape_content():
    from meeting_agent.ui import components as ui

    seg = Segment(start=3, end=4, text="<script>x</script> bütçe", speaker="Ben")
    html = ui.transcript_html([seg], "bütçe")
    assert "<script>" not in html and "&lt;script&gt;" in html
    assert "<mark>bütçe</mark>" in html
    assert ui.transcript_html([seg], "yok-böyle-bir-şey") == ""


def test_cli_theme_matches_streamlit_config():
    """`meeting-agent ui` flags and .streamlit/config.toml must describe the same theme."""
    import tomllib

    from meeting_agent.ui.theme import SERVER, THEME

    config = tomllib.loads(
        (Path(__file__).parents[1] / ".streamlit" / "config.toml").read_text("utf-8")
    )
    for key, value in {**SERVER, **THEME}.items():
        node = config
        for part in key.split("."):
            node = node[part]
        assert str(node).lower() == value.lower(), key


def test_bundled_fonts_exist():
    fonts = Path(__file__).parents[1] / "src" / "meeting_agent" / "ui" / "static" / "fonts"
    from meeting_agent.ui import components as ui

    for name in ("inter-latin", "inter-latin-ext", "jakarta-latin", "jetbrains-mono-latin"):
        assert (fonts / f"{name}.woff2").is_file()
        assert f"app/static/fonts/{name}.woff2" in ui.CSS


def test_summary_box_stays_one_html_block():
    from meeting_agent.ui import components as ui

    html = ui.summary_box("**Konuşulanlar:** bütçe\n\nKararlar:\n- <b>A</b>\n- B", "Özet")
    assert "\n" not in html
    assert "**" not in html
    assert "• &lt;b&gt;A&lt;/b&gt;<br>• B" in html
