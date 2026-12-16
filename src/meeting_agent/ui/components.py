"""HTML building blocks for the Streamlit UI.

The functions return HTML strings (rendered with ``st.markdown(..., unsafe_allow_html=True)``)
so they can be unit-tested without Streamlit. Every piece of meeting content is escaped.
"""

from __future__ import annotations

from html import escape

from meeting_agent.export import DASH, short_ts
from meeting_agent.i18n import t
from meeting_agent.schemas import ActionItem, Decision, RejectedItem, Segment

CSS = """
<style>
:root {
  --ma-accent: #4f46e5;
  --ma-accent-soft: #eef2ff;
  --ma-text: #111827;
  --ma-muted: #6b7280;
  --ma-border: #e5e7eb;
  --ma-card: #ffffff;
  --ma-warn: #b45309;
  --ma-rec: #dc2626;
}
.block-container { padding-top: 2.2rem; max-width: 1180px; }
h1, h2, h3 { letter-spacing: -0.01em; }
[data-testid="stSidebar"] { border-right: 1px solid var(--ma-border); }

.ma-hero { display: flex; align-items: center; gap: .9rem; margin-bottom: .6rem; }
.ma-logo {
  width: 46px; height: 46px; border-radius: 12px; display: grid; place-items: center;
  background: linear-gradient(135deg, #6366f1, #4338ca); color: #fff; font-size: 1.45rem;
  box-shadow: 0 4px 14px rgba(79, 70, 229, .25);
}
.ma-logo.sm { width: 28px; height: 28px; border-radius: 8px; box-shadow: none; }
.ma-logo.sm svg { width: 16px; height: 16px; }
.ma-hero h1 { font-size: 1.65rem; margin: 0; padding: 0; line-height: 1.2; }
.ma-hero p { margin: 0; color: var(--ma-muted); font-size: .95rem; }

.ma-pill {
  display: inline-flex; align-items: center; gap: .35rem; padding: .12rem .6rem;
  border-radius: 999px; font-size: .78rem; font-weight: 600; white-space: nowrap;
  background: #f3f4f6; color: #374151; border: 1px solid var(--ma-border);
}
.ma-pill.ok { background: #ecfdf5; color: #047857; border-color: #a7f3d0; }
.ma-pill.off { background: #fef2f2; color: #b91c1c; border-color: #fecaca; }
.ma-pill.accent { background: var(--ma-accent-soft); color: var(--ma-accent);
  border-color: #c7d2fe; }
.ma-pill.warn { background: #fffbeb; color: var(--ma-warn); border-color: #fde68a; }
.ma-pill.mono { font-family: ui-monospace, SFMono-Regular, Consolas, monospace; font-weight: 500; }
.ma-pill.muted { color: var(--ma-muted); font-weight: 500; background: transparent; }

.ma-meeting-head { margin: .4rem 0 .2rem 0; }
.ma-meeting-head h2 { margin: 0; padding: 0; font-size: 1.45rem; }
.ma-meeting-head .ma-sub { color: var(--ma-muted); font-size: .9rem; margin-top: .15rem; }

.ma-stats { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: .75rem;
  margin: .8rem 0 1.1rem 0; }
.ma-stat { background: var(--ma-card); border: 1px solid var(--ma-border); border-radius: 12px;
  padding: .75rem 1rem; }
.ma-stat .label { color: var(--ma-muted); font-size: .8rem; font-weight: 500; }
.ma-stat .value { font-size: 1.45rem; font-weight: 700; color: var(--ma-text); line-height: 1.3; }

.ma-summary { background: var(--ma-accent-soft); border: 1px solid #e0e7ff;
  border-left: 4px solid var(--ma-accent); border-radius: 12px; padding: 1rem 1.2rem;
  font-size: 1.02rem; line-height: 1.65; color: var(--ma-text); }

.ma-section-title { font-weight: 700; font-size: .95rem; margin: 1.1rem 0 .5rem 0;
  color: var(--ma-text); }

.ma-card { background: var(--ma-card); border: 1px solid var(--ma-border); border-radius: 12px;
  padding: .8rem 1rem; margin-bottom: .6rem; display: flex; gap: .8rem;
  align-items: flex-start; }
.ma-card:hover { border-color: #c7d2fe; box-shadow: 0 2px 10px rgba(17, 24, 39, .05); }
.ma-card .num { flex: 0 0 auto; width: 1.7rem; height: 1.7rem; border-radius: 999px;
  display: grid; place-items: center; font-size: .8rem; font-weight: 700;
  background: var(--ma-accent-soft); color: var(--ma-accent); margin-top: .05rem; }
.ma-card.decision .num { background: #ecfdf5; color: #047857; }
.ma-card .body { flex: 1 1 auto; min-width: 0; }
.ma-card .title { font-weight: 600; color: var(--ma-text); line-height: 1.45; }
.ma-card.superseded .title { text-decoration: line-through; color: var(--ma-muted); }
.ma-card .meta { display: flex; flex-wrap: wrap; gap: .35rem; margin-top: .4rem; }
.ma-card .quote { color: var(--ma-muted); font-size: .88rem; margin-top: .45rem;
  border-left: 2px solid var(--ma-border); padding-left: .6rem; font-style: italic; }

.ma-compact { list-style: none; padding: 0; margin: 0; }
.ma-compact li { padding: .45rem 0; border-bottom: 1px solid #f3f4f6; display: flex;
  gap: .5rem; align-items: baseline; }
.ma-compact li:last-child { border-bottom: 0; }
.ma-compact .txt { flex: 1 1 auto; }

.ma-transcript { border: 1px solid var(--ma-border); border-radius: 12px; background: #fff;
  max-height: 520px; overflow-y: auto; padding: .4rem 0; }
.ma-line { display: grid; grid-template-columns: 4.2rem 7.2rem 1fr; gap: .6rem;
  padding: .35rem 1rem; align-items: baseline; }
.ma-transcript.nospk .ma-line { grid-template-columns: 4.2rem 1fr; }
.ma-line:nth-child(odd) { background: #fafafa; }
.ma-line .ts { font-family: ui-monospace, Consolas, monospace; font-size: .8rem;
  color: var(--ma-muted); }
.ma-line .who { font-size: .78rem; font-weight: 700; }
.ma-line .txt { color: var(--ma-text); line-height: 1.5; }
.ma-line mark { background: #fef08a; padding: 0 .1rem; border-radius: 3px; }

.ma-rec { display: inline-flex; align-items: center; gap: .5rem; font-weight: 700;
  color: var(--ma-rec); letter-spacing: .04em; font-size: .9rem; }
.ma-rec .dot { width: .7rem; height: .7rem; border-radius: 999px; background: var(--ma-rec);
  animation: ma-pulse 1.2s ease-in-out infinite; }
@keyframes ma-pulse { 0%, 100% { opacity: 1; } 50% { opacity: .25; } }

.ma-steps { counter-reset: step; list-style: none; padding: 0; margin: .2rem 0 1rem 0; }
.ma-steps li { counter-increment: step; display: flex; gap: .7rem; align-items: center;
  padding: .45rem 0; color: var(--ma-text); }
.ma-steps li::before { content: counter(step); width: 1.6rem; height: 1.6rem;
  border-radius: 999px; display: grid; place-items: center; font-size: .8rem;
  font-weight: 700; background: var(--ma-accent-soft); color: var(--ma-accent);
  flex: 0 0 auto; }
.ma-empty { color: var(--ma-muted); padding: 1.2rem; text-align: center;
  border: 1px dashed var(--ma-border); border-radius: 12px; }
.ma-sidebar-brand { font-weight: 700; font-size: 1.05rem; display: flex; gap: .5rem;
  align-items: center; margin-bottom: .2rem; }
</style>
"""

# Speaker chip colours: the recording person, the others, then a cycle for named speakers
_SPEAKER_COLORS = ["#4f46e5", "#0f766e", "#b45309", "#be185d", "#1d4ed8", "#7c3aed"]


def pill(text: str, kind: str = "") -> str:
    return f'<span class="ma-pill {kind}">{escape(text)}</span>'


MIC_SVG = (
    '<svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" '
    'stroke-width="2" stroke-linecap="round" stroke-linejoin="round">'
    '<rect x="9" y="2" width="6" height="12" rx="3"/>'
    '<path d="M5 10v1a7 7 0 0 0 14 0v-1"/><line x1="12" y1="18" x2="12" y2="22"/></svg>'
)


def hero(title: str, tagline: str) -> str:
    return (
        f'<div class="ma-hero"><div class="ma-logo">{MIC_SVG}</div><div>'
        f"<h1>{escape(title)}</h1><p>{escape(tagline)}</p></div></div>"
    )


def meeting_header(title: str, subtitle: str) -> str:
    return (
        f'<div class="ma-meeting-head"><h2>{escape(title)}</h2>'
        f'<div class="ma-sub">{escape(subtitle)}</div></div>'
    )


def stats(items: list[tuple[str, str]]) -> str:
    cells = "".join(
        f'<div class="ma-stat"><div class="label">{escape(label)}</div>'
        f'<div class="value">{escape(value)}</div></div>'
        for label, value in items
    )
    return f'<div class="ma-stats">{cells}</div>'


def summary_box(text: str) -> str:
    return f'<div class="ma-summary">{escape(text or DASH)}</div>'


def empty(text: str) -> str:
    return f'<div class="ma-empty">{escape(text)}</div>'


def steps(lines: list[str]) -> str:
    return '<ol class="ma-steps">' + "".join(f"<li>{escape(x)}</li>" for x in lines) + "</ol>"


def action_card(i: int, a: ActionItem, lang: str) -> str:
    meta = [
        pill(f"👤 {a.owner}", "accent")
        if a.owner
        else pill(f"👤 {t('md.unknown', lang=lang)}", "muted"),
        pill(f"📅 {a.due}", "accent")
        if a.due
        else pill(f"📅 {t('md.unknown', lang=lang)}", "muted"),
        pill(f"🕒 {short_ts(a.timestamp)}", "mono"),
    ]
    meta += [pill(f"⚠️ {w}", "warn") for w in [*a.changes, *a.warnings]]
    return (
        f'<div class="ma-card action"><div class="num">{i}</div><div class="body">'
        f'<div class="title">{escape(a.task)}</div>'
        f'<div class="meta">{"".join(meta)}</div>'
        f'<div class="quote">“{escape(a.evidence_quote)}”</div></div></div>'
    )


def decision_card(i: int, d: Decision, lang: str) -> str:
    superseded = d.superseded_by is not None
    meta = [pill(f"🕒 {short_ts(d.timestamp)}", "mono")]
    if superseded:
        note = f" → #{d.superseded_by + 1}" if d.superseded_by is not None else ""
        meta.append(pill(f"⚠️ {t('ui.superseded', lang=lang)}{note}", "warn"))
    meta += [pill(f"⚠️ {w}", "warn") for w in d.warnings]
    cls = "ma-card decision" + (" superseded" if superseded else "")
    return (
        f'<div class="{cls}"><div class="num">✓</div><div class="body">'
        f'<div class="title">{escape(d.text)}</div>'
        f'<div class="meta">{"".join(meta)}</div>'
        f'<div class="quote">“{escape(d.evidence_quote)}”</div></div></div>'
    )


def compact_list(rows: list[tuple[str, str]]) -> str:
    """Rows of (timestamp, text) for the overview."""
    items = "".join(
        f'<li>{pill(ts, "mono")}<span class="txt">{escape(txt)}</span></li>' for ts, txt in rows
    )
    return f'<ul class="ma-compact">{items}</ul>'


# reason strings written by extract.ground_window / analyzer -> i18n keys (prefix match)
_REASONS = [
    ("evidence not found", "reject.evidence"),
    ("text unrelated", "reject.unrelated"),
    ("task unrelated", "reject.unrelated"),
    ("negation lost", "reject.negation"),
    ("line marker", "reject.line_marker"),
    ("owner not near", "reject.owner_far"),
    ("due not near", "reject.due_far"),
    ("group label", "reject.group"),
    ("'me' did not", "reject.me"),
    ("same sentence", "reject.copy"),
]


def rejected_rows(rejected: list[RejectedItem], lang: str) -> list[dict[str, str]]:
    """Rows for the "removed by grounding" table, translated and de-duplicated."""
    rows: list[dict[str, str]] = []
    seen: set[tuple[str, str, str]] = set()
    for r in rejected:
        key = next((k for prefix, k in _REASONS if r.reason.startswith(prefix)), None)
        reason = t(key, lang=lang) if key else r.reason
        kind = t(f"reject.kind.{r.kind}", lang=lang)
        if kind.startswith("reject.kind."):
            kind = r.kind
        d = r.data
        if r.kind in ("owner", "due"):
            content = f"{d.get(r.kind) or ''} ({d.get('task', '')})"
        else:
            content = d.get("task") or d.get("text") or d.get("evidence_quote") or ""
        if (kind, reason, content) in seen:
            continue
        seen.add((kind, reason, content))
        rows.append(
            {
                t("ui.kind", lang=lang): kind,
                t("ui.content", lang=lang): content,
                t("ui.reason", lang=lang): reason,
            }
        )
    return rows


def speaker_colors(segments: list[Segment]) -> dict[str, str]:
    colors: dict[str, str] = {}
    for s in segments:
        if s.speaker and s.speaker not in colors:
            colors[s.speaker] = _SPEAKER_COLORS[len(colors) % len(_SPEAKER_COLORS)]
    return colors


def _highlight(text: str, query: str) -> str:
    if not query:
        return escape(text)
    low, q = text.casefold(), query.casefold()
    out, pos = [], 0
    while (hit := low.find(q, pos)) >= 0:
        out += [escape(text[pos:hit]), f"<mark>{escape(text[hit : hit + len(q)])}</mark>"]
        pos = hit + len(q)
    out.append(escape(text[pos:]))
    return "".join(out)


def transcript_html(segments: list[Segment], query: str = "") -> str:
    colors = speaker_colors(segments)
    q = query.strip()
    rows = []
    for s in segments:
        if q and q.casefold() not in s.text.casefold():
            continue
        who = ""
        if colors:
            color = colors.get(s.speaker or "", "#6b7280")
            who = f'<span class="who" style="color:{color}">{escape(s.speaker or "")}</span>'
        rows.append(
            f'<div class="ma-line"><span class="ts">{short_ts(s.start)}</span>{who}'
            f'<span class="txt">{_highlight(s.text.strip(), q)}</span></div>'
        )
    if not rows:
        return ""
    cls = "ma-transcript" if colors else "ma-transcript nospk"
    return f'<div class="{cls}">{"".join(rows)}</div>'
