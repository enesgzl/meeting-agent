"""Background work that needs the GPU: one job at a time, visible to every open tab.

The UI only starts jobs and watches their state, so closing or reloading the page never
stops one. Whisper and the LLM do not fit into 4 GB of VRAM together, which is why there
is a single :attr:`Hub.gpu` lock for jobs, live recording and chat.
"""

from __future__ import annotations

import threading
import time
import uuid
from collections.abc import Callable
from dataclasses import asdict, dataclass, field
from pathlib import Path

from meeting_agent.config import Settings
from meeting_agent.export import write_exports
from meeting_agent.logging_utils import get_logger
from meeting_agent.power import keep_awake
from meeting_agent.schemas import Transcript, WindowAnalysis

log = get_logger("api")


class Busy(RuntimeError):
    """The GPU is taken by a recording, a job or a chat answer."""


class JobFailed(RuntimeError):
    """An expected failure; ``code`` is translated by the UI."""

    def __init__(self, code: str, detail: str = "") -> None:
        super().__init__(detail or code)
        self.code, self.detail = code, detail


@dataclass
class Job:
    kind: str  # upload | transcribe | analyze | finish
    session: str | None = None
    title: str = ""  # file name, shown until the meeting has a title
    id: str = field(default_factory=lambda: uuid.uuid4().hex[:12])
    status: str = "running"  # running | done | error
    stage: str = "starting"  # starting | transcribing | windows | supersede | summary | title
    done: float = 0.0
    total: float = 0.0
    summary: str = ""  # streamed while the LLM writes it
    error: str | None = None
    detail: str | None = None


class Hub:
    """Shared state. ``version`` grows with every change; the event stream watches it."""

    def __init__(self) -> None:
        self.gpu = threading.Lock()
        self.job: Job | None = None
        self.version = 0
        self._thread: threading.Thread | None = None

    def touch(self) -> None:
        self.version += 1

    def update(self, job: Job, **changes: object) -> None:
        for name, value in changes.items():
            setattr(job, name, value)
        self.touch()

    def snapshot(self) -> dict | None:
        return asdict(self.job) if self.job else None

    def take_gpu(self) -> None:
        if not self.gpu.acquire(blocking=False):
            raise Busy

    def start(self, job: Job, work: Callable[[Job], None], *, gpu_held: bool = False) -> Job:
        """Run ``work`` in the background; raises :class:`Busy` when the GPU is taken.

        ``gpu_held``: the caller already owns the lock and hands it over to the job."""
        if not gpu_held:
            self.take_gpu()
        self.job = job
        self.touch()

        def run() -> None:
            try:
                with keep_awake():
                    work(job)
                self.update(job, status="done")
            except JobFailed as exc:
                log.warning("job %s failed: %s", job.kind, exc)
                self.update(job, status="error", error=exc.code, detail=exc.detail)
            except Exception as exc:
                log.exception("job %s failed", job.kind)
                self.update(job, status="error", error="unexpected", detail=str(exc))
            finally:
                self.gpu.release()
                self.touch()

        self._thread = threading.Thread(target=run, name=f"job-{job.kind}", daemon=True)
        self._thread.start()
        return job

    def wait(self, timeout: float | None = None) -> None:
        if self._thread:
            self._thread.join(timeout)


def free_gpu(settings: Settings) -> None:
    """The LLM leaves the GPU before Whisper is loaded."""
    from meeting_agent.analyze.llm import OllamaClient

    llm = OllamaClient(settings.llm)
    if llm.loaded_models():
        llm.unload()


def progress(hub: Hub, job: Job) -> Callable[[float, float], None]:
    last = 0.0

    def report(done: float, total: float) -> None:
        nonlocal last
        now = time.monotonic()
        if now - last > 0.2 or done >= total:
            last = now
            hub.update(job, stage="transcribing", done=done, total=total)

    return report


def analyze(
    hub: Hub,
    job: Job,
    settings: Settings,
    transcript: Transcript,
    out_dir: Path,
    force: bool = False,
) -> None:
    from meeting_agent.analyze import AnalysisEvents, analyze_transcript
    from meeting_agent.analyze.llm import LLMError, OllamaClient

    client = OllamaClient(settings.llm)
    if not client.ping():
        raise JobFailed("ollama_down", settings.llm.base_url)
    hub.update(job, stage="windows", done=0, total=0, summary="")

    def window_done(_: WindowAnalysis, cached: bool) -> None:
        hub.update(job, done=job.done + 1)

    try:
        analysis, _ = analyze_transcript(
            transcript,
            settings,
            client,
            out_dir,
            events=AnalysisEvents(
                on_windows=lambda n: hub.update(job, total=n),
                on_window_done=window_done,
                on_stage=lambda name: hub.update(job, stage=name),
                on_summary_token=lambda piece: hub.update(job, summary=job.summary + piece),
            ),
            force=force,
        )
    except LLMError as exc:
        raise JobFailed("llm_failed", str(exc)) from exc
    write_exports(analysis, out_dir)
