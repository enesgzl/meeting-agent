"""Meeting archive (search, tag filter) and the view of a single meeting."""

from __future__ import annotations

from collections import Counter

import streamlit as st

from meeting_agent.config import Settings
from meeting_agent.export import duration_text, short_ts, to_markdown
from meeting_agent.i18n import t
from meeting_agent.schemas import MeetingAnalysis, Transcript
from meeting_agent.store import Store
from meeting_agent.templates import get_template
from meeting_agent.ui import components as ui
from meeting_agent.ui.common import (
    LANGS,
    flash,
    go,
    html,
    is_live,
    meeting_rows,
    run_analysis,
    settings_for,
    template_picker,
    when_text,
)
from meeting_agent.ui.sessions import (
    SessionEntry,
    delete_session,
    edited_analysis,
    filter_sessions,
    list_sessions,
    load_analysis,
    load_transcript,
)
from meeting_agent.ui.tasks import ics_button, meeting_tasks

PAGE_SIZE = 20


def meetings_page(settings: Settings, store: Store) -> None:
    entries = list_sessions(settings, store)
    chosen = st.session_state.get("open_session")
    entry = next((e for e in entries if e.name == chosen), None)
    if entry:
        meeting_view(entry, settings, store)
        return
    html(ui.page_header(t("ui.page_meetings"), t("ui.sub_meetings")))
    if entries:
        archive(entries, settings, store)
    else:
        html(ui.empty(t("ui.no_sessions")))


@st.fragment
def archive(entries: list[SessionEntry], settings: Settings, store: Store) -> None:
    query = st.text_input(
        t("ui.search_meetings"),
        key="meeting-query",
        placeholder=t("ui.search_meetings"),
        icon=":material/search:",
        label_visibility="collapsed",
    )
    counts = Counter(tag for e in entries for tag in e.info.tags)
    tags: list[str] = []
    if counts:
        tags = st.pills(
            t("ui.filter_tags"),
            [tag for tag, _ in counts.most_common(20)],
            selection_mode="multi",
            format_func=lambda x: f"#{x}",
            key="meeting-tags",
            label_visibility="collapsed",
        )
    found = filter_sessions(entries, query, tags, settings.ui_language)
    if not found:
        html(ui.empty(t("ui.no_meeting_match")))
        return
    open_tasks = Counter(x.session or "" for x in store.tasks() if x.status != "done")
    limit = st.session_state.get("meeting-limit", PAGE_SIZE)
    meeting_rows(found[:limit], open_tasks, "list")
    if len(found) > limit and st.button(t("ui.show_more"), width="stretch"):
        st.session_state["meeting-limit"] = limit + PAGE_SIZE
        st.rerun(scope="fragment")


# --- one meeting --------------------------------------------------------------------------


def meeting_view(entry: SessionEntry, settings: Settings, store: Store) -> None:
    lang = settings.ui_language
    raw = load_analysis(entry.path)
    analysis = edited_analysis(raw, entry.info, store) if raw else None
    transcript = load_transcript(entry.path)
    title, key = entry.title(lang), entry.name
    duration = duration_text((analysis.duration if analysis else None) or entry.duration, lang)

    st.button(
        t("ui.back"),
        icon=":material/arrow_back:",
        type="tertiary",
        on_click=go,
        args=("meetings",),
        key="back",
    )
    head, actions = st.columns([5, 4], vertical_alignment="center")
    with head:
        sub = " · ".join(x for x in (when_text(entry, lang), duration) if x)
        html(ui.meeting_header(title, sub, entry.info.tags))
    with actions, st.container(horizontal=True, horizontal_alignment="right"):
        if transcript:
            export_menu(entry, analysis, transcript, store, title, lang)
        if st.button(t("ui.edit"), icon=":material/edit:", key="edit"):
            edit_dialog(entry, store, title)
        if st.button("", icon=":material/delete:", key="delete", help=t("ui.delete")):
            delete_dialog(entry, settings, store, title)

    if transcript is None:
        html(ui.empty(t("ui.state_audio"), "mic"))
        if is_live():
            st.info(t("ui.live_busy"), icon=":material/mic:")
        elif st.button(t("ui.transcribe_session"), type="primary"):
            from meeting_agent.transcribe.session import build_session_transcript

            with st.spinner(t("transcribe.progress")):
                build_session_transcript(entry.path, settings_for(settings, store, key))
            st.rerun()
        return

    n_decisions = str(len(analysis.decisions)) if analysis else "—"
    n_tasks = str(len(analysis.action_items)) if analysis else "—"
    html(
        ui.stats(
            [
                (t("ui.metric_duration"), duration or "—", "clock", "violet"),
                (t("ui.metric_decisions"), n_decisions, "check-circle", "emerald"),
                (t("ui.metric_actions"), n_tasks, "list", "amber"),
                (t("ui.metric_lines"), str(len(transcript.segments)), "lines", "sky"),
            ]
        )
    )
    # no counters in the labels: a changed label would jump back to the first tab
    overview, tasks, decisions, text, chat, details = st.tabs(
        [
            t("ui.tab_overview"),
            t("md.actions"),
            t("md.decisions"),
            t("ui.transcript"),
            t("ui.tab_chat"),
            t("ui.tab_details"),
        ]
    )
    with overview:
        if analysis is None:
            html(ui.empty(t("ui.not_analyzed"), "sparkles"))
            analyze_button(entry, transcript, settings, store, force=False)
        else:
            overview_tab(analysis)
    with tasks:
        meeting_tasks(store, key)
    with decisions:
        if analysis and analysis.decisions:
            cards = [ui.decision_card(i, d, lang) for i, d in enumerate(analysis.decisions, 1)]
            html("".join(cards))
        else:
            html(ui.empty(t("md.none")))
    with text:
        transcript_tab(transcript, key)
    with chat:
        chat_tab(transcript, analysis, settings, key)
    with details:
        details_tab(entry, analysis, transcript, settings, store)


def analyze_button(
    entry: SessionEntry,
    transcript: Transcript,
    settings: Settings,
    store: Store,
    force: bool,
) -> None:
    if is_live():
        st.info(t("ui.live_busy"), icon=":material/mic:")
    elif st.button(
        t("ui.reanalyze") if force else t("ui.analyze"),
        type="secondary" if force else "primary",
        icon=":material/refresh:" if force else ":material/auto_awesome:",
        key=f"analyze-{force}",
    ):
        run_analysis(settings_for(settings, store, entry.name), transcript, entry.path, force)
        st.rerun()


def export_menu(
    entry: SessionEntry,
    analysis: MeetingAnalysis | None,
    transcript: Transcript,
    store: Store,
    title: str,
    lang: str,
) -> None:
    """Files are built from the edited data, so they match what is on the screen."""
    files = []
    if analysis:
        md = to_markdown(analysis, title=title, date=when_text(entry, lang))
        js = analysis.model_dump_json(indent=2)
        files += [
            ("md", t("ui.download_md"), md, "text/markdown"),
            ("json", t("ui.download_json"), js, "application/json"),
        ]
    files.append(("txt", t("ui.download_txt"), transcript.render() + "\n", "text/plain"))
    with st.popover(t("ui.export"), icon=":material/download:"):
        for suffix, label, data, mime in files:
            st.download_button(
                label,
                data,
                f"{entry.name}.{suffix}",
                mime,
                key=f"dl-{suffix}",
                width="stretch",
                on_click="ignore",
            )
        ics_button(store.tasks(entry.name), {entry.name: title}, f"{entry.name}.ics", "dl-ics")


AVATARS = {"user": ":material/person:", "assistant": ":material/graphic_eq:"}


@st.dialog(" ")
def edit_dialog(entry: SessionEntry, store: Store, title: str) -> None:
    st.subheader(t("ui.edit_title"))
    with st.form("edit-meeting", border=False):
        new_title = st.text_input(t("ui.f_title"), value=title, max_chars=100)
        tags = st.text_input(t("ui.f_tags"), value=", ".join(entry.info.tags))
        day = st.date_input(
            t("ui.meeting_date"),
            value=entry.when.date(),
            format="DD.MM.YYYY",
            help=t("ui.date_help"),
        )
        if st.form_submit_button(t("ui.save"), type="primary"):
            changes: dict = {"user_tags": tags}
            if new_title.strip() and new_title.strip() != title:
                changes["user_title"] = new_title.strip()
            if day != entry.when.date():
                changes["meeting_date"] = day
            store.set_meeting(entry.name, **changes)
            st.rerun()


@st.dialog(" ")
def delete_dialog(entry: SessionEntry, settings: Settings, store: Store, title: str) -> None:
    st.subheader(t("ui.delete_title"))
    st.write(t("ui.delete_text", title=title, n=len(store.tasks(entry.name))))
    with st.container(horizontal=True):
        if st.button(t("ui.delete"), type="primary", icon=":material/delete:", key="delete-yes"):
            try:
                delete_session(settings, store, entry.name)
            except OSError as exc:
                st.error(t("ui.delete_failed", error=str(exc)))
                return
            flash("success", t("ui.deleted"))
            go("meetings")
            st.rerun()
        if st.button(t("ui.cancel"), key="delete-no"):
            st.rerun()


def overview_tab(analysis: MeetingAnalysis) -> None:
    html(ui.summary_box(analysis.summary, t("md.summary")))
    if analysis.sections:
        html(ui.sections([(s.title, s.items) for s in analysis.sections]))
    left, right = st.columns(2, gap="large")
    with left:
        rows = [
            (short_ts(d.timestamp), d.text) for d in analysis.decisions if d.superseded_by is None
        ]
        html(
            ui.section_title(t("md.decisions"), "check-circle", len(rows))
            + (ui.compact_list(rows) if rows else ui.empty(t("md.none")))
        )
    with right:
        items = [(short_ts(a.timestamp), a.task, a.owner or "") for a in analysis.action_items]
        html(
            ui.section_title(t("md.actions"), "list", len(items))
            + (ui.compact_list(items) if items else ui.empty(t("md.none")))
        )


@st.fragment
def transcript_tab(transcript: Transcript, key: str) -> None:
    query = st.text_input(
        t("ui.search"),
        key=f"q-{key}",
        placeholder=t("ui.search"),
        icon=":material/search:",
        label_visibility="collapsed",
    )
    html(ui.transcript_html(transcript.segments, query) or ui.empty(t("ui.no_match"), "lines"))


@st.fragment
def chat_tab(
    transcript: Transcript, analysis: MeetingAnalysis | None, settings: Settings, key: str
) -> None:
    from meeting_agent.analyze.chat import ask
    from meeting_agent.analyze.llm import LLMError

    st.caption(t("ui.chat_intro"))
    if is_live():
        st.info(t("ui.live_busy"), icon=":material/mic:")
        return
    history: list[dict[str, str]] = st.session_state.setdefault(f"chat-{key}", [])
    box = st.container()
    question = st.chat_input(t("ui.chat_ph"), key=f"ask-{key}")
    with box:
        for message in history:
            st.chat_message(message["role"], avatar=AVATARS[message["role"]]).write(
                message["content"]
            )
        if not question:
            return
        st.chat_message("user", avatar=AVATARS["user"]).write(question)
        try:
            with st.chat_message("assistant", avatar=AVATARS["assistant"]):
                answer = st.write_stream(ask(question, history, transcript, analysis, settings))
        except LLMError as exc:
            st.error(t("ui.llm_failed", error=str(exc)))
            return
    history += [
        {"role": "user", "content": question},
        {"role": "assistant", "content": str(answer)},
    ]


def details_tab(
    entry: SessionEntry,
    analysis: MeetingAnalysis | None,
    transcript: Transcript,
    settings: Settings,
    store: Store,
) -> None:
    if analysis is not None:
        language = LANGS.get(analysis.language, analysis.language)
        html(
            ui.stats(
                [
                    (t("ui.detail_model"), analysis.model or "—", "cpu", "violet"),
                    (t("ui.detail_windows"), str(analysis.windows), "layers", "sky"),
                    (t("ui.detail_calls"), str(analysis.llm_calls), "zap", "amber"),
                    (t("ui.detail_language"), language, "globe", "emerald"),
                ]
            )
        )
        with st.container(border=True, key="panel-reanalyze"):
            current = get_template(entry.info.template).key
            template = template_picker(f"tpl-{entry.name}", current)
            if template != current:
                store.set_meeting(entry.name, template=template)
            analyze_button(entry, transcript, settings, store, force=True)
        if analysis.rejected:
            st.markdown(f"**{t('ui.rejected_title')}** ({analysis.rejected_count})")
            st.caption(t("ui.rejected_help"))
            st.dataframe(
                ui.rejected_rows(analysis.rejected, settings.ui_language),
                hide_index=True,
                width="stretch",
            )
    timings = st.session_state.get("timings", {}).get(str(entry.path))
    if timings:
        st.markdown(f"**{t('timings.title')}**")
        st.dataframe([{"stage": k, "s": round(v, 2)} for k, v in timings.items()], hide_index=True)
    st.caption(str(entry.path))
