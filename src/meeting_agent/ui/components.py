"""HTML building blocks for the Streamlit UI.

The functions return HTML strings (rendered with ``st.markdown(..., unsafe_allow_html=True)``)
so they can be unit-tested without Streamlit. Every piece of meeting content is escaped.
Icons are inline SVG (stroke style, 24x24 grid) so the UI needs no icon font or CDN.
"""

from __future__ import annotations

import re
from html import escape

from meeting_agent.export import DASH, due_text, short_ts
from meeting_agent.i18n import t
from meeting_agent.schemas import ActionItem, Decision, RejectedItem, Segment

_FONTS = "app/static/fonts"

CSS = (
    """
<style>
@font-face { font-family: "Inter"; font-style: normal; font-weight: 100 900; font-display: swap;
  src: url("FONTS/inter-latin-ext.woff2") format("woff2");
  unicode-range: U+0100-02BA, U+02BD-02C5, U+02C7-02CC, U+02CE-02D7, U+02DD-02FF, U+0304,
    U+0308, U+0329, U+1D00-1DBF, U+1E00-1E9F, U+1EF2-1EFF, U+2020, U+20A0-20AB, U+20AD-20C0,
    U+2113, U+2C60-2C7F, U+A720-A7FF; }
@font-face { font-family: "Inter"; font-style: normal; font-weight: 100 900; font-display: swap;
  src: url("FONTS/inter-latin.woff2") format("woff2");
  unicode-range: U+0000-00FF, U+0131, U+0152-0153, U+02BB-02BC, U+02C6, U+02DA, U+02DC,
    U+0304, U+0308, U+0329, U+2000-206F, U+20AC, U+2122, U+2191, U+2193, U+2212, U+2215,
    U+FEFF, U+FFFD; }
@font-face { font-family: "Plus Jakarta Sans"; font-style: normal; font-weight: 200 800;
  font-display: swap; src: url("FONTS/jakarta-latin-ext.woff2") format("woff2");
  unicode-range: U+0100-02BA, U+02BD-02C5, U+02C7-02CC, U+02CE-02D7, U+02DD-02FF, U+0304,
    U+0308, U+0329, U+1D00-1DBF, U+1E00-1E9F, U+1EF2-1EFF, U+2020, U+20A0-20AB, U+20AD-20C0,
    U+2113, U+2C60-2C7F, U+A720-A7FF; }
@font-face { font-family: "Plus Jakarta Sans"; font-style: normal; font-weight: 200 800;
  font-display: swap; src: url("FONTS/jakarta-latin.woff2") format("woff2");
  unicode-range: U+0000-00FF, U+0131, U+0152-0153, U+02BB-02BC, U+02C6, U+02DA, U+02DC,
    U+0304, U+0308, U+0329, U+2000-206F, U+20AC, U+2122, U+2191, U+2193, U+2212, U+2215,
    U+FEFF, U+FFFD; }
@font-face { font-family: "JetBrains Mono"; font-style: normal; font-weight: 100 800;
  font-display: swap; src: url("FONTS/jetbrains-mono-latin.woff2") format("woff2"); }

:root {
  --ma-accent: #5b4cf0;
  --ma-accent-2: #22b8e6;
  --ma-accent-soft: #f0eeff;
  --ma-accent-line: #d9d4ff;
  --ma-ink: #0d1224;
  --ma-text: #0f172a;
  --ma-muted: #64748b;
  --ma-faint: #94a3b8;
  --ma-border: #e3e6ef;
  --ma-card: #ffffff;
  --ma-bg: #f5f6fb;
  --ma-rec: #e11d48;
  --ma-head: "Plus Jakarta Sans", Inter, "Segoe UI", sans-serif;
  --ma-mono: "JetBrains Mono", Consolas, monospace;
  --ma-shadow: 0 1px 2px rgba(15, 23, 42, .04), 0 4px 16px rgba(15, 23, 42, .05);
  --ma-shadow-lg: 0 10px 40px rgba(45, 33, 160, .18);
}

/* ---- page chrome -------------------------------------------------------------- */
[data-testid="stHeader"] { background: transparent; }
[data-testid="stDecoration"] { display: none; }
.block-container { padding-top: 1.6rem; padding-bottom: 3rem; max-width: 1200px; }
h1, h2, h3, h4 { font-family: var(--ma-head); letter-spacing: -0.01em; }
svg.ma-i { flex: 0 0 auto; vertical-align: -0.15em; }

/* ---- hero --------------------------------------------------------------------- */
.ma-hero { position: relative; overflow: hidden; border-radius: 20px; padding: 1.5rem 1.7rem;
  margin-bottom: 1.3rem; color: #fff; box-shadow: var(--ma-shadow-lg);
  background:
    radial-gradient(600px 220px at 88% -10%, rgba(34, 184, 230, .38), transparent 60%),
    radial-gradient(520px 260px at 8% 120%, rgba(139, 125, 255, .55), transparent 60%),
    linear-gradient(120deg, #0d1224 0%, #1d1a4f 55%, #2b2580 100%); }
.ma-hero::after { content: ""; position: absolute; inset: 0; pointer-events: none;
  background-image: radial-gradient(rgba(255, 255, 255, .07) 1px, transparent 1px);
  background-size: 18px 18px; mask-image: linear-gradient(90deg, transparent, #000 70%); }
.ma-hero-row { position: relative; z-index: 1; display: flex; align-items: center; gap: 1.1rem;
  flex-wrap: wrap; }
.ma-hero h1 { font-size: 1.85rem; font-weight: 800; margin: 0; padding: 0; line-height: 1.15;
  color: #fff; }
.ma-hero p { margin: .25rem 0 0 0; color: #c7cdf2; font-size: .98rem; }
.ma-hero .grow { flex: 1 1 260px; min-width: 0; }
.ma-hero .chips { display: flex; flex-wrap: wrap; gap: .45rem; justify-content: flex-end; }
.ma-hero .ma-pill { background: rgba(255, 255, 255, .09); color: #e6e9fb;
  border-color: rgba(255, 255, 255, .16); backdrop-filter: blur(6px); }
.ma-hero .ma-pill.ok { color: #86efac; background: rgba(52, 211, 153, .12); border-color: rgba(52, 211, 153, .35); }
.ma-hero .ma-pill.off { color: #fda4af; background: rgba(251, 113, 133, .12); border-color: rgba(251, 113, 133, .35); }
.ma-logo { display: block; flex: 0 0 auto; filter: drop-shadow(0 6px 16px rgba(91, 76, 240, .45)); }

/* ---- pills -------------------------------------------------------------------- */
.ma-pill { display: inline-flex; align-items: center; gap: .35rem; padding: .18rem .62rem;
  border-radius: 999px; font-size: .78rem; font-weight: 600; white-space: nowrap;
  background: #f1f3f9; color: #334155; border: 1px solid var(--ma-border); line-height: 1.5; }
.ma-pill.ok { background: #ecfdf5; color: #047857; border-color: #bbf7d0; }
.ma-pill.off { background: #fff1f2; color: #be123c; border-color: #fecdd3; }
.ma-pill.accent { background: var(--ma-accent-soft); color: #4338ca; border-color: var(--ma-accent-line); }
.ma-pill.warn { background: #fffbeb; color: #b45309; border-color: #fde68a; }
.ma-pill.mono { font-family: var(--ma-mono); font-weight: 500; font-size: .74rem; }
.ma-pill.muted { color: var(--ma-faint); font-weight: 500; background: transparent;
  border-style: dashed; }
.ma-pill .dot { width: .45rem; height: .45rem; border-radius: 999px; background: currentColor;
  box-shadow: 0 0 0 3px color-mix(in srgb, currentColor 22%, transparent); }

/* ---- tabs of a meeting ---------------------------------------------------------- */
[data-testid="stTab"] p { font-weight: 600; }

/* ---- widgets ------------------------------------------------------------------ */
[data-testid="stBaseButton-primary"] { background: linear-gradient(135deg, #6a5cff, #4b3fe0);
  border: 0; box-shadow: 0 4px 14px rgba(91, 76, 240, .3); font-weight: 600; }
[data-testid="stBaseButton-primary"]:hover { filter: brightness(1.07); }
[data-testid="stBaseButton-primary"]:disabled { background: #e7e8f0; box-shadow: none;
  color: #9aa3b5; }
[data-testid="stBaseButton-secondary"] { font-weight: 600; }
[data-testid="stFileUploaderDropzone"] { background: #fff; border: 1.5px dashed #c4bdff;
  border-radius: 16px; padding: 1.6rem 1.4rem; }
[data-testid="stFileUploaderDropzone"]:hover { background: #faf9ff; border-color: var(--ma-accent); }
[data-testid="stExpander"] details, [data-testid="stDataFrame"] { border-radius: 12px; }

/* ---- sidebar ------------------------------------------------------------------ */
[data-testid="stSidebar"] { background:
  radial-gradient(380px 260px at 0% 0%, rgba(91, 76, 240, .22), transparent 70%), #0d1224; }
.ma-brand { display: flex; align-items: center; gap: .7rem; margin: .1rem 0 1.1rem 0; }
.ma-brand .name { font-family: var(--ma-head); font-weight: 800; font-size: 1.12rem;
  color: #fff; letter-spacing: -0.01em; line-height: 1.15; }
.ma-brand .sub { font-size: .74rem; color: #8f9abf; font-weight: 500; }
.ma-side-label { font-size: .7rem; font-weight: 700; letter-spacing: .09em; text-transform: uppercase;
  color: #7c87ad; margin: 1rem 0 .35rem 0; }
.ma-status { display: flex; align-items: center; gap: .55rem; padding: .6rem .75rem;
  border-radius: 12px; background: #141b33; border: 1px solid #263052; font-size: .85rem;
  color: #d6dcf0; }
.ma-status .dot { width: .55rem; height: .55rem; border-radius: 999px; flex: 0 0 auto; }
.ma-status.ok .dot { background: #34d399; box-shadow: 0 0 0 4px rgba(52, 211, 153, .18); }
.ma-status.off .dot { background: #fb7185; box-shadow: 0 0 0 4px rgba(251, 113, 133, .18); }
.ma-status .meta { margin-left: auto; color: #7c87ad; font-size: .75rem; }
.ma-privacy { display: flex; gap: .6rem; padding: .75rem .8rem; border-radius: 12px;
  background: rgba(52, 211, 153, .07); border: 1px solid rgba(52, 211, 153, .2);
  color: #b7c0dd; font-size: .78rem; line-height: 1.5; margin-top: .4rem; word-break: break-word; }
.ma-privacy svg { color: #34d399; margin-top: .1rem; }

/* ---- meeting header + stats ---------------------------------------------------- */
.ma-meeting-head { display: flex; align-items: center; gap: .85rem; margin: .3rem 0 .1rem 0; }
.ma-meeting-head .icon { width: 44px; height: 44px; border-radius: 12px; display: grid;
  place-items: center; background: var(--ma-accent-soft); color: var(--ma-accent);
  border: 1px solid var(--ma-accent-line); flex: 0 0 auto; }
.ma-meeting-head h2 { margin: 0; padding: 0; font-size: 1.4rem; font-weight: 750; line-height: 1.2; }
.ma-meeting-head .ma-sub { color: var(--ma-muted); font-size: .88rem; margin-top: .1rem; }

.ma-stats { display: grid; grid-template-columns: repeat(auto-fit, minmax(170px, 1fr));
  gap: .8rem; margin: 1rem 0 1.2rem 0; }
.ma-stat { background: var(--ma-card); border: 1px solid var(--ma-border); border-radius: 16px;
  padding: .9rem 1rem; display: flex; align-items: center; gap: .85rem;
  box-shadow: var(--ma-shadow); }
.ma-stat .badge { width: 42px; height: 42px; border-radius: 12px; display: grid;
  place-items: center; flex: 0 0 auto; }
.ma-stat .label { color: var(--ma-muted); font-size: .78rem; font-weight: 600; }
.ma-stat .value { font-family: var(--ma-head); font-size: 1.4rem; font-weight: 800;
  color: var(--ma-text); line-height: 1.25; white-space: nowrap; overflow: hidden;
  text-overflow: ellipsis; }
.ma-stat .value.sm { font-size: 1rem; font-weight: 700; }
.tone-violet .badge { background: #f0eeff; color: #5b4cf0; }
.tone-emerald .badge { background: #e9fbf3; color: #059669; }
.tone-amber .badge { background: #fff6e6; color: #d97706; }
.tone-sky .badge { background: #e8f7fd; color: #0284c7; }
.tone-rose .badge { background: #fff0f3; color: #e11d48; }
.tone-slate .badge { background: #f1f3f9; color: #475569; }

/* ---- summary ------------------------------------------------------------------ */
.ma-summary { position: relative; background: var(--ma-card); border: 1px solid var(--ma-border);
  border-radius: 16px; padding: 1.1rem 1.3rem 1.15rem 1.45rem; box-shadow: var(--ma-shadow);
  overflow: hidden; }
.ma-summary::before { content: ""; position: absolute; left: 0; top: 0; bottom: 0; width: 4px;
  background: linear-gradient(180deg, #6a5cff, var(--ma-accent-2)); }
.ma-summary .kicker { display: inline-flex; align-items: center; gap: .4rem; font-size: .72rem;
  font-weight: 700; letter-spacing: .08em; text-transform: uppercase; color: var(--ma-accent);
  margin-bottom: .45rem; }
.ma-summary .text { font-size: 1.02rem; line-height: 1.7; color: #1e293b; }

/* ---- sections, cards, lists ---------------------------------------------------- */
.ma-section-title { display: flex; align-items: center; gap: .5rem; font-family: var(--ma-head);
  font-weight: 700; font-size: 1rem; margin: 1.3rem 0 .6rem 0; color: var(--ma-text); }
.ma-section-title .count { margin-left: .1rem; font-family: Inter, sans-serif; font-size: .72rem;
  font-weight: 700; padding: .05rem .5rem; border-radius: 999px; background: #eef0f7;
  color: var(--ma-muted); }

.ma-card { background: var(--ma-card); border: 1px solid var(--ma-border); border-radius: 16px;
  padding: .95rem 1.1rem; margin-bottom: .7rem; display: flex; gap: .9rem;
  align-items: flex-start; box-shadow: var(--ma-shadow); transition: border-color .15s, transform .15s; }
.ma-card:hover { border-color: var(--ma-accent-line); transform: translateY(-1px); }
.ma-card .num { flex: 0 0 auto; width: 2rem; height: 2rem; border-radius: 10px; display: grid;
  place-items: center; font-size: .82rem; font-weight: 800; font-family: var(--ma-head);
  background: var(--ma-accent-soft); color: var(--ma-accent); }
.ma-card.decision .num { background: #e9fbf3; color: #059669; }
.ma-card .body { flex: 1 1 auto; min-width: 0; }
.ma-card .title { font-weight: 650; font-size: 1rem; color: var(--ma-text); line-height: 1.45; }
.ma-card.superseded .title { text-decoration: line-through; color: var(--ma-faint); }
.ma-card .meta { display: flex; flex-wrap: wrap; gap: .4rem; margin-top: .55rem; align-items: center; }
.ma-card .quote { display: flex; gap: .5rem; color: var(--ma-muted); font-size: .88rem;
  margin-top: .65rem; padding: .55rem .75rem; background: #f8f9fc; border-radius: 10px;
  line-height: 1.55; }
.ma-card .quote svg { color: var(--ma-faint); margin-top: .15rem; }
.ma-avatar { display: inline-grid; place-items: center; width: 1.35rem; height: 1.35rem;
  border-radius: 999px; color: #fff; font-size: .68rem; font-weight: 800; margin-left: -.3rem; }

.ma-panel { background: var(--ma-card); border: 1px solid var(--ma-border); border-radius: 16px;
  padding: .35rem 1rem; box-shadow: var(--ma-shadow); }
.ma-compact { list-style: none; padding: 0; margin: 0; }
.ma-compact li { margin-left: 0; padding: .6rem 0; border-bottom: 1px solid #f0f2f7; display: flex;
  gap: .65rem; align-items: baseline; }
.ma-compact li:last-child { border-bottom: 0; }
.ma-compact .txt { flex: 1 1 auto; color: #1e293b; line-height: 1.5; }
.ma-compact .who { color: var(--ma-muted); font-size: .85rem; white-space: nowrap; }

/* ---- transcript ---------------------------------------------------------------- */
.ma-transcript { border: 1px solid var(--ma-border); border-radius: 16px; background: #fff;
  max-height: 560px; overflow-y: auto; padding: .4rem 0; box-shadow: var(--ma-shadow); }
.ma-line { display: grid; grid-template-columns: 4.4rem 7.8rem 1fr; gap: .7rem;
  padding: .5rem 1.1rem; align-items: baseline; border-bottom: 1px solid #f3f4f8; }
.ma-line:last-child { border-bottom: 0; }
.ma-transcript.nospk .ma-line { grid-template-columns: 4.4rem 1fr; }
.ma-line:hover { background: #fafaff; }
.ma-line .ts { font-family: var(--ma-mono); font-size: .76rem; color: var(--ma-faint); }
.ma-line .who { font-size: .76rem; font-weight: 700; display: inline-flex; align-items: center;
  gap: .35rem; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.ma-line .who::before { content: ""; width: .5rem; height: .5rem; border-radius: 999px;
  background: currentColor; flex: 0 0 auto; }
.ma-line .txt { color: #1e293b; line-height: 1.6; }
.ma-line mark { background: #fde68a; padding: 0 .15rem; border-radius: 4px; }

/* ---- record ------------------------------------------------------------------- */
.ma-rec { display: inline-flex; align-items: center; gap: .6rem; font-weight: 800;
  color: var(--ma-rec); letter-spacing: .06em; font-size: .9rem; padding: .45rem .9rem;
  border-radius: 999px; background: #fff1f2; border: 1px solid #fecdd3; }
.ma-rec .dot { width: .7rem; height: .7rem; border-radius: 999px; background: var(--ma-rec);
  animation: ma-pulse 1.2s ease-in-out infinite; }
.ma-rec .time { font-family: var(--ma-mono); font-weight: 600; letter-spacing: 0; color: #9f1239; }
@keyframes ma-pulse { 0%, 100% { opacity: 1; transform: scale(1); }
  50% { opacity: .35; transform: scale(.8); } }

.ma-steps { counter-reset: step; list-style: none; padding: 0; margin: .2rem 0 1rem 0; }
.ma-steps li { margin-left: 0; counter-increment: step; display: flex; gap: .8rem; align-items: center;
  padding: .7rem .9rem; color: var(--ma-text); background: var(--ma-card);
  border: 1px solid var(--ma-border); border-radius: 14px; margin-bottom: .5rem;
  box-shadow: var(--ma-shadow); }
.ma-steps li::before { content: counter(step); width: 1.9rem; height: 1.9rem;
  border-radius: 10px; display: grid; place-items: center; font-size: .85rem;
  font-weight: 800; color: #fff; flex: 0 0 auto; font-family: var(--ma-head);
  background: linear-gradient(135deg, #6a5cff, #4b3fe0); }

.ma-info { display: flex; gap: .8rem; padding: 1rem 1.1rem; border-radius: 16px;
  background: linear-gradient(135deg, #f5f3ff, #ecfaff); border: 1px solid #ddd8ff;
  color: #334155; font-size: .92rem; line-height: 1.6; }
.ma-info .badge { width: 38px; height: 38px; border-radius: 11px; display: grid;
  place-items: center; background: #fff; color: var(--ma-accent); flex: 0 0 auto;
  box-shadow: var(--ma-shadow); }

.ma-empty { display: flex; flex-direction: column; align-items: center; gap: .5rem;
  color: var(--ma-muted); padding: 1.6rem 1rem; text-align: center; font-size: .92rem;
  border: 1.5px dashed #d8dcea; border-radius: 16px; background: rgba(255, 255, 255, .6); }
.ma-empty svg { color: #b4bccf; }
/* ---- navigation ----------------------------------------------------------------- */
.st-key-nav { gap: .2rem; }
[data-testid="stSidebarHeader"] { height: 2.4rem; padding-bottom: 0; margin-bottom: .4rem; }
.st-key-nav button { justify-content: flex-start; padding: .5rem .8rem; border-radius: 10px;
  font-weight: 600; }
.st-key-nav button > div { justify-content: flex-start; }
.st-key-nav [data-testid="stBaseButton-tertiary"] { color: #aeb8d8; }
.st-key-nav [data-testid="stBaseButton-tertiary"]:hover { color: #fff;
  background: rgba(255, 255, 255, .06); }
.st-key-nav-live button { background: rgba(225, 29, 72, .16); color: #fda4af;
  border-color: rgba(251, 113, 133, .4); }

/* ---- page header, tags, meeting rows --------------------------------------------- */
.ma-page-head { margin: .2rem 0 1rem 0; }
.ma-page-head h1 { font-size: 1.75rem; font-weight: 800; margin: 0; padding: 0; line-height: 1.2;
  color: var(--ma-text); }
.ma-page-head p { margin: .3rem 0 0 0; color: var(--ma-muted); font-size: .98rem; }
.ma-tag { display: inline-block; font-size: .78rem; font-weight: 600; color: #4338ca;
  background: var(--ma-accent-soft); border-radius: 6px; padding: .08rem .45rem; }
.ma-tags { display: inline-flex; flex-wrap: wrap; gap: .35rem; }
[class*="st-key-mrow-"], [class*="st-key-panel-"] { background: var(--ma-card);
  border-radius: 14px; }
[class*="st-key-mrow-"] { padding: .75rem 1rem; transition: border-color .15s; }
/* Streamlit pulls Markdown up by 1rem, which clips a card that holds only HTML */
[class*="st-key-mrow-"] [data-testid="stMarkdownContainer"] { margin-bottom: 0; }
[class*="st-key-mrow-"]:hover { border-color: var(--ma-accent-line); }
.ma-mrow .t { font-weight: 650; color: var(--ma-text); font-size: 1rem; line-height: 1.4; }
.ma-mrow .s { display: flex; flex-wrap: wrap; align-items: center; gap: .3rem .7rem;
  color: var(--ma-muted); font-size: .85rem; margin-top: .2rem; }

/* ---- start page -------------------------------------------------------------------- */
.st-key-cta { margin: .2rem 0 .6rem 0; }
.ma-hero.home { padding: 2.1rem 2rem; margin-bottom: 1rem; }
.ma-hero.home h1 { font-size: 2.1rem; }
.ma-hero.home p { max-width: 46rem; font-size: 1.02rem; line-height: 1.6; margin-top: .5rem; }
.ma-flow { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 0;
  background: var(--ma-card); border: 1px solid var(--ma-border); border-radius: 16px;
  box-shadow: var(--ma-shadow); }
.ma-flow .step { position: relative; padding: 1.2rem 1.2rem 1.25rem 1.2rem; }
.ma-flow .step + .step { border-left: 1px solid var(--ma-border); }
.ma-flow .step + .step::before { content: ""; position: absolute; left: -6px; top: 2.05rem;
  width: 10px; height: 10px; background: var(--ma-card); transform: rotate(45deg);
  border-top: 1px solid var(--ma-border); border-right: 1px solid var(--ma-border); }
.ma-flow .ico { width: 40px; height: 40px; border-radius: 11px; display: grid;
  place-items: center; color: var(--ma-accent); background: var(--ma-accent-soft); }
.ma-flow .t { font-family: var(--ma-head); font-weight: 700; margin: .75rem 0 .25rem 0;
  color: var(--ma-text); }
.ma-flow .d { color: var(--ma-muted); font-size: .88rem; line-height: 1.55; }
.ma-example { display: grid; grid-template-columns: 1fr auto 1fr; gap: .9rem;
  align-items: center; background: var(--ma-card); border: 1px solid var(--ma-border);
  border-radius: 16px; padding: 1.1rem 1.2rem; box-shadow: var(--ma-shadow); }
.ma-example .cap { font-size: .8rem; font-weight: 600; color: var(--ma-muted);
  margin-bottom: .5rem; }
.ma-example .say { background: #f4f5fa; border-radius: 4px 12px 12px 12px; font-size: .9rem;
  padding: .5rem .75rem; margin-bottom: .45rem; color: #1e293b; line-height: 1.5; }
.ma-example .say b { color: var(--ma-accent); font-size: .78rem; display: block; }
.ma-example .say.other b { color: #0d9488; }
.ma-example .arrow { color: var(--ma-faint); }
.ma-example .res { border: 1px solid var(--ma-accent-line); border-radius: 12px;
  padding: .75rem .85rem; }
.ma-example .res .t { font-weight: 650; color: var(--ma-text); margin-bottom: .5rem; }
.ma-check { list-style: none; margin: 0; padding: .3rem 1.1rem; background: var(--ma-card);
  border: 1px solid var(--ma-border); border-radius: 16px; box-shadow: var(--ma-shadow); }
.ma-check li { display: flex; gap: .65rem; align-items: flex-start; padding: .65rem 0; margin: 0;
  font-size: .92rem; line-height: 1.5; color: #1e293b; }
.ma-check li + li { border-top: 1px solid #f0f2f7; }
.ma-check .ok { color: #059669; margin-top: .1rem; }
.ma-check .no { color: #d97706; margin-top: .1rem; }
.ma-check code { font-size: .82rem; }
.ma-due { list-style: none; margin: 0; padding: .3rem 1.1rem; background: var(--ma-card);
  border: 1px solid var(--ma-border); border-radius: 16px; box-shadow: var(--ma-shadow); }
.ma-due li { padding: .6rem 0; margin: 0; }
.ma-due li + li { border-top: 1px solid #f0f2f7; }
.ma-due .t { color: var(--ma-text); font-weight: 600; font-size: .93rem; line-height: 1.4; }
.ma-due .s { color: var(--ma-muted); font-size: .83rem; margin-top: .1rem; }
.ma-due .late { color: #be123c; font-weight: 600; }

/* ---- chat ------------------------------------------------------------------------------- */
[data-testid="stChatMessageAvatarCustom"] { background: var(--ma-accent-soft);
  color: var(--ma-accent); }

/* ---- template sections --------------------------------------------------------------- */
.ma-sections { display: grid; grid-template-columns: repeat(auto-fit, minmax(240px, 1fr));
  gap: .8rem; margin-top: .9rem; }
.ma-sections .sec { background: var(--ma-card); border: 1px solid var(--ma-border);
  border-radius: 14px; padding: .9rem 1.1rem; }
.ma-sections .t { font-family: var(--ma-head); font-weight: 700; font-size: .95rem;
  color: var(--ma-text); margin-bottom: .4rem; }
.ma-sections ul { margin: 0; padding-left: 1.05rem; }
.ma-sections li { color: #1e293b; font-size: .92rem; line-height: 1.55; margin: .25rem 0; }

@media (max-width: 1000px) {
  .ma-flow { grid-template-columns: 1fr 1fr; }
  .ma-flow .step + .step { border-left: 0; }
  .ma-flow .step + .step::before { display: none; }
}
@media (max-width: 640px) {
  .ma-flow, .ma-example { grid-template-columns: 1fr; }
  .ma-example .arrow { transform: rotate(90deg); justify-self: center; }
  .ma-line { grid-template-columns: 3.6rem 1fr; }
  .ma-line .txt { grid-column: 1 / -1; }
}
@media (prefers-reduced-motion: reduce) { .ma-rec .dot { animation: none; } }
</style>
"""
).replace("FONTS", _FONTS)


# --- icons ---------------------------------------------------------------------------

_ICON_PATHS = {
    "mic": '<rect x="9" y="2" width="6" height="12" rx="3"/>'
    '<path d="M5 10v1a7 7 0 0 0 14 0v-1M12 18v4"/>',
    "user": '<circle cx="12" cy="8" r="4"/><path d="M4 21a8 8 0 0 1 16 0"/>',
    "calendar": '<rect x="3" y="5" width="18" height="16" rx="2"/><path d="M16 3v4M8 3v4M3 11h18"/>',
    "clock": '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
    "check": '<path d="M20 6 9 17l-5-5"/>',
    "check-circle": '<circle cx="12" cy="12" r="9"/><path d="m8.5 12.5 2.5 2.5 5-5.5"/>',
    "list": '<path d="M10 6h10M10 12h10M10 18h10"/>'
    '<path d="m3.5 6 1.2 1.2L7 5M3.5 12l1.2 1.2L7 11M3.5 18l1.2 1.2L7 17"/>',
    "lines": '<path d="M4 6h16M4 10h16M4 14h10M4 18h7"/>',
    "alert": '<path d="M12 3 2 20h20L12 3z"/><path d="M12 10v4M12 17h.01"/>',
    "lock": '<rect x="4" y="11" width="16" height="10" rx="2"/><path d="M8 11V7a4 4 0 0 1 8 0v4"/>',
    "sparkles": '<path d="M12 3l1.9 5.1L19 10l-5.1 1.9L12 17l-1.9-5.1L5 10l5.1-1.9z"/>'
    '<path d="M19 15l.7 1.8 1.8.7-1.8.7L19 20l-.7-1.8-1.8-.7 1.8-.7z"/>',
    "arrow": '<path d="M4 12h16M14 6l6 6-6 6"/>',
    "quote": '<path d="M7 7h4v4c0 3-1.5 5-4 6M14 7h4v4c0 3-1.5 5-4 6"/>',
    "inbox": '<path d="M3 13h5l2 3h4l2-3h5"/><path d="M5 5h14l2 8v6H3v-6z"/>',
    "cpu": '<rect x="6" y="6" width="12" height="12" rx="2"/><rect x="9.5" y="9.5" width="5" height="5"/>'
    '<path d="M9 2v3M15 2v3M9 19v3M15 19v3M2 9h3M2 15h3M19 9h3M19 15h3"/>',
    "layers": '<path d="m12 3 9 5-9 5-9-5z"/><path d="m3 13 9 5 9-5"/>',
    "zap": '<path d="M13 2 4 14h7l-1 8 9-12h-7z"/>',
    "globe": '<circle cx="12" cy="12" r="9"/><path d="M3 12h18M12 3c2.5 3 2.5 15 0 18M12 3c-2.5 3-2.5 15 0 18"/>',
    "headphones": '<path d="M3 15v-3a9 9 0 0 1 18 0v3"/>'
    '<rect x="3" y="14" width="4" height="7" rx="1.5"/><rect x="17" y="14" width="4" height="7" rx="1.5"/>',
    "file-audio": '<path d="M14 3H6a1 1 0 0 0-1 1v16a1 1 0 0 0 1 1h12a1 1 0 0 0 1-1V8z"/>'
    '<path d="M14 3v5h5M9 13v3M12 11v7M15 14v1"/>',
}


def icon(name: str, size: int = 16, stroke: float = 2.0) -> str:
    return (
        f'<svg class="ma-i" width="{size}" height="{size}" viewBox="0 0 24 24" fill="none" '
        f'stroke="currentColor" stroke-width="{stroke}" stroke-linecap="round" '
        f'stroke-linejoin="round" aria-hidden="true">{_ICON_PATHS[name]}</svg>'
    )


def logo(size: int = 48) -> str:
    """App mark: a speech bubble holding a waveform, on a violet-to-cyan tile."""
    gid = f"ma-logo-g{size}"
    bars = "".join(
        f'<line x1="{x}" y1="{23 - h / 2}" x2="{x}" y2="{23 + h / 2}"/>'
        for x, h in ((16, 4), (20, 10), (24, 15), (28, 8), (32, 4))
    )
    return (
        f'<svg class="ma-logo" width="{size}" height="{size}" viewBox="0 0 48 48" '
        f'xmlns="http://www.w3.org/2000/svg" role="img" aria-label="Meeting Agent">'
        f'<defs><linearGradient id="{gid}" x1="0" y1="0" x2="1" y2="1">'
        '<stop offset="0" stop-color="#7c6cff"/><stop offset=".55" stop-color="#5b4cf0"/>'
        '<stop offset="1" stop-color="#22b8e6"/></linearGradient></defs>'
        f'<rect width="48" height="48" rx="13" fill="url(#{gid})"/>'
        '<path d="M14 12.5h20a5.5 5.5 0 0 1 5.5 5.5v10a5.5 5.5 0 0 1-5.5 5.5h-9.5l-6 5v-5'
        'H14A5.5 5.5 0 0 1 8.5 28V18a5.5 5.5 0 0 1 5.5-5.5z" fill="#fff" fill-opacity=".16" '
        'stroke="#fff" stroke-opacity=".6" stroke-width="1.4"/>'
        f'<g stroke="#fff" stroke-width="2.6" stroke-linecap="round">{bars}</g>'
        '<path d="M38.5 5.5l.9 2.3 2.3.9-2.3.9-.9 2.3-.9-2.3-2.3-.9 2.3-.9z" fill="#fff"/>'
        "</svg>"
    )


# --- small pieces -------------------------------------------------------------------

_SPEAKER_COLORS = ["#5b4cf0", "#0d9488", "#d97706", "#db2777", "#2563eb", "#7c3aed"]
_AVATAR_COLORS = ["#5b4cf0", "#0d9488", "#d97706", "#db2777", "#2563eb", "#7c3aed", "#0891b2"]


def pill(text: str, kind: str = "", icon_name: str | None = None) -> str:
    ico = icon(icon_name, 13) if icon_name else ""
    return f'<span class="ma-pill {kind}">{ico}{escape(text)}</span>'


def avatar(name: str) -> str:
    color = _AVATAR_COLORS[sum(map(ord, name)) % len(_AVATAR_COLORS)]
    initial = escape(name.strip()[:1].upper() or "?")
    return f'<span class="ma-avatar" style="background:{color}">{initial}</span>'


def hero(title: str, tagline: str) -> str:
    """Banner of the start page."""
    return (
        f'<div class="ma-hero home"><div class="ma-hero-row">{logo(72)}'
        f'<div class="grow"><h1>{escape(title)}</h1><p>{escape(tagline)}</p></div></div></div>'
    )


def page_header(title: str, subtitle: str) -> str:
    return f'<div class="ma-page-head"><h1>{escape(title)}</h1><p>{escape(subtitle)}</p></div>'


def tag_list(tags: list[str]) -> str:
    if not tags:
        return ""
    chips = "".join(f'<span class="ma-tag">#{escape(x)}</span>' for x in tags)
    return f'<span class="ma-tags">{chips}</span>'


def meeting_row(title: str, subtitle: str, tags: list[str], state: str = "") -> str:
    """One line of the archive; ``state`` flags a meeting that still needs work."""
    flag = pill(state, "warn") if state else ""
    return (
        f'<div class="ma-mrow"><div class="t">{escape(title)}</div>'
        f'<div class="s"><span>{escape(subtitle)}</span>{tag_list(tags)}{flag}</div></div>'
    )


def _with_code(text: str) -> str:
    """Escaped text with `backticks` shown as code."""
    return re.sub(r"`([^`]+)`", r"<code>\1</code>", escape(text))


def flow(items: list[tuple[str, str, str]]) -> str:
    """ "How it works": (icon, title, text) in order."""
    cells = "".join(
        f'<div class="step"><div class="ico">{icon(ico, 20)}</div>'
        f'<div class="t">{escape(title)}</div><div class="d">{escape(text)}</div></div>'
        for ico, title, text in items
    )
    return f'<div class="ma-flow">{cells}</div>'


def example(
    said: str, lines: list[tuple[str, str]], got: str, task: str, owner: str, due: str
) -> str:
    """Two spoken lines next to the task extracted from them."""
    talk = "".join(
        f'<div class="say{" other" if i % 2 else ""}"><b>{escape(who)}</b>{escape(text)}</div>'
        for i, (who, text) in enumerate(lines)
    )
    person = f'<span class="ma-pill accent">{avatar(owner)}{escape(owner)}</span>'
    return (
        f'<div class="ma-example"><div><div class="cap">{escape(said)}</div>{talk}</div>'
        f'<div class="arrow">{icon("arrow", 22)}</div>'
        f'<div><div class="cap">{escape(got)}</div><div class="res">'
        f'<div class="t">{escape(task)}</div>'
        f'<span class="ma-tags">{person}{pill(due, "accent", "calendar")}</span>'
        "</div></div></div>"
    )


def checklist(rows: list[tuple[bool, str]]) -> str:
    items = "".join(
        f'<li><span class="{"ok" if ok else "no"}">'
        f"{icon('check-circle' if ok else 'alert', 18)}</span><span>{_with_code(text)}</span></li>"
        for ok, text in rows
    )
    return f'<ul class="ma-check">{items}</ul>'


def due_list(rows: list[tuple[str, str, str, str, bool]]) -> str:
    """Upcoming tasks: (task, person, day, time left, overdue)."""
    items = []
    for task, person, day, left, late in rows:
        who = f"{escape(person)} · " if person else ""
        cls = ' class="late"' if late else ""
        items.append(
            f'<li><div class="t">{escape(task)}</div><div class="s">{who}{escape(day)} · '
            f"<span{cls}>{escape(left)}</span></div></li>"
        )
    return f'<ul class="ma-due">{"".join(items)}</ul>'


def sections(groups: list[tuple[str, list[str]]]) -> str:
    """Notes grouped under the headings of the meeting template."""
    cells = []
    for title, notes in groups:
        items = "".join(f"<li>{escape(x)}</li>" for x in notes)
        cells.append(f'<div class="sec"><div class="t">{escape(title)}</div><ul>{items}</ul></div>')
    return f'<div class="ma-sections">{"".join(cells)}</div>'


def sidebar_brand(title: str, subtitle: str) -> str:
    return (
        f'<div class="ma-brand">{logo(38)}<div><div class="name">{escape(title)}</div>'
        f'<div class="sub">{escape(subtitle)}</div></div></div>'
    )


def side_label(text: str) -> str:
    return f'<div class="ma-side-label">{escape(text)}</div>'


def status_row(text: str, ok: bool, meta: str = "") -> str:
    extra = f'<span class="meta">{escape(meta)}</span>' if meta else ""
    return (
        f'<div class="ma-status {"ok" if ok else "off"}"><span class="dot"></span>'
        f"<span>{escape(text)}</span>{extra}</div>"
    )


def privacy_note(text: str) -> str:
    return f'<div class="ma-privacy">{icon("lock", 15)}<span>{escape(text)}</span></div>'


def meeting_header(title: str, subtitle: str, tags: list[str]) -> str:
    return (
        f'<div class="ma-meeting-head"><div class="icon">{icon("file-audio", 22)}</div>'
        f'<div><h2>{escape(title)}</h2><div class="ma-sub">{escape(subtitle)}</div>'
        f"{tag_list(tags)}</div></div>"
    )


def stats(items: list[tuple[str, ...]]) -> str:
    """Stat cards from ``(label, value)`` or ``(label, value, icon, tone)`` tuples."""
    cells = []
    for item in items:
        label, value = item[0], item[1]
        ico = item[2] if len(item) > 2 else "layers"
        tone = item[3] if len(item) > 3 else "slate"
        size = " sm" if len(value) > 9 else ""
        cells.append(
            f'<div class="ma-stat tone-{tone}"><div class="badge">{icon(ico, 20)}</div>'
            f'<div style="min-width:0"><div class="label">{escape(label)}</div>'
            f'<div class="value{size}" title="{escape(value)}">{escape(value)}</div></div></div>'
        )
    return f'<div class="ma-stats">{"".join(cells)}</div>'


def _summary_html(text: str) -> str:
    """Escaped summary on a single line: a newline would end the HTML block and let
    Streamlit's Markdown parser loose on the rest (summaries from older prompt versions
    contain ``**labels**`` and bullet lists)."""
    lines = []
    for raw in (text or DASH).splitlines():
        line = raw.strip().replace("**", "").replace("__", "")
        if not line:
            continue
        if line[:2] in ("- ", "* ", "• "):
            line = "• " + line[2:].strip()
        lines.append(escape(line))
    return "<br>".join(lines) or escape(DASH)


def summary_box(text: str, kicker: str = "") -> str:
    head = f'<div class="kicker">{icon("sparkles", 14)}{escape(kicker)}</div>' if kicker else ""
    return f'<div class="ma-summary">{head}<div class="text">{_summary_html(text)}</div></div>'


def section_title(text: str, icon_name: str, count: int | None = None) -> str:
    badge = f'<span class="count">{count}</span>' if count is not None else ""
    return f'<div class="ma-section-title">{icon(icon_name, 18)}{escape(text)}{badge}</div>'


def info_card(text: str, icon_name: str = "headphones") -> str:
    return (
        f'<div class="ma-info"><div class="badge">{icon(icon_name, 20)}</div>'
        f"<div>{escape(text)}</div></div>"
    )


def empty(text: str, icon_name: str = "inbox") -> str:
    return f'<div class="ma-empty">{icon(icon_name, 28, 1.6)}<span>{escape(text)}</span></div>'


def steps(lines: list[str]) -> str:
    return '<ol class="ma-steps">' + "".join(f"<li>{escape(x)}</li>" for x in lines) + "</ol>"


def recording_badge(label: str, elapsed: str) -> str:
    return (
        f'<div class="ma-rec"><span class="dot"></span>{escape(label)}'
        f'<span class="time">{escape(elapsed)}</span></div>'
    )


# --- cards ---------------------------------------------------------------------------


def _quote(text: str) -> str:
    return f'<div class="quote">{icon("quote", 14)}<span>{escape(text)}</span></div>'


def action_card(i: int, a: ActionItem, lang: str) -> str:
    unknown = t("md.unknown", lang=lang)
    owner = (
        f'<span class="ma-pill accent">{avatar(a.owner)}{escape(a.owner)}</span>'
        if a.owner
        else pill(unknown, "muted", "user")
    )
    meta = [
        owner,
        pill(due_text(a, lang), "accent", "calendar")
        if a.due or a.due_date
        else pill(unknown, "muted", "calendar"),
        pill(short_ts(a.timestamp), "mono", "clock"),
    ]
    meta += [pill(w, "warn", "alert") for w in [*a.changes, *a.warnings]]
    return (
        f'<div class="ma-card action"><div class="num">{i}</div><div class="body">'
        f'<div class="title">{escape(a.task)}</div>'
        f'<div class="meta">{"".join(meta)}</div>{_quote(a.evidence_quote)}</div></div>'
    )


def decision_card(i: int, d: Decision, lang: str) -> str:
    superseded = d.superseded_by is not None
    meta = [pill(short_ts(d.timestamp), "mono", "clock")]
    if superseded:
        note = f" → #{d.superseded_by + 1}" if d.superseded_by is not None else ""
        meta.append(pill(f"{t('ui.superseded', lang=lang)}{note}", "warn", "alert"))
    meta += [pill(w, "warn", "alert") for w in d.warnings]
    cls = "ma-card decision" + (" superseded" if superseded else "")
    return (
        f'<div class="{cls}"><div class="num">{icon("check", 16, 2.6)}</div><div class="body">'
        f'<div class="title">{escape(d.text)}</div>'
        f'<div class="meta">{"".join(meta)}</div>{_quote(d.evidence_quote)}</div></div>'
    )


def compact_list(rows: list[tuple[str, str] | tuple[str, str, str]]) -> str:
    """Rows of (timestamp, text[, owner]) for the overview, inside a card."""
    items = []
    for row in rows:
        ts, txt = row[0], row[1]
        who = row[2] if len(row) > 2 else ""
        tail = f'<span class="who">{avatar(who)} {escape(who)}</span>' if who else ""
        items.append(f'<li>{pill(ts, "mono")}<span class="txt">{escape(txt)}</span>{tail}</li>')
    return f'<div class="ma-panel"><ul class="ma-compact">{"".join(items)}</ul></div>'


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
            color = colors.get(s.speaker or "", "#64748b")
            who = f'<span class="who" style="color:{color}">{escape(s.speaker or "")}</span>'
        rows.append(
            f'<div class="ma-line"><span class="ts">{short_ts(s.start)}</span>{who}'
            f'<span class="txt">{_highlight(s.text.strip(), q)}</span></div>'
        )
    if not rows:
        return ""
    cls = "ma-transcript" if colors else "ma-transcript nospk"
    return f'<div class="{cls}">{"".join(rows)}</div>'
