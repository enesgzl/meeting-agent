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
