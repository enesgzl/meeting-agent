from pathlib import Path

import pytest
from pydantic import ValidationError

from meeting_agent.config import load_settings


@pytest.fixture(autouse=True)
def _isolate(monkeypatch, tmp_path):
    # Keep tests independent of the developer's env/.env/TOML.
    monkeypatch.chdir(tmp_path)
    for key in list(__import__("os").environ):
        if key.startswith("MEETING_AGENT_"):
            monkeypatch.delenv(key)


def test_defaults():
    s = load_settings()
    assert s.llm.model == "qwen2.5:3b"
    assert s.llm.num_ctx == 8192
    assert s.llm.keep_alive == "5m"
    assert s.whisper.language == "tr"
    assert s.whisper.vad_filter is True
    assert s.whisper.condition_on_previous_text is False
    assert s.ui_language == "tr"


def test_toml_file(tmp_path: Path):
    cfg = tmp_path / "custom.toml"
    cfg.write_text(
        '[llm]\nmodel = "qwen2.5:7b"\nnum_ctx = 4096\n[whisper]\nmodel_size = "medium"\n',
        encoding="utf-8",
    )
    s = load_settings(cfg)
    assert s.llm.model == "qwen2.5:7b"
    assert s.llm.num_ctx == 4096
    assert s.whisper.model_size == "medium"


def test_env_overrides_toml(tmp_path: Path, monkeypatch):
    cfg = tmp_path / "meeting_agent.toml"
    cfg.write_text('[llm]\nmodel = "from-toml"\n', encoding="utf-8")
    monkeypatch.setenv("MEETING_AGENT_LLM__MODEL", "from-env")
    assert load_settings().llm.model == "from-env"


def test_data_dir_configurable(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("MEETING_AGENT_DATA_DIR", str(tmp_path / "d"))
    s = load_settings()
    assert s.data_dir == tmp_path / "d"
    assert s.sessions_dir == tmp_path / "d" / "sessions"


@pytest.mark.parametrize("url", ["http://localhost:11434", "http://127.0.0.1:11434/"])
def test_llm_url_local_ok(url):
    assert load_settings(llm={"base_url": url}).llm.base_url.startswith("http")


def test_llm_url_remote_rejected():
    with pytest.raises(ValidationError, match="localhost"):
        load_settings(llm={"base_url": "https://api.example.com"})
