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
from meeting_agent.logging_utils import setup_logging

app = typer.Typer(add_completion=False, no_args_is_help=True, help="Offline meeting agent")
console = Console()


def _settings(ctx: typer.Context) -> Settings:
    return ctx.obj["settings"]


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
    force: bool = typer.Option(False, help="Ignore cache and re-transcribe"),
) -> None:
    """Transcribe an audio file locally with faster-whisper."""
    from rich.progress import BarColumn, Progress, TextColumn, TimeElapsedColumn

    from meeting_agent.logging_utils import Timings
    from meeting_agent.pipeline import TRANSCRIPT_JSON, transcribe_file

    _require_file(audio)
    settings = _settings(ctx)
    _apply_whisper_overrides(settings, model, language, device, compute_type)
    timings = Timings()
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
        results.append(res)

    table = Table(title=t("benchmark.title"))
    cols = [
        ("model", "model_size"),
        ("device", "device"),
        ("compute", "compute_type"),
        ("audio s", "audio_seconds"),
        ("load s", "load_seconds"),
        ("transcribe s", "transcribe_seconds"),
        ("RTF", "rtf"),
        ("peak VRAM Δ MiB", "peak_vram_delta_mib"),
        ("after release Δ MiB", "vram_after_release_delta_mib"),
        ("WER", "wer"),
    ]
    for title, _ in cols:
        table.add_column(title, justify="right")
    for r in results:
        row = []
        for _, attr in cols:
            v = getattr(r, attr)
            row.append("-" if v is None else (f"{v:.3f}" if isinstance(v, float) else str(v)))
        table.add_row(*row)
    console.print(table)

    out = out or settings.data_dir / "benchmarks" / f"{datetime.now():%Y%m%d-%H%M%S}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "audio": str(audio),
        "created": datetime.now().isoformat(timespec="seconds"),
        "results": [r.model_dump() for r in results],
    }
    out.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    console.print(t("benchmark.saved", path=str(out)))


if __name__ == "__main__":
    app()
