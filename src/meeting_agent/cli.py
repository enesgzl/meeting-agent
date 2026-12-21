"""Typer command-line interface."""

from __future__ import annotations

from pathlib import Path

import typer
from rich.console import Console
from rich.markup import escape
from rich.table import Table

from meeting_agent import __version__
from meeting_agent.config import Settings, load_settings
from meeting_agent.i18n import set_language, t
from meeting_agent.logging_utils import Timings, setup_logging
from meeting_agent.power import full_speed, keep_awake
from meeting_agent.schemas import Transcript

app = typer.Typer(add_completion=False, no_args_is_help=True, help="Offline meeting agent")
console = Console()


def _settings(ctx: typer.Context) -> Settings:
    return ctx.obj["settings"]


# the UI is not listed: it runs all day and blocks sleep only while it works
LONG_COMMANDS = {"record", "process", "transcribe", "analyze", "benchmark", "eval"}


@app.callback()
def main(
    ctx: typer.Context,
    config: Path | None = typer.Option(None, "--config", "-c", help="TOML settings file"),
    log_level: str | None = typer.Option(None, help="Override log level"),
) -> None:
    settings = load_settings(config)
    if log_level:
        settings.log_level = log_level
    set_language(settings.ui_language)
    setup_logging(settings.log_level, settings.data_dir / "logs" / "meeting_agent.jsonl")
    ctx.obj = {"settings": settings}
    full_speed()
    if ctx.invoked_subcommand in LONG_COMMANDS:
        ctx.with_resource(keep_awake())


@app.command()
def version() -> None:
    """Print the version."""
    console.print(__version__)


@app.command("config")
def show_config(ctx: typer.Context) -> None:
    """Show the effective settings."""
    console.rule(t("config.title"))
    console.print_json(_settings(ctx).model_dump_json())


@app.command()
def doctor(ctx: typer.Context) -> None:
    """Check Python, GPU, Ollama and optional dependencies."""
    from meeting_agent.doctor import run_checks

    table = Table(title=t("doctor.title"))
    table.add_column("check")
    table.add_column("status")
    table.add_column("detail")
    for c in run_checks(_settings(ctx)):
        status = f"[green]{t('doctor.ok')}[/]" if c.ok else f"[red]{t('doctor.missing')}[/]"
        table.add_row(escape(c.name), status, escape(c.detail))
    console.print(table)


def _require_file(path: Path) -> None:
    if not path.is_file():
        console.print(f"[red]{escape(t('file.missing', path=str(path)))}[/]")
        raise typer.Exit(2)


TEMPLATE_OPTION = typer.Option(None, help="Meeting type: general | sprint | client | legal")
TERMS_OPTION = typer.Option(None, help="Names and special terms, comma separated")


def _with_template(settings: Settings, template: str | None, terms: str | None) -> Settings:
    from meeting_agent.templates import TEMPLATES, apply_template

    if template and template not in TEMPLATES:
        raise typer.BadParameter(f"{template!r}; expected one of: {', '.join(TEMPLATES)}")
    if not (template or terms):
        return settings
    return apply_template(settings, template or settings.analysis.template, terms)


def _apply_whisper_overrides(
    settings: Settings,
    model: str | None,
    language: str | None,
    device: str | None,
    compute_type: str | None,
) -> None:
    w = settings.whisper
    if model:
        w.model_size = model
    if language:
        w.language = None if language == "auto" else language
    if device:
        w.device = device  # type: ignore[assignment]
    if compute_type:
        w.compute_type = compute_type


def _print_timings(timings: dict[str, float]) -> None:
    table = Table(title=t("timings.title"))
    table.add_column("stage")
    table.add_column("seconds", justify="right")
    for k, v in timings.items():
        table.add_row(k, f"{v:.2f}")
    console.print(table)


@app.command()
def transcribe(
    ctx: typer.Context,
    audio: Path = typer.Argument(..., help="Audio file (wav/mp3/m4a/...)"),
    out: Path | None = typer.Option(None, help="Output directory (default: session dir)"),
    model: str | None = typer.Option(None, help="Whisper model size"),
    language: str | None = typer.Option(None, help="Language code or 'auto'"),
    device: str | None = typer.Option(None, help="auto | cuda | cpu"),
    compute_type: str | None = typer.Option(None, help="e.g. int8_float16, int8, float16"),
    speaker: str | None = typer.Option(None, help="Speaker label for all segments"),
    template: str | None = TEMPLATE_OPTION,
    terms: str | None = TERMS_OPTION,
    force: bool = typer.Option(False, help="Ignore cache and re-transcribe"),
) -> None:
    """Transcribe an audio file (or a recorded session directory) with faster-whisper."""
    from rich.progress import BarColumn, Progress, TextColumn, TimeElapsedColumn

    from meeting_agent.pipeline import TRANSCRIPT_JSON, transcribe_file

    settings = _settings(ctx)
    _apply_whisper_overrides(settings, model, language, device, compute_type)
    settings = _with_template(settings, template, terms)
    timings = Timings()
    if _is_session(audio):
        transcript = _transcribe_session(settings, audio, timings)
        console.print(escape(transcript.render()))
        _print_timings(timings.as_dict())
        return
    _require_file(audio)
    with Progress(
        TextColumn("{task.description}"),
        BarColumn(),
        TextColumn("{task.completed:.0f} s"),
        TimeElapsedColumn(),
        console=console,
    ) as bar:
        task = bar.add_task(t("transcribe.progress"), total=None)

        def on_progress(done: float, total: float) -> None:
            bar.update(task, completed=done, total=total)

        transcript, out_dir, cached = transcribe_file(
            audio,
            settings,
            out,
            speaker=speaker,
            force=force,
            progress=on_progress,
            timings=timings,
        )
    path = str(out_dir / TRANSCRIPT_JSON)
    console.print(t("transcribe.cached" if cached else "transcribe.saved", path=path))
    console.print(escape(transcript.render()))
    if not cached:
        _print_timings(timings.as_dict())


def _is_session(path: Path) -> bool:
    from meeting_agent.audio.recorder import SESSION_JSON

    return path.is_dir() and (path / SESSION_JSON).is_file()


def _transcribe_session(
    settings: Settings, session_dir: Path, timings: Timings, segmenter=None
) -> Transcript:
    """Transcribe whatever is not cached yet, release Whisper, merge channels."""
    from meeting_agent.pipeline import TRANSCRIPT_JSON
    from meeting_agent.schemas import format_ts
    from meeting_agent.transcribe.session import build_session_transcript

    def on_segment(ch, seg, tr, cached) -> None:
        if not cached:
            console.print(
                escape(f"  {ch} #{seg.index} [{format_ts(seg.start)}]: {len(tr.segments)} seg")
            )

    transcript, fresh = build_session_transcript(
        session_dir, settings, segmenter=segmenter, on_segment=on_segment, timings=timings
    )
    console.print(t("session.transcribed", fresh=fresh, path=str(session_dir / TRANSCRIPT_JSON)))
    return transcript


def _load_transcript(path: Path, settings: Settings) -> tuple[Transcript, Path]:
    """Load .json/.txt transcript; output goes next to a session transcript.json."""
    from meeting_agent.cache import file_digest
    from meeting_agent.pipeline import TRANSCRIPT_JSON

    if path.suffix.lower() == ".json":
        transcript = Transcript.model_validate_json(path.read_text(encoding="utf-8"))
        if path.name == TRANSCRIPT_JSON:
            return transcript, path.parent
    elif path.suffix.lower() == ".txt":
        transcript = Transcript.from_text(path.read_text(encoding="utf-8"))
    else:
        console.print(f"[red]{escape(t('analyze.bad_input', path=str(path)))}[/]")
        raise typer.Exit(2)
    return transcript, settings.sessions_dir / f"{path.stem}-{file_digest(path)[:8]}"


def _run_analysis(
    settings: Settings, transcript: Transcript, out_dir: Path, force: bool, timings: Timings
) -> None:
    import sys

    from meeting_agent.analyze import AnalysisEvents, analyze_transcript
    from meeting_agent.analyze.llm import OllamaClient
    from meeting_agent.export import write_exports
    from meeting_agent.schemas import format_ts

    client = OllamaClient(settings.llm)
    if not client.ping():
        console.print(f"[red]{escape(t('analyze.ollama_down', url=settings.llm.base_url))}[/]")
        raise typer.Exit(3)

    state = {"total": 0}

    def on_windows(n: int) -> None:
        state["total"] = n
        console.print(f"{t('analyze.windows')}: {n}")

    def on_window_done(wa, cached: bool) -> None:
        tag = " (cache)" if cached else ""
        console.print(
            f"  \\[{wa.index + 1}/{state['total']}] {format_ts(wa.start)}-{format_ts(wa.end)}: "
            f"{len(wa.decisions)} decision(s), {len(wa.action_items)} action(s), "
            f"{len(wa.rejected)} rejected{tag}"
            + (f" [red]{escape(wa.error)}[/]" if wa.error else "")
        )

    def on_stage(stage: str) -> None:
        console.print(t(f"analyze.{stage}"))

    def on_summary_token(piece: str) -> None:
        sys.stdout.write(piece)
        sys.stdout.flush()

    events = AnalysisEvents(
        on_windows=on_windows,
        on_window_done=on_window_done,
        on_stage=on_stage,
        on_summary_token=on_summary_token,
    )
    analysis, cached = analyze_transcript(
        transcript, settings, client, out_dir, events=events, timings=timings, force=force
    )
    sys.stdout.write("\n")
    if cached:
        console.print(t("analyze.cached"))
    paths = write_exports(analysis, out_dir)
    console.print()
    console.print(escape(paths["markdown"].read_text(encoding="utf-8")))
    console.print(t("analyze.saved", path=str(paths["markdown"])))
    console.print(t("analyze.saved", path=str(paths["json"])))


@app.command()
def analyze(
    ctx: typer.Context,
    transcript_file: Path = typer.Argument(..., help="transcript.json or .txt"),
    out: Path | None = typer.Option(None, help="Output directory"),
    model: str | None = typer.Option(None, help="Ollama model"),
    template: str | None = TEMPLATE_OPTION,
    force: bool = typer.Option(False, help="Ignore cache"),
) -> None:
    """Extract summary, decisions and action items with the local LLM."""
    _require_file(transcript_file)
    settings = _settings(ctx)
    if model:
        settings.llm.model = model
    settings = _with_template(settings, template, None)
    transcript, out_dir = _load_transcript(transcript_file, settings)
    timings = Timings()
    _run_analysis(settings, transcript, out or out_dir, force, timings)
    _print_timings(timings.as_dict())


@app.command()
def process(
    ctx: typer.Context,
    audio: Path = typer.Argument(..., help="Audio file"),
    out: Path | None = typer.Option(None, help="Output directory"),
    whisper_model: str | None = typer.Option(None, "--whisper-model", help="Whisper size"),
    model: str | None = typer.Option(None, help="Ollama model"),
    language: str | None = typer.Option(None, help="Language code or 'auto'"),
    template: str | None = TEMPLATE_OPTION,
    terms: str | None = TERMS_OPTION,
    force: bool = typer.Option(False, help="Ignore all caches"),
) -> None:
    """Transcribe, release Whisper, then analyze: the full offline pipeline.

    AUDIO can be an audio file or a session directory created by `record`."""
    from meeting_agent.analyze.llm import OllamaClient
    from meeting_agent.pipeline import transcribe_file

    if not _is_session(audio):
        _require_file(audio)
    settings = _settings(ctx)
    _apply_whisper_overrides(settings, whisper_model, language, None, None)
    if model:
        settings.llm.model = model
    settings = _with_template(settings, template, terms)
    timings = Timings()

    # 4 GB VRAM: never keep Whisper and the LLM on the GPU together.
    llm = OllamaClient(settings.llm)
    if llm.loaded_models():
        with timings.stage("llm_unload"):
            llm.unload()
    with timings.stage("transcribe_total"):
        if _is_session(audio):
            transcript, out_dir = _transcribe_session(settings, audio, timings), out or audio
        else:
            transcript, out_dir, _ = transcribe_file(
                audio, settings, out, force=force, timings=timings
            )  # model released inside, even on error
            console.print(t("transcribe.saved", path=str(out_dir)))
    _run_analysis(settings, transcript, out_dir, force, timings)
    _print_timings(timings.as_dict())


def _audio_backend():
    from meeting_agent.audio.devices import AudioDeviceError, PyAudioBackend

    try:
        return PyAudioBackend()
    except AudioDeviceError as exc:
        console.print(f"[red]{escape(t('record.no_device', error=str(exc)))}[/]")
        raise typer.Exit(4) from exc


@app.command()
def devices() -> None:
    """List WASAPI input and loopback devices."""
    backend = _audio_backend()
    try:
        table = Table(title=t("record.devices"))
        for col in ("index", "name", "rate", "channels", "loopback"):
            table.add_column(col)
        for d in backend.list_devices():
            table.add_row(
                str(d.index), escape(d.name), str(d.rate), str(d.channels), str(d.loopback)
            )
        console.print(table)
    finally:
        backend.close()


@app.command()
def record(
    ctx: typer.Context,
    duration: float | None = typer.Option(None, help="Stop after N seconds (default: Ctrl+C)"),
    mic: str | None = typer.Option(None, help="Microphone name substring"),
    loopback: str | None = typer.Option(None, help="Output device name substring"),
    live: bool = typer.Option(True, help="Transcribe finished segments while recording"),
    analyze: bool = typer.Option(True, help="Summarize with the local LLM after stopping"),
    whisper_model: str | None = typer.Option(None, "--whisper-model", help="Whisper size"),
    template: str | None = TEMPLATE_OPTION,
    terms: str | None = TERMS_OPTION,
) -> None:
    """Record microphone + system audio; transcribe live; summarize after stopping."""
    import time

    from rich.live import Live
    from rich.panel import Panel

    from meeting_agent.analyze.llm import OllamaClient
    from meeting_agent.audio.devices import AudioDeviceError
    from meeting_agent.audio.recorder import Recorder
    from meeting_agent.schemas import format_ts
    from meeting_agent.transcribe.session import LiveTranscriber

    settings = _settings(ctx)
    if mic:
        settings.audio.mic_device = mic
    if loopback:
        settings.audio.loopback_device = loopback
    _apply_whisper_overrides(settings, whisper_model, None, None, None)
    settings = _with_template(settings, template, terms)
    timings = Timings()
    if live:  # 4 GB VRAM: Whisper will sit on the GPU, so the LLM must not.
        llm = OllamaClient(settings.llm)
        if llm.loaded_models():
            llm.unload()

    backend = _audio_backend()
    counts = {"mic": 0, "system": 0}
    worker: LiveTranscriber | None = None

    def on_audio_segment(ch: str, info) -> None:
        counts[ch] += 1
        if worker is not None:
            worker.submit(ch, info)

    rec = Recorder(settings, backend, on_segment=on_audio_segment)
    if live:
        worker = LiveTranscriber(settings, rec.session_dir)
    try:
        try:
            meta = rec.start()
        except AudioDeviceError as exc:
            console.print(f"[red]{escape(t('record.no_device', error=str(exc)))}[/]")
            raise typer.Exit(4) from exc
        if worker is not None:
            worker.start(meta.channels)
        console.print(
            Panel(
                f"[bold]{escape(t('recording.started'))}[/]\n\n"
                + escape(
                    t(
                        "record.using",
                        mic=meta.channels["mic"].device,
                        system=meta.channels["system"].device,
                    )
                )
                + f"\n{escape(str(rec.session_dir))}\n\n{t('record.hint')}",
                border_style="red",
            )
        )
        try:
            with Live(console=console, refresh_per_second=2) as status:
                while duration is None or rec.elapsed() < duration:
                    line = t(
                        "record.status",
                        elapsed=format_ts(rec.elapsed()),
                        mic=counts["mic"],
                        system=counts["system"],
                    )
                    if worker is not None:
                        line += " · " + t("record.live", done=worker.done, pending=worker.pending)
                    status.update("[red]●[/] " + escape(line))
                    time.sleep(0.25)
        except KeyboardInterrupt:
            pass
        stopped_at = time.perf_counter()
        meta = rec.stop()  # closes the last segments -> submitted to the worker
    finally:
        backend.close()
    console.print(t("recording.stopped"))
    if meta.channels["system"].first_data_offset is None:
        console.print(f"[yellow]{escape(t('record.silent_system'))}[/]")
    console.print(t("record.saved", path=str(rec.session_dir)))
    if not live and not analyze:
        return

    if worker is not None:
        # Remaining segments + merge + Whisper release, all on the worker's thread.
        transcript = worker.finish(
            lambda seg: _transcribe_session(settings, rec.session_dir, timings, segmenter=seg)
        )
    else:
        transcript = _transcribe_session(settings, rec.session_dir, timings)
    ready = time.perf_counter() - stopped_at
    timings.stages["stop_to_transcript"] = ready
    console.print(t("record.ready", seconds=ready))
    if analyze:
        _run_analysis(settings, transcript, rec.session_dir, False, timings)
        timings.stages["stop_to_summary"] = time.perf_counter() - stopped_at
    _print_timings(timings.as_dict())


@app.command("eval")
def eval_cmd(
    ctx: typer.Context,
    cases: Path = typer.Argument(Path("eval"), help="Case directory or folder of cases"),
    threshold: float = typer.Option(60.0, help="Task similarity (0-100) to count a match"),
    model: str | None = typer.Option(None, help="Ollama model"),
    whisper_model: str | None = typer.Option(None, "--whisper-model", help="Whisper size"),
    out: Path | None = typer.Option(None, help="Report JSON path"),
    verbose: bool = typer.Option(False, "--verbose", "-v", help="Show matches/misses"),
) -> None:
    """Action-item precision/recall vs. hand-written ground truth (+ WER if audio given)."""
    from datetime import datetime

    from meeting_agent.analyze import analyze_transcript
    from meeting_agent.analyze.llm import OllamaClient
    from meeting_agent.evaluation import (
        aggregate,
        find_cases,
        load_case,
        plain_text,
        save_report,
        score_case,
    )
    from meeting_agent.pipeline import transcribe_file
    from meeting_agent.transcribe.benchmark import word_error_rate

    settings = _settings(ctx)
    if model:
        settings.llm.model = model
    _apply_whisper_overrides(settings, whisper_model, None, None, None)
    case_dirs = find_cases(cases)
    if not case_dirs:
        console.print(f"[red]{escape(t('eval.no_cases', path=str(cases)))}[/]")
        raise typer.Exit(2)
    client = OllamaClient(settings.llm)
    if not client.ping():
        console.print(f"[red]{escape(t('analyze.ollama_down', url=settings.llm.base_url))}[/]")
        raise typer.Exit(3)

    results = []
    for case_dir in case_dirs:
        name = case_dir.name
        console.print(t("eval.case", name=name))
        gold, cfg, ref = load_case(case_dir)
        source, wer = "transcript", None
        if cfg.audio:
            audio = (case_dir / cfg.audio).resolve()
            if client.loaded_models():
                client.unload()  # 4 GB VRAM: Whisper first, LLM afterwards
            timings = Timings()
            if _is_session(audio):
                transcript = _transcribe_session(settings, audio, timings)
            else:
                _require_file(audio)
                transcript, _, _ = transcribe_file(audio, settings, timings=timings)
            source = "audio"
            if ref is not None:
                wer = word_error_rate(plain_text(ref), plain_text(transcript))
        elif ref is not None:
            transcript = ref
        else:
            console.print(f"[red]{escape(t('eval.no_input', name=name))}[/]")
            continue
        analysis, _ = analyze_transcript(
            transcript, settings, client, settings.data_dir / "eval" / name
        )
        res = score_case(name, gold, analysis.action_items, threshold)
        res.wer, res.source = wer, source
        results.append(res)
        if verbose:
            for m in res.matches:
                flag = ("" if m.owner_ok else " owner✗") + ("" if m.due_ok else " due✗")
                console.print(escape(f"  ✓ {m.gold.task}  ←  {m.pred.task} ({m.score:.0f}){flag}"))
            for g in res.missed:
                console.print(escape(f"  ✗ missed: {g.task}"))
            for p in res.extra:
                console.print(escape(f"  + extra: {p.task}"))

    def pct(v: float | None) -> str:
        return "-" if v is None else f"{v:.2f}"

    table = Table(title=t("eval.title"))
    for col in ("case", "src", "gold", "pred", "TP", "P", "R", "F1", "owner", "due", "WER"):
        table.add_column(col, justify="right")
    rows = [(r.name, r.to_dict()) for r in results]
    rows.append(
        ("TOTAL", {**aggregate(results), "source": "", "wer": aggregate(results)["mean_wer"]})
    )
    for name, d in rows:
        table.add_row(
            escape(name), d["source"], str(d["gold"]), str(d["predicted"]),
            str(d["true_positives"]), pct(d["precision"]), pct(d["recall"]), pct(d["f1"]),
            pct(d["owner_accuracy"]), pct(d["due_accuracy"]), pct(d["wer"]),
        )  # fmt: skip
    console.print(table)
    out = out or settings.data_dir / "eval" / "reports" / f"{datetime.now():%Y%m%d-%H%M%S}.json"
    save_report(
        out,
        results,
        {
            "llm_model": settings.llm.model,
            "whisper_model": settings.whisper.model_size,
            "threshold": threshold,
            "num_ctx": settings.llm.num_ctx,
            "window_minutes": settings.analysis.window_minutes,
        },
    )
    console.print(t("benchmark.saved", path=str(out)))


@app.command()
def ui(
    ctx: typer.Context,
    port: int = typer.Option(8501, help="Local port"),
    browser: bool = typer.Option(True, help="Open the page in the default browser"),
) -> None:
    """Start the web UI on 127.0.0.1."""
    import socket

    from meeting_agent.api.app import serve

    with socket.socket() as s:
        if s.connect_ex(("127.0.0.1", port)) == 0:
            console.print(f"[red]{escape(t('ui.port_busy', port=port))}[/]")
            raise typer.Exit(1)
    console.print(f"http://127.0.0.1:{port}")
    serve(_settings(ctx), port, browser)


@app.command()
def recover(session_dir: Path = typer.Argument(..., help="Session directory")) -> None:
    """Repair a session left behind by a crash (fix/rename unfinished segments)."""
    from meeting_agent.audio.recorder import recover_session

    meta = recover_session(session_dir)
    console.print(t("record.recovered", path=str(session_dir), duration=meta.duration))


@app.command()
def benchmark(
    ctx: typer.Context,
    audio: Path = typer.Argument(..., help="Sample audio file"),
    models: str = typer.Option(
        "tiny,base,small,medium,large-v3-turbo", help="Comma-separated model sizes"
    ),
    reference: Path | None = typer.Option(None, help="Reference transcript (.txt) for WER"),
    device: str | None = typer.Option(None, help="auto | cuda | cpu"),
    compute_type: str | None = typer.Option(None),
    language: str | None = typer.Option(None),
    out: Path | None = typer.Option(None, help="Write results JSON here"),
) -> None:
    """Measure load time, real-time factor and peak VRAM for several model sizes."""
    import json
    from datetime import datetime

    import httpx

    from meeting_agent.transcribe.benchmark import run_one, word_error_rate

    _require_file(audio)
    settings = _settings(ctx)
    try:
        loaded = httpx.get(f"{settings.llm.base_url}/api/ps", timeout=3).json().get("models", [])
    except (httpx.HTTPError, ValueError):
        loaded = []
    if loaded:
        names = ", ".join(m.get("name", "?") for m in loaded)
        console.print(f"[yellow]{escape(t('benchmark.ollama_loaded', models=names))}[/]")

    ref_text = reference.read_text(encoding="utf-8") if reference else None
    out = out or settings.data_dir / "benchmarks" / f"{datetime.now():%Y%m%d-%H%M%S}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    created = datetime.now().isoformat(timespec="seconds")
    results = []
    for size in [m.strip() for m in models.split(",") if m.strip()]:
        run_settings = settings.model_copy(update={"whisper": settings.whisper.model_copy()})
        _apply_whisper_overrides(run_settings, size, language, device, compute_type)
        console.print(t("benchmark.running", model=size))
        res = run_one(run_settings.whisper, audio)
        if ref_text and res.text:
            res.wer = word_error_rate(ref_text, res.text)
        if res.error:
            console.print(f"[red]{escape(res.error)}[/]")
        else:
            console.print(
                f"  load {res.load_seconds} s · transcribe {res.transcribe_seconds} s · "
                f"RTF {res.rtf} · peak VRAM Δ {res.peak_vram_delta_mib} MiB"
            )
        results.append(res)
        # Save after every model so an interrupted run keeps what was measured.
        payload = {
            "audio": str(audio),
            "created": created,
            "results": [r.model_dump() for r in results],
        }
        out.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

    table = Table(title=t("benchmark.title"))
    if results and results[0].device:
        console.print(f"device: {results[0].device} · compute: {results[0].compute_type}")
    cols = [
        ("model", "model_size"),
        ("audio s", "audio_seconds"),
        ("load s", "load_seconds"),
        ("run s", "transcribe_seconds"),
        ("RTF", "rtf"),
        ("VRAM peak Δ", "peak_vram_delta_mib"),
        ("VRAM after Δ", "vram_after_release_delta_mib"),
        ("WER", "wer"),
    ]
    for title, _ in cols:
        table.add_column(title, justify="right")
    for r in results:
        row = []
        for _, attr in cols:
            v = getattr(r, attr)
            if v is None:
                row.append("-")
            elif attr.endswith("_mib"):
                row.append(f"{v:.0f} MiB")
            elif isinstance(v, float):
                row.append(f"{v:.3f}" if attr in ("rtf", "wer") else f"{v:.2f}")
            else:
                row.append(str(v))
        table.add_row(*row)
    console.print(table)
    console.print(t("benchmark.saved", path=str(out)))


if __name__ == "__main__":
    app()
