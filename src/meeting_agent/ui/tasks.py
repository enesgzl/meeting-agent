"""Editable task tables: one meeting's tasks, and "My tasks" across all meetings."""

from __future__ import annotations

from datetime import date

import pandas as pd
import streamlit as st

from meeting_agent.config import Settings
from meeting_agent.i18n import t
from meeting_agent.ics import calendar_tasks, to_ics
from meeting_agent.store import STATUSES, Store, Task
from meeting_agent.ui import components as ui
from meeting_agent.ui.common import html, left_text
from meeting_agent.ui.sessions import list_sessions


def save_edits(store: Store, ids: list[int], key: str, ctx: str) -> None:
    """Editor callback: write the changed cells to the database, then remount the editor
    (new key) so that it shows what was stored."""
    state = st.session_state[key]
    for row, cells in state["edited_rows"].items():
        store.update_task(ids[int(row)], **cells)
    for row in state["deleted_rows"]:
        store.delete_task(ids[int(row)])
    version = f"ed-version-{ctx}"
    st.session_state[version] = st.session_state.get(version, 0) + 1


def task_editor(
    store: Store, tasks: list[Task], ctx: str, meetings: dict[str, str] | None = None
) -> None:
    """``meetings`` (session -> title) adds a read-only meeting column."""
    today, lang = date.today(), st.session_state.opt_lang
    columns: dict[str, list] = {
        "status": [x.status for x in tasks],
        "task": [x.task for x in tasks],
        "person": [x.person or "" for x in tasks],
        "due_date": [x.due_date for x in tasks],
        "left": ["" if x.status == "done" else left_text(x.due_date, today) for x in tasks],
    }
    if meetings is not None:
        columns["meeting"] = [meetings.get(x.session or "", "") for x in tasks]
    key = f"ed-{ctx}-{lang}-{st.session_state.get(f'ed-version-{ctx}', 0)}"
    cc = st.column_config
    st.data_editor(
        pd.DataFrame(columns),
        key=key,
        num_rows="delete",
        hide_index=True,
        width="stretch",
        placeholder="",
        disabled=["left", "meeting"],
        column_config={
            "status": cc.SelectboxColumn(
                t("ui.t_status"),
                options=list(STATUSES),
                format_func=lambda s: t(f"status.{s}", lang=lang),
                required=True,
                width=110,
            ),
            "task": cc.TextColumn(t("ui.t_task"), required=True, width="large"),
            "person": cc.TextColumn(t("ui.t_person"), width="small"),
            "due_date": cc.DateColumn(t("ui.t_due"), format="DD.MM.YYYY", width=120),
            "left": cc.TextColumn(t("ui.t_left"), width="small"),
            "meeting": cc.TextColumn(t("ui.t_meeting"), width="medium"),
        },
        on_change=save_edits,
        args=(store, [x.id for x in tasks], key, ctx),
    )
    st.caption(t("ui.table_help"))


def add_task_form(store: Store, ctx: str, session: str | None = None) -> None:
    with (
        st.popover(t("ui.add_task"), icon=":material/add:"),
        st.form(f"add-{ctx}", clear_on_submit=True, border=False),
    ):
        task = st.text_input(t("ui.t_task"))
        person = st.text_input(t("ui.t_person"))
        due = st.date_input(t("ui.t_due"), value=None, format="DD.MM.YYYY")
        if st.form_submit_button(t("ui.save"), type="primary") and task.strip():
            store.add_task(task, person, due, session)
            st.rerun(scope="app" if session else "fragment")


def ics_button(tasks: list[Task], titles: dict[str, str], filename: str, key: str) -> None:
    st.download_button(
        t("ui.ics"),
        to_ics(tasks, titles),
        filename,
        "text/calendar",
        icon=":material/event:",
        key=key,
        help=t("ui.ics_help"),
        disabled=not calendar_tasks(tasks),
        on_click="ignore",
    )


def meeting_tasks(store: Store, session: str) -> None:
    """Tasks of one meeting. Not a fragment: the overview and the counters above show the
    same tasks and have to follow an edit."""
    tasks = store.tasks(session)
    add_task_form(store, session, session)
    if not tasks:
        html(ui.empty(t("md.none"), "list"))
        return
    task_editor(store, tasks, session)
    quoted = [x for x in tasks if x.evidence]
    if quoted:
        with st.expander(t("ui.evidence"), icon=":material/format_quote:"):
            lang = st.session_state.opt_lang
            cards = [ui.action_card(i, x.to_action_item(), lang) for i, x in enumerate(quoted, 1)]
            html("".join(cards))


@st.fragment
def tasks_page(settings: Settings, store: Store) -> None:
    """A fragment: filtering or ticking a task redraws the list, not the whole page."""
    lang = settings.ui_language
    titles = {e.name: e.title(lang) for e in list_sessions(settings, store)}
    every = store.tasks()
    today = date.today()
    active = [x for x in every if x.status != "done"]
    late = [x for x in active if x.due_date and x.due_date < today]
    week = [x for x in active if x.due_date and 0 <= (x.due_date - today).days <= 7]
    html(
        ui.stats(
            [
                (t("ui.m_open"), str(len(active)), "list", "violet"),
                (t("ui.m_late"), str(len(late)), "alert", "rose"),
                (t("ui.m_week"), str(len(week)), "calendar", "amber"),
                (t("ui.m_done"), str(len(every) - len(active)), "check-circle", "emerald"),
            ]
        )
    )
    with st.container(horizontal=True, vertical_alignment="bottom"):
        show = st.segmented_control(
            t("ui.show"),
            ["open", "done", "all"],
            default="open",
            required=True,
            format_func=lambda x: t(f"ui.show_{x}", lang=lang),
            key=f"task-show-{lang}",
        )
        person = st.selectbox(
            t("ui.t_person"),
            ["", *sorted({x.person for x in every if x.person})],
            format_func=lambda x: x or t("ui.everyone", lang=lang),
            key=f"task-person-{lang}",
            width=180,
        )
        query = st.text_input(t("ui.search_tasks"), key="task-query", width=240)
        add_task_form(store, "all")
    q = query.strip().casefold()
    shown = [
        x
        for x in every
        if (show == "all" or (x.status == "done") == (show == "done"))
        and (not person or x.person == person)
        and (not q or q in x.task.casefold() or q in titles.get(x.session or "", "").casefold())
    ]
    if not shown:
        html(ui.empty(t("ui.no_task_match") if every else t("ui.no_tasks"), "list"))
        return
    task_editor(store, shown, "all", titles)
    ics_button(shown, titles, "gorevler.ics" if lang == "tr" else "tasks.ics", "ics-all")
