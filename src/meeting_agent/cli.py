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


if __name__ == "__main__":
    app()
