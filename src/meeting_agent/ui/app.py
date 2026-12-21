"""Streamlit UI entry point: settings, sidebar navigation, page dispatch.

Start with ``meeting-agent ui`` (binds to 127.0.0.1 and disables Streamlit usage stats).
Pages live in home.py, capture.py (record, upload), meetings.py and tasks.py.
"""

from __future__ import annotations

import streamlit as st

from meeting_agent.config import Settings, load_settings
from meeting_agent.i18n import set_language, t
from meeting_agent.logging_utils import setup_logging
from meeting_agent.store import Store
from meeting_agent.ui import components as ui
from meeting_agent.ui.capture import record_page, upload_page
from meeting_agent.ui.common import LANGS, PAGES, current_page, go, html, is_live, show_flash
from meeting_agent.ui.home import home_page
from meeting_agent.ui.meetings import meetings_page
from meeting_agent.ui.sessions import sync_store
from meeting_agent.ui.tasks import tasks_page

WHISPER_SIZES = ["tiny", "base", "small", "medium", "large-v3-turbo"]

# The sidebar widgets own their values through fixed session-state keys. Settings are
# rebuilt from those keys at the top of every run, so a change applies on the run the
# widget triggers: no st.rerun() and no widget whose identity depends on the language.


def current_settings() -> Settings:
    ss = st.session_state
    if "base_settings" not in ss:
        base = load_settings()
        ss.base_settings = base
        setup_logging(base.log_level, base.data_dir / "logs" / "meeting_agent.jsonl")
        ss.opt_lang = base.ui_language
        ss.opt_whisper = base.whisper.model_size
        ss.opt_llm = base.llm.model
    s: Settings = ss.base_settings.model_copy(deep=True)
    s.ui_language = ss.opt_lang
    s.whisper.model_size = ss.opt_whisper
    s.llm.model = ss.opt_llm
    set_language(s.ui_language)
    return s


@st.cache_data(ttl=15, show_spinner=False)
def ollama_models(base_url: str) -> list[str] | None:
    """Installed chat models, or None when Ollama is not reachable (localhost only)."""
    import httpx

    try:
        with httpx.Client(base_url=base_url, timeout=2) as c:
            models = c.get("/api/tags").json().get("models", [])
    except (httpx.HTTPError, ValueError):
        return None
    return sorted(m["name"] for m in models if "embedding" not in (m.get("capabilities") or []))


def sidebar(settings: Settings, models: list[str] | None, page: str) -> None:
    busy = is_live()
    with st.sidebar:
        html(ui.sidebar_brand(t("ui.title"), t("ui.brand_sub")))
        with st.container(key="nav", gap="xsmall"):
            for name, icon in PAGES.items():
                st.button(
                    t(f"ui.page_{name}"),
                    icon=icon,
                    type="primary" if name == page else "tertiary",
                    width="stretch",
                    on_click=go,
                    args=(name,),
                    key=f"nav-{name}",
                )
        if busy and page != "record":
            st.button(
                f"{t('ui.recording_badge')} · {t('ui.goto_live')}",
                icon=":material/radio_button_checked:",
                width="stretch",
                on_click=go,
                args=("record",),
                key="nav-live",
            )
        html(ui.side_label(t("ui.settings")))
        st.radio(
            "Dil · Language",
            list(LANGS),
            format_func=LANGS.__getitem__,
            horizontal=True,
            key="opt_lang",
            disabled=busy,
        )
        sizes = list(dict.fromkeys([*WHISPER_SIZES, st.session_state.opt_whisper]))
        st.selectbox(
            t("ui.whisper_model"),
            sizes,
            key="opt_whisper",
            disabled=busy,
            help=t("ui.whisper_help"),
        )
        llms = list(dict.fromkeys([*(models or []), st.session_state.opt_llm]))
        st.selectbox(t("ui.llm_model"), llms, key="opt_llm", disabled=busy)
        html(
            ui.status_row(t("ui.ollama_ok"), True)
            if models is not None
            else ui.status_row(t("ui.ollama_off"), False, t("ui.ollama_hint"))
        )
        html(ui.privacy_note(t("ui.privacy", path=str(settings.data_dir))))


def main() -> None:
    st.set_page_config(page_title="Meeting Agent", page_icon=":material/graphic_eq:", layout="wide")
    settings = current_settings()
    html(ui.CSS)
    store = Store.open(settings)
    sync_store(settings, store)
    models = ollama_models(settings.llm.base_url)
    page = current_page()
    sidebar(settings, models, page)
    show_flash()
    if page == "home":
        home_page(settings, store, models)
    elif page == "meetings":
        meetings_page(settings, store)
    else:
        html(ui.page_header(t(f"ui.page_{page}"), t(f"ui.sub_{page}")))
        if page == "record":
            record_page(settings, store)
        elif page == "upload":
            upload_page(settings, store)
        else:
            tasks_page(settings, store)


main()
