"""FastAPI application: JSON routes, the event stream and the built React files.

It listens on 127.0.0.1 only, but any web page open in the same browser can still send
requests to localhost. :func:`local_only` therefore rejects foreign hosts (DNS rebinding)
and requests that come from another site.
"""

from __future__ import annotations

import asyncio
import json
import queue
import threading
from collections.abc import AsyncIterator, Callable, Iterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, Literal
from urllib.parse import quote

from fastapi import FastAPI, Request, Response
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from pydantic import BaseModel, Field

from meeting_agent import __version__
from meeting_agent.api import media, views
from meeting_agent.api.jobs import Busy, Job, JobFailed, analyze, free_gpu, progress
from meeting_agent.api.live import LiveSession
from meeting_agent.api.state import (
    WHISPER_SIZES,
    Preferences,
    State,
    error,
    ollama_models,
    whisper_cached,
)
from meeting_agent.config import Settings
from meeting_agent.export import format_date, to_markdown
from meeting_agent.ics import to_ics
from meeting_agent.library import (
    delete_session,
    edited_analysis,
    load_analysis,
    load_transcript,
)
from meeting_agent.logging_utils import get_logger
from meeting_agent.templates import TEMPLATES, apply_template

log = get_logger("api")

WEB_DIR = Path(__file__).parents[1] / "web"
AUDIO_TYPES = {".wav", ".mp3", ".m4a", ".flac", ".ogg", ".webm", ".mp4"}
LOCAL_NAMES = {"127.0.0.1", "localhost"}
CSP = (
    "default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; "
    "frame-ancestors 'none'; base-uri 'none'; form-action 'self'"
)


class RecordingRequest(BaseModel):
    template: str = "general"
    terms: str = Field(default="", max_length=500)
    consent: bool = False


class MeetingPatch(BaseModel):
    title: str | None = Field(default=None, max_length=100)
    tags: list[str] | None = None
    date: str | None = None


class AnalyzeRequest(BaseModel):
    template: str | None = None
    force: bool = True


class ChatMessage(BaseModel):
    role: Literal["user", "assistant"]
    content: str


class ChatRequest(BaseModel):
    question: str = Field(min_length=1, max_length=2000)
    history: list[ChatMessage] = Field(default_factory=list)


class TaskBody(BaseModel):
    task: str | None = None
    person: str | None = None
    due_date: str | None = None
    status: Literal["open", "doing", "done"] | None = None
    session: str | None = None


def create_app(
    settings: Settings,
    *,
    backend_factory: Callable | None = None,
    whisper_factory: Any = None,
) -> FastAPI:
    state = State(settings, backend_factory, whisper_factory)
    hub, store = state.hub, state.store

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        yield
        if state.live:  # Ctrl+C while recording: keep the audio, analyze it another time
            log.warning("server stopped during a recording; the audio was saved")
            await asyncio.to_thread(state.live.stop_audio)

    app = FastAPI(title="meeting-agent", version=__version__, lifespan=lifespan, docs_url=None)
    app.state.meeting = state

    @app.middleware("http")
    async def local_only(request: Request, call_next: Callable) -> Response:
        host = request.headers.get("host", "")
        origin = request.headers.get("origin")
        if (
            host.rsplit(":", 1)[0] not in LOCAL_NAMES
            or (
                request.headers.get("sec-fetch-site") == "cross-site"
                and request.url.path.startswith("/api/")
            )
            or (origin is not None and origin != f"http://{host}")
        ):
            return JSONResponse({"detail": {"code": "forbidden"}}, status_code=403)
        response = await call_next(request)
        response.headers["Content-Security-Policy"] = CSP
        response.headers["X-Content-Type-Options"] = "nosniff"
        return response

    @app.exception_handler(Busy)
    async def busy(_: Request, __: Busy) -> JSONResponse:
        code = "recording" if state.live else "busy"
        return JSONResponse({"detail": {"code": code}}, status_code=409)

    # --- status and settings ------------------------------------------------------------

    @app.get("/api/status")
    def status() -> dict:
        s = state.settings()
        return {
            "version": __version__,
            "language": s.ui_language,
            "whisper_model": s.whisper.model_size,
            "whisper_models": list(dict.fromkeys([*WHISPER_SIZES, s.whisper.model_size])),
            "llm_model": s.llm.model,
            "mic_device": s.audio.mic_device or "",
            "data_dir": str(s.data_dir),
            "templates": list(TEMPLATES),
        }

    @app.get("/api/health")
    def health() -> dict:
        """What is installed and running. Apart from the status, because it can take seconds
        (imports faster-whisper, waits for Ollama) and the page should not wait for it."""
        s = state.settings()
        models = ollama_models(s.llm.base_url)
        return {
            "whisper_ready": whisper_cached(s),
            "ollama": models is not None,
            "llm_models": models or [],
            "llm_ready": models is not None and s.llm.model in models,
        }

    @app.patch("/api/settings")
    def change_settings(body: Preferences) -> dict:
        known = {*WHISPER_SIZES, state.base.whisper.model_size}
        if body.whisper_model and body.whisper_model not in known:
            raise error(422, "invalid")
        state.save_prefs(body)
        return status()

    @app.get("/api/devices")
    def devices() -> dict:
        from meeting_agent.audio.devices import AudioDeviceError

        empty: dict[str, Any] = {"microphones": [], "default": None}
        if state.live:
            return empty
        try:
            backend = state.open_backend()
        except AudioDeviceError:
            return empty
        try:
            names = [d.name for d in backend.list_devices() if not d.loopback]
            return {
                "microphones": list(dict.fromkeys(names)),
                "default": backend.find_mic(None).name,
            }
        except AudioDeviceError:
            return empty
        finally:
            backend.close()

    @app.get("/api/events")
    async def events(request: Request) -> StreamingResponse:
        async def stream() -> AsyncIterator[str]:
            version, sent, session, idle = -1, 0, None, 0.0
            while not await request.is_disconnected():
                live = state.live
                if (live.name if live else None) != session:
                    session, sent = (live.name if live else None), 0
                if live or hub.version != version or idle >= 15:
                    version, idle = hub.version, 0.0
                    lines = live.segments[sent:] if live else []
                    data = {
                        "job": hub.snapshot(),
                        "live": live.snapshot() if live else None,
                        "from": sent,  # 0 = a new list; the tab may have reconnected
                        "lines": [views.line(x) for x in lines],
                    }
                    sent += len(lines)
                    yield f"data: {json.dumps(data, ensure_ascii=False)}\n\n"
                await asyncio.sleep(0.2)
                idle += 0.2

        return StreamingResponse(
            stream(), media_type="text/event-stream", headers={"Cache-Control": "no-store"}
        )

    # --- meetings -----------------------------------------------------------------------

    @app.get("/api/meetings")
    def meetings() -> list[dict]:
        entries = state.entries()
        n_open = views.open_tasks(store)
        lang = state.settings().ui_language
        return [views.meeting_row(e, lang, n_open[e.name]) for e in entries]

    @app.get("/api/meetings/{name}")
    def meeting(name: str) -> dict:
        return views.meeting_detail(state.entry(name), state.settings(), store)

    @app.patch("/api/meetings/{name}")
    def edit_meeting(name: str, body: MeetingPatch) -> dict:
        entry = state.entry(name)
        changes: dict[str, Any] = {}
        if body.title and body.title.strip():
            changes["user_title"] = body.title.strip()
        if body.tags is not None:
            changes["user_tags"] = body.tags
        if body.date and (day := _day(body.date)) != entry.when.date():
            changes["meeting_date"] = day
        if changes:
            store.set_meeting(name, **changes)
        return meeting(name)

    @app.delete("/api/meetings/{name}", status_code=204)
    def remove_meeting(name: str) -> None:
        state.entry(name)
        if hub.job and hub.job.status == "running" and hub.job.session == name:
            raise Busy
        try:
            delete_session(state.settings(), store, name)
        except OSError as exc:  # open in a player, for example
            raise error(409, "delete_failed", str(exc)) from exc

    @app.get("/api/meetings/{name}/audio")
    def audio(name: str) -> FileResponse:
        path = media.playback_file(state.settings(), state.entry(name).path)
        if path is None:
            raise error(404, "no_audio")
        return FileResponse(path)

    @app.get("/api/meetings/{name}/waveform")
    def waveform(name: str) -> dict:
        entry = state.entry(name)
        return media.waveform(state.settings(), entry.path, entry.duration or 0.0)

    @app.get("/api/meetings/{name}/export/{kind}")
    def export(name: str, kind: Literal["md", "json", "txt", "ics"]) -> Response:
        entry, s = state.entry(name), state.settings()
        title = entry.title(s.ui_language)
        if kind == "ics":
            return _download(to_ics(store.tasks(name), {name: title}), f"{name}.ics")
        if kind == "txt":
            transcript = load_transcript(entry.path)
            if transcript is None:
                raise error(404, "not_found")
            return _download(transcript.render() + "\n", f"{name}.txt")
        raw = load_analysis(entry.path)
        if raw is None:
            raise error(404, "not_found")
        analysis = edited_analysis(raw, entry.info, store)
        if kind == "json":
            return _download(analysis.model_dump_json(indent=2), f"{name}.json")
        day = format_date(entry.when, s.ui_language)
        if not entry.has_time:
            day = day.rsplit(",", 1)[0]
        return _download(to_markdown(analysis, title=title, date=day), f"{name}.md")

    @app.post("/api/meetings/{name}/analyze", status_code=202)
    def reanalyze(name: str, body: AnalyzeRequest) -> dict:
        entry = state.entry(name)
        template = _template(body.template or entry.info.template)
        chosen = apply_template(state.settings(), template, entry.info.terms)

        def work(job: Job) -> None:
            transcript = load_transcript(entry.path)
            if transcript is None:  # recorded, but never transcribed
                from meeting_agent.transcribe.session import build_session_transcript

                free_gpu(chosen)
                hub.update(job, stage="transcribing")
                transcript, _ = build_session_transcript(entry.path, chosen, factory=state.whisper)
            if not transcript.segments:
                raise JobFailed("no_speech")
            analyze(hub, job, chosen, transcript, entry.path, force=body.force)

        hub.start(Job("analyze", name, entry.title(chosen.ui_language)), work)
        store.set_meeting(name, template=template)
        return {"job": hub.snapshot()}

    @app.post("/api/meetings/{name}/chat")
    def chat(name: str, body: ChatRequest) -> StreamingResponse:
        from meeting_agent.analyze.chat import ask
        from meeting_agent.analyze.llm import LLMError

        entry, s = state.entry(name), state.settings()
        transcript = load_transcript(entry.path)
        if transcript is None:
            raise error(404, "not_found")
        hub.take_gpu()
        pieces: queue.Queue[str | Exception | None] = queue.Queue()

        def produce() -> None:
            """Owns the GPU lock, so it is released even when the tab is closed."""
            history = [m.model_dump() for m in body.history]
            try:
                for piece in ask(body.question, history, transcript, load_analysis(entry.path), s):
                    pieces.put(piece)
            except Exception as exc:
                log.error("chat failed: %s", exc)
                pieces.put(exc)
            finally:
                hub.gpu.release()
                pieces.put(None)

        threading.Thread(target=produce, name="chat", daemon=True).start()
        first = pieces.get()  # shows whether Ollama answers at all
        if isinstance(first, Exception):
            code = "llm_failed" if isinstance(first, LLMError) else "unexpected"
            raise error(502, code, str(first))

        def answer() -> Iterator[str]:
            piece = first
            while isinstance(piece, str):
                yield piece
                piece = pieces.get()

        return StreamingResponse(answer(), media_type="text/plain; charset=utf-8")

    # --- upload and recording -------------------------------------------------------------

    @app.post("/api/uploads", status_code=202)
    async def upload(
        request: Request, filename: str, template: str = "general", terms: str = "", date: str = ""
    ) -> dict:
        """The request body is the file itself, written to disk as it arrives."""
        name = Path(filename.replace("\\", "/")).name
        if Path(name).suffix.lower() not in AUDIO_TYPES:
            raise error(422, "file_type")
        key, day, terms = _template(template), _day(date) if date else None, terms.strip()
        hub.take_gpu()
        folder = state.base.data_dir / "uploads"
        part = folder / f"{name}.part"
        try:
            folder.mkdir(parents=True, exist_ok=True)
            with part.open("wb") as f:
                async for chunk in request.stream():
                    await asyncio.to_thread(f.write, chunk)
            path = folder / name
            part.replace(path)
        except BaseException:  # includes a closed tab
            part.unlink(missing_ok=True)
            hub.gpu.release()
            raise
        chosen = apply_template(state.settings(), key, terms)

        def work(job: Job) -> None:
            from meeting_agent.pipeline import transcribe_file

            free_gpu(chosen)
            try:
                transcript, out_dir, _ = transcribe_file(
                    path, chosen, progress=progress(hub, job), transcriber_factory=state.whisper
                )
            except (OSError, ValueError, RuntimeError) as exc:
                log.exception("upload failed")
                raise JobFailed("file_failed", str(exc)) from exc
            store.set_meeting(out_dir.name, template=key, terms=terms or None)
            if day:
                store.set_meeting(out_dir.name, meeting_date=day)
            hub.update(job, session=out_dir.name)
            if not transcript.segments:
                raise JobFailed("no_speech")
            analyze(hub, job, chosen, transcript, out_dir)

        hub.start(Job("upload", title=name), work, gpu_held=True)
        return {"job": hub.snapshot()}

    @app.post("/api/recording", status_code=201)
    def start_recording(body: RecordingRequest) -> dict:
        from meeting_agent.audio.devices import AudioDeviceError

        if not body.consent:
            raise error(422, "consent")
        key, terms = _template(body.template), body.terms.strip()
        hub.take_gpu()  # held until the finishing job ends
        backend = None
        try:
            chosen = apply_template(state.settings(), key, terms)
            free_gpu(chosen)
            backend = state.open_backend()
            live = LiveSession(chosen, backend, hub, state.whisper)
            live.start()
        except BaseException as exc:
            if backend:
                backend.close()
            hub.gpu.release()
            if isinstance(exc, (AudioDeviceError, OSError)):
                raise error(503, "no_device", str(exc)) from exc
            raise
        store.set_meeting(live.name, template=key, terms=terms or None)
        state.live = live
        hub.job = None
        hub.touch()
        return live.snapshot()

    @app.post("/api/recording/stop", status_code=202)
    def stop_recording() -> dict:
        live, state.live = state.live, None
        if live is None:
            raise error(409, "not_recording")

        def work(job: Job) -> None:
            live.stop_audio()
            live.finish(job)

        hub.start(Job("finish", live.name), work, gpu_held=True)
        return {"job": hub.snapshot()}

    # --- tasks ----------------------------------------------------------------------------

    @app.get("/api/tasks")
    def tasks() -> list[dict]:
        titles = state.titles()
        return [views.task_row(x, titles) for x in store.tasks()]

    @app.get("/api/tasks.ics")
    def tasks_ics() -> Response:
        name = "gorevler.ics" if state.settings().ui_language == "tr" else "tasks.ics"
        active = [x for x in store.tasks() if x.status != "done"]
        return _download(to_ics(active, state.titles()), name)

    @app.post("/api/tasks", status_code=201)
    def add_task(body: TaskBody) -> dict:
        if not (body.task or "").strip():
            raise error(422, "empty_task")
        if body.session:
            state.entry(body.session)
        day = _day(body.due_date) if body.due_date else None
        return {"id": store.add_task(body.task or "", body.person, day, body.session)}

    @app.patch("/api/tasks/{task_id}", status_code=204)
    def edit_task(task_id: int, body: TaskBody) -> None:
        changes = body.model_dump(exclude_unset=True, exclude={"session"})
        if changes.get("due_date"):
            changes["due_date"] = _day(changes["due_date"])
        if changes.get("status", "open") is None:
            raise error(422, "invalid")
        store.update_task(task_id, **changes)

    @app.delete("/api/tasks/{task_id}", status_code=204)
    def remove_task(task_id: int) -> None:
        store.delete_task(task_id)

    @app.post("/api/tasks/{task_id}/restore", status_code=204)
    def restore_task(task_id: int) -> None:
        """Undo for the "task deleted" message."""
        store.restore_task(task_id)

    # --- React files ------------------------------------------------------------------------

    @app.api_route("/api/{path:path}", methods=["GET", "POST", "PATCH", "DELETE"])
    def unknown(path: str) -> None:
        raise error(404, "not_found")

    @app.get("/{path:path}")
    def web(path: str) -> Response:
        """A built file, or the page itself: the browser handles /meetings/... routes."""
        root = WEB_DIR.resolve()
        file = (root / path).resolve()
        if path and file.is_relative_to(root) and file.is_file():
            hashed = path.startswith("assets/")
            cache = "public, max-age=31536000, immutable" if hashed else "no-cache"
            return FileResponse(file, headers={"Cache-Control": cache})
        index = root / "index.html"
        if not index.is_file():
            return Response("UI not built: cd frontend && npm install && npm run build", 503)
        return FileResponse(index, headers={"Cache-Control": "no-cache"})

    return app


def _template(key: str | None) -> str:
    key = key or "general"
    if key not in TEMPLATES:
        raise error(422, "invalid", key)
    return key


def _day(value: str) -> Any:
    try:
        return views.parse_day(value)
    except ValueError as exc:
        raise error(422, "invalid", value) from exc


def _download(text: str, name: str) -> Response:
    kinds = {"md": "markdown", "txt": "plain", "ics": "calendar"}
    suffix = name.rsplit(".", 1)[1]
    mime = "application/json" if suffix == "json" else f"text/{kinds[suffix]}; charset=utf-8"
    return Response(
        text.encode("utf-8"),
        media_type=mime,
        headers={"Content-Disposition": f"attachment; filename*=UTF-8''{quote(name)}"},
    )


def serve(settings: Settings, port: int, open_browser: bool = True) -> None:
    import webbrowser

    import uvicorn

    if open_browser:
        threading.Timer(1.0, webbrowser.open, [f"http://127.0.0.1:{port}"]).start()
    uvicorn.run(
        create_app(settings),
        host="127.0.0.1",
        port=port,
        log_level="warning",
        timeout_graceful_shutdown=2,  # the event stream never ends by itself
    )
