"""One place for the UI theme.

``meeting-agent ui`` turns ``THEME`` into ``--theme.*`` flags; ``.streamlit/config.toml``
repeats the same values for a plain ``streamlit run`` (a test keeps the two in step).
The fonts are bundled under ``ui/static/fonts`` (SIL OFL) and served by Streamlit's
static file server, so nothing is fetched from the internet.
"""

from __future__ import annotations

FONT_SANS = "Inter, 'Segoe UI', system-ui, sans-serif"
FONT_HEADING = "'Plus Jakarta Sans', Inter, 'Segoe UI', sans-serif"
FONT_MONO = "'JetBrains Mono', Consolas, monospace"

THEME: dict[str, str] = {
    "theme.base": "light",
    "theme.primaryColor": "#5b4cf0",
    "theme.backgroundColor": "#f5f6fb",
    "theme.secondaryBackgroundColor": "#ffffff",
    "theme.textColor": "#0f172a",
    "theme.borderColor": "#e3e6ef",
    "theme.showWidgetBorder": "true",
    "theme.baseRadius": "0.7rem",
    "theme.font": FONT_SANS,
    "theme.headingFont": FONT_HEADING,
    "theme.codeFont": FONT_MONO,
    "theme.sidebar.backgroundColor": "#0d1224",
    "theme.sidebar.secondaryBackgroundColor": "#161d35",
    "theme.sidebar.textColor": "#d6dcf0",
    "theme.sidebar.borderColor": "#263052",
    "theme.sidebar.primaryColor": "#8b7dff",
}

SERVER: dict[str, str] = {
    "server.address": "127.0.0.1",
    "server.headless": "true",
    "server.enableStaticServing": "true",
    "server.maxUploadSize": "2048",  # MB; a two-hour WAV is over the default 200
    "browser.gatherUsageStats": "false",
    "client.toolbarMode": "minimal",
}


def cli_flags() -> list[str]:
    flags: list[str] = []
    for key, value in {**SERVER, **THEME}.items():
        flags += [f"--{key}", value]
    return flags
