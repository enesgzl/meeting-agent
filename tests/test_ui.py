from __future__ import annotations

import os
from datetime import date
from pathlib import Path

import pytest

pytest.importorskip("streamlit")

from streamlit.testing.v1 import AppTest

from meeting_agent.cache import file_digest, save_model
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
from meeting_agent.store import Store
from meeting_agent.ui.sessions import (
    delete_session,
    edited_analysis,
    filter_sessions,
    list_sessions,
    load_analysis,
    sync_store,
)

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


def open_app(page: str = "home", session: str | None = None) -> AppTest:
    at = AppTest.from_file(str(APP), default_timeout=30)
    at.query_params["page"] = page
    if session:
        at.session_state["open_session"] = session
    at.run()
    assert not at.exception
    return at


def button(at: AppTest, key: str):
    return next(b for b in at.button if b.key == key)


def test_home_explains_the_app_to_a_new_user(data_dir):
    at = open_app()
    md = page_text(at)
    assert "Nasıl çalışır?" in md
    assert "Ollama kapalı" in md  # readiness check says what is missing
    assert "Son toplantılar" not in md
    button(at, "cta-upload").click().run()
    assert not at.exception
    assert at.session_state["page"] == "upload"
    assert "Dosya yükle" in page_text(at)


def test_home_shows_recent_work(data_dir):
    make_done_session(data_dir)
    at = open_app()
    assert "Son toplantılar" in page_text(at)
    button(at, "open-home-toplanti-1").click().run()
    assert not at.exception
    assert "Yayın salıya alındı." in page_text(at)


@pytest.mark.parametrize("lang", ["tr", "en"])
@pytest.mark.parametrize("page", ["home", "record", "upload", "meetings", "tasks"])
def test_every_page_renders(data_dir, monkeypatch, page, lang):
    monkeypatch.setenv("MEETING_AGENT_UI_LANGUAGE", lang)
    make_done_session(data_dir)
    at = open_app(page)
    assert "ui." not in "".join(b.label for b in at.button)  # no missing translation


def test_meeting_view_exports_edited_data(data_dir):
    make_done_session(data_dir)
    at = open_app("meetings", "toplanti-1")
    md = page_text(at)
    assert "Yayın salıya alındı." in md and "Raporu hazırla" in md
    labels = [b.label for b in at.get("download_button")]
    assert {"Markdown", "JSON", "Takvime ekle (.ics)"} <= set(labels)


def test_unknown_page_falls_back_to_home(data_dir):
    assert "Nasıl çalışır?" in page_text(open_app("../etc"))


def test_record_requires_consent(data_dir):
    at = open_app("record")
    start = next(b for b in at.button if "Kaydı başlat" in b.label)
    assert start.disabled
    at.checkbox[0].check().run()
    start = next(b for b in at.button if "Kaydı başlat" in b.label)
    assert not start.disabled


def test_language_switch_keeps_the_page(data_dir):
    make_done_session(data_dir)
    at = open_app("meetings", "toplanti-1")
    at.radio(key="opt_lang").set_value("en").run()
    assert not at.exception
    assert button(at, "back").label == "Back to meetings"
    assert "Yayın salıya alındı." in page_text(at)
    at.radio(key="opt_lang").set_value("tr").run()
    assert not at.exception
    assert button(at, "back").label == "Toplantılara dön"
    assert at.radio(key="opt_lang").value == "tr"


# --- sessions + store ---------------------------------------------------------------------


@pytest.fixture
def synced(data_dir):
    make_done_session(data_dir, "butce-1")
    make_done_session(data_dir, "yayin-2")
    settings = load_settings()
    store = Store.open(settings)
    sync_store(settings, store)
    return settings, store


def test_sync_imports_once_and_notices_reanalysis(synced, data_dir):
    settings, store = synced
    assert [x.task for x in store.tasks("butce-1")] == ["Raporu hazırla"]
    store.update_task(store.tasks("butce-1")[0].id, task="Bütçe raporu", status="done")
    sync_store(settings, store)
    path = data_dir / "sessions" / "butce-1" / "analysis.json"
    os.utime(path, (1, 1))  # as after a re-analysis
    sync_store(settings, store)
    assert [(x.task, x.status) for x in store.tasks("butce-1")] == [("Bütçe raporu", "done")]


def test_filter_by_tag_and_title(synced):
    settings, store = synced
    store.set_meeting("butce-1", user_title="Yıllık bütçe", user_tags="bütçe, ekip")
    store.set_meeting("yayin-2", user_tags="yayın, ekip")
    entries = list_sessions(settings, store)

    def names(query="", tags=()):
        return sorted(e.name for e in filter_sessions(entries, query, list(tags), "tr"))

    assert names() == ["butce-1", "yayin-2"]
    assert names("yıllık") == ["butce-1"]
    assert names("#yay") == ["yayin-2"]
    assert names(tags=["ekip"]) == ["butce-1", "yayin-2"]
    assert names(tags=["ekip", "bütçe"]) == ["butce-1"]


def test_edited_analysis_is_what_gets_exported(synced):
    settings, store = synced
    store.set_meeting("butce-1", user_title="Yeni başlık", user_tags="bütçe")
    task = store.tasks("butce-1")[0]
    store.update_task(task.id, due_date=date(2026, 12, 30), person="Ali")
    entry = next(e for e in list_sessions(settings, store) if e.name == "butce-1")
    out = edited_analysis(load_analysis(entry.path), entry.info, store)
    assert (out.title, out.tags) == ("Yeni başlık", ["bütçe"])
    item = out.action_items[0]
    assert (item.owner, item.due_date, item.status) == ("Ali", "2026-12-30", "open")


def test_meeting_date_changes_order_and_hides_time(synced):
    settings, store = synced
    store.set_meeting("butce-1", meeting_date=date(2020, 1, 2))
    entries = list_sessions(settings, store)
    assert [e.name for e in entries] == ["yayin-2", "butce-1"]
    assert not entries[1].has_time and entries[1].when.year == 2020


def test_delete_session_removes_only_that_meeting(synced, data_dir):
    settings, store = synced
    uploads = data_dir / "uploads"
    uploads.mkdir()
    mine, other = uploads / "ses.wav", uploads / "ses.mp3"
    mine.write_bytes(b"audio")
    other.write_bytes(b"another file, same stem")
    name = f"ses-{file_digest(mine)[:8]}"
    make_done_session(data_dir, name)
    sync_store(settings, store)
    delete_session(settings, store, name)
    assert not (data_dir / "sessions" / name).exists()
    assert not mine.exists() and other.exists()
    assert store.tasks(name) == [] and len(store.tasks()) == 2


@pytest.mark.parametrize("name", ["", ".", "..", "../uploads", "yok"])
def test_delete_session_refuses_other_paths(synced, data_dir, name):
    settings, store = synced
    (data_dir / "uploads").mkdir()
    with pytest.raises(ValueError):
        delete_session(settings, store, name)
    assert len(list_sessions(settings)) == 2 and (data_dir / "uploads").is_dir()


def test_task_editor_callback_saves_and_deletes(synced, monkeypatch):
    from meeting_agent.ui import tasks as page

    _, store = synced
    ids = [x.id for x in store.tasks()]
    state = {"ed": {"edited_rows": {0: {"status": "done"}}, "deleted_rows": [1]}}
    monkeypatch.setattr(page.st, "session_state", state)
    page.save_edits(store, ids, "ed", "all")
    assert [(x.id, x.status) for x in store.tasks()] == [(ids[0], "done")]
    assert state["ed-version-all"] == 1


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
