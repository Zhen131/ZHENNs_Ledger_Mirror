"""The demo's look: the ledger's palette and cards, as one CSS string.

Every colour comes from the ledger's ``globals.css`` (canvas #f7f3eb, shell
#fffdf8, surface #ffffff, border #eadfcd, strong border #d9c6aa, ink
#2d251d, muted #786b5d, accent #df8f32, strong accent #b96516, soft accent
#fff0d6, success #3f7454, warning #9a641e, danger #a54135) — nothing is
invented here. ``app.py`` injects ``CSS`` once with ``st.html``.
"""

from __future__ import annotations

CANVAS = "#f7f3eb"
SHELL = "#fffdf8"
SURFACE = "#ffffff"
BORDER = "#eadfcd"
BORDER_STRONG = "#d9c6aa"
INK = "#2d251d"
MUTED = "#786b5d"
ACCENT = "#df8f32"
ACCENT_STRONG = "#b96516"
ACCENT_SOFT = "#fff0d6"
SUCCESS = "#3f7454"
SUCCESS_SOFT = "#e8f2ec"
WARNING = "#9a641e"
DANGER = "#a54135"
SHADOW_SOFT = "0 8px 24px rgba(85, 59, 30, 0.07)"
FONT_STACK = '-apple-system, BlinkMacSystemFont, "PingFang SC", "Helvetica Neue", Arial, sans-serif'
MONO_STACK = 'ui-monospace, SFMono-Regular, Menlo, Consolas, monospace'

# Streamlit theme values handed to `streamlit run` on the command line (the
# same as .streamlit/config.toml, for when the working directory is elsewhere).
STREAMLIT_THEME = {
    "theme.primaryColor": ACCENT,
    "theme.backgroundColor": CANVAS,
    "theme.secondaryBackgroundColor": SHELL,
    "theme.textColor": INK,
    "theme.font": "sans serif",
    "theme.sidebar.backgroundColor": SHELL,
    "browser.gatherUsageStats": "false",
    "server.headless": "true",
    "server.address": "localhost",
}

CSS = f"""
/* ---- Streamlit's own chrome: top bar, hamburger menu, footer, deploy button ---- */
header[data-testid="stHeader"], #MainMenu, footer, [data-testid="stToolbar"], [data-testid="stDecoration"],
[data-testid="stStatusWidget"], [data-testid="stAppDeployButton"], .stDeployButton, [data-testid="stSidebarCollapseButton"],
[data-testid="stSidebarCollapsedControl"] {{ display: none !important; }}

/* ---- canvas, font, sidebar ---- */
html, body, .stApp {{ background: {CANVAS}; color: {INK}; }}
.stApp, .stApp *:not([data-testid="stIconMaterial"]):not(code):not(pre):not(.lm-mono):not(.lm-mono *) {{ font-family: {FONT_STACK}; }}
[data-testid="stMainBlockContainer"], .block-container {{ padding: 28px 34px 64px 34px; max-width: 1560px; }}
[data-testid="stSidebar"] {{ background: {SHELL}; border-right: 1px solid {BORDER}; }}
[data-testid="stSidebar"] [data-testid="stSidebarContent"] {{ background: {SHELL}; }}
[data-testid="stSidebar"] [data-testid="stSidebarUserContent"] {{ padding: 30px 20px 24px 20px; }}
[data-testid="stSidebar"][aria-expanded="true"] {{ width: 296px !important; min-width: 296px !important; }}

/* ---- sidebar: eyebrow, title, the three entries ---- */
.lm-side-eyebrow {{ font-size: 11px; font-weight: 700; letter-spacing: 0.16em; text-transform: uppercase; color: {ACCENT_STRONG}; margin: 0 0 6px 8px; }}
.lm-side-title {{ font-size: 19px; font-weight: 700; color: {INK}; margin: 0 0 26px 8px; white-space: nowrap; }}
[class*="st-key-nav_"] {{ gap: 0; }}
[class*="st-key-nav_"] [data-testid="stPageLink-NavLink"] {{
  display: flex; align-items: center; gap: 12px; width: 100%; padding: 11px 14px; border-radius: 14px;
  color: {MUTED}; font-size: 15px; font-weight: 600; text-decoration: none; background: transparent; margin: 0;
}}
[class*="st-key-nav_"] [data-testid="stPageLink-NavLink"] *, [class*="st-key-nav_"] [data-testid="stPageLink-NavLink"] p {{ color: {MUTED}; font-weight: 600; font-size: 14.5px; overflow: visible; text-overflow: clip; }}
[class*="st-key-nav_"] [data-testid="stPageLink-NavLink"] [data-testid="stIconMaterial"] {{ font-size: 20px; }}
[class*="st-key-nav_"] [data-testid="stPageLink-NavLink"]:hover {{ background: {CANVAS}; }}
[class*="_active"] [data-testid="stPageLink-NavLink"] {{ background: {ACCENT_SOFT}; }}
[class*="_active"] [data-testid="stPageLink-NavLink"] *, [class*="_active"] [data-testid="stPageLink-NavLink"] p {{ color: {ACCENT_STRONG}; }}
.lm-side-foot {{ font-size: 12px; color: {MUTED}; margin: 28px 8px 0 8px; line-height: 1.5; }}

/* ---- sidebar: the language switch, two cells; the current one in the nav's active colours ---- */
[class*="st-key-lang_switch"] {{ margin-top: 10px; }}
[class*="st-key-lang_switch"] [role="radiogroup"] {{ display: flex; width: 100%; border: 1px solid {BORDER}; border-radius: 12px; overflow: hidden; background: {SURFACE}; gap: 0; }}
[class*="st-key-lang_switch"] [role="radiogroup"] button {{
  flex: 1 1 0; margin: 0; border: none; border-radius: 0; background: transparent; padding: 7px 0; box-shadow: none; min-height: 0;
}}
[class*="st-key-lang_switch"] [role="radiogroup"] button + button {{ border-left: 1px solid {BORDER}; }}
[class*="st-key-lang_switch"] [role="radiogroup"] button p {{ color: {MUTED}; font-size: 13.5px; font-weight: 600; }}
[class*="st-key-lang_switch"] [role="radiogroup"] button > div {{ width: 100%; justify-content: center; }}
[class*="st-key-lang_switch"] [role="radiogroup"] button:hover {{ background: {CANVAS}; }}
[class*="st-key-lang_switch"] [role="radiogroup"] button[aria-checked="true"], [class*="st-key-lang_switch"] [role="radiogroup"] button[aria-checked="true"]:hover {{ background: {ACCENT_SOFT}; }}
[class*="st-key-lang_switch"] [role="radiogroup"] button[aria-checked="true"] p {{ color: {ACCENT_STRONG}; }}

/* ---- the simulated ledger's banner, on top of every page (53B S-6) ---- */
.lm-banner-simulated {{ background: {ACCENT_SOFT}; color: {ACCENT_STRONG}; font-size: 12.5px; font-weight: 600; line-height: 1.45;
  padding: 7px 14px; border: 1px solid {BORDER}; border-radius: 10px; margin: 0 0 10px 0; }}

/* ---- page head ---- */
.lm-page-head {{ display: flex; justify-content: space-between; align-items: flex-end; gap: 16px; padding-bottom: 18px; margin-bottom: 8px; border-bottom: 1px solid {BORDER}; }}
.lm-page-eyebrow {{ font-size: 13px; color: {MUTED}; margin: 0 0 4px 0; }}
.lm-page-title {{ font-size: 24px; font-weight: 700; color: {INK}; margin: 0; line-height: 1.2; }}
.lm-page-status {{ font-size: 13px; color: {SUCCESS}; white-space: nowrap; }}
.lm-eyebrow {{ font-size: 11px; font-weight: 700; letter-spacing: 0.16em; text-transform: uppercase; color: {ACCENT_STRONG}; }}

/* ---- cards ---- */
.lm-card, [class*="st-key-card_"] {{
  background: {SURFACE}; border: 1px solid {BORDER}; border-radius: 20px; padding: 20px 24px; box-shadow: {SHADOW_SOFT};
}}
[class*="st-key-card_"] {{ padding: 22px 24px 24px 24px; }}
.lm-card-title {{ font-size: 18px; font-weight: 700; color: {INK}; margin: 0; }}
.lm-card-sub {{ font-size: 13px; color: {MUTED}; margin: 4px 0 0 0; line-height: 1.5; }}
.lm-card-foot {{ font-size: 12px; color: {MUTED}; margin-top: 14px; display: flex; gap: 10px; align-items: center; flex-wrap: wrap; }}
.lm-grid {{ display: grid; gap: 16px; }}
.lm-grid-3 {{ grid-template-columns: repeat(3, minmax(0, 1fr)); }}
.lm-grid-2 {{ grid-template-columns: repeat(2, minmax(0, 1fr)); }}
@media (max-width: 1100px) {{ .lm-grid-3 {{ grid-template-columns: repeat(2, minmax(0, 1fr)); }} }}
@media (max-width: 720px) {{ .lm-grid-3, .lm-grid-2 {{ grid-template-columns: minmax(0, 1fr); }} }}

/* ---- metric cards ---- */
.lm-metric .lm-metric-label {{ font-size: 13px; color: {MUTED}; }}
.lm-metric .lm-metric-value {{ font-size: 24px; font-weight: 600; color: {INK}; font-variant-numeric: tabular-nums; margin-top: 8px; line-height: 1.2; }}
.lm-metric .lm-metric-sub {{ font-size: 12px; color: {MUTED}; margin-top: 6px; }}
.lm-metric-value.lm-small {{ font-size: 20px; }}

/* ---- page 2's table: the words between the pager's two buttons (57B S-2) ---- */
.lm-pager-where {{ font-size: 13px; color: {MUTED}; margin: 0; text-align: center; white-space: nowrap; font-variant-numeric: tabular-nums; }}

/* ---- the ⓘ on pages 1 and 2 (57B): a small round mark; resting the mouse on it, or reaching it with the
   keyboard, opens a box. Plain CSS, no script. The box opens across the element that holds the mark (the card, or
   the block the card's head is in), under the mark, so it never leaves the card nor, on a phone, the screen ---- */
.lm-card-title:has(+ .lm-info) {{ display: inline-block; vertical-align: middle; }}
.lm-card:has(> .lm-info), [data-testid="stHtml"]:has(> .lm-info) {{ position: relative; }}
.lm-info {{ display: inline-block; vertical-align: middle; box-sizing: border-box; width: 18px; height: 18px; margin-left: 8px;
  border: 1px solid {BORDER_STRONG}; border-radius: 50%; background: {SURFACE}; color: {MUTED}; text-align: center;
  font-size: 11px; font-weight: 700; line-height: 16px; cursor: help; outline: none; }}
.lm-info:hover, .lm-info:focus, .lm-info:focus-within {{ color: {ACCENT_STRONG}; border-color: {ACCENT}; }}
.lm-info:focus-visible {{ box-shadow: 0 0 0 3px {ACCENT_SOFT}; }}
.lm-info-box {{ display: none; position: absolute; left: 16px; right: 16px; z-index: 1000; max-width: 560px; margin-top: 8px;
  box-sizing: border-box; padding: 12px 14px; background: {SURFACE}; border: 1px solid {BORDER_STRONG}; border-radius: 12px;
  box-shadow: {SHADOW_SOFT}; color: {INK}; font-size: 12.5px; font-weight: 400; line-height: 1.55; text-align: left;
  white-space: normal; letter-spacing: normal; text-transform: none; cursor: auto; }}
.lm-info-box::before {{ content: ""; position: absolute; left: 0; right: 0; top: -10px; height: 10px; }}
.lm-info:hover .lm-info-box, .lm-info:focus .lm-info-box, .lm-info:focus-within .lm-info-box {{ display: block; }}
.lm-info-row {{ display: block; margin: 0 0 6px 0; }}
.lm-info-row:last-child {{ margin-bottom: 0; }}
.lm-info-row strong {{ font-weight: 600; color: {MUTED}; margin-right: 6px; }}

/* ---- page 1's six cards said plainly (57B S-5): the question, the academic name, the plain reading; the ⓘ in the corner ---- */
.lm-indicator > .lm-info {{ float: right; margin: 0 0 0 8px; }}
.lm-indicator > .lm-info .lm-info-box {{ top: 46px; margin-top: 0; }}
.lm-indicator-question {{ font-size: 16px; font-weight: 700; color: {INK}; line-height: 1.35; margin-top: 6px; }}
.lm-indicator-academic {{ font-size: 12px; color: {MUTED}; margin-top: 3px; }}
.lm-indicator-plain {{ font-size: 13px; color: {INK}; line-height: 1.55; margin-top: 8px; }}

/* ---- page 1's Details, folded away in its card (57B S-5): the fold's head reads like a card title ---- */
.st-key-card_details [data-testid="stExpander"] details {{ border: none; background: transparent; }}
.st-key-card_details [data-testid="stExpander"] summary {{ padding: 0; }}
.st-key-card_details [data-testid="stExpander"] summary p {{ font-size: 16px; font-weight: 700; color: {INK}; }}

/* ---- pills and status dots ---- */
.lm-pill {{ display: inline-block; padding: 2px 10px; border-radius: 999px; font-size: 12px; font-weight: 600; line-height: 18px; white-space: nowrap; }}
.lm-pill-buy {{ color: {SUCCESS}; background: {SUCCESS_SOFT}; }}
.lm-pill-sell {{ color: {WARNING}; background: {ACCENT_SOFT}; }}
.lm-pill-src {{ color: {MUTED}; background: {CANVAS}; }}
.lm-dot {{ display: inline-block; width: 9px; height: 9px; border-radius: 50%; margin-right: 6px; vertical-align: middle; }}
.lm-dot-ok {{ background: {SUCCESS}; }}
.lm-dot-small {{ background: {ACCENT}; }}
.lm-dot-none {{ background: {BORDER_STRONG}; }}

/* ---- the light on page 3: a dot, the level's words, what it was compared with (52B S-6) ---- */
.lm-light {{ display: flex; align-items: center; gap: 12px; flex-wrap: wrap; }}
.lm-light-dot {{ display: inline-block; width: 16px; height: 16px; border-radius: 50%; background: {MUTED}; flex: none; }}
.lm-light-level {{ font-size: 20px; font-weight: 700; color: {INK}; }}
.lm-light-meta {{ font-size: 13px; color: {MUTED}; }}
.lm-light-worse .lm-light-dot {{ background: {DANGER}; }}
.lm-light-worse .lm-light-level {{ color: {DANGER}; }}
.lm-light-better .lm-light-dot {{ background: {SUCCESS}; }}
.lm-light-better .lm-light-level {{ color: {SUCCESS}; }}
.lm-card .lm-light + .lm-mono {{ margin-top: 14px; }}

/* ---- page 3's K-line chart: the lines under it (53B S-3) ---- */
.lm-kline-note {{ font-size: 12.5px; color: {MUTED}; margin: 6px 2px 0 2px; line-height: 1.5; }}
.lm-kline-focus {{ font-size: 13.5px; color: {INK}; margin: 10px 2px 0 2px; line-height: 1.55; }}
.lm-kline-focus strong {{ font-weight: 600; font-variant-numeric: tabular-nums; }}
.lm-kline-focus span {{ display: block; color: {MUTED}; }}

/* ---- page 3 said plainly (55B): what the sentence was read as, the ⓘ and the sentence under the light, the small tables ---- */
.lm-read {{ display: flex; flex-wrap: wrap; align-items: center; gap: 8px; margin: 2px 0 0 0; }}
.lm-read-title {{ font-size: 13px; color: {MUTED}; margin-right: 2px; }}
.lm-read-group {{ display: inline-flex; flex-wrap: wrap; align-items: center; gap: 8px; }}
.lm-read-horizon {{ margin-left: 6px; padding-left: 14px; border-left: 1px solid {BORDER_STRONG}; }}
.lm-read-note {{ font-size: 12px; color: {MUTED}; }}
.lm-tag {{ display: inline-block; padding: 3px 11px; border-radius: 999px; font-size: 13px; font-weight: 600; line-height: 18px; white-space: nowrap; }}
.lm-tag-used {{ background: {ACCENT_SOFT}; color: {ACCENT_STRONG}; border: 1px solid {ACCENT}; }}
.lm-tag-left {{ background: transparent; color: {MUTED}; border: 1px dashed {BORDER_STRONG}; font-weight: 500; }}
.lm-tag-horizon {{ background: {SURFACE}; color: {INK}; border: 1px solid {BORDER_STRONG}; }}
.lm-light-card {{ display: flex; flex-wrap: wrap; align-items: center; column-gap: 8px; }}
.lm-conclusion {{ flex-basis: 100%; font-size: 15px; line-height: 1.6; color: {INK}; margin: 12px 0 0 0; }}
.lm-card .lm-light + .lm-conclusion {{ margin-top: 10px; }}
.lm-how {{ position: relative; display: inline-flex; align-items: center; justify-content: center; width: 24px; height: 24px; border-radius: 50%;
  font-size: 15px; line-height: 1; color: {MUTED}; cursor: help; outline: none; }}
.lm-how:hover, .lm-how:focus {{ color: {ACCENT_STRONG}; background: {ACCENT_SOFT}; }}
.lm-how:focus-visible {{ box-shadow: 0 0 0 2px {ACCENT}; }}
.lm-how-tip {{ display: none; position: absolute; top: calc(100% + 8px); left: 50%; transform: translateX(-50%); width: 340px; max-width: 80vw; z-index: 1000;
  background: {INK}; color: {SHELL}; font-size: 12.5px; font-weight: 400; line-height: 1.6; text-align: left; white-space: normal;
  padding: 10px 14px; border-radius: 12px; box-shadow: {SHADOW_SOFT}; }}
.lm-how:hover .lm-how-tip, .lm-how:focus .lm-how-tip, .lm-how:focus-within .lm-how-tip {{ display: block; }}
.lm-plain-line {{ font-size: 13.5px; color: {INK}; line-height: 1.6; margin: 0 0 8px 0; }}
.lm-plain-kind {{ font-size: 13px; font-weight: 700; color: {INK}; margin: 14px 0 2px 0; }}
.lm-plain-table td {{ padding: 8px 6px; }}
.lm-plain-table tr.lm-plain-on td {{ background: {ACCENT_SOFT}; }}
.lm-plain-table tr.lm-plain-on td.lm-field {{ color: {ACCENT_STRONG}; font-weight: 700; }}
.lm-plain-usual {{ font-size: 13px; color: {MUTED}; margin: 8px 2px 4px 2px; font-variant-numeric: tabular-nums; }}
.lm-model-title {{ font-size: 18px; font-weight: 700; color: {INK}; margin: 8px 0 0 2px; }}

/* ---- page 3's horizon switch (56B): the buttons under the light, the grey lines ---- */
[class*="st-key-look_horizon"] {{ margin-top: 2px; }}
.lm-horizon-note {{ font-size: 12.5px; color: {MUTED}; margin: 4px 2px 0 2px; line-height: 1.5; }}
/* the K-line's asset buttons wrap onto a second line when their column is too narrow, instead of running under the view switch (51D) */
[class*="st-key-kline_asset_"] [data-testid="stButtonGroup"] > div {{ flex-wrap: wrap; row-gap: 6px; }}
/* on a phone 55's small tables are wider than their card: they scroll inside it, the page does not */
.lm-plain-wrap {{ overflow-x: auto; }}
/* on a phone the light's ⓘ sits at a line's start, and its note, centred on it, ran off the left edge: it opens across the card instead */
@media (max-width: 720px) {{
  .lm-light-card {{ position: relative; }}
  .lm-light-card .lm-how {{ position: static; }}
  .lm-light-card .lm-how-tip {{ left: 12px; right: 12px; top: auto; width: auto; max-width: none; transform: none; align-self: flex-start; margin-top: 32px; }}
}}

/* ---- the crowd's mood (54B): a tag by the main light, a dot coloured from fear (red) to greed (green) ---- */
.lm-crowd-tag {{ display: inline-flex; align-items: center; gap: 8px; font-size: 13px; font-weight: 600; color: {INK}; background: {SURFACE};
  border: 1px solid {BORDER}; border-radius: 999px; padding: 6px 14px; white-space: nowrap; }}
.lm-crowd-dot {{ display: inline-block; width: 9px; height: 9px; border-radius: 50%; background: {MUTED}; flex: none; }}
.lm-crowd-extreme_fear, .lm-crowd-fear {{ background: {DANGER}; }}
.lm-crowd-greed, .lm-crowd-extreme_greed {{ background: {SUCCESS}; }}
.lm-crowd-fear, .lm-crowd-greed {{ opacity: 0.55; }}
.lm-crowd-table td .lm-crowd-dot {{ margin-right: 8px; vertical-align: middle; }}
.lm-crowd-table tr.lm-crowd-total td {{ border-top: 1px solid {BORDER_STRONG}; }}

/* ---- accent card (the paragraph on page 3) ---- */
.lm-accent-card {{ background: {ACCENT_SOFT}; border: 1px solid {BORDER}; border-radius: 20px; padding: 22px 26px; }}
.lm-accent-card p {{ font-size: 16px; line-height: 1.6; color: {INK}; margin: 0 0 12px 0; }}
.lm-accent-card .lm-disclaimer {{ font-size: 13px; color: {MUTED}; margin: 0; }}
.lm-accent-card .lm-byline {{ font-size: 12px; color: {MUTED}; margin: 4px 0 0 0; }}

/* ---- text colours, mono block ---- */
.lm-pos, .lm-table td.lm-pos {{ color: {SUCCESS}; }}
.lm-neg, .lm-table td.lm-neg {{ color: {DANGER}; }}
.lm-muted, .lm-table td.lm-muted {{ color: {MUTED}; }}
.lm-mono {{ font-family: {MONO_STACK}; font-size: 13px; line-height: 1.6; color: {MUTED}; white-space: pre-wrap; margin: 0; }}

/* ---- tables ---- */
.lm-table {{ width: 100%; border-collapse: collapse; font-size: 13.5px; }}
.lm-table th {{ text-align: left; font-size: 12px; font-weight: 600; color: {MUTED}; padding: 8px 6px; border-bottom: 1px solid {BORDER}; white-space: nowrap; }}
.lm-table td {{ padding: 11px 6px; border-bottom: 1px solid {BORDER}; vertical-align: top; color: {INK}; }}
.lm-table tr:last-child td {{ border-bottom: none; }}
.lm-table td.lm-num, .lm-table th.lm-num {{ text-align: right; font-variant-numeric: tabular-nums; white-space: nowrap; }}
.lm-table td.lm-words {{ min-width: 200px; line-height: 1.55; }}
.lm-table td.lm-field {{ color: {MUTED}; white-space: nowrap; font-size: 13px; }}
.lm-table td.lm-date {{ white-space: nowrap; font-variant-numeric: tabular-nums; }}

/* ---- Streamlit widgets inside cards ---- */
[class*="st-key-card_"] [data-testid="stTextArea"] textarea {{ background: {SHELL}; border: 1px solid {BORDER}; border-radius: 14px; color: {INK}; font-size: 15px; }}
[class*="st-key-card_"] [data-testid="stTextArea"] label {{ display: none; }}
[class*="st-key-card_"] .stButton button[kind="primary"] {{ background: {ACCENT}; border: none; border-radius: 12px; color: #ffffff; font-weight: 700; padding: 8px 22px; }}
[class*="st-key-card_"] .stButton button[kind="primary"]:hover {{ background: {ACCENT_STRONG}; }}
/* the button's word is never cut to "…": in a narrow window the button grows past its column instead */
[class*="st-key-card_"] .stButton button[kind="primary"] {{ min-width: max-content; white-space: nowrap; }}
[class*="st-key-card_"] .stButton button[kind="primary"] p {{ overflow: visible; text-overflow: clip; }}
.lm-hint {{ font-size: 12px; color: {MUTED}; margin: 0; }}
[data-testid="stAlert"] {{ border-radius: 14px; }}
"""
