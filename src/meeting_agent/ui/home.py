"""Start page: what the app does, whether it is ready, and where the user left off."""

from __future__ import annotations

from collections import Counter
from datetime import date
from pathlib import Path

import streamlit as st

from meeting_agent.config import Settings
from meeting_agent.export import format_day
from meeting_agent.i18n import t
from meeting_agent.store import Store
from meeting_agent.ui import components as ui
from meeting_agent.ui.common import go, html, left_text, meeting_rows
from meeting_agent.ui.sessions import list_sessions


@st.cache_data(ttl=60, show_spinner=False)
def whisper_installed(size: str, download_root: str | None) -> bool:
    """Look for the model in the local Hugging Face cache (no network, no model load)."""
    try:
        from huggingface_hub.constants import HF_HUB_CACHE
    except ImportError:
        return False
    root = Path(download_root or HF_HUB_CACHE)
    return any(root.glob(f"models--*--*whisper-{size}/snapshots/*/model.bin"))


def readiness(settings: Settings, models: list[str] | None) -> str:
    llm, size = settings.llm.model, settings.whisper.model_size
    root = settings.whisper.download_root
    rows = [
        (models is not None, t("ui.ready_ollama"), t("ui.ready_ollama_fix")),
        (
            llm in (models or []) or f"{llm}:latest" in (models or []),
            t("ui.ready_llm", model=llm),
            t("ui.ready_llm_fix", model=llm),
        ),
        (
            whisper_installed(size, str(root) if root else None),
            t("ui.ready_whisper", model=size),
            t("ui.ready_whisper_fix", model=size),
        ),
    ]
    return ui.checklist([(ok, good if ok else fix) for ok, good, fix in rows])


def how_it_works(settings: Settings, models: list[str] | None) -> None:
    icons = ("mic", "lines", "sparkles", "check-circle")
    html(
        ui.section_title(t("ui.how_title"), "layers")
        + ui.flow([(ico, t(f"ui.how{i}_t"), t(f"ui.how{i}")) for i, ico in enumerate(icons, 1)])
    )
    left, right = st.columns([3, 2], gap="large")
    with left:
        html(
            ui.section_title(t("ui.example"), "quote")
            + ui.example(
                t("ui.example_said"),
                [
                    (t("speaker.me"), t("ui.example_l1")),
                    (t("speaker.others"), t("ui.example_l2")),
                ],
                t("ui.example_got"),
                t("ui.example_task"),
                t("ui.example_owner"),
                t("ui.example_due"),
            )
        )
    with right:
        html(ui.section_title(t("ui.ready_title"), "zap") + readiness(settings, models))


def home_page(settings: Settings, store: Store, models: list[str] | None) -> None:
    html(ui.hero(t("ui.home_title"), t("ui.home_text")))
    with st.container(horizontal=True, key="cta"):
        st.button(
            t("ui.home_record"),
            type="primary",
            icon=":material/mic:",
            on_click=go,
            args=("record",),
            key="cta-record",
        )
        st.button(
            t("ui.page_upload"),
            icon=":material/upload_file:",
            on_click=go,
            args=("upload",),
            key="cta-upload",
        )
    recent_work(settings, store)
    how_it_works(settings, models)


def recent_work(settings: Settings, store: Store) -> None:
    """Latest meetings and next deadlines; nothing for a first-time user."""
    entries = list_sessions(settings, store)
    tasks = [x for x in store.tasks() if x.status != "done"]
    if not entries and not tasks:
        return
    left, right = st.columns([3, 2], gap="large")
    with left:
        html(ui.section_title(t("ui.recent"), "file-audio", len(entries)))
        meeting_rows(entries[:3], Counter(x.session or "" for x in tasks), "home")
        st.button(
            t("ui.see_all"), type="tertiary", on_click=go, args=("meetings",), key="all-meetings"
        )
    with right:
        today = date.today()
        dated = [x for x in tasks if x.due_date]
        html(ui.section_title(t("ui.upcoming"), "calendar", len(dated)))
        rows = [
            (
                x.task,
                x.person or "",
                format_day(x.due_date.isoformat(), settings.ui_language),
                left_text(x.due_date, today),
                x.due_date < today,
            )
            for x in dated[:5]
            if x.due_date
        ]
        html(ui.due_list(rows) if rows else ui.empty(t("ui.no_upcoming"), "calendar"))
        st.button(t("ui.see_all"), type="tertiary", on_click=go, args=("tasks",), key="all-tasks")
