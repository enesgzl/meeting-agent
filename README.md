# meeting-agent

Offline meeting & voice-note agent for Windows: records microphone + system audio,
transcribes locally with faster-whisper, and extracts summary, decisions and action items
with a local LLM via Ollama. No cloud APIs, no telemetry.

> Work in progress — full Turkish/English documentation, install steps, privacy notes and
> measured benchmarks arrive in milestone M6.

## Quick start (development)

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e ".[dev]"
meeting-agent doctor
pytest
```
