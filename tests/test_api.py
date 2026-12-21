from __future__ import annotations

import io
import time
import wave

import numpy as np
import pytest

pytest.importorskip("fastapi")

from fastapi.testclient import TestClient

from conftest import write_wav
from meeting_agent.api.app import create_app
from meeting_agent.schemas import MeetingAnalysis
from meeting_agent.transcribe.whisper import WhisperTranscriber
from test_audio import FakeBackend
from test_library import make_done_session
from test_session import make_session


@pytest.fixture
def app(settings, fake_factory):
    settings.llm.base_url = "http://127.0.0.1:9"  # closed port: no Ollama in tests
    return create_app(
        settings,
        backend_factory=FakeBackend,
        whisper_factory=lambda: WhisperTranscriber(settings.whisper, model_factory=fake_factory),
    )


@pytest.fixture
def client(app):
    with TestClient(app, base_url="http://127.0.0.1:8501") as c:
        yield c


@pytest.fixture
def analyzed(monkeypatch):
    """The LLM step answers at once."""
    monkeypatch.setattr("meeting_agent.analyze.llm.OllamaClient.ping", lambda self: True)

    def fake(transcript, settings, client, out_dir, events=None, force=False):
        events.on_windows(1)
        events.on_summary_token("Özet.")
        analysis = MeetingAnalysis(
            title="Rapor", summary="Özet.", template=settings.analysis.template
        )
        (out_dir / "analysis.json").write_text(analysis.model_dump_json(), encoding="utf-8")
        return analysis, False

    monkeypatch.setattr("meeting_agent.analyze.analyze_transcript", fake)


def job(client):
    hub = client.app.state.meeting.hub
    hub.wait(20)
    return hub.job


# --- who may talk to the server --------------------------------------------------------------


@pytest.mark.parametrize(
    "headers",
    [
        {"host": "evil.example"},  # DNS rebinding
        {"origin": "https://evil.example"},
        {"origin": "http://127.0.0.1:3000"},  # another local server
        {"sec-fetch-site": "cross-site"},
    ],
)
def test_foreign_requests_are_refused(client, headers):
    assert client.get("/api/meetings", headers=headers).status_code == 403
    r = client.post("/api/recording", json={"consent": True}, headers=headers)
    assert r.status_code == 403
    assert client.app.state.meeting.live is None


def test_own_page_is_allowed(client):
    headers = {"origin": "http://127.0.0.1:8501", "sec-fetch-site": "same-origin"}
    r = client.get("/api/meetings", headers=headers)
    assert r.status_code == 200 and "default-src 'self'" in r.headers["content-security-policy"]


def test_files_outside_the_web_folder_are_not_served(client):
    for path in ("/../config.py", "/..%2fconfig.py", "/%2e%2e/config.py"):
        assert "class Settings" not in client.get(path).text


# --- settings ---------------------------------------------------------------------------------


def test_settings_survive_a_restart(client, settings):
    r = client.patch("/api/settings", json={"ui_language": "en", "whisper_model": "small"})
    assert r.json()["language"] == "en"
    again = create_app(settings).state.meeting.settings()
    assert (again.ui_language, again.whisper.model_size) == ("en", "small")
    bad = client.patch("/api/settings", json={"whisper_model": "../x"})
    assert bad.status_code == 422


def test_health_reports_missing_ollama(client):
    s = client.get("/api/health").json()
    assert s["ollama"] is False and s["llm_ready"] is False


# --- meetings and tasks --------------------------------------------------------------------------


def test_meeting_edit_and_export(client, settings):
    make_done_session(settings.data_dir)
    assert [m["id"] for m in client.get("/api/meetings").json()] == ["toplanti-1"]
    m = client.get("/api/meetings/toplanti-1").json()
    assert m["analysis"]["summary"] == "Yayın salıya alındı."
    assert m["tasks"][0]["task"] == "Raporu hazırla"

    changes = {"title": "Yayın planı", "tags": ["#Yayın"], "date": "2026-12-01"}
    m = client.patch("/api/meetings/toplanti-1", json=changes).json()
    assert (m["title"], m["tags"], m["when"][:10]) == ("Yayın planı", ["yayın"], "2026-12-01")

    task = m["tasks"][0]["id"]
    edit = {"status": "done", "due_date": "2026-12-05"}
    assert client.patch(f"/api/tasks/{task}", json=edit).status_code == 204
    md = client.get("/api/meetings/toplanti-1/export/md")
    assert "# Yayın planı" in md.text and "✅" in md.text
    assert md.headers["content-disposition"].startswith("attachment")
    assert client.get("/api/meetings/toplanti-1/export/exe").status_code == 422


def test_tasks_can_be_added_and_removed(client):
    assert client.post("/api/tasks", json={"task": " "}).status_code == 422
    new = client.post("/api/tasks", json={"task": "Ara", "due_date": "2026-12-25"}).json()["id"]
    assert "DTSTART;VALUE=DATE:20261225" in client.get("/api/tasks.ics").text
    assert client.patch(f"/api/tasks/{new}", json={"status": "later"}).status_code == 422
    assert client.patch(f"/api/tasks/{new}", json={"due_date": "yarın"}).status_code == 422
    client.delete(f"/api/tasks/{new}")
    assert client.get("/api/tasks").json() == []
    client.post(f"/api/tasks/{new}/restore")
    assert client.get("/api/tasks").json()[0]["task"] == "Ara"


def test_delete_meeting(client, settings):
    path = make_done_session(settings.data_dir)
    assert client.delete("/api/meetings/yok").status_code == 404
    assert client.delete("/api/meetings/toplanti-1").status_code == 204
    assert not path.exists()


# --- audio ------------------------------------------------------------


def test_player_audio_mixes_both_channels(client, settings):
    make_session(settings.sessions_dir)
    base = "/api/meetings/20261216-100000"
    r = client.get(f"{base}/audio", headers={"range": "bytes=0-99"})
    assert r.status_code == 206 and len(r.content) == 100  # seeking works
    with wave.open(io.BytesIO(client.get(f"{base}/audio").content)) as w:
        data = np.frombuffer(w.readframes(w.getnframes()), dtype="<i2").astype(int)
        assert w.getnframes() == 20 * 16000
    # system is silent in the first half, both speak in the second
    assert np.abs(data[160000:]).max() > 1.8 * np.abs(data[:160000]).max()

    lanes = client.get(f"{base}/waveform").json()
    assert set(lanes) == {"mic", "system"}
    assert max(lanes["system"][:290]) == 0 and min(lanes["system"][310:]) > 0.9


# --- jobs ------------------------------------------------------------


def test_upload_runs_to_a_finished_meeting(client, tmp_path, analyzed):
    audio = write_wav(tmp_path / "a.wav", 10).read_bytes()
    params = {"filename": "../../görüşme.wav", "template": "client", "date": "2026-12-01"}
    r = client.post("/api/uploads", params=params, content=audio)
    assert r.status_code == 202
    done = job(client)
    assert (done.status, done.summary) == ("done", "Özet.")
    m = client.get(f"/api/meetings/{done.session}").json()
    assert (m["title"], m["template"], m["when"][:10]) == ("Rapor", "client", "2026-12-01")
    assert m["has_audio"] and len(m["segments"]) == 2
    uploads = client.app.state.meeting.base.data_dir / "uploads"
    assert [f.name for f in uploads.iterdir()] == ["görüşme.wav"]


def test_transcript_is_kept_when_ollama_is_down(client, tmp_path):
    audio = write_wav(tmp_path / "a.wav", 10).read_bytes()
    client.post("/api/uploads", params={"filename": "a.wav"}, content=audio)
    done = job(client)
    assert (done.status, done.error) == ("error", "ollama_down")
    assert client.get("/api/meetings").json()[0]["state"] == "transcript"
    assert not client.app.state.meeting.hub.gpu.locked()


def test_unreadable_upload_reports_an_error(client):
    assert client.post("/api/uploads", params={"filename": "a.exe"}).status_code == 422
    client.post("/api/uploads", params={"filename": "a.mp3"}, content=b"not audio")
    assert job(client).error == "file_failed"


def test_recording_from_start_to_analysis(client, analyzed):
    assert client.post("/api/recording", json={}).status_code == 422  # consent
    r = client.post("/api/recording", json={"consent": True, "template": "sprint"})
    assert r.status_code == 201
    name, live = r.json()["session"], client.app.state.meeting.live
    tone = (np.sin(np.arange(48000) / 20) * 9000).astype("<i2").repeat(2).tobytes()
    live.backend.callbacks["mic"](tone)
    deadline = time.monotonic() + 5  # the recorder handles audio on its own thread
    while live.snapshot()["mic_peak"] < 0.1:
        assert time.monotonic() < deadline
        time.sleep(0.02)

    # one GPU: nothing else may start, and the meeting is not listed yet
    assert client.post("/api/recording", json={"consent": True}).status_code == 409
    busy = client.post("/api/uploads", params={"filename": "a.wav"}, content=b"x")
    assert busy.json()["detail"]["code"] == "recording"
    assert client.get("/api/meetings").json() == []

    assert client.post("/api/recording/stop").status_code == 202
    assert job(client).status == "done"
    m = client.get(f"/api/meetings/{name}").json()
    assert m["template"] == "sprint" and m["segments"][0]["channel"] == "mic"
    assert client.post("/api/recording/stop").status_code == 409


def test_missing_microphone_frees_the_gpu(client, monkeypatch):
    from meeting_agent.audio.devices import AudioDeviceError

    def broken(self, name):
        raise AudioDeviceError("no default microphone")

    monkeypatch.setattr(FakeBackend, "find_mic", broken)
    r = client.post("/api/recording", json={"consent": True})
    assert r.status_code == 503 and r.json()["detail"]["code"] == "no_device"
    assert not client.app.state.meeting.hub.gpu.locked()


def test_chat_streams_and_releases_the_gpu(client, settings, monkeypatch):
    make_done_session(settings.data_dir)
    monkeypatch.setattr(
        "meeting_agent.analyze.llm.OllamaClient.stream",
        lambda self, messages, **kw: iter(["Salı ", "günü."]),
    )
    r = client.post("/api/meetings/toplanti-1/chat", json={"question": "Yayın ne zaman?"})
    assert r.text == "Salı günü."
    assert not client.app.state.meeting.hub.gpu.locked()


def test_chat_without_ollama(client, settings):
    make_done_session(settings.data_dir)
    r = client.post("/api/meetings/toplanti-1/chat", json={"question": "Ne zaman?"})
    assert r.status_code == 502 and r.json()["detail"]["code"] == "llm_failed"
    assert not client.app.state.meeting.hub.gpu.locked()
