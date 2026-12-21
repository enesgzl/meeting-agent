from typer.testing import CliRunner

from meeting_agent import __version__
from meeting_agent.cli import app

runner = CliRunner()


def test_version(tmp_path, monkeypatch):
    monkeypatch.setenv("MEETING_AGENT_DATA_DIR", str(tmp_path))
    result = runner.invoke(app, ["version"])
    assert result.exit_code == 0
    assert __version__ in result.output


def test_config_shows_json(tmp_path, monkeypatch):
    monkeypatch.setenv("MEETING_AGENT_DATA_DIR", str(tmp_path))
    result = runner.invoke(app, ["config"])
    assert result.exit_code == 0
    assert "qwen2.5:3b" in result.output


def test_unknown_template_is_refused(tmp_path, monkeypatch):
    monkeypatch.setenv("MEETING_AGENT_DATA_DIR", str(tmp_path / "data"))
    transcript = tmp_path / "transcript.txt"
    transcript.write_text("Ben: merhaba", encoding="utf-8")
    result = runner.invoke(app, ["analyze", str(transcript), "--template", "nope"])
    assert result.exit_code == 2
    assert "sprint" in result.output
