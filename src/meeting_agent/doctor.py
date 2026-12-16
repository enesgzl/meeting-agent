"""Environment checks (Python, GPU, Ollama, optional dependencies)."""

from __future__ import annotations

import importlib.util
import platform
import shutil
import subprocess
from dataclasses import dataclass

import httpx

from meeting_agent.config import Settings


@dataclass
class Check:
    name: str
    ok: bool
    detail: str


def _module_check(module: str, extra: str) -> Check:
    found = importlib.util.find_spec(module) is not None
    hint = "" if found else f"pip install -e .[{extra}]"
    return Check(f"python: {module}", found, hint)


def _gpu_check() -> Check:
    smi = shutil.which("nvidia-smi")
    if not smi:
        return Check("gpu", False, "nvidia-smi not found (CPU only)")
    try:
        out = subprocess.run(
            [smi, "--query-gpu=name,memory.total", "--format=csv,noheader"],
            capture_output=True,
            text=True,
            timeout=10,
            check=True,
        ).stdout.strip()
    except (subprocess.SubprocessError, OSError) as exc:
        return Check("gpu", False, str(exc))
    return Check("gpu", bool(out), out)


def _ollama_check(settings: Settings) -> list[Check]:
    url = settings.llm.base_url
    try:
        version = httpx.get(f"{url}/api/version", timeout=3).json().get("version", "?")
        tags = httpx.get(f"{url}/api/tags", timeout=3).json().get("models", [])
    except (httpx.HTTPError, ValueError) as exc:
        return [Check("ollama server", False, f"{url} unreachable: {exc}")]
    names = {m.get("name") for m in tags} | {m.get("model") for m in tags}
    model = settings.llm.model
    has_model = model in names or f"{model}:latest" in names
    return [
        Check("ollama server", True, f"{url} (v{version})"),
        Check(f"ollama model {model}", has_model, "" if has_model else f"ollama pull {model}"),
    ]


def run_checks(settings: Settings) -> list[Check]:
    checks = [Check("python", True, f"{platform.python_version()} ({platform.system()})")]
    checks.append(_gpu_check())
    checks.extend(_ollama_check(settings))
    checks.append(_module_check("faster_whisper", "transcribe"))
    checks.append(_module_check("pyaudiowpatch", "audio"))
    checks.append(_module_check("streamlit", "ui"))
    return checks
