from __future__ import annotations

import os
from datetime import date
from pathlib import Path

import pytest

from meeting_agent.cache import file_digest, save_model
from meeting_agent.config import load_settings
from meeting_agent.export import write_exports
from meeting_agent.library import (
    delete_session,
    edited_analysis,
    filter_sessions,
    list_sessions,
    load_analysis,
    sync_store,
)
from meeting_agent.pipeline import TRANSCRIPT_JSON
from meeting_agent.schemas import (
    ActionItem,
    Decision,
    MeetingAnalysis,
    Segment,
    Transcript,
)
from meeting_agent.store import Store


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
