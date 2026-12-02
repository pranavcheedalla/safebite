"""Look and feel for SafeBite. CSS is loaded once from app.py."""
import html

import streamlit as st

GRAIN = ("data:image/svg+xml;utf8,<svg xmlns='http://www.w3.org/2000/svg' width='160' height='160'>"
         "<filter id='n'><feTurbulence type='fractalNoise' baseFrequency='.8' numOctaves='2'/>"
         "<feColorMatrix values='0 0 0 0 .35  0 0 0 0 .3  0 0 0 0 .2  0 0 0 .07 0'/></filter>"
         "<rect width='160' height='160' filter='url(%23n)'/></svg>")

CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Fraunces:ital,opsz,wght@0,9..144,500;0,9..144,700;1,9..144,500&family=Inter:wght@400;500;600&display=swap');

:root {
  --forest: #17372E; --forest-2: #0F2922;
  --paper: #F4EEE1; --card: #FFFCF5; --ink: #1D2622; --muted: #66706A;
  --line: #1D2622; --soft: #DDD4C0;
  --terracotta: #C8553D; --saffron: #E3A53A; --sage: #A9BFA3; --plum: #5B3A5E;
}

/* ---------- Base (readable in light and dark mode) ---------- */
.stApp { background-color: var(--paper); background-image: url("GRAIN_URL");
  font-family: 'Inter', system-ui, sans-serif; }
.stApp, .stApp p, .stApp li, .stApp label, .stApp h1, .stApp h2, .stApp h3,
.stApp [data-testid="stWidgetLabel"] p, .stApp [data-testid="stMetricValue"],
.stApp [data-testid="stMetricLabel"] { color: var(--ink); }
.stApp [data-testid="stCaptionContainer"] { color: var(--muted); }
h1, h2, h3 { font-family: 'Fraunces', Georgia, serif !important; font-weight: 700;
  letter-spacing: -0.02em; }
[data-testid="stHeader"], [data-testid="stToolbar"], #MainMenu, footer { display: none !important; }
.block-container { max-width: 1200px; padding: 1.4rem 2rem 2.5rem; }

/* ---------- Tabs ---------- */
[data-baseweb="tab-list"] { gap: 2px; border-bottom: 2px solid var(--ink); }
button[data-baseweb="tab"] { background: transparent; padding: 10px 18px; height: auto; }
button[data-baseweb="tab"] p { color: var(--muted) !important; font-family: 'Fraunces', serif;
  font-size: 1.05rem; font-weight: 500; }
button[data-baseweb="tab"][aria-selected="true"] p { color: var(--ink) !important; font-weight: 700; }
[data-baseweb="tab-highlight"] { background: var(--terracotta) !important; height: 4px; }
[data-baseweb="tab-border"] { display: none; }

/* ---------- Inputs, cards, buttons ---------- */
[data-baseweb="input"], [data-baseweb="input"] > div, [data-baseweb="textarea"],
[data-baseweb="select"] > div { background: #fff !important; border-radius: 6px; }
[data-baseweb="input"], [data-baseweb="textarea"] { border: 1.5px solid var(--ink); }
.stApp input, .stApp textarea { color: var(--ink) !important;
  -webkit-text-fill-color: var(--ink) !important; background: #fff !important; }
.stApp input::placeholder { color: #8A948F !important; -webkit-text-fill-color: #8A948F !important; }
[data-testid="stForm"] { background: var(--card); border: 1.5px solid var(--ink);
  border-radius: 10px; padding: 1.4rem; box-shadow: 5px 5px 0 var(--ink); }
[data-testid="stMetric"], [data-testid="stExpander"] { background: var(--card);
  border: 1.5px solid var(--ink); border-radius: 8px; box-shadow: 3px 3px 0 var(--soft); }
[data-testid="stMetric"] { padding: .7rem 1rem; }
.stButton > button, .stFormSubmitButton > button, .stDownloadButton > button {
  border-radius: 6px; font-weight: 600; padding: .5rem 1.1rem; background: var(--card);
  border: 1.5px solid var(--ink); box-shadow: 3px 3px 0 var(--ink);
  transition: transform .08s, box-shadow .08s; }
.stButton > button p, .stFormSubmitButton > button p, .stDownloadButton > button p { color: var(--ink); }
.stButton > button:hover, .stFormSubmitButton > button:hover { transform: translate(2px, 2px);
  box-shadow: 1px 1px 0 var(--ink); border-color: var(--ink); }
button[kind="primary"], button[kind="primaryFormSubmit"] { background: var(--forest); }
button[kind="primary"] p, button[kind="primaryFormSubmit"] p { color: #FFFCF5 !important; }

/* ---------- Top bar ---------- */
.sbx-brand { font-family: 'Fraunces', Georgia, serif; font-size: 1.6rem; font-weight: 700;
  color: var(--forest); letter-spacing: -0.03em; }
.sbx-brand i { color: var(--terracotta); font-weight: 500; }
.sbx-user { display: flex; align-items: center; justify-content: flex-end; gap: 10px; font-size: .92rem; }
.sbx-avatar { width: 32px; height: 32px; border-radius: 50%; background: var(--saffron);
  border: 1.5px solid var(--ink); display: flex; align-items: center; justify-content: center;
  font-family: 'Fraunces', serif; font-weight: 700; color: var(--ink); }

/* ---------- Stats strip ---------- */
.sbx-stats { display: grid; grid-template-columns: repeat(auto-fit, minmax(170px, 1fr));
  gap: 14px; margin: 16px 0 20px; }
.sbx-stat { background: var(--card); border: 1.5px solid var(--ink); border-radius: 8px;
  padding: 12px 16px; box-shadow: 3px 3px 0 var(--ink); }
.sbx-stat-num { font-family: 'Fraunces', serif; font-size: 2.2rem; font-weight: 700; line-height: 1; }
.sbx-stat-label { font-size: .78rem; text-transform: uppercase; letter-spacing: .08em;
  color: var(--muted); margin-top: 6px; }
.sbx-stat-bar { height: 5px; border-radius: 3px; margin-top: 8px; }

/* ---------- Signed-out screen ---------- */
.sbx-hero { background: var(--forest); border: 1.5px solid var(--ink); border-radius: 14px;
  padding: 1.8rem; box-shadow: 8px 8px 0 var(--ink); min-height: 76vh;
  display: flex; flex-direction: column; justify-content: space-between; gap: 1.2rem; }
.stApp .sbx-hero, .stApp .sbx-hero p, .stApp .sbx-hero h1, .stApp .sbx-hero div { color: #F4EEE1; }
.sbx-hero .sbx-brand { color: #F4EEE1; }
.sbx-hero .sbx-brand i { color: var(--saffron); }
.stApp .sbx-hero h1 { font-size: 2.5rem; line-height: 1.05; margin: 0 0 .6rem; padding: 0; }
.stApp .sbx-hero h1 i { color: var(--saffron); font-weight: 500; }
.stApp .sbx-hero p.sbx-lede { color: #C9D8CF; margin: 0; max-width: 34ch; }
.sbx-art { width: 100%; max-height: 210px; }
.sbx-feats { display: grid; grid-template-columns: 1fr 1fr; gap: 10px 18px; }
.sbx-feat { border-top: 1px solid rgba(244,238,225,.35); padding-top: 8px; }
.stApp .sbx-feat-n { color: var(--saffron); font-family: 'Fraunces', serif; font-style: italic; font-size: .9rem; }
.stApp .sbx-feat-t { font-family: 'Fraunces', serif; font-weight: 700; font-size: 1.05rem; }
.stApp .sbx-feat-d { color: #B8C9BF; font-size: .82rem; line-height: 1.35; }
.stApp .sbx-fine { color: #9DB3A8; font-size: .75rem; }
.sbx-form-top { margin-top: 6vh; }
.sbx-form-top h2 { margin: 0 0 .2rem; font-size: 2.1rem; }
.sbx-sub { color: var(--muted); margin-bottom: 1.1rem; }
.sbx-auth-switch { display: flex; align-items: center; gap: .75rem; color: var(--muted);
  font-size: .88rem; margin: 1.25rem 0 .65rem; }
.sbx-auth-switch::before, .sbx-auth-switch::after {
  content: ""; height: 1px; background: var(--soft); flex: 1; }

/* ---------- Shared section headings, cards and alerts (used by every tab) ---------- */
.sbx-section { margin: .4rem 0 .9rem; }
.stApp .sbx-section h2 { margin: 0; padding: 0; font-size: 1.7rem; }
.sbx-section .sbx-sub { margin: .15rem 0 0; }
.sbx-card { background: var(--card); border: 1.5px solid var(--ink); border-radius: 10px;
  padding: 14px 18px; box-shadow: 3px 3px 0 var(--ink); margin-bottom: 12px; }
.stApp .sbx-card-h { font-size: .75rem; text-transform: uppercase; letter-spacing: .08em;
  color: var(--muted); margin-bottom: 6px; }
.sbx-row { display: flex; justify-content: space-between; gap: 10px; padding: 6px 0;
  border-top: 1px solid var(--soft); font-size: .93rem; }
.sbx-row:first-of-type { border-top: 0; }
.sbx-dot { display: inline-block; width: 10px; height: 10px; border-radius: 50%;
  margin-right: 8px; border: 1px solid var(--ink); vertical-align: middle; }
.sbx-alert { border: 3px solid var(--ink); border-radius: 12px; padding: 18px 22px;
  margin: 12px 0; box-shadow: 5px 5px 0 var(--ink); }
.stApp .sbx-alert, .stApp .sbx-alert div, .stApp .sbx-alert li, .stApp .sbx-alert b { color: #fff; }
.stApp .sbx-alert-t { font-family: 'Fraunces', serif; font-size: 1.9rem; font-weight: 700; line-height: 1.1; }
.sbx-alert ul { margin: 6px 0 0; padding-left: 22px; font-size: 1.05rem; }
.sbx-alert li { margin: 3px 0; }
.stApp .sbx-alert .sbx-badge { background: #fff; color: var(--ink); padding: 1px 8px;
  border-radius: 4px; font-size: .8rem; font-weight: 700; margin-left: 6px; }
.stApp .sbx-alert-note { margin-top: 10px; font-size: .92rem; opacity: .92; }
.sbx-empty { color: var(--muted); font-size: .93rem; padding: 4px 0; }
</style>
""".replace("GRAIN_URL", GRAIN)


def apply_style():
    st.markdown(CSS, unsafe_allow_html=True)


ART = (
    "<svg class='sbx-art' viewBox='0 0 420 220' xmlns='http://www.w3.org/2000/svg'>"
    "<circle cx='210' cy='110' r='96' fill='#A9BFA3' stroke='#1D2622' stroke-width='2'/>"
    "<path d='M92 128 Q210 238 328 128 Z' fill='#F4EEE1' stroke='#1D2622' stroke-width='2.5'/>"
    "<circle cx='170' cy='112' r='38' fill='#C8553D' stroke='#1D2622' stroke-width='2.5'/>"
    "<path d='M170 76 q-16 -18 -34 -10 q14 16 34 10z' fill='#2F6B4F' stroke='#1D2622' stroke-width='2'/>"
    "<path d='M170 76 q16 -18 34 -10 q-14 16 -34 10z' fill='#3E8A62' stroke='#1D2622' stroke-width='2'/>"
    "<ellipse cx='246' cy='118' rx='38' ry='30' fill='#E3A53A' stroke='#1D2622' stroke-width='2.5'/>"
    "<path d='M208 118 q-10 -4 -8 -12 M284 118 q10 -4 8 -12' stroke='#1D2622' stroke-width='2.5' fill='none'/>"
    "<path d='M236 106 q10 -8 22 0' stroke='#F4EEE1' stroke-width='3' fill='none' stroke-linecap='round'/>"
    "<circle cx='208' cy='128' r='16' fill='#5B3A5E' stroke='#1D2622' stroke-width='2.5'/>"
    "<path d='M30 190 Q80 170 130 190 T230 190 T330 190 T400 188' stroke='#E3A53A' "
    "stroke-width='3' fill='none' stroke-linecap='round'/>"
    "<circle cx='60' cy='40' r='6' fill='#E3A53A'/><circle cx='370' cy='48' r='9' fill='#C8553D'/>"
    "<circle cx='350' cy='170' r='5' fill='#A9BFA3'/>"
    "</svg>"
)


def brand_html():
    return "<div class='sbx-brand'>Safe<i>Bite</i> 🥗</div>"


def hero_html():
    features = [
        ("01", "Profile", "Save allergies, medications and foods to avoid once."),
        ("02", "Scanner", "Check any barcode and get a clear answer."),
        ("03", "Calories", "Log meals against your daily goal."),
        ("04", "Symptoms", "Chat about how you feel, with your profile in mind."),
    ]
    rows = "".join(
        f"<div class='sbx-feat'><div class='sbx-feat-n'>{n}</div>"
        f"<div class='sbx-feat-t'>{t}</div><div class='sbx-feat-d'>{d}</div></div>"
        for n, t, d in features
    )
    return (
        "<div class='sbx-hero'>"
        "<div class='sbx-brand'>Safe<i>Bite</i> 🥗</div>"
        "<div><h1>Eat with <i>confidence</i>, one scan at a time.</h1>"
        "<p class='sbx-lede'>One profile powers four tools, so every check is personal.</p></div>"
        f"{ART}"
        f"<div class='sbx-feats'>{rows}</div>"
        "<div class='sbx-fine'>A student project. Not medical advice. Always read the package label.</div>"
        "</div>"
    )


def form_heading(title, subtitle):
    st.markdown(
        f"<div class='sbx-form-top'><h2>{html.escape(title)}</h2>"
        f"<div class='sbx-sub'>{html.escape(subtitle)}</div></div>",
        unsafe_allow_html=True,
    )


def user_chip(username):
    st.markdown(
        f"<div class='sbx-user'><div class='sbx-avatar'>{html.escape(username[:1].upper())}</div>"
        f"<div>{html.escape(username)}</div></div>",
        unsafe_allow_html=True,
    )


def stat_strip(user):
    history = user.get("scan_history", [])
    flagged = sum(1 for h in history if h.get("level") in ("caution", "avoid"))
    stats = [
        (len(user.get("allergies", [])), "Allergies", "#C8553D"),
        (len(user.get("medications", [])), "Medications", "#5B3A5E"),
        (len(history), "Scans saved", "#A9BFA3"),
        (flagged, "Flagged scans", "#E3A53A"),
    ]
    cards = "".join(
        f"<div class='sbx-stat'><div class='sbx-stat-num'>{n}</div>"
        f"<div class='sbx-stat-label'>{label}</div>"
        f"<div class='sbx-stat-bar' style='background:{color}'></div></div>"
        for n, label, color in stats
    )
    st.markdown(f"<div class='sbx-stats'>{cards}</div>", unsafe_allow_html=True)

# ---------------------------------------------------------------------------
# Shared building blocks. Use these in every tab so the app looks like one app.
# Every argument is plain text; it is escaped here, so product data is safe to pass.
# ---------------------------------------------------------------------------
LEVEL_COLORS = {"avoid": "#B3261E", "caution": "#C77D0A", "safe": "#2E7D4F"}
LEVEL_LABELS = {"avoid": "Avoid", "caution": "Caution", "safe": "Clear"}


def section(title, subtitle=""):
    """Heading at the top of a tab or block."""
    sub = f"<div class='sbx-sub'>{html.escape(subtitle)}</div>" if subtitle else ""
    st.markdown(f"<div class='sbx-section'><h2>{html.escape(title)}</h2>{sub}</div>",
                unsafe_allow_html=True)


def card(heading, rows=None, empty="Nothing here yet."):
    """A bordered card. rows is a list of (left_text, right_text, level_or_None)."""
    body = ""
    for left, right, level in rows or []:
        dot = (f"<span class='sbx-dot' style='background:{LEVEL_COLORS[level]}'></span>"
               if level in LEVEL_COLORS else "")
        body += (f"<div class='sbx-row'><div>{dot}{html.escape(str(left))}</div>"
                 f"<div>{html.escape(str(right))}</div></div>")
    if not body:
        body = f"<div class='sbx-empty'>{html.escape(empty)}</div>"
    st.markdown(f"<div class='sbx-card'><div class='sbx-card-h'>{html.escape(heading)}</div>{body}</div>",
                unsafe_allow_html=True)


def alert(level, title, items=(), note=""):
    """Big, hard-to-miss warning. items is a list of (text, badge_or_empty)."""
    lis = "".join(
        f"<li>{html.escape(text)}"
        + (f"<span class='sbx-badge'>{html.escape(badge.upper())}</span>" if badge else "")
        + "</li>"
        for text, badge in items
    )
    st.markdown(
        f"<div class='sbx-alert' style='background:{LEVEL_COLORS.get(level, LEVEL_COLORS['avoid'])}'>"
        f"<div class='sbx-alert-t'>{html.escape(title)}</div>"
        + (f"<ul>{lis}</ul>" if lis else "")
        + (f"<div class='sbx-alert-note'>{html.escape(note)}</div>" if note else "")
        + "</div>",
        unsafe_allow_html=True,
    )
