import streamlit as st
import requests
import pandas as pd
import plotly.graph_objects as go
from datetime import datetime
import time
import os

API_BASE = "http://localhost:8000/api/v1"
REQUEST_TIMEOUT = 30
BACKEND_ENV_PATH = "/home/kethanvr/Documents/Main-Projects/bluewhale/backend/.env"


def read_backend_env(path=BACKEND_ENV_PATH):
    values = {}
    try:
        with open(path, "r", encoding="utf-8") as f:
            for raw_line in f:
                line = raw_line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                key, value = line.split("=", 1)
                values[key.strip()] = value.strip().strip('"').strip("'")
    except Exception:
        pass
    return values


ENV_VALUES = read_backend_env()
GEMINI_MODEL_DEFAULT = os.getenv("LLM_MODEL") or ENV_VALUES.get("LLM_MODEL", "gemini-1.5-pro")
GEMINI_API_KEY_DEFAULT = os.getenv("LLM_API_KEY") or ENV_VALUES.get("LLM_API_KEY") or os.getenv("GEMINI_KEY", "")
LOCAL_LLM_MODEL_DEFAULT = os.getenv("LOCAL_LLM") or ENV_VALUES.get("LOCAL_LLM", "ollama/qwen2.5-coder:7b")
LOCAL_LLM_BASE_URL_DEFAULT = os.getenv("LOCAL_LLM_BASE_URL") or ENV_VALUES.get("LOCAL_LLM_BASE_URL", "http://localhost:11434")

st.set_page_config(
    page_title="BlueWhale Security",
    page_icon="🐋",
    layout="wide",
    initial_sidebar_state="expanded"
)

st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=DM+Sans:ital,opsz,wght@0,9..40,300;0,9..40,400;0,9..40,500;0,9..40,600;0,9..40,700;1,9..40,300&family=DM+Mono:wght@400;500&family=Syne:wght@700;800&display=swap');

:root {
    --ink:        #ffffff;
    --ink-soft:   #8892a4;
    --ink-muted:  #4a5568;
    --surface:    #12121a;
    --surface-2:  #0a0a0f;
    --surface-3:  #1e1e2e;
    --border:     #1e1e2e;
    --border-soft:#12121a;

    --blue:       #00d4ff;
    --blue-light: rgba(0, 212, 255, 0.1);
    --blue-glow:  rgba(0, 212, 255, 0.18);
    --blue-dark:  #0099cc;

    --red:        #ff4444;
    --red-critical: #ff2222;
    --red-light:  rgba(255, 34, 34, 0.1);
    --orange:     #ff8c00;
    --orange-light:rgba(255, 140, 0, 0.1);
    --amber:      #ffaa00;
    --amber-light:rgba(255, 170, 0, 0.1);
    --yellow:     #ffcc00;
    --yellow-light:rgba(255, 204, 0, 0.1);
    --green:      #00ff88;
    --green-light:rgba(0, 255, 136, 0.1);
    --purple:     #7c3aed;

    --radius:     12px;
    --radius-sm:  8px;
    --radius-lg:  20px;
    --transition: 0.22s cubic-bezier(0.4, 0, 0.2, 1);
    --shadow-sm:  0 1px 3px rgba(0,0,0,0.3), 0 1px 2px rgba(0,0,0,0.2);
    --shadow-md:  0 4px 16px rgba(0,0,0,0.4), 0 2px 6px rgba(0,0,0,0.2);
    --shadow-lg:  0 12px 40px rgba(0,0,0,0.5), 0 4px 12px rgba(0,0,0,0.3);
    --shadow-blue:0 8px 32px rgba(0,212,255,0.20);
}

/* ── Reset & Base ─────────────────────────────── */
*, *::before, *::after { box-sizing: border-box; }

html, body,
[data-testid="stAppViewContainer"],
[data-testid="stAppViewContainer"] > section,
.main .block-container {
    background: var(--surface-2) !important;
    font-family: 'DM Sans', -apple-system, sans-serif !important;
    color: var(--ink);
}

#MainMenu, footer, header, .stDeployButton { visibility: hidden; }

.block-container {
    padding: 2rem 2.5rem 4rem !important;
    max-width: 1280px !important;
}

/* ── Sidebar ──────────────────────────────────── */
[data-testid="stSidebar"] {
    background: var(--ink) !important;
    border-right: none !important;
    box-shadow: 4px 0 24px rgba(0,0,0,0.12);
}
[data-testid="stSidebar"] * {
    color: #c9d1db !important;
}
[data-testid="stSidebar"] .stButton > button {
    background: rgba(255,255,255,0.06) !important;
    border: 1px solid rgba(255,255,255,0.1) !important;
    color: #c9d1db !important;
    border-radius: var(--radius-sm) !important;
    font-size: 0.82rem !important;
    font-weight: 500 !important;
    padding: 10px 6px !important;
    transition: var(--transition) !important;
    letter-spacing: 0.2px;
}
[data-testid="stSidebar"] .stButton > button:hover {
    background: rgba(26,108,246,0.22) !important;
    border-color: rgba(26,108,246,0.45) !important;
    color: #fff !important;
    transform: none !important;
    box-shadow: none !important;
}

/* ── Header ───────────────────────────────────── */
.bw-header {
    background: var(--ink);
    border-radius: var(--radius-lg);
    padding: 52px 48px 44px;
    margin-bottom: 36px;
    position: relative;
    overflow: hidden;
}
.bw-header::before {
    content: '';
    position: absolute;
    inset: 0;
    background:
        radial-gradient(ellipse 60% 80% at 80% 50%, rgba(0,212,255,0.15) 0%, transparent 70%),
        radial-gradient(ellipse 40% 60% at 20% 80%, rgba(124,58,237,0.1) 0%, transparent 60%);
    pointer-events: none;
}
.bw-header-badge {
    display: inline-flex;
    align-items: center;
    gap: 6px;
    background: var(--blue-light);
    border: 1px solid rgba(0, 212, 255, 0.3);
    border-radius: 99px;
    padding: 4px 14px;
    font-size: 0.75rem;
    font-weight: 600;
    color: var(--blue);
    letter-spacing: 0.8px;
    text-transform: uppercase;
    margin-bottom: 20px;
}
.bw-header-title {
    font-family: 'Syne', sans-serif;
    font-size: 3rem;
    font-weight: 800;
    color: #ffffff;
    line-height: 1.1;
    margin: 0 0 14px;
    letter-spacing: -1.5px;
    position: relative;
}
.bw-header-title span {
    color: var(--blue);
}
.bw-header-sub {
    color: #8b97a8;
    font-size: 1rem;
    font-weight: 400;
    line-height: 1.6;
    margin: 0;
    max-width: 480px;
}
.bw-header-whale {
    position: absolute;
    right: 48px;
    top: 50%;
    transform: translateY(-50%);
    font-size: 7rem;
    opacity: 0.08;
    line-height: 1;
    user-select: none;
    pointer-events: none;
}

/* ── Metric Cards ─────────────────────────────── */
.metric-grid {
    display: grid;
    grid-template-columns: repeat(4, 1fr);
    gap: 16px;
    margin-bottom: 28px;
}
.metric-card {
    background: var(--surface);
    border: 1px solid var(--border);
    border-radius: var(--radius);
    padding: 24px 22px 20px;
    position: relative;
    overflow: hidden;
    box-shadow: var(--shadow-sm);
    transition: var(--transition);
}
.metric-card:hover {
    box-shadow: var(--shadow-md);
    border-color: #d0d9e6;
    transform: translateY(-2px);
}
.metric-card-accent {
    position: absolute;
    top: 0; left: 0; right: 0;
    height: 3px;
    border-radius: var(--radius) var(--radius) 0 0;
}
.metric-label {
    font-size: 0.72rem;
    font-weight: 600;
    color: var(--ink-muted);
    text-transform: uppercase;
    letter-spacing: 1.1px;
    margin-bottom: 10px;
}
.metric-value {
    font-family: 'Syne', sans-serif;
    font-size: 2.6rem;
    font-weight: 800;
    line-height: 1;
    margin: 2px 0 6px;
}
.metric-sub {
    font-size: 0.78rem;
    color: var(--ink-muted);
    font-weight: 500;
}

/* ── Info Banner ──────────────────────────────── */
.info-banner {
    display: flex;
    align-items: flex-start;
    gap: 12px;
    background: var(--blue-light);
    border: 1px solid var(--blue-glow);
    border-radius: var(--radius-sm);
    padding: 14px 18px;
    margin: 14px 0 20px;
    font-size: 0.9rem;
    color: var(--blue);
    line-height: 1.5;
}
.info-banner-icon {
    font-size: 1.1rem;
    flex-shrink: 0;
    margin-top: 1px;
}

/* ── Section Heading ──────────────────────────── */
.section-head {
    display: flex;
    align-items: center;
    gap: 10px;
    margin: 32px 0 18px;
}
.section-head h3 {
    font-family: 'Syne', sans-serif;
    font-size: 1.15rem;
    font-weight: 700;
    color: var(--ink);
    margin: 0;
    letter-spacing: -0.3px;
}
.section-head-line {
    flex: 1;
    height: 1px;
    background: var(--border);
}

/* ── Tab Bar ──────────────────────────────────── */
[data-baseweb="tab-list"] {
    background: var(--surface-3) !important;
    border-radius: var(--radius) !important;
    padding: 6px !important;
    gap: 4px !important;
    border: 1px solid var(--border) !important;
    margin-bottom: 20px !important;
}
[data-baseweb="tab"] {
    border-radius: var(--radius-sm) !important;
    font-family: 'DM Sans', sans-serif !important;
    font-size: 0.88rem !important;
    font-weight: 600 !important;
    color: var(--ink-soft) !important;
    padding: 9px 20px !important;
    border: none !important;
    background: transparent !important;
    transition: var(--transition) !important;
    opacity: 1 !important;
}
[aria-selected="true"] {
    background: var(--surface) !important;
    color: var(--ink) !important;
    box-shadow: var(--shadow-sm) !important;
}
[data-baseweb="tab"] p {
    color: inherit !important;
}

/* ── Buttons ──────────────────────────────────── */
.stButton > button {
    font-family: 'DM Sans', sans-serif !important;
    font-weight: 600 !important;
    font-size: 0.9rem !important;
    border-radius: var(--radius-sm) !important;
    padding: 10px 22px !important;
    border: 1.5px solid transparent !important;
    transition: var(--transition) !important;
    letter-spacing: 0.1px;
}
.stButton > button[kind="primary"],
.stButton > button[type="submit"] {
    background: var(--blue) !important;
    color: var(--surface-2) !important;
    border-color: var(--blue) !important;
    box-shadow: 0 4px 14px rgba(0,212,255,0.28) !important;
}
.stButton > button[kind="primary"]:hover,
.stButton > button[type="submit"]:hover {
    background: var(--blue-dark) !important;
    box-shadow: var(--shadow-blue) !important;
    transform: translateY(-1px) !important;
}
.stButton > button[kind="secondary"] {
    background: var(--surface) !important;
    color: var(--ink-soft) !important;
    border-color: var(--border) !important;
}
.stButton > button[kind="secondary"]:hover {
    border-color: var(--blue) !important;
    color: var(--blue) !important;
}

/* ── Inputs ───────────────────────────────────── */
.stTextInput > div > div > input,
.stNumberInput > div > div > input {
    font-family: 'DM Sans', sans-serif !important;
    border-radius: var(--radius-sm) !important;
    border: 1.5px solid var(--border) !important;
    padding: 11px 14px !important;
    font-size: 0.92rem !important;
    color: var(--ink) !important;
    background: var(--surface) !important;
    transition: var(--transition) !important;
}
.stTextInput > div > div > input:focus,
.stNumberInput > div > div > input:focus {
    border-color: var(--blue) !important;
    box-shadow: 0 0 0 3px var(--blue-glow) !important;
}
.stTextInput label, .stNumberInput label {
    font-weight: 600 !important;
    font-size: 0.82rem !important;
    color: var(--ink-soft) !important;
    letter-spacing: 0.3px;
}

/* ── Visibility & Contrast Boost ─────────────── */
.main .stMarkdown, .main .stMarkdown p,
.main label,
.main [data-testid="stWidgetLabel"],
.main [data-testid="stCaptionContainer"] {
    color: var(--ink-soft) !important;
    opacity: 1 !important;
}

div[role="radiogroup"] {
    background: var(--surface) !important;
    border: 1px solid var(--border) !important;
    border-radius: var(--radius-sm) !important;
    padding: 8px 12px !important;
}
div[role="radiogroup"] label,
div[role="radiogroup"] p,
[data-baseweb="radio"] label,
[data-baseweb="radio"] p {
    color: var(--ink) !important;
    opacity: 1 !important;
    font-weight: 600 !important;
}

.stTextArea textarea {
    background: var(--surface) !important;
    color: var(--ink) !important;
    border: 1.5px solid var(--border) !important;
    border-radius: var(--radius-sm) !important;
    font-family: 'DM Mono', monospace !important;
    font-size: 0.88rem !important;
}
.stTextArea textarea:focus {
    border-color: var(--blue) !important;
    box-shadow: 0 0 0 3px var(--blue-glow) !important;
}

[data-testid="stFileUploadDropzone"] * {
    color: var(--ink-soft) !important;
    opacity: 1 !important;
}

/* ── Selectbox ────────────────────────────────── */
[data-baseweb="select"] > div {
    border-radius: var(--radius-sm) !important;
    border: 1.5px solid var(--border) !important;
    background: var(--surface) !important;
}
[data-baseweb="select"] > div:focus-within {
    border-color: var(--blue) !important;
    box-shadow: 0 0 0 3px var(--blue-glow) !important;
}

/* ── File uploader ────────────────────────────── */
[data-testid="stFileUploadDropzone"] {
    border-radius: var(--radius) !important;
    border: 2px dashed var(--border) !important;
    background: var(--surface) !important;
    transition: var(--transition) !important;
}
[data-testid="stFileUploadDropzone"]:hover {
    border-color: var(--blue) !important;
    background: var(--blue-light) !important;
}

/* ── Progress Bar ─────────────────────────────── */
.stProgress > div > div > div > div {
    background: linear-gradient(90deg, var(--blue), var(--blue-dark)) !important;
    border-radius: 6px !important;
}
.stProgress > div > div > div {
    background: var(--surface-3) !important;
    border-radius: 6px !important;
}

/* ── Dataframe ────────────────────────────────── */
.stDataFrame, [data-testid="dataframe"] {
    border-radius: var(--radius) !important;
    border: 1px solid var(--border) !important;
    overflow: hidden !important;
    box-shadow: var(--shadow-sm) !important;
}
.stDataFrame th {
    background: var(--surface-3) !important;
    font-weight: 600 !important;
    font-size: 0.8rem !important;
    letter-spacing: 0.5px !important;
    color: var(--ink-soft) !important;
    text-transform: uppercase !important;
}
.stDataFrame td {
    font-size: 0.88rem !important;
    color: var(--ink-soft) !important;
}

/* ── Expanders ────────────────────────────────── */
[data-testid="expander"] {
    background: var(--surface) !important;
    border: 1px solid var(--border) !important;
    border-radius: var(--radius) !important;
    box-shadow: var(--shadow-sm) !important;
    margin-bottom: 8px !important;
    overflow: hidden;
    transition: var(--transition) !important;
}
[data-testid="expander"]:hover {
    border-color: #c8d3e0 !important;
    box-shadow: var(--shadow-md) !important;
}
[data-testid="expander"] summary {
    font-weight: 600 !important;
    font-size: 0.92rem !important;
    padding: 14px 18px !important;
    color: var(--ink) !important;
}

/* ── Status container ─────────────────────────── */
[data-testid="stStatusContainer"] {
    border-radius: var(--radius) !important;
    border: 1px solid var(--border) !important;
    background: var(--surface) !important;
    box-shadow: var(--shadow-md) !important;
}

/* ── Alerts ───────────────────────────────────── */
.stSuccess > div {
    background: var(--green-light) !important;
    border-left: 4px solid var(--green) !important;
    border-radius: var(--radius-sm) !important;
    font-size: 0.9rem !important;
}
.stError > div {
    background: var(--red-light) !important;
    border-left: 4px solid var(--red) !important;
    border-radius: var(--radius-sm) !important;
    font-size: 0.9rem !important;
}
.stWarning > div {
    background: var(--amber-light) !important;
    border-left: 4px solid var(--amber) !important;
    border-radius: var(--radius-sm) !important;
    font-size: 0.9rem !important;
}
.stInfo > div {
    background: var(--blue-light) !important;
    border-left: 4px solid var(--blue) !important;
    border-radius: var(--radius-sm) !important;
    font-size: 0.9rem !important;
}

/* ── Chart card wrapper ───────────────────────── */
.chart-card {
    background: var(--surface);
    border: 1px solid var(--border);
    border-radius: var(--radius);
    padding: 28px 24px;
    box-shadow: var(--shadow-sm);
}

/* ── Severity bar ─────────────────────────────── */
.sev-row { margin-bottom: 18px; }
.sev-row-top {
    display: flex;
    justify-content: space-between;
    align-items: baseline;
    margin-bottom: 7px;
}
.sev-label {
    font-size: 0.8rem;
    font-weight: 700;
    display: flex;
    align-items: center;
    gap: 6px;
}
.sev-dot {
    width: 8px;
    height: 8px;
    border-radius: 50%;
    flex-shrink: 0;
}
.sev-count {
    font-family: 'Syne', sans-serif;
    font-size: 1.15rem;
    font-weight: 800;
}
.sev-track {
    height: 8px;
    background: var(--surface-3);
    border-radius: 6px;
    overflow: hidden;
}
.sev-fill {
    height: 100%;
    border-radius: 6px;
    transition: width 0.6s cubic-bezier(0.4, 0, 0.2, 1);
}

/* ── Scan progress state ──────────────────────── */
.scan-step {
    background: var(--surface);
    border: 1px solid var(--border);
    border-radius: var(--radius);
    padding: 20px 22px;
    display: flex;
    align-items: flex-start;
    gap: 14px;
    box-shadow: var(--shadow-sm);
}
.scan-step-icon {
    font-size: 1.4rem;
    flex-shrink: 0;
}
.scan-step-title {
    font-weight: 700;
    font-size: 0.9rem;
    color: var(--ink);
    margin-bottom: 3px;
}
.scan-step-desc {
    font-size: 0.82rem;
    color: var(--ink-muted);
    line-height: 1.4;
}

/* ── Tag chips ────────────────────────────────── */
.chip {
    display: inline-flex;
    align-items: center;
    gap: 5px;
    padding: 3px 10px;
    border-radius: 99px;
    font-size: 0.74rem;
    font-weight: 700;
    letter-spacing: 0.4px;
}
.chip-critical { background: var(--red-light); color: var(--red); }
.chip-high     { background: var(--orange-light); color: var(--orange); }
.chip-medium   { background: var(--amber-light); color: var(--amber); }
.chip-low      { background: var(--green-light); color: var(--green); }

/* ── Empty state ──────────────────────────────── */
.empty-state {
    text-align: center;
    padding: 64px 24px;
    background: var(--surface);
    border: 2px dashed var(--border);
    border-radius: var(--radius-lg);
    color: var(--ink-muted);
}
.empty-state-icon { font-size: 3rem; margin-bottom: 16px; }
.empty-state h4 {
    font-family: 'Syne', sans-serif;
    font-size: 1.2rem;
    font-weight: 700;
    color: var(--ink-soft);
    margin: 0 0 8px;
}
.empty-state p { font-size: 0.9rem; margin: 0; }

/* ── Active scan badge ────────────────────────── */
.active-scan-badge {
    background: rgba(26,108,246,0.1);
    border: 1px solid rgba(26,108,246,0.25);
    border-radius: var(--radius-sm);
    padding: 12px 14px;
    margin: 12px 0;
    font-size: 0.82rem;
}
.active-scan-badge strong {
    display: block;
    color: #7fb3ff !important;
    font-size: 0.75rem;
    letter-spacing: 0.5px;
    margin-bottom: 4px;
}
.active-scan-badge code {
    font-family: 'DM Mono', monospace !important;
    font-size: 0.78rem;
    color: #8b97a8 !important;
    background: transparent !important;
}

/* ── Sidebar brand block ──────────────────────── */
.sidebar-brand {
    padding: 32px 20px 24px;
    border-bottom: 1px solid rgba(255,255,255,0.07);
    margin-bottom: 8px;
}
.sidebar-logo {
    font-size: 2.4rem;
    line-height: 1;
    margin-bottom: 10px;
    display: block;
}
.sidebar-name {
    font-family: 'Syne', sans-serif;
    font-size: 1.3rem;
    font-weight: 800;
    color: #ffffff !important;
    letter-spacing: -0.5px;
    display: block;
}
.sidebar-tagline {
    font-size: 0.72rem;
    color: #5a6880 !important;
    text-transform: uppercase;
    letter-spacing: 1px;
    font-weight: 600;
    display: block;
    margin-top: 3px;
}
.sidebar-version {
    font-size: 0.72rem;
    color: #3d4d60 !important;
    margin-top: 6px;
    display: inline-flex;
    align-items: center;
    gap: 5px;
    background: rgba(255,255,255,0.05);
    padding: 3px 8px;
    border-radius: 99px;
    border: 1px solid rgba(255,255,255,0.07);
}

/* ── Download buttons ─────────────────────────── */
.stDownloadButton > button {
    font-family: 'DM Sans', sans-serif !important;
    font-weight: 600 !important;
    font-size: 0.88rem !important;
    border-radius: var(--radius-sm) !important;
    padding: 10px 18px !important;
    background: var(--surface) !important;
    border: 1.5px solid var(--border) !important;
    color: var(--ink-soft) !important;
    transition: var(--transition) !important;
}
.stDownloadButton > button:hover {
    border-color: var(--blue) !important;
    color: var(--blue) !important;
    background: var(--blue-light) !important;
}

/* ── Divider ──────────────────────────────────── */
hr {
    border: none;
    height: 1px;
    background: var(--border);
    margin: 28px 0;
}

/* ── Code blocks ──────────────────────────────── */
.stCode, code {
    font-family: 'DM Mono', monospace !important;
    font-size: 0.84rem !important;
    border-radius: var(--radius-sm) !important;
}

/* ── Spinner override ─────────────────────────── */
.stSpinner > div { border-top-color: var(--blue) !important; }
</style>
""", unsafe_allow_html=True)

# ── Session State ──────────────────────────────────────────────────────────────
for key, default in {
    "task_id": None,
    "project_id": None,
    "current_page": "Home / Scan",
    "scan_complete": False,
    "model_choice": "🌐 Gemini API (Fast)",
}.items():
    if key not in st.session_state:
        st.session_state[key] = default

# ── Helpers ────────────────────────────────────────────────────────────────────
def color_for_score(score):
    if score is None:          return "#8892a4", "Unknown"
    if score <= 40:            return "#ff2222", "Critical Risk"
    elif score <= 70:          return "#ffaa00", "Moderate Risk"
    else:                      return "#00ff88", "Healthy"

def section_head(icon, title):
    st.markdown(f"""
    <div class="section-head">
        <span style="font-size:1.05rem">{icon}</span>
        <h3>{title}</h3>
        <div class="section-head-line"></div>
    </div>""", unsafe_allow_html=True)

SEVERITY_STYLES = {
    "CRITICAL": ("🔴", "#ff2222", "rgba(255,34,34,0.1)"),
    "HIGH":     ("🟠", "#ff8c00", "rgba(255,140,0,0.1)"),
    "MEDIUM":   ("🟡", "#ffcc00", "rgba(255,204,0,0.1)"),
    "LOW":      ("⚪", "#8892a4", "rgba(136,146,164,0.1)"),
}


def detect_language_from_filename(filename):
    ext = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    mapping = {
        "js": "javascript",
        "jsx": "javascript",
        "ts": "typescript",
        "tsx": "typescript",
        "py": "python",
        "php": "php",
        "java": "java",
        "html": "javascript",
        "css": "javascript",
    }
    return mapping.get(ext, "javascript")


def update_model_config(model_choice, gemini_key):
    if model_choice == "🌐 Gemini API (Fast)":
        key = (gemini_key or "").strip()
        if not key:
            st.error("Gemini API key is required. Set LLM_API_KEY or enter it in the field.")
            return False

        payload = {
            "llmConfig": {
                "llmProvider": "gemini",
                "llmModel": GEMINI_MODEL_DEFAULT,
                "llmApiKey": key,
                "geminiApiKey": key,
            }
        }
        try:
            res = requests.put(f"{API_BASE}/config/me", json=payload, timeout=REQUEST_TIMEOUT)
            if res.status_code not in [200, 201]:
                st.error(f"Failed to set Gemini config: {res.text}")
                return False
        except Exception as e:
            st.error(f"Failed to set Gemini config: {e}")
            return False
        return True

    ollama_base_url = LOCAL_LLM_BASE_URL_DEFAULT.rstrip("/")
    health_base = ollama_base_url[:-3] if ollama_base_url.endswith("/v1") else ollama_base_url

    try:
        ollama_res = requests.get(f"{health_base}/api/tags", timeout=5)
        if ollama_res.status_code != 200:
            st.error("Start Ollama first: run `ollama serve`")
            return False
    except Exception:
        st.error("Start Ollama first: run `ollama serve`")
        return False

    payload = {
        "llmConfig": {
            "llmProvider": "ollama",
            "llmModel": LOCAL_LLM_MODEL_DEFAULT,
            "llmBaseUrl": ollama_base_url,
            "ollamaBaseUrl": ollama_base_url,
        }
    }
    try:
        res = requests.put(f"{API_BASE}/config/me", json=payload, timeout=REQUEST_TIMEOUT)
        if res.status_code not in [200, 201]:
            st.error(f"Failed to set Ollama config: {res.text}")
            return False
    except Exception as e:
        st.error(f"Failed to set Ollama config: {e}")
        return False
    return True


def run_instant_scan(code, language):
    chunk_size = 6000
    needs_chunking = len(code) > 8000
    chunks = [code[i:i + chunk_size] for i in range(0, len(code), chunk_size)] if needs_chunking else [code]

    all_issues = []
    analysis_ids = []
    total_time = 0.0

    for idx, chunk in enumerate(chunks):
        payload = {"code": chunk, "language": language}
        res = requests.post(f"{API_BASE}/scan/instant", json=payload, timeout=REQUEST_TIMEOUT)
        if res.status_code not in [200, 201]:
            detail = res.text
            raise RuntimeError(f"Instant scan failed on chunk {idx + 1}/{len(chunks)}: {detail}")

        data = res.json()
        issues = data.get("issues", []) or []
        all_issues.extend(issues)
        total_time += float(data.get("analysis_time", 0) or 0)

        aid = data.get("analysis_id")
        if aid:
            analysis_ids.append(aid)

    quality_score = max(0, 100 - len(all_issues) * 5)
    return {
        "issues": all_issues,
        "quality_score": quality_score,
        "analysis_time": total_time,
        "chunks_scanned": len(chunks),
        "analysis_ids": analysis_ids,
    }


def render_instant_scan_result(result, source_label):
    if not result:
        return

    section_head("⚡", f"Instant Scan Results - {source_label}")
    issues = result.get("issues", []) or []
    score = result.get("quality_score", 0)
    s_color, s_label = color_for_score(score)
    analysis_time = result.get("analysis_time", 0)
    chunks_scanned = result.get("chunks_scanned", 1)

    col1, col2, col3 = st.columns(3)
    with col1:
        st.metric("Security Score", f"{int(score)}", s_label)
    with col2:
        st.metric("Issues Found", len(issues))
    with col3:
        st.metric("Analysis Time", f"{analysis_time:.1f}s")

    if chunks_scanned > 1:
        st.info(f"Large input detected. Scanned in {chunks_scanned} chunks and merged all findings.")

    if not issues:
        st.success("No vulnerabilities found in instant analysis.")
        return

    rows = []
    for issue in issues:
        sev = str(issue.get("severity", "LOW")).upper()
        icon, _, _ = SEVERITY_STYLES.get(sev, ("⚪", "#7a8694", "#f5f7fa"))
        rows.append({
            "Severity": f"{icon} {sev}",
            "Type": issue.get("type", issue.get("category", "other")),
            "Line": issue.get("line", "-"),
            "Title": issue.get("title", "Issue"),
        })

    st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)

    for idx, issue in enumerate(issues, 1):
        title = issue.get("title", f"Issue {idx}")
        sev = str(issue.get("severity", "LOW")).upper()
        icon, _, _ = SEVERITY_STYLES.get(sev, ("⚪", "#7a8694", "#f5f7fa"))
        with st.expander(f"{icon} {title}"):
            st.write(issue.get("description", "No description provided."))

# ── Sidebar ────────────────────────────────────────────────────────────────────
with st.sidebar:
    st.markdown("""
    <div class="sidebar-brand">
        <span class="sidebar-logo">🐋</span>
        <span class="sidebar-name">BlueWhale</span>
        <span class="sidebar-tagline">Security Intelligence</span>
        <span class="sidebar-version">● v1.0 Enterprise</span>
    </div>
    """, unsafe_allow_html=True)

    st.markdown('<div style="padding: 8px 4px;">', unsafe_allow_html=True)
    nav_c1, nav_c2, nav_c3 = st.columns(3)
    with nav_c1:
        if st.button("🏠 Home", use_container_width=True):
            st.session_state.current_page = "Home / Scan"; st.rerun()
    with nav_c2:
        if st.button("📊 Results", use_container_width=True):
            st.session_state.current_page = "Results"; st.rerun()
    with nav_c3:
        if st.button("📜 History", use_container_width=True):
            st.session_state.current_page = "History"; st.rerun()
    st.markdown("</div>", unsafe_allow_html=True)

    st.markdown('<hr style="border-color:rgba(255,255,255,0.06);margin:16px 0;">', unsafe_allow_html=True)

    if st.session_state.task_id:
        st.markdown(f"""
        <div class="active-scan-badge">
            <strong>● ACTIVE SCAN</strong>
            <code>{st.session_state.task_id[:14]}…</code>
        </div>""", unsafe_allow_html=True)

    st.markdown("""
    <div style="position:absolute;bottom:24px;left:0;right:0;padding:0 20px;">
        <div style="font-size:0.72rem;color:#3d4d60;line-height:1.7;">
            Enterprise-grade static analysis<br>
            Powered by BlueWhale Engine
        </div>
    </div>
    """, unsafe_allow_html=True)

# ── Page Router ────────────────────────────────────────────────────────────────
page = st.session_state.current_page

# ══════════════════════════════════════════════════════════════════════════════
#  HOME / SCAN
# ══════════════════════════════════════════════════════════════════════════════
if page == "Home / Scan":
    st.markdown("""
    <div class="bw-header">
        <div class="bw-header-whale">🐋</div>
        <div class="bw-header-badge">
            <span>●</span> Enterprise Security Scanner
        </div>
        <h1 class="bw-header-title">
            Find vulnerabilities<br>before they find <span>you.</span>
        </h1>
        <p class="bw-header-sub">
            Deep static analysis for modern codebases.
            Connect a repo or upload an archive to get started.
        </p>
    </div>
    """, unsafe_allow_html=True)

    section_head("🔐", "Start a Security Scan")

    st.markdown('<div class="chart-card" style="padding: 24px; margin-bottom: 32px;">', unsafe_allow_html=True)
    st.markdown("<div style='margin-bottom:12px;font-weight:700;color:var(--ink);'>⚙️ Analysis Engine Configuration</div>", unsafe_allow_html=True)
    c_left, c_right = st.columns([1, 1.5])
    with c_left:
        model_choice = st.radio(
            "Engine Select",
            ["🌐 Gemini API (Fast)", "🔒 Local Ollama (Private)"],
            label_visibility="collapsed",
            index=0 if st.session_state.model_choice == "🌐 Gemini API (Fast)" else 1,
        )
        st.session_state.model_choice = model_choice

    gemini_key = ""
    with c_right:
        if model_choice == "🌐 Gemini API (Fast)":
            gemini_key = st.text_input(
                "Gemini API Key",
                value=GEMINI_API_KEY_DEFAULT,
                type="password",
                placeholder="Enter Gemini API Key",
                label_visibility="collapsed",
            )
            st.caption(f"Model: {GEMINI_MODEL_DEFAULT}")
        else:
            st.caption(f"Connected to: {LOCAL_LLM_BASE_URL_DEFAULT}")
            st.caption(f"Model: {LOCAL_LLM_MODEL_DEFAULT}")
    st.markdown('</div>', unsafe_allow_html=True)

    tab1, tab2, tab3, tab4 = st.tabs([
        "  🔗  GitHub Repository  ",
        "  📦  Upload ZIP Archive  ",
        "  📄  Single File Upload  ",
        "  🧾  Paste Code  ",
    ])

    with tab1:
        st.markdown("""
        <div class="info-banner">
            <span class="info-banner-icon">💡</span>
            <span>Enter the full URL of a public or private GitHub repository and the branch you want to scan.</span>
        </div>""", unsafe_allow_html=True)

        col1, col2 = st.columns([3, 1])
        with col1:
            repo_url = st.text_input("Repository URL", placeholder="https://github.com/your-org/your-repo")
        with col2:
            branch = st.text_input("Branch", value="main")

        if st.button("🔍  Run Security Scan", type="primary", use_container_width=True, key="scan_github"):
            if repo_url:
                project_name = repo_url.rstrip("/").split("/")[-1]
                try:
                    with st.spinner("Initialising scan…"):
                        if not update_model_config(model_choice, gemini_key):
                            st.stop()

                        p_res = requests.post(f"{API_BASE}/projects/", json={
                            "name": project_name,
                            "repository_url": repo_url,
                            "source_type": "repository",
                            "repository_type": "github",
                            "default_branch": branch,
                        }, timeout=REQUEST_TIMEOUT)
                        if p_res.status_code in [200, 201]:
                            pid = p_res.json().get("id")
                            if pid:
                                s_res = requests.post(
                                    f"{API_BASE}/projects/{pid}/scan",
                                    timeout=REQUEST_TIMEOUT,
                                )
                                if s_res.status_code in [200, 201]:
                                    task_id = s_res.json().get("task_id")
                                    st.session_state.project_id = pid
                                    st.session_state.task_id = task_id
                                    st.session_state.scan_complete = False
                                    st.session_state.current_page = "Results"
                                    st.success("✅ Scan initiated — navigating to results…")
                                    time.sleep(1); st.rerun()
                                else:
                                    st.error(f"Failed to start scan: {s_res.text}")
                            else:
                                st.error("Project was created but no project ID was returned by the backend.")
                        else:
                            st.error(f"Failed to create project: {p_res.text}")
                except Exception as e:
                    st.error(f"Connection error: {e}")
            else:
                st.warning("Please enter a valid GitHub repository URL.")

    with tab2:
        st.markdown("""
        <div class="info-banner">
            <span class="info-banner-icon">💡</span>
            <span>Upload a ZIP archive of your codebase for offline analysis.</span>
        </div>""", unsafe_allow_html=True)

        uploaded_file = st.file_uploader("Select a ZIP file", type=["zip"])
        if st.button("🔍  Scan Archive", type="primary", use_container_width=True, key="scan_zip"):
            if uploaded_file:
                st.info("ZIP archive scanning is coming soon — backend API integration pending.")
            else:
                st.warning("Please upload a ZIP file first.")

    with tab3:
        st.markdown("""
        <div class="info-banner">
            <span class="info-banner-icon">⚡</span>
            <span>Upload one source file and run instant vulnerability analysis without creating a project.</span>
        </div>""", unsafe_allow_html=True)

        single_file = st.file_uploader(
            "Upload a single file to scan",
            type=["js", "ts", "py", "jsx", "tsx", "html", "css", "php"],
            key="instant_single_file",
        )

        if st.button("⚡ Scan File Instantly", type="primary", use_container_width=True, key="scan_single_file"):
            if not single_file:
                st.warning("Please upload a file first.")
            else:
                try:
                    if not update_model_config(model_choice, gemini_key):
                        st.stop()

                    code_text = single_file.getvalue().decode("utf-8", errors="ignore")
                    if not code_text.strip():
                        st.warning("Uploaded file is empty.")
                    else:
                        language = detect_language_from_filename(single_file.name)
                        with st.spinner("Running instant scan..."):
                            instant_result = run_instant_scan(code_text, language)
                        render_instant_scan_result(instant_result, single_file.name)
                except Exception as e:
                    st.error(f"Instant file scan failed: {e}")

    with tab4:
        st.markdown("""
        <div class="info-banner">
            <span class="info-banner-icon">⚡</span>
            <span>Paste code directly for immediate vulnerability analysis.</span>
        </div>""", unsafe_allow_html=True)

        code = st.text_area("Paste your code here", height=300, key="instant_paste_code")
        language = st.selectbox(
            "Language",
            ["javascript", "typescript", "python", "php", "java"],
            key="instant_paste_language",
        )

        if st.button("⚡ Scan Pasted Code", type="primary", use_container_width=True, key="scan_pasted_code"):
            if not code.strip():
                st.warning("Please paste code first.")
            else:
                try:
                    if not update_model_config(model_choice, gemini_key):
                        st.stop()

                    with st.spinner("Running instant scan..."):
                        instant_result = run_instant_scan(code, language)
                    render_instant_scan_result(instant_result, "Pasted Code")
                except Exception as e:
                    st.error(f"Instant scan failed: {e}")

    # Recent Scans
    section_head("🕐", "Recent Scans")

    try:
        tasks_res = requests.get(f"{API_BASE}/tasks/", params={"limit": 10}, timeout=REQUEST_TIMEOUT)
        if tasks_res.status_code == 200:
            tasks = tasks_res.json()
            if tasks:
                rows = []
                for t in tasks:
                    created = t.get("created_at", "")
                    try:
                        created = datetime.fromisoformat(created.replace("Z", "+00:00")).strftime("%b %d, %H:%M")
                    except:
                        created = "—"
                    status = t.get("status", "pending")
                    icons = {"pending": "⏳", "running": "🔄", "completed": "✅", "failed": "❌"}
                    rows.append({
                        "": icons.get(status, "❓"),
                        "Status": status.title(),
                        "Project": str(t.get("project_id", "Unknown"))[:30],
                        "Date": created,
                    })
                st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)
            else:
                st.markdown("""
                <div class="empty-state">
                    <div class="empty-state-icon">📭</div>
                    <h4>No scans yet</h4>
                    <p>Start your first security scan above to see results here.</p>
                </div>""", unsafe_allow_html=True)
    except Exception as e:
        st.warning(f"Could not fetch recent scans: {e}")


# ══════════════════════════════════════════════════════════════════════════════
#  RESULTS
# ══════════════════════════════════════════════════════════════════════════════
elif page == "Results":
    if not st.session_state.task_id:
        st.markdown("""
        <div class="info-banner" style="margin-top:24px;">
            <span class="info-banner-icon">ℹ️</span>
            <span>No active scan. Navigate to the Home page to start a new security scan.</span>
        </div>""", unsafe_allow_html=True)
    else:
        task_id = st.session_state.task_id
        try:
            t_res = requests.get(f"{API_BASE}/tasks/{task_id}", timeout=REQUEST_TIMEOUT)
            if t_res.status_code == 200:
                task_data = t_res.json()
                status = task_data.get("status")

                # ── In Progress ──────────────────────────────────────────────
                if status not in ("completed", "failed"):
                    st.markdown("""
                    <div class="bw-header">
                        <div class="bw-header-whale">🐋</div>
                        <div class="bw-header-badge"><span>●</span> Analysis Running</div>
                        <h1 class="bw-header-title">Scanning your<br><span>codebase…</span></h1>
                        <p class="bw-header-sub">We're analysing your repository for vulnerabilities. This won't take long.</p>
                    </div>""", unsafe_allow_html=True)

                    col1, col2, col3 = st.columns(3)
                    steps = [
                        (col1, "🧬", "Cloning Repository", "Fetching latest code from remote"),
                        (col2, "🗂️", "Filtering Files",    "Identifying relevant source files"),
                        (col3, "🔍", "Analysing Code",      "Running vulnerability checks"),
                    ]
                    for col, icon, title, desc in steps:
                        with col:
                            st.markdown(f"""
                            <div class="scan-step">
                                <div class="scan-step-icon">{icon}</div>
                                <div>
                                    <div class="scan-step-title">{title}</div>
                                    <div class="scan-step-desc">{desc}</div>
                                </div>
                            </div>""", unsafe_allow_html=True)

                    st.markdown("")
                    total = task_data.get("total_files", 0)
                    scanned = task_data.get("scanned_files", 0)
                    if total and total > 0:
                        pct = min(scanned / total, 1.0)
                    else:
                        progress = task_data.get("progress", {})
                        if isinstance(progress, dict):
                            total = max(progress.get("total_files", 1), 1)
                            scanned = progress.get("scanned_files", 0)
                            pct = min(scanned / total, 1.0)
                        else:
                            pct = 0.5

                    st.markdown(f"**{scanned} / {max(total, 1)} files analysed ({pct*100:.0f}%)**")
                    st.progress(pct)

                    time.sleep(3); st.rerun()

                # ── Failed ───────────────────────────────────────────────────
                elif status == "failed":
                    st.markdown("""
                    <div class="bw-header" style="background:linear-gradient(135deg,#1a0a0a,#2a0d0d);">
                        <div class="bw-header-whale" style="opacity:0.05;">⚠️</div>
                        <div class="bw-header-badge" style="background:rgba(229,57,53,0.2);border-color:rgba(229,57,53,0.4);color:#ff8a80;">
                            <span>●</span> Scan Failed
                        </div>
                        <h1 class="bw-header-title">Something went<br><span style="background:linear-gradient(90deg,#ff8a80,#e53935);-webkit-background-clip:text;-webkit-text-fill-color:transparent;">wrong.</span></h1>
                        <p class="bw-header-sub">The security analysis encountered an error. See details below.</p>
                    </div>""", unsafe_allow_html=True)

                    err = task_data.get("error_message", "An unknown error occurred.")
                    st.error(f"**Error details:** {err}")
                    if st.button("← Return to Home", use_container_width=True):
                        st.session_state.task_id = None
                        st.session_state.current_page = "Home / Scan"; st.rerun()

                # ── Completed ────────────────────────────────────────────────
                else:
                    st.markdown("""
                    <div class="bw-header">
                        <div class="bw-header-whale">🐋</div>
                        <div class="bw-header-badge"><span style="color:#4cdf8f">●</span> Scan Complete</div>
                        <h1 class="bw-header-title">Analysis<br><span>complete.</span></h1>
                        <p class="bw-header-sub">Review the findings below and apply the suggested remediations.</p>
                    </div>""", unsafe_allow_html=True)

                    issues = []
                    try:
                        i_res = requests.get(f"{API_BASE}/tasks/{task_id}/issues", timeout=REQUEST_TIMEOUT)
                        if i_res.status_code == 200:
                            issues = i_res.json() or []
                    except Exception:
                        issues = []

                    stats = {
                        "quality_score": task_data.get("quality_score", 0),
                        "files_scanned": task_data.get("scanned_files", 0),
                        "total_files": task_data.get("total_files", 0),
                        "issues_count": task_data.get("issues_count", len(issues)),
                    }
                    score = max(0, min(100, stats.get("quality_score", max(0, 100 - len(issues) * 5))))
                    s_color, s_label = color_for_score(score)

                    # Metric cards via HTML
                    dur = "N/A"
                    try:
                        st_dt = datetime.fromisoformat(task_data["started_at"].replace("Z","+00:00"))
                        en_dt = datetime.fromisoformat(task_data["completed_at"].replace("Z","+00:00"))
                        dur   = str(en_dt - st_dt).split(".")[0]
                    except: pass

                    files_scanned = stats.get(
                        "files_scanned",
                        len(set(i.get("file_path") for i in issues if i.get("file_path")))
                    )

                    issue_color = "#ff2222" if len(issues)>10 else "#ffcc00" if len(issues)>0 else "#00ff88"
                    issue_label = "Critical load" if len(issues)>10 else "Needs attention" if len(issues)>0 else "All clear"

                    st.markdown(f"""
                    <div class="metric-grid">
                        <div class="metric-card">
                            <div class="metric-card-accent" style="background:linear-gradient(90deg,{s_color},{s_color}88);"></div>
                            <div class="metric-label">Security Score</div>
                            <div class="metric-value" style="color:{s_color};">{int(score)}</div>
                            <div class="metric-sub">{s_label}</div>
                        </div>
                        <div class="metric-card">
                            <div class="metric-card-accent" style="background:linear-gradient(90deg,{issue_color},{issue_color}88);"></div>
                            <div class="metric-label">Issues Found</div>
                            <div class="metric-value" style="color:{issue_color};">{len(issues)}</div>
                            <div class="metric-sub">{issue_label}</div>
                        </div>
                        <div class="metric-card">
                            <div class="metric-card-accent" style="background:linear-gradient(90deg,#00d4ff,#0099cc);"></div>
                            <div class="metric-label">Files Scanned</div>
                            <div class="metric-value" style="color:#00d4ff;">{files_scanned}</div>
                            <div class="metric-sub">source files</div>
                        </div>
                        <div class="metric-card">
                            <div class="metric-card-accent" style="background:linear-gradient(90deg,#8892a4,#4a5568);"></div>
                            <div class="metric-label">Duration</div>
                            <div class="metric-value" style="color:#ffffff;font-size:2rem;">{dur}</div>
                            <div class="metric-sub">scan time</div>
                        </div>
                    </div>""", unsafe_allow_html=True)

                    # Charts row
                    col_g, col_s = st.columns([3, 2])

                    with col_g:
                        st.markdown('<div class="chart-card">', unsafe_allow_html=True)
                        fig = go.Figure(go.Indicator(
                            mode="gauge+number",
                            value=score,
                            title={"text": "Vibe Security Score", "font": {"size": 18, "color": "#8892a4", "family": "Syne"}},
                            domain={"x": [0,1], "y": [0,1]},
                            number={"font": {"size": 64, "color": s_color, "family": "Syne"}},
                            gauge={
                                "axis": {"range": [0,100], "tickcolor": "#1e1e2e",
                                         "tickfont": {"color": "#4a5568", "size": 11}},
                                "steps": [
                                    {"range": [0,40],  "color": "rgba(255, 34, 34, 0.1)"},
                                    {"range": [40,70], "color": "rgba(255, 170, 0, 0.1)"},
                                    {"range": [70,100],"color": "rgba(0, 255, 136, 0.1)"},
                                ],
                                "threshold": {"line": {"color": s_color, "width": 4},
                                              "thickness": 0.8, "value": score},
                                "bar": {"color": s_color, "thickness": 0.25},
                                "bgcolor": "#12121a",
                                "borderwidth": 0,
                            }
                        ))
                        fig.update_layout(
                            paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
                            font={"family": "Inter, sans-serif", "color": "#ffffff"},
                            height=300,
                            margin={"l": 30, "r": 30, "t": 60, "b": 20},
                        )
                        st.plotly_chart(fig, use_container_width=True, config={"displayModeBar": False})
                        st.markdown("</div>", unsafe_allow_html=True)

                    with col_s:
                        st.markdown('<div class="chart-card" style="height:100%;">', unsafe_allow_html=True)
                        sev_counts = {"CRITICAL": 0, "HIGH": 0, "MEDIUM": 0, "LOW": 0}
                        for iss in issues:
                            s = str(iss.get("severity","LOW")).upper()
                            if s in sev_counts: sev_counts[s] += 1

                        max_count = max(max(sev_counts.values()), 1)

                        st.markdown("""<div style="font-size:0.75rem;font-weight:700;color:#7a8694;
                            text-transform:uppercase;letter-spacing:1px;margin-bottom:20px;">
                            Severity Breakdown</div>""", unsafe_allow_html=True)

                        for sev_key, (icon, clr, bg) in SEVERITY_STYLES.items():
                            cnt = sev_counts[sev_key]
                            w   = max(cnt / max_count * 100, 2) if cnt else 2
                            st.markdown(f"""
                            <div class="sev-row">
                                <div class="sev-row-top">
                                    <span class="sev-label">
                                        <span class="sev-dot" style="background:{clr};"></span>
                                        {sev_key}
                                    </span>
                                    <span class="sev-count" style="color:{clr};">{cnt}</span>
                                </div>
                                <div class="sev-track">
                                    <div class="sev-fill" style="width:{w}%;background:{clr};opacity:0.85;"></div>
                                </div>
                            </div>""", unsafe_allow_html=True)
                        st.markdown("</div>", unsafe_allow_html=True)

                    # Findings
                    if issues:
                        section_head("🔍", "Security Findings")

                        rows = []
                        for iss in issues:
                            sev = str(iss.get("severity","LOW")).upper()
                            icon, clr, _ = SEVERITY_STYLES.get(sev, ("⚪","#7a8694","#f5f7fa"))
                            rows.append({
                                "Sev": f"{icon} {sev}",
                                "Category": iss.get("category", "General"),
                                "File": iss.get("file_path", "N/A"),
                                "Line": iss.get("line_number", "—"),
                                "Title": iss.get("title", "Issue"),
                            })
                        st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)

                        section_head("📋", "Finding Details")
                        for idx, iss in enumerate(issues):
                            sev   = str(iss.get("severity","LOW")).upper()
                            icon, clr, bg = SEVERITY_STYLES.get(sev, ("⚪","#7a8694","#f5f7fa"))
                            title = iss.get("title", f"Issue {idx+1}")
                            fpath = iss.get("file_path", "unknown file")

                            with st.expander(f"{icon}  {title}", expanded=False):
                                c1, c2 = st.columns([4, 1])
                                with c1:
                                    st.markdown("**File**")
                                    st.code(fpath, language="text")
                                with c2:
                                    ln = iss.get("line_number", "N/A")
                                    st.markdown(f"""
                                    <div style="background:{bg};border-radius:10px;padding:14px 12px;
                                        text-align:center;margin-top:22px;">
                                        <div style="font-size:0.7rem;font-weight:700;color:{clr};
                                            text-transform:uppercase;letter-spacing:0.8px;margin-bottom:4px;">Line</div>
                                        <div style="font-family:'Syne',sans-serif;font-size:1.5rem;
                                            font-weight:800;color:{clr};">{ln}</div>
                                    </div>""", unsafe_allow_html=True)
                                
                                st.markdown(f'<div style="display:inline-block;padding:4px 10px;background:rgba(124,58,237,0.15);color:var(--purple);border-radius:6px;font-size:0.75rem;font-weight:600;margin-bottom:12px;">🤖 Classic Vibe Coding Pattern</div>', unsafe_allow_html=True)

                                st.markdown("**Description**")
                                st.write(iss.get("description", "No description available."))

                                fix = iss.get("fix_suggestion") or iss.get("remediation")
                                if fix:
                                    st.markdown("**Suggested Fix**")
                                    st.code(fix, language="python")

                        # Export
                        section_head("📥", "Export & Share")
                        ec1, ec2, ec3 = st.columns(3)
                        with ec1:
                            st.download_button(
                                "💾  Download JSON",
                                data=pd.DataFrame(issues).to_json(indent=2),
                                file_name=f"bluewhale_{task_id[:12]}.json",
                                mime="application/json",
                                use_container_width=True,
                            )
                        with ec2:
                            st.markdown("""
                            <div style="padding:10px 18px;border-radius:8px;border:1.5px solid #e3e8ef;
                                background:#f5f7fa;color:#aab4c0;font-size:0.88rem;font-weight:600;
                                text-align:center;cursor:not-allowed;">
                                📄  PDF Report <span style="font-size:0.7rem;">(Soon)</span>
                            </div>""", unsafe_allow_html=True)
                        with ec3:
                            st.markdown("""
                            <div style="padding:10px 18px;border-radius:8px;border:1.5px solid #e3e8ef;
                                background:#f5f7fa;color:#aab4c0;font-size:0.88rem;font-weight:600;
                                text-align:center;cursor:not-allowed;">
                                🔗  Share Link <span style="font-size:0.7rem;">(Soon)</span>
                            </div>""", unsafe_allow_html=True)
                    else:
                        st.markdown("""
                        <div style="text-align:center;padding:64px 24px;
                            background:var(--green-light);
                            border:2px dashed var(--green);border-radius:20px;margin:20px 0;">
                            <div style="font-size:3rem;margin-bottom:14px;">🎉</div>
                            <h2 style="font-family:'Syne',sans-serif;color:var(--green);margin:0 0 10px;
                                font-size:1.8rem;letter-spacing:-0.5px;">No Issues Found</h2>
                            <p style="color:var(--ink-soft);font-size:0.95rem;margin:0;">
                                Your codebase passed all security checks cleanly.</p>
                        </div>""", unsafe_allow_html=True)

        except Exception as e:
            st.error(f"Error fetching results: {e}")


# ══════════════════════════════════════════════════════════════════════════════
#  HISTORY
# ══════════════════════════════════════════════════════════════════════════════
elif page == "History":
    st.markdown("""
    <div class="bw-header">
        <div class="bw-header-whale">🐋</div>
        <div class="bw-header-badge"><span>●</span> Scan History</div>
        <h1 class="bw-header-title">All previous<br><span>scans.</span></h1>
        <p class="bw-header-sub">Browse and reload any previous security analysis.</p>
    </div>""", unsafe_allow_html=True)

    try:
        tasks_res = requests.get(f"{API_BASE}/tasks/", params={"limit": 50}, timeout=REQUEST_TIMEOUT)
        if tasks_res.status_code == 200:
            tasks = tasks_res.json()
            if tasks:
                rows = []
                for t in tasks:
                    created = t.get("created_at", "")
                    try:
                        created = datetime.fromisoformat(created.replace("Z","+00:00")).strftime("%Y-%m-%d %H:%M")
                    except: created = "—"
                    icons = {"pending":"⏳ Pending","running":"🔄 Running",
                             "completed":"✅ Completed","failed":"❌ Failed"}
                    rows.append({
                        "Status":  icons.get(t.get("status","pending"), "❓ Unknown"),
                        "Project": str(t.get("project_id","N/A"))[:30],
                        "Date":    created,
                        "Scan ID": str(t.get("id",""))[:16] + "…",
                    })

                section_head("📋", "All Scans")
                st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)

                section_head("🔁", "Load Scan Details")

                task_opts = []
                task_ids  = []
                for t in tasks:
                    created = t.get("created_at","")
                    try:
                        created = datetime.fromisoformat(created.replace("Z","+00:00")).strftime("%Y-%m-%d %H:%M")
                    except: created = "Unknown"
                    project = str(t.get("project_id","Unknown"))[:22]
                    status  = t.get("status","unknown").upper()
                    task_opts.append(f"[{status}] {project} — {created}")
                    task_ids.append(t.get("id"))

                sel = st.selectbox(
                    "Select a scan to view:",
                    range(len(task_opts)),
                    format_func=lambda i: task_opts[i],
                )
                bc1, bc2, _ = st.columns([1,1,2])
                with bc1:
                    if st.button("📊  View Results", use_container_width=True, type="primary"):
                        if sel < len(task_ids):
                            st.session_state.task_id = task_ids[sel]
                            st.session_state.current_page = "Results"; st.rerun()
                with bc2:
                    if st.button("🔄  Re-scan", use_container_width=True):
                        st.info("Re-scan feature coming soon.")
            else:
                st.markdown("""
                <div class="empty-state">
                    <div class="empty-state-icon">📭</div>
                    <h4>No scan history</h4>
                    <p>You haven't run any security scans yet. Start one from the Home page.</p>
                </div>""", unsafe_allow_html=True)
    except Exception as e:
        st.error(f"Error fetching scan history: {e}")