import streamlit as st
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
from datetime import datetime, timedelta, date, timezone
from concurrent.futures import ThreadPoolExecutor, as_completed
from functools import lru_cache
import tempfile
import zipfile
import os
import time
import hashlib
import uuid
import base64
import json
import calendar
import re
import math
import random
import io
import numpy as np
import firebase_admin
from firebase_admin import credentials, firestore
from google.cloud.firestore_v1.base_query import FieldFilter
import html
import unicodedata
import hmac
import secrets
import streamlit.components.v1 as components

# Cards: o Streamlit não marca no HTML quais containers têm borda. Cada st.container(border=True)
# recebe um marcador invisível para o CSS reconhecer o card e aplicar o visual do app.
_st_container_original = st.container


def _container_com_marcador(*args, **kwargs):
    caixa = _st_container_original(*args, **kwargs)
    if kwargs.get("border") or kwargs.get("height"):
        try:
            caixa.markdown("<span class='rpcard-m'></span>", unsafe_allow_html=True)
        except Exception:
            pass
    return caixa


st.container = _container_com_marcador

# ==========================================
# IMPORTAÇÃO DE BIBLIOTECAS EXTERNAS E IA
# ==========================================
try:
    from streamlit_cookies_controller import CookieController
    cookie_controller = CookieController()
except ImportError: 
    cookie_controller = None

try:
    from PIL import Image
except ImportError: 
    Image = None

try:
    import fitz  # PyMuPDF — usado apenas para renderizar páginas PDF na extração visual
except ImportError:
    fitz = None

try:
    import PyPDF2
    from groq import Groq
except ImportError:
    PyPDF2 = None
    Groq = None

try:
    from streamlit_paste_button import paste_image_button
except ImportError:
    paste_image_button = None

# ==========================================
# CONFIGURAÇÃO GERAL DA PÁGINA E MODELOS
# ==========================================
st.set_page_config(page_title="Residência PRO", page_icon="🩺", layout="wide", initial_sidebar_state="auto")

# Modelos atuais da Groq (2026-08)
# Texto: substitui llama-3.1-8b-instant, desligado em 16/08/2026.
# Visão: substitui llama-3.2-11b-vision-preview, desligado em 14/04/2025.
MODELO_TEXTO = "qwen/qwen3.8-27b"
MODELO_VISAO = "qwen/qwen3.8-27b"

# Fallbacks para evitar que uma descontinuação/restrição de modelo derrube a função inteira.
MODELOS_TEXTO_FALLBACK = [
    "qwen/qwen3.8-27b",
    "openai/gpt-oss-20b",
]
# Ambos são multimodais; não use um modelo somente-texto como fallback de visão.
MODELOS_VISAO_FALLBACK = [
    "qwen/qwen3.8-27b",
]


def ativar_pwa():
    pwa_html = """
    <script>
        if (!document.getElementById('pwa-manifest')) {
            const manifest = {
                "name": "Residência PRO",
                "short_name": "Residência",
                "theme_color": "#17171A",
                "background_color": "#F7F7F5",
                "display": "standalone",
                "orientation": "portrait",
                "start_url": "/",
                "icons": [{
                    "src": "data:image/svg+xml," + encodeURIComponent("<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 32 32'><rect width='32' height='32' rx='9' fill='#17171a'/><path d='M4 17h6l2-5 3 10 3-13 2 8h8' fill='none' stroke='#fff' stroke-width='2' stroke-linecap='round' stroke-linejoin='round'/></svg>"),
                    "sizes": "any",
                    "type": "image/svg+xml"
                }]
            };
            const stringManifest = JSON.stringify(manifest);
            const blob = new Blob([stringManifest], {type: 'application/manifest+json'});
            const manifestUrl = URL.createObjectURL(blob);
            const link = document.createElement('link');
            link.id = 'pwa-manifest';
            link.rel = 'manifest';
            link.href = manifestUrl;
            window.parent.document.head.appendChild(link);
        }
    </script>
    """
    components.html(pwa_html.replace("document.getElementById", "window.parent.document.getElementById"), height=0)

ativar_pwa()

# ==========================================
# FUNÇÃO MESTRE DE ESTILIZAÇÃO CSS
# ==========================================
# ==========================================
# DESIGN 6.0 — "PRONTUÁRIO"
# Um único sistema visual. A interface é neutra (gaze + grafite) e a cor é
# reservada para DADOS: % de acerto e matérias. O único gesto expressivo é o
# papel milimetrado de ECG ao fundo e o traçado PQRST sob o título da página.
# ==========================================
ACENTOS = {
    # nome: (destaque no escuro, destaque no claro, botão)
    "Azul": ("#4C8DFF", "#2563EB", "#2F6BFF"),
    "Vermelho": ("#FF4D5E", "#E11D2E", "#E5263A"),
    "Roxo": ("#8B8BF0", "#5B5BD6", "#6262E0"),
}


def _hex_rgba(cor, alfa):
    cor = cor.lstrip("#")
    return f"rgba({int(cor[0:2], 16)},{int(cor[2:4], 16)},{int(cor[4:6], 16)},{alfa})"


def tokens(modo=None, acento=None):
    """Tokens de cor (também usados dentro de iframes, onde variáveis CSS não chegam).

    Design 12 — "Plataforma": fundo escuro profundo, cards separados com borda fina,
    uma cor de destaque escolhida pelo aluno (azul, vermelho ou roxo) e cor reservada aos DADOS.
    """
    prefs = st.session_state.get("user_settings") or {}
    if modo is None:
        modo = prefs.get("tema_modo") or st.session_state.get("temp_theme", "Escuro")
    acento = acento or prefs.get("cor_destaque") or "Azul"
    a_esc, a_cla, a_btn = ACENTOS.get(acento, ACENTOS["Azul"])
    if modo == "Escuro":
        if acento == "Vermelho":  # base grafite, quase preta
            base = dict(bg="#09090B", side="#0C0C0F", surface="#121215", surface2="#18181C", line="#26262C", line2="#1C1C21", hover="#1D1D22")
        else:  # base azul-marinho profunda
            base = dict(bg="#070B14", side="#0A0F1C", surface="#0F1624", surface2="#141C2D", line="#1F2A3F", line2="#182236", hover="#18223A")
        return dict(dark=True, **base, text="#E8ECF5", muted="#8C96AB", ink="#E8ECF5", on_ink="#0B0F18",
                    grid=_hex_rgba(a_esc, .03), grid2=_hex_rgba(a_esc, .06), trace=a_esc, ring=_hex_rgba(a_esc, .42),
                    brand=a_esc, shadow="0 1px 0 rgba(255,255,255,.03) inset, 0 12px 32px -20px rgba(0,0,0,.9)",
                    b_vermelho="#EB6263", b_azul="#338CED", b_amarelo="#D49B0A", b_verde="#0F9A3A", neutro="#8A8A93",
                    brand_btn=a_btn, on_brand="#FFFFFF", brand_soft=_hex_rgba(a_esc, .15), acento=acento,
                    serie=["#338CED", "#E76624", "#00A888", "#D28E05", "#E24D8B", "#0AAC23", "#9887EF", "#EB6263"])
    return dict(dark=False, bg="#F4F6FA", side="#FFFFFF", surface="#FFFFFF", surface2="#F1F4F9", line="#E2E7EF", line2="#EDF0F5",
                text="#0F172A", muted="#64748B", ink="#0F172A", on_ink="#FFFFFF", hover="#EEF2F8",
                grid=_hex_rgba(a_cla, .035), grid2=_hex_rgba(a_cla, .07), trace=a_cla, ring=_hex_rgba(a_cla, .30),
                brand=a_cla, shadow="0 1px 2px rgba(15,23,42,.04), 0 10px 28px -14px rgba(15,23,42,.14)",
                b_vermelho="#EC4647", b_azul="#257DE0", b_amarelo="#F2A600", b_verde="#008A17", neutro="#94949C",
                brand_btn=a_cla, on_brand="#FFFFFF", brand_soft=_hex_rgba(a_cla, .10), acento=acento,
                serie=["#257DE0", "#F47230", "#00B894", "#F2A600", "#EE7FAC", "#008A17", "#6A4CE2", "#EC4647"])


LOGO_SVG = ("<svg viewBox='0 0 28 28' width='28' height='28' aria-hidden='true'><rect width='28' height='28' rx='8' fill='var(--rp-ink)'/>"
            "<path d='M3 15h6l2-5 3 10 3-13 2 8h6' fill='none' stroke='var(--rp-on-ink)' stroke-width='1.8' stroke-linecap='round' stroke-linejoin='round'/>"
            "<circle cx='22.5' cy='15' r='1.6' fill='var(--rp-brand)'/></svg>")


def aplicar_design(modo):
    T = tokens(modo)
    css = f"""<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&family=Geist:wght@400;500;600;700&family=Geist+Mono:wght@500;600&display=swap');
:root {{
  --rp-bg:{T['bg']}; --rp-surface:{T['surface']}; --rp-surface2:{T['surface2']}; --rp-border:{T['line']}; --rp-line2:{T['line2']};
  --rp-text:{T['text']}; --rp-muted:{T['muted']}; --rp-ink:{T['ink']}; --rp-on-ink:{T['on_ink']}; --rp-hover:{T['hover']};
  --rp-accent:{T['ink']}; --rp-trace:{T['trace']}; --rp-ring:{T['ring']}; --rp-brand:{T['brand']}; --rp-shadow:{T['shadow']};
  --rp-b-vermelho:{T['b_vermelho']}; --rp-b-azul:{T['b_azul']}; --rp-b-amarelo:{T['b_amarelo']}; --rp-b-verde:{T['b_verde']};
  --rp-btn:{T['brand_btn']}; --rp-on-btn:{T['on_brand']}; --rp-brand-soft:{T['brand_soft']}; --rp-side:{T['side']};
  --rp-s1:{T['serie'][0]}; --rp-s2:{T['serie'][1]}; --rp-s3:{T['serie'][2]}; --rp-s4:{T['serie'][3]}; --rp-s5:{T['serie'][4]}; --rp-s6:{T['serie'][5]}; --rp-s7:{T['serie'][6]};
  --rp-sans:'Geist','Inter',-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,sans-serif;
  --rp-cond:'Geist','Inter',-apple-system,BlinkMacSystemFont,'Segoe UI',sans-serif;
  --rp-mono:'Geist Mono',ui-monospace,'SF Mono',Menlo,monospace;
  --rp-r-ctl:8px; --rp-r-box:14px;
}}
html,body {{ color-scheme:{'dark' if T['dark'] else 'light'}; }}
html,body,.stApp,[data-testid="stAppViewContainer"],.main {{ background-color:var(--rp-bg) !important; color:var(--rp-text) !important; }}
[data-testid="stAppViewContainer"] {{ background-image:radial-gradient(760px 420px at 88% -160px, color-mix(in srgb, var(--rp-brand) {'16' if T['dark'] else '9'}%, transparent), transparent 70%),
  radial-gradient(620px 300px at 30% -200px, color-mix(in srgb, var(--rp-brand) {'7' if T['dark'] else '4'}%, transparent), transparent 70%) !important; background-repeat:no-repeat !important; }}
body,button,input,textarea,select,.stMarkdown,p,li,label {{ font-family:var(--rp-sans) !important; -webkit-font-smoothing:antialiased; font-feature-settings:'ss01','cv11'; }}
p,li,label,[data-testid="stMarkdownContainer"] {{ color:var(--rp-text); }}
.stMarkdown p,.stMarkdown li {{ font-size:.94rem; line-height:1.6; }}
h1,h2,h3,h4,h5,h6 {{ font-family:var(--rp-cond) !important; color:var(--rp-text) !important; letter-spacing:-.022em !important; font-weight:600 !important; }}
h1 {{ font-size:2.1rem !important; }} h2 {{ font-size:1.6rem !important; }} h3 {{ font-size:1.2rem !important; }} h4 {{ font-size:1.05rem !important; }} h5 {{ font-size:.98rem !important; }}
[data-testid="stCaptionContainer"],[data-testid="stCaptionContainer"] p,small {{ color:var(--rp-muted) !important; }}
hr {{ border:0 !important; border-top:1px solid var(--rp-border) !important; margin:1.25rem 0 !important; }}
::selection {{ background:var(--rp-ring); }}

/* ---------- Estrutura e fluidez ---------- */
[data-testid="stHeader"] {{ background:transparent !important; height:0 !important; }}
#MainMenu,footer,[data-testid="stToolbar"],[data-testid="stDecoration"] {{ display:none !important; }}
[data-testid="stMainBlockContainer"],.main .block-container {{ max-width:1240px !important; padding:2.4rem 2.6rem 4rem !important; }}
[data-stale="true"] {{ opacity:1 !important; transition:none !important; }}  /* sem "piscar" a cada clique */
[data-testid="stElementContainer"]:has(iframe[height="0"]),.element-container:has(iframe[height="0"]) {{ display:none !important; }}
.rp-dash-hero,.rp-simple-crono-head,.notes-hero,.hiit-editor-head,.rp-topbar,.rp-brand,.rp-nav-caption {{ display:none !important; }}

/* ---------- Barra lateral ---------- */
[data-testid="stSidebar"] {{ background:var(--rp-surface) !important; border-right:1px solid var(--rp-border) !important; width:252px !important; min-width:252px !important; }}
[data-testid="stSidebar"] [data-testid="stSidebarUserContent"] {{ padding:20px 14px 14px !important; }}
[data-testid="stSidebar"] [data-testid="stVerticalBlock"] {{ gap:1px !important; }}
.rp6-brand {{ display:flex; align-items:center; gap:10px; padding:2px 6px 18px; }}
.rp6-brand b {{ font-family:var(--rp-cond); font-size:1.08rem; font-weight:600; color:var(--rp-text); }}
.rp6-me {{ display:flex; align-items:center; gap:10px; padding:10px; margin:0 0 6px; border:1px solid var(--rp-border); border-radius:var(--rp-r-box); background:var(--rp-surface); }}
.rp6-av {{ width:34px; height:34px; border-radius:50%; flex:none; object-fit:cover; display:grid; place-items:center; background:linear-gradient(135deg, var(--rp-brand), var(--rp-s3)); color:#fff; font:600 .8rem var(--rp-sans); }}
.rp6-me b {{ display:block; font-size:.88rem; font-weight:600; color:var(--rp-text); max-width:160px; overflow:hidden; text-overflow:ellipsis; white-space:nowrap; }}
.rp6-me small {{ font-size:.76rem; }}
.rp6-group {{ display:block; font:600 .7rem/1 var(--rp-sans); color:var(--rp-muted); letter-spacing:.06em; text-transform:uppercase; padding:18px 12px 6px; }}
[data-testid="stSidebar"] [data-testid="stMarkdownContainer"],[data-testid="stSidebar"] .stMarkdown {{ margin:0 !important; }}
[data-testid="stSidebar"] [data-testid="stElementContainer"]:has(.rp6-group) {{ margin:0 !important; height:auto !important; }}
[data-testid="stSidebar"] [class*="st-key-rp5nav_"],[data-testid="stSidebar"] [class*="st-key-rp5nav_"] [data-testid="stVerticalBlock"] {{ gap:2px !important; }}
/* Menu: apenas texto. O estilo vale para o botão e para os blocos de texto dentro dele,
   sem trocar fontes de descendentes (isso quebrava os ícones do Streamlit). */
[data-testid="stSidebar"] :is([class*="st-key-rp5nav_"],.st-key-rp5_footer) .stButton {{ width:100% !important; }}
[data-testid="stSidebar"] :is([class*="st-key-rp5nav_"],.st-key-rp5_footer) button {{
  width:100% !important; display:flex !important; justify-content:flex-start !important; align-items:center !important;
  height:36px !important; min-height:36px !important; padding:0 12px !important; margin:0 !important;
  border:0 !important; border-radius:8px !important; background:transparent !important; color:var(--rp-muted) !important; box-shadow:none !important; }}
[data-testid="stSidebar"] :is([class*="st-key-rp5nav_"],.st-key-rp5_footer) button > :is(div,span:not([data-testid="stIconMaterial"])),
[data-testid="stSidebar"] :is([class*="st-key-rp5nav_"],.st-key-rp5_footer) button [data-testid="stMarkdownContainer"] {{
  display:block !important; width:100% !important; min-width:0 !important; margin:0 !important; text-align:left !important; color:inherit !important; }}
[data-testid="stSidebar"] :is([class*="st-key-rp5nav_"],.st-key-rp5_footer) button p {{
  margin:0 !important; font-size:.9rem !important; font-weight:450 !important; line-height:1.2 !important; color:inherit !important;
  text-align:left !important; white-space:nowrap !important; overflow:hidden !important; text-overflow:ellipsis !important; }}
[data-testid="stSidebar"] :is([class*="st-key-rp5nav_"],.st-key-rp5_footer) button:hover {{ background:color-mix(in srgb, var(--rp-ink) 6%, transparent) !important; color:var(--rp-text) !important; }}
[data-testid="stSidebar"] :is([class*="st-key-rp5nav_"],.st-key-rp5_footer) button[kind*="rimary"] {{ background:var(--rp-brand-soft) !important; color:var(--rp-brand) !important; box-shadow:inset 3px 0 0 var(--rp-brand) !important; }}
[data-testid="stSidebar"] :is([class*="st-key-rp5nav_"],.st-key-rp5_footer) button[kind*="rimary"] p {{ font-weight:600 !important; }}
[data-testid="stSidebar"] .st-key-busca_global {{ margin:2px 0 6px !important; }}
[data-testid="stSidebar"] .st-key-busca_global :is([data-baseweb="input"],[data-baseweb="base-input"],[data-testid="stTextInputRootElement"]) {{ background:var(--rp-surface) !important; border:1px solid var(--rp-border) !important; border-radius:8px !important; }}
[data-testid="stSidebar"] .st-key-busca_global input {{ background:transparent !important; font-size:.88rem !important; padding:8px 10px !important; }}
.st-key-rp5_footer {{ margin-top:20px !important; padding-top:14px !important; border-top:1px solid var(--rp-border); gap:2px !important; }}

/* ---------- Cabeçalho da página: o traçado é o único gesto expressivo ---------- */
.rp6-head {{ display:flex; justify-content:space-between; align-items:flex-end; gap:24px; flex-wrap:wrap; padding-bottom:20px; margin-bottom:26px; border-bottom:1px solid var(--rp-border); }}
.rp6-title {{ font:650 2.2rem/1.08 var(--rp-cond); letter-spacing:-.032em; color:var(--rp-text); margin:0; }}
.rp6-title::after {{ content:""; display:block; width:44px; height:4px; border-radius:4px; margin-top:12px; background:linear-gradient(90deg, var(--rp-brand), var(--rp-s3)); }}
.rp6-sub {{ color:var(--rp-muted); font-size:.95rem; margin-top:8px; max-width:62ch; }}
.rp6-meta {{ text-align:right; font-size:.86rem; color:var(--rp-muted); line-height:1.5; }}
.rp6-meta strong {{ color:var(--rp-text); font-weight:600; }}
.rp6-trace {{ display:flex; align-items:center; margin:18px 0 26px; height:26px; }}
.rp6-trace svg {{ flex:none; }}
.rp6-trace::after {{ content:""; flex:1; height:1.5px; background:var(--rp-trace); opacity:.55; }}
.rp6-trace path {{ stroke:var(--rp-trace); stroke-dasharray:260; stroke-dashoffset:260; animation:rp6draw .9s cubic-bezier(.4,0,.2,1) forwards; }}
@keyframes rp6draw {{ to {{ stroke-dashoffset:0; }} }}

/* ---------- Sinais vitais: métricas numa faixa contínua, como um monitor ---------- */
[data-testid="stHorizontalBlock"]:has(> :is([data-testid="stColumn"],[data-testid="column"]) [data-testid="stMetric"]) {{
  gap:0 !important; background:var(--rp-surface); border:1px solid var(--rp-border); border-radius:var(--rp-r-box); overflow:hidden; margin-bottom:8px; box-shadow:var(--rp-shadow); }}
[data-testid="stHorizontalBlock"]:has(> :is([data-testid="stColumn"],[data-testid="column"]) [data-testid="stMetric"]) > :is([data-testid="stColumn"],[data-testid="column"]) + :is([data-testid="stColumn"],[data-testid="column"]) {{ border-left:1px solid var(--rp-line2); }}
[data-testid="stMetric"] {{ padding:16px 20px !important; background:transparent !important; border:0 !important; box-shadow:none !important; }}
[data-testid="stHorizontalBlock"]:has(> :is([data-testid="stColumn"],[data-testid="column"]) [data-testid="stMetric"]) > :is([data-testid="stColumn"],[data-testid="column"]) {{ --mc:var(--rp-s1); box-shadow:inset 0 3px 0 var(--mc); }}
[data-testid="stHorizontalBlock"]:has(> :is([data-testid="stColumn"],[data-testid="column"]) [data-testid="stMetric"]) > :is([data-testid="stColumn"],[data-testid="column"]):nth-child(2) {{ --mc:var(--rp-s3); }}
[data-testid="stHorizontalBlock"]:has(> :is([data-testid="stColumn"],[data-testid="column"]) [data-testid="stMetric"]) > :is([data-testid="stColumn"],[data-testid="column"]):nth-child(3) {{ --mc:var(--rp-s7); }}
[data-testid="stHorizontalBlock"]:has(> :is([data-testid="stColumn"],[data-testid="column"]) [data-testid="stMetric"]) > :is([data-testid="stColumn"],[data-testid="column"]):nth-child(4) {{ --mc:var(--rp-s2); }}
[data-testid="stHorizontalBlock"]:has(> :is([data-testid="stColumn"],[data-testid="column"]) [data-testid="stMetric"]) > :is([data-testid="stColumn"],[data-testid="column"]):nth-child(5) {{ --mc:var(--rp-s5); }}
[data-testid="stHorizontalBlock"]:has(> :is([data-testid="stColumn"],[data-testid="column"]) [data-testid="stMetric"]) > :is([data-testid="stColumn"],[data-testid="column"]):nth-child(6) {{ --mc:var(--rp-s6); }}
[data-testid="stMetricLabel"],[data-testid="stMetricLabel"] p {{ color:var(--rp-muted) !important; font-size:.82rem !important; font-weight:500 !important; text-transform:none !important; letter-spacing:0 !important; }}
[data-testid="stMetricValue"],[data-testid="stMetricValue"] div {{ font:600 1.7rem/1.15 var(--rp-cond) !important; letter-spacing:-.03em !important; color:var(--rp-text) !important; font-variant-numeric:tabular-nums; }}
[data-testid="stMetricDelta"] {{ font-size:.8rem !important; }}

/* ---------- Superfícies ---------- */
[data-testid="stVerticalBlockBorderWrapper"] {{ background:var(--rp-surface) !important; border:1px solid var(--rp-border) !important; border-radius:var(--rp-r-box) !important; box-shadow:var(--rp-shadow) !important; }}
[data-testid="stExpander"] details {{ background:var(--rp-surface) !important; border:1px solid var(--rp-border) !important; border-radius:var(--rp-r-box) !important; }}
[data-testid="stExpander"] summary {{ padding:12px 16px !important; border-radius:var(--rp-r-box) !important; }}
[data-testid="stExpander"] summary:hover {{ background:var(--rp-hover) !important; }}
[data-testid="stExpander"] summary p {{ font-weight:500 !important; font-size:.92rem !important; }}
[data-testid="stForm"] {{ background:var(--rp-surface) !important; border:1px solid var(--rp-border) !important; border-radius:var(--rp-r-box) !important; padding:20px !important; }}

/* ---------- Controles ---------- */
.stButton button,.stDownloadButton button,[data-testid="stFormSubmitButton"] button,[data-testid="stLinkButton"] a {{
  min-height:38px !important; border-radius:var(--rp-r-ctl) !important; border:1px solid var(--rp-border) !important;
  background:var(--rp-surface) !important; color:var(--rp-text) !important; box-shadow:none !important;
  transition:background .12s ease, border-color .12s ease, transform .06s ease !important; }}
.stButton button p,.stDownloadButton button p,[data-testid="stFormSubmitButton"] button p {{ color:inherit !important; font-weight:500 !important; font-size:.9rem !important; }}
.stButton button:hover,.stDownloadButton button:hover {{ background:var(--rp-hover) !important; border-color:var(--rp-muted) !important; }}
.stButton button:active,[data-testid="stFormSubmitButton"] button:active,.stDownloadButton button:active {{ transform:scale(.985); }}
.stButton button[kind*="rimary"],[data-testid="stFormSubmitButton"] button {{ background:var(--rp-btn) !important; border-color:var(--rp-btn) !important; color:var(--rp-on-btn) !important;
  box-shadow:0 1px 0 rgba(255,255,255,.18) inset, 0 6px 16px -8px var(--rp-btn) !important; }}
.stButton button[kind*="rimary"]:hover,[data-testid="stFormSubmitButton"] button:hover {{ filter:brightness(1.08); }}
.stButton button:not([kind*="rimary"]):hover,.stDownloadButton button:hover {{ border-color:var(--rp-brand) !important; color:var(--rp-brand) !important; }}
button:focus-visible,a:focus-visible {{ outline:none !important; box-shadow:0 0 0 3px var(--rp-ring) !important; }}
::selection {{ background:var(--rp-ring); }}
input,textarea,[data-baseweb="select"] span {{ color:var(--rp-text) !important; -webkit-text-fill-color:var(--rp-text) !important; }}
input::placeholder,textarea::placeholder {{ color:var(--rp-muted) !important; -webkit-text-fill-color:var(--rp-muted) !important; opacity:.8 !important; }}
textarea {{ line-height:1.6 !important; }}
[data-testid="stWidgetLabel"] p,[data-testid="stWidgetLabel"] label {{ font-size:.85rem !important; font-weight:500 !important; color:var(--rp-text) !important; }}
[data-baseweb="popover"] > div,[data-baseweb="menu"],ul[role="listbox"] {{ background:var(--rp-surface) !important; border:1px solid var(--rp-border) !important; border-radius:var(--rp-r-box) !important; box-shadow:0 12px 32px -12px rgba(0,0,0,.28) !important; }}
[role="option"] {{ color:var(--rp-text) !important; }} [role="option"]:hover,[role="option"][aria-selected="true"] {{ background:var(--rp-hover) !important; }}
[data-testid="stFileUploaderDropzone"],[data-testid="stFileUploadDropzone"] {{ background:var(--rp-surface2) !important; border:1px dashed var(--rp-border) !important; border-radius:var(--rp-r-box) !important; }}
[data-testid="stCheckbox"] label p,[data-testid="stRadio"] label p,[data-testid="stToggle"] label p {{ color:var(--rp-text) !important; font-size:.9rem !important; }}

/* ---------- Abas: sublinhado fino, rolagem lateral no celular ---------- */
[data-baseweb="tab-list"] {{ gap:22px !important; border-bottom:1px solid var(--rp-border) !important; overflow-x:auto !important; scrollbar-width:none; background:transparent !important; }}
[data-baseweb="tab-list"]::-webkit-scrollbar {{ display:none; }}
[data-baseweb="tab"] {{ padding:10px 0 11px !important; background:transparent !important; flex:none !important; }}
[data-baseweb="tab"] p {{ color:var(--rp-muted) !important; font-size:.9rem !important; font-weight:500 !important; }}
[data-baseweb="tab"]:hover p {{ color:var(--rp-text) !important; }}
[aria-selected="true"][data-baseweb="tab"] p {{ color:var(--rp-brand) !important; font-weight:600 !important; }}
[data-baseweb="tab-highlight"] {{ background:var(--rp-brand) !important; height:2.5px !important; border-radius:2px; }}
[data-baseweb="tab-border"] {{ display:none !important; }}

/* ---------- Feedback ---------- */
[data-testid="stAlert"] {{ border-radius:var(--rp-r-box) !important; }}
[data-testid="stAlert"] > div {{ border-radius:var(--rp-r-box) !important; }}
[data-testid="stAlertContainer"]:has([data-testid="stAlertContentInfo"]) {{ background:color-mix(in srgb, var(--rp-b-azul) 9%, var(--rp-surface)) !important; border:1px solid color-mix(in srgb, var(--rp-b-azul) 30%, var(--rp-border)) !important; color:var(--rp-text) !important; }}
[data-testid="stAlertContainer"]:has([data-testid="stAlertContentSuccess"]) {{ background:color-mix(in srgb, var(--rp-b-verde) 10%, var(--rp-surface)) !important; border:1px solid color-mix(in srgb, var(--rp-b-verde) 32%, var(--rp-border)) !important; }}
[data-testid="stAlertContainer"]:has([data-testid="stAlertContentWarning"]) {{ background:color-mix(in srgb, var(--rp-b-amarelo) 11%, var(--rp-surface)) !important; border:1px solid color-mix(in srgb, var(--rp-b-amarelo) 35%, var(--rp-border)) !important; }}
[data-testid="stAlertContainer"]:has([data-testid="stAlertContentError"]) {{ background:color-mix(in srgb, var(--rp-b-vermelho) 10%, var(--rp-surface)) !important; border:1px solid color-mix(in srgb, var(--rp-b-vermelho) 32%, var(--rp-border)) !important; }}
[data-testid="stAlertContainer"] :is(p,li,span) {{ color:var(--rp-text) !important; }}
[data-testid="stAlertContentInfo"] p {{ color:var(--rp-text) !important; }}
[data-testid="stProgress"] [role="progressbar"] > div {{ background:var(--rp-line2) !important; height:6px !important; border-radius:99px !important; }}
[data-testid="stProgress"] [role="progressbar"] > div > div > div {{ background:linear-gradient(90deg, var(--rp-brand), var(--rp-s3)) !important; border-radius:99px !important; }}
[data-testid="stToast"] {{ background:var(--rp-surface) !important; color:var(--rp-text) !important; border:1px solid var(--rp-border) !important; border-left:4px solid var(--rp-brand) !important; border-radius:var(--rp-r-box) !important; box-shadow:var(--rp-shadow) !important; }}
[data-testid="stToast"] p {{ color:var(--rp-text) !important; }}
[data-testid="stSpinner"] i {{ border-top-color:var(--rp-brand) !important; }}

/* ---------- Tabelas e chat ---------- */
[data-testid="stDataFrame"],[data-testid="stTable"] {{ border:1px solid var(--rp-border) !important; border-radius:var(--rp-r-box) !important; overflow:auto !important; background:var(--rp-surface) !important; }}
[data-testid="stTable"] table {{ width:100%; border-collapse:collapse; }}
[data-testid="stTable"] th,[data-testid="stMarkdownContainer"] th {{ background:var(--rp-surface2) !important; color:var(--rp-muted) !important; font-weight:500 !important; font-size:.82rem !important; text-transform:none !important; text-align:left !important; border-bottom:1px solid var(--rp-border) !important; padding:10px 12px !important; }}
[data-testid="stTable"] td,[data-testid="stMarkdownContainer"] td {{ border-bottom:1px solid var(--rp-line2) !important; padding:10px 12px !important; font-size:.9rem; font-variant-numeric:tabular-nums; }}
[data-testid="stChatMessage"] {{ background:var(--rp-surface) !important; border:1px solid var(--rp-border) !important; border-radius:var(--rp-r-box) !important; }}
[data-testid="stChatInput"] > div {{ background:var(--rp-surface) !important; border:1px solid var(--rp-border) !important; border-radius:var(--rp-r-box) !important; }}
.js-plotly-plot .modebar {{ display:none !important; }}

/* ---------- Blocos próprios do app ---------- */
.rp-dash-alert {{ background:var(--rp-surface); border:1px solid var(--rp-border); border-left:3px solid var(--rp-trace); border-radius:var(--rp-r-box); padding:14px 16px; margin:0 0 18px; box-shadow:var(--rp-shadow); }}
.rp-dash-alert-title {{ font-weight:600; color:var(--rp-text); }} .rp-dash-alert-sub {{ color:var(--rp-muted); font-size:.86rem; margin-top:2px; }}
.rp-dash-section,.note-section-label,.note-library-title,.note-form-title {{ display:flex; align-items:center; gap:10px; font:600 1.1rem var(--rp-cond); color:var(--rp-text); margin:24px 0 10px; }}
.rp-dash-section::before {{ content:""; width:4px; height:18px; border-radius:3px; background:linear-gradient(180deg, var(--rp-brand), var(--rp-s3)); }}
.note-section-label span {{ display:none; }}
.rp-chart-title {{ font-weight:600; font-size:.92rem; color:var(--rp-text); margin:4px 0 8px; }}
.note-tip,.notes-toolbar,.notes-result-bar,.note-image-strip {{ background:var(--rp-surface); border:1px solid var(--rp-border); border-radius:var(--rp-r-box); padding:12px 14px; margin:6px 0 14px; color:var(--rp-text); font-size:.88rem; }}
.notes-toolbar {{ display:flex; justify-content:space-between; align-items:center; gap:12px; }}
.notes-toolbar-title {{ font-weight:600; }} .notes-toolbar-sub,.note-form-sub {{ color:var(--rp-muted); font-size:.84rem; }}
.notes-count {{ font-weight:600; font-variant-numeric:tabular-nums; }}
.notes-result-bar {{ display:flex; gap:8px; color:var(--rp-muted); }}
.hiit-editor-page {{ display:none; }}
.hiit-editor-image-head {{ display:flex; justify-content:space-between; gap:12px; margin:16px 0 8px; }}
.hiit-editor-image-title,.hiit-editor-canvas-label strong {{ font-weight:600; color:var(--rp-text); font-size:.92rem; }}
.hiit-editor-image-help,.hiit-editor-canvas-label span {{ color:var(--rp-muted); font-size:.84rem; }}
.hiit-editor-canvas {{ margin-top:12px; }} .hiit-editor-canvas-label {{ display:flex; justify-content:space-between; gap:10px; }}
.rp-acao {{ padding:12px 14px; border:1px solid var(--rp-border); border-radius:var(--rp-r-box); background:var(--rp-surface); font-size:.92rem; }}
.profile-img {{ display:none; }}

/* ================= BLINDAGEM DE TEMA =================
   O tema nativo do Streamlit (claro/escuro) pode divergir do tema escolhido no app.
   Aqui todo componente nativo recebe as cores do app, em qualquer combinação. */
:is([data-testid="stTextInput"],[data-testid="stNumberInput"],[data-testid="stDateInput"],[data-testid="stTimeInput"],[data-testid="stTextArea"],[data-testid="stSelectbox"],[data-testid="stMultiSelect"]) > div:has(input,textarea) {{
  background:var(--rp-surface) !important; border:1px solid var(--rp-border) !important; border-radius:var(--rp-r-ctl) !important; overflow:hidden; box-shadow:none !important; }}
:is([data-testid="stTextInput"],[data-testid="stNumberInput"],[data-testid="stDateInput"],[data-testid="stTimeInput"],[data-testid="stTextArea"],[data-testid="stSelectbox"],[data-testid="stMultiSelect"]) > div:has(input,textarea) :is(div,span,input,textarea):not(button):not(button *):not([data-baseweb="tag"]):not([data-baseweb="tag"] *) {{
  background-color:transparent !important; border-color:transparent !important; box-shadow:none !important; color:var(--rp-text) !important; -webkit-text-fill-color:var(--rp-text) !important; }}
:is([data-testid="stTextInput"],[data-testid="stNumberInput"],[data-testid="stDateInput"],[data-testid="stTimeInput"],[data-testid="stTextArea"],[data-testid="stSelectbox"],[data-testid="stMultiSelect"]) > div:has(:is(input,textarea):focus) {{
  border-color:var(--rp-muted) !important; box-shadow:0 0 0 3px var(--rp-ring) !important; }}
:is([data-testid="stTextInput"],[data-testid="stNumberInput"],[data-testid="stDateInput"],[data-testid="stTimeInput"],[data-testid="stTextArea"],[data-testid="stSelectbox"],[data-testid="stMultiSelect"]) :is(input,textarea)::placeholder {{
  color:var(--rp-muted) !important; -webkit-text-fill-color:var(--rp-muted) !important; opacity:.75 !important; }}
:is([data-testid="stSelectbox"],[data-testid="stMultiSelect"],[data-testid="stDateInput"],[data-testid="stTimeInput"]) svg {{ fill:var(--rp-muted) !important; color:var(--rp-muted) !important; }}
[data-testid="stNumberInput"] button {{ background:var(--rp-surface2) !important; color:var(--rp-text) !important; border:0 !important; border-left:1px solid var(--rp-line2) !important; border-radius:0 !important; }}
[data-testid="stNumberInput"] button svg {{ fill:var(--rp-text) !important; color:var(--rp-text) !important; }}
[data-testid="stNumberInput"] button:hover {{ background:var(--rp-hover) !important; }}
[data-baseweb="tag"] {{ background:var(--rp-hover) !important; color:var(--rp-text) !important; }}
/* listas suspensas e calendário (ficam fora da página no DOM) */
:is([data-baseweb="popover"],[data-baseweb="menu"],[role="listbox"],[data-baseweb="calendar"],[data-baseweb="datepicker"]) {{ background-color:var(--rp-surface) !important; color:var(--rp-text) !important; }}
:is([data-baseweb="popover"],[data-baseweb="calendar"],[data-baseweb="datepicker"]) :is(div,ul,li,span,button,select):not([aria-selected="true"]) {{ background-color:transparent !important; color:var(--rp-text) !important; }}
[data-baseweb="popover"] > div {{ background-color:var(--rp-surface) !important; border:1px solid var(--rp-border) !important; border-radius:var(--rp-r-box) !important; box-shadow:0 12px 32px -12px rgba(0,0,0,.3) !important; }}
:is([role="option"],[data-baseweb="menu"] li):hover {{ background-color:var(--rp-hover) !important; }}
:is([data-baseweb="calendar"],[data-baseweb="datepicker"]) [aria-selected="true"],:is([data-baseweb="calendar"],[data-baseweb="datepicker"]) [aria-selected="true"] * {{ background-color:var(--rp-btn) !important; color:#fff !important; }}
:is([data-baseweb="calendar"],[data-baseweb="datepicker"]) [role="gridcell"]:hover {{ background-color:var(--rp-hover) !important; }}
/* caixa de marcar, opção, botão do upload */
:is([data-testid="stCheckbox"],[data-baseweb="checkbox"]) label > span:first-child,[data-baseweb="checkbox"] > span:first-child {{
  background-color:var(--rp-surface) !important; border:1.5px solid var(--rp-muted) !important; border-radius:4px !important; }}
:is([data-testid="stCheckbox"],[data-baseweb="checkbox"]) label:has(input:checked) > span:first-child,[data-baseweb="checkbox"]:has(input:checked) > span:first-child {{
  background-color:var(--rp-btn) !important; border-color:var(--rp-btn) !important; }}
[data-testid="stRadio"] label > div:first-child,[data-baseweb="radio"] > div:first-child {{ background-color:var(--rp-surface) !important; border:1.5px solid var(--rp-muted) !important; }}
[data-testid="stRadio"] label:has(input:checked) > div:first-child,[data-baseweb="radio"]:has(input:checked) > div:first-child {{ background-color:var(--rp-btn) !important; border-color:var(--rp-btn) !important; }}
[data-testid="stRadio"] label:has(input:checked) > div:first-child > div,[data-baseweb="radio"]:has(input:checked) > div:first-child > div {{ background-color:#fff !important; }}
[data-testid="stFileUploader"] button {{ background:var(--rp-surface) !important; color:var(--rp-text) !important; border:1px solid var(--rp-border) !important; border-radius:var(--rp-r-ctl) !important; }}
[data-testid="stFileUploader"] button:hover {{ background:var(--rp-hover) !important; }}
[data-testid="stFileUploader"] :is(small,span,p):not(button *) {{ color:var(--rp-muted) !important; }}
[data-testid="stFileUploader"] [data-testid="stFileUploaderFile"] * {{ color:var(--rp-text) !important; }}
:is([data-testid="stSlider"],[data-testid="stSelectSlider"]) [role="slider"] {{ background-color:var(--rp-btn) !important; border-color:var(--rp-btn) !important; box-shadow:0 0 0 4px var(--rp-brand-soft) !important; }}
:is([data-testid="stSlider"],[data-testid="stSelectSlider"]) [data-testid="stSliderThumbValue"],:is([data-testid="stSlider"],[data-testid="stSelectSlider"]) [data-testid="stTickBar"] * {{ color:var(--rp-muted) !important; }}
[data-testid="stAudioInput"] {{ background:var(--rp-surface) !important; border:1px solid var(--rp-border) !important; border-radius:var(--rp-r-box) !important; }}
[data-testid="stTooltipContent"],[data-baseweb="tooltip"] > div {{ background:var(--rp-ink) !important; color:var(--rp-on-ink) !important; }}
/* tabelas HTML do app (substituem o st.dataframe, que é desenhado em canvas e ignora o tema) */
.rp-tabela {{ overflow:auto; border:1px solid var(--rp-border); border-radius:var(--rp-r-box); background:var(--rp-surface); margin:4px 0 14px; }}
.rp-tabela table {{ width:100%; border-collapse:collapse; font-size:.88rem; }}
.rp-tabela th {{ position:sticky; top:0; z-index:1; background:color-mix(in srgb, var(--rp-brand) 8%, var(--rp-surface2)) !important; color:var(--rp-text) !important; font-weight:600 !important; font-size:.8rem !important; text-align:left; padding:10px 12px !important; border-bottom:1px solid var(--rp-border) !important; white-space:nowrap; }}
.rp-tabela td {{ padding:9px 12px !important; border-bottom:1px solid var(--rp-line2) !important; color:var(--rp-text); font-variant-numeric:tabular-nums; font-size:.88rem; }}
.rp-tabela tbody tr:nth-child(even) td {{ background:color-mix(in srgb, var(--rp-surface2) 60%, transparent); }}
.rp-tabela tbody tr:hover td {{ background:var(--rp-brand-soft); }}
.rp-tabela td.rp-pct span {{ display:inline-flex; align-items:center; gap:6px; padding:2px 9px; border-radius:99px; font-weight:600;
  background:color-mix(in srgb, var(--c) 14%, transparent); color:var(--rp-text); border:1px solid color-mix(in srgb, var(--c) 40%, transparent); }}
.rp-tabela td.rp-pct span::before {{ content:""; width:7px; height:7px; border-radius:50%; background:var(--c); }}
.rp-tabela tr:last-child td {{ border-bottom:0; }}

/* ---------- 10.1: texto de botão sempre legível ---------- */
button [data-testid="stMarkdownContainer"], button p, button span:not([data-testid="stIconMaterial"]) {{ color:inherit !important; }}
/* Seletor de seções: pílulas em linha, com espaço entre elas */
[class*="st-key-secbar_"], [class*="st-key-secbar_"] > [data-testid="stVerticalBlock"] {{
  display:flex !important; flex-direction:row !important; flex-wrap:wrap !important; gap:8px !important; align-items:center !important; margin:0 0 20px !important; }}
[class*="st-key-secbar_"] :is([data-testid="stElementContainer"],.element-container,.stButton) {{ width:auto !important; flex:0 0 auto !important; margin:0 !important; }}
[class*="st-key-secbar_"] button {{ width:auto !important; min-height:34px !important; height:34px !important; padding:0 16px !important; border-radius:999px !important;
  background:var(--rp-surface) !important; color:var(--rp-muted) !important; border:1px solid var(--rp-border) !important; box-shadow:none !important; white-space:nowrap !important; }}
[class*="st-key-secbar_"] button p {{ font-size:.88rem !important; font-weight:500 !important; }}
[class*="st-key-secbar_"] button:hover {{ color:var(--rp-text) !important; border-color:var(--rp-muted) !important; }}
[class*="st-key-secbar_"] button[kind*="rimary"] {{ background:var(--rp-btn) !important; color:var(--rp-on-btn) !important; border-color:var(--rp-btn) !important; box-shadow:0 6px 16px -9px var(--rp-btn) !important; }}
[class*="st-key-secbar_"] button[kind*="rimary"] p {{ font-weight:600 !important; }}
.rp6-group.rp6-sep {{ border-top:1px solid var(--rp-border); margin-top:12px; padding-top:16px; }}

/* ---------- 8.0: seções, grupos, rodapé do menu ---------- */
[class*="st-key-sec_"] {{ margin:0 0 18px; }}
[data-testid="stButtonGroup"] {{ flex-wrap:wrap; gap:6px; }}
button[data-testid^="stBaseButton-segmented_control"] {{ background:var(--rp-surface) !important; color:var(--rp-muted) !important; border:1px solid var(--rp-border) !important; border-radius:999px !important; padding:6px 14px !important; min-height:34px !important; box-shadow:none !important; }}
button[data-testid^="stBaseButton-segmented_control"] p {{ font-size:.88rem !important; font-weight:500 !important; color:inherit !important; }}
button[data-testid^="stBaseButton-segmented_control"]:hover {{ color:var(--rp-text) !important; border-color:var(--rp-muted) !important; }}
button[data-testid="stBaseButton-segmented_controlActive"] {{ background:var(--rp-btn) !important; color:var(--rp-on-btn) !important; border-color:var(--rp-btn) !important; }}
.rp8-group {{ font:600 1rem var(--rp-cond); color:var(--rp-text); margin:20px 0 8px; padding-bottom:6px; border-bottom:2px solid var(--rp-brand-soft); }}
.rp8-month {{ text-align:center; font:650 1.15rem var(--rp-cond); letter-spacing:-.01em; color:var(--rp-text); padding-top:6px; }}
.rp8-user {{ display:flex; align-items:center; gap:10px; padding:4px 6px 10px; }}
.rp8-user b {{ display:block; font-size:.86rem; font-weight:600; color:var(--rp-text); max-width:150px; overflow:hidden; text-overflow:ellipsis; white-space:nowrap; }}
.rp8-user small {{ font-size:.75rem; }}

/* ---------- Visão geral 7.0 ---------- */
.rp7-cardhead {{ display:flex; justify-content:space-between; align-items:baseline; gap:12px; flex-wrap:wrap; margin:2px 0 10px; }}
.rp7-cardhead b {{ font:600 1.02rem var(--rp-cond); color:var(--rp-text); }}
.rp7-cardhead span {{ color:var(--rp-muted); font-size:.82rem; }}
.rp7-list {{ display:flex; flex-direction:column; margin-bottom:10px; }}
.rp7-row {{ display:flex; gap:10px; align-items:flex-start; padding:9px 0; border-top:1px solid var(--rp-line2); }}
.rp7-row:first-child {{ border-top:0; }}
.rp7-row-tight {{ padding:4px 0; border-top:0; }}
.rp7-row b {{ display:block; font-weight:500; font-size:.92rem; color:var(--rp-text); line-height:1.35; }}
.rp7-row small {{ color:var(--rp-muted); font-size:.8rem; }}
.rp7-dot {{ width:8px; height:8px; border-radius:50%; background:var(--rp-muted); flex:none; margin-top:7px; }}
.rp7-dot.rp7-late {{ background:var(--rp-b-vermelho); }}
.rp7-more {{ color:var(--rp-muted); font-size:.82rem; padding:6px 0 0 18px; }}
.rp7-empty {{ color:var(--rp-muted); font-size:.9rem; padding:6px 0 10px; }}
.rp7-box {{ background:var(--rp-surface); border:1px dashed var(--rp-border); border-radius:var(--rp-r-box); padding:22px; text-align:center; }}
.rp7-heatwrap {{ display:flex; gap:8px; overflow-x:auto; padding-bottom:4px; }}
.rp7-heatdays {{ display:grid; grid-template-rows:repeat(7,13px); gap:3px; font-size:.68rem; color:var(--rp-muted); line-height:13px; }}
.rp7-heat {{ display:grid; grid-template-rows:repeat(7,13px); grid-auto-flow:column; grid-auto-columns:13px; gap:3px; }}
.rp7-h {{ display:inline-block; width:13px; height:13px; border-radius:3px; background:var(--rp-line2); }}
.rp7-hf {{ background:transparent; }}
.rp7-h1 {{ background:color-mix(in srgb, var(--rp-brand) 25%, var(--rp-surface)); }}
.rp7-h2 {{ background:color-mix(in srgb, var(--rp-brand) 48%, var(--rp-surface)); }}
.rp7-h3 {{ background:color-mix(in srgb, var(--rp-brand) 72%, var(--rp-surface)); }}
.rp7-h4 {{ background:var(--rp-brand); }}
.rp7-heatleg {{ display:flex; align-items:center; gap:3px; justify-content:flex-end; color:var(--rp-muted); font-size:.74rem; margin-top:8px; }}
.rp7-heatleg .rp7-h {{ width:11px; height:11px; }}
.rp7-sr b {{ font-weight:600; }} .rp7-sr span {{ color:var(--rp-muted); font-size:.82rem; margin-left:6px; }}
.rp7-sr ul {{ margin:4px 0 6px 0; padding-left:18px; }} .rp7-sr li {{ font-size:.88rem; color:var(--rp-text); }}
.rp7-sr mark {{ background:color-mix(in srgb, var(--rp-b-amarelo) 30%, transparent); color:inherit; border-radius:3px; padding:0 2px; }}
[data-testid="stSidebar"] .st-key-busca_global input {{ font-size:.88rem !important; }}

/* ---------- 7.0: pontos de atenção, pílulas de faixa, login ---------- */
.rp9-alerts {{ display:flex; flex-direction:column; gap:8px; }}
.rp9-alert {{ --c:var(--rp-muted); display:flex; gap:12px; align-items:flex-start; padding:11px 13px; border:1px solid color-mix(in srgb, var(--c) 28%, var(--rp-line2)); border-left:4px solid var(--c); border-radius:12px; background:color-mix(in srgb, var(--c) 8%, var(--rp-surface)); }}
.rp9-alert.alta {{ --c:var(--rp-b-vermelho); }} .rp9-alert.media {{ --c:var(--rp-b-amarelo); }} .rp9-alert.boa {{ --c:var(--rp-b-verde); }}
.rp9-alert i {{ flex:none; width:8px; height:8px; border-radius:50%; margin-top:7px; background:var(--rp-muted); }}
.rp9-alert.alta i {{ background:var(--rp-b-vermelho); }} .rp9-alert.media i {{ background:var(--rp-b-amarelo); }} .rp9-alert.boa i {{ background:var(--rp-b-verde); }}
.rp9-alert b {{ display:block; font-weight:600; font-size:.92rem; color:var(--rp-text); line-height:1.3; }}
.rp9-alert small {{ color:var(--rp-muted); font-size:.82rem; }}
.rp9-pill {{ display:inline-flex; align-items:center; gap:6px; padding:2px 9px; border-radius:99px; border:1px solid var(--rp-line2); background:var(--rp-surface2); font-size:.8rem; font-weight:600; font-variant-numeric:tabular-nums; }}
.rp9-pill::before {{ content:""; width:7px; height:7px; border-radius:50%; background:var(--c, var(--rp-muted)); }}
.rp9-login-feats {{ display:flex; flex-wrap:wrap; gap:6px; margin:14px 0 4px; }}
.rp9-login-feats span {{ font-size:.78rem; color:var(--rp-muted); border:1px solid var(--rp-border); border-radius:99px; padding:3px 10px; background:var(--rp-surface); }}

/* ---------- Calendários (grade própria; não usa <table>, que herda estilos de tabela) ---------- */
.rpcal-wrap {{ overflow-x:auto; margin:4px 0 22px; padding:14px; background:var(--rp-surface); border:1px solid var(--rp-border); border-radius:var(--rp-r-box); box-shadow:var(--rp-shadow); }}
.rpcal {{ display:grid; grid-template-columns:repeat(7, minmax(0, 1fr)); gap:6px; min-width:660px; }}
.rpcal-wd {{ text-align:center; font-size:.72rem; font-weight:600; letter-spacing:.06em; text-transform:uppercase; color:var(--rp-muted); padding:2px 0 6px; }}
.rpcal-wd.rpcal-we {{ color:var(--rp-brand); }}
.rpcal-d {{ min-height:104px; min-width:0; padding:7px; border-radius:10px; background:var(--rp-surface2); border:1px solid var(--rp-line2); display:flex; flex-direction:column; gap:4px; overflow:hidden; }}
.rpcal-d.rpcal-we {{ background:color-mix(in srgb, var(--rp-brand) 4%, var(--rp-surface2)); }}
.rpcal-d.rpcal-out {{ background:transparent; border-color:transparent; }}
.rpcal-d.rpcal-past {{ opacity:.78; }}
.rpcal-d.rpcal-today {{ border:1.5px solid var(--rp-brand); box-shadow:0 0 0 3px var(--rp-brand-soft); opacity:1; }}
.rpcal-n {{ display:flex; align-items:center; justify-content:space-between; gap:4px; margin-bottom:2px; }}
.rpcal-n b {{ font-size:.86rem; font-weight:600; color:var(--rp-muted); font-variant-numeric:tabular-nums; }}
.rpcal-has .rpcal-n b {{ color:var(--rp-text); }}
.rpcal-today .rpcal-n b {{ display:inline-grid; place-items:center; min-width:24px; height:24px; border-radius:99px; background:var(--rp-btn); color:#fff; }}
.rpcal-c {{ font-size:.68rem; font-weight:600; color:var(--rp-muted); background:var(--rp-surface); border:1px solid var(--rp-line2); border-radius:99px; padding:0 6px; line-height:16px; }}
.rpcal-ev {{ --c:var(--rp-neutro, #7B7B86); display:block; min-width:0; font-size:.74rem; line-height:1.25; font-weight:500; color:var(--rp-text); padding:3px 6px 3px 7px;
  border-radius:6px; border-left:3px solid var(--c); background:var(--rp-surface); background:color-mix(in srgb, var(--c) 17%, var(--rp-surface));
  white-space:nowrap; overflow:hidden; text-overflow:ellipsis; cursor:default; }}
.rpcal-more {{ display:flex; align-items:center; gap:3px; font-size:.72rem; font-weight:600; color:var(--rp-muted); padding:2px 2px 0; cursor:help; }}
.rpcal-more i {{ width:7px; height:7px; border-radius:50%; background:var(--c); flex:none; }}
.rpcal-more span {{ margin-left:3px; }}

.rpcal-list {{ display:none; }}
@media (max-width:640px) {{
  .rpcal-wrap {{ display:none; }}
  .rpcal-list {{ display:flex; flex-direction:column; gap:8px; margin:4px 0 22px; }}
  .rpcal-li {{ display:flex; gap:12px; padding:10px 12px; background:var(--rp-surface); border:1px solid var(--rp-border); border-radius:12px; }}
  .rpcal-li.rpcal-today {{ border-color:var(--rp-brand); box-shadow:0 0 0 3px var(--rp-brand-soft); }}
  .rpcal-lid {{ flex:none; width:38px; text-align:center; }}
  .rpcal-lid b {{ display:block; font-size:1.15rem; font-weight:650; color:var(--rp-text); font-variant-numeric:tabular-nums; }}
  .rpcal-lid span {{ font-size:.7rem; text-transform:uppercase; letter-spacing:.05em; color:var(--rp-muted); }}
  .rpcal-today .rpcal-lid b {{ color:var(--rp-brand); }}
  .rpcal-lie {{ flex:1; min-width:0; display:flex; flex-direction:column; gap:4px; }}
  .rpcal-lie .rpcal-ev {{ font-size:.82rem; padding:5px 8px; white-space:normal; }}
  .rpcal-vazio {{ color:var(--rp-muted); font-size:.9rem; padding:12px; border:1px dashed var(--rp-border); border-radius:12px; text-align:center; }}
}}

/* ---------- Barra de abas do celular ---------- */
.st-key-rp5_tabbar {{ display:none !important; }}
@media (max-width:900px) {{
  [data-testid="stMainBlockContainer"],.main .block-container {{ padding:1.4rem 1.1rem 3rem !important; }}
  .rp6-title {{ font-size:1.9rem; }}
}}
@media (max-width:768px) {{
  .st-key-rp5_tabbar {{ display:block !important; position:fixed; left:10px; right:10px; bottom:calc(10px + env(safe-area-inset-bottom)); z-index:999;
    background:{'rgba(20,20,23,.86)' if T['dark'] else 'rgba(255,255,255,.88)'}; backdrop-filter:blur(16px) saturate(1.5); -webkit-backdrop-filter:blur(16px) saturate(1.5);
    border:1px solid var(--rp-border); border-radius:16px; padding:5px !important; box-shadow:0 14px 36px -14px rgba(0,0,0,.4); }}
  .st-key-rp5_tabbar [data-testid="stHorizontalBlock"] {{ flex-wrap:nowrap !important; gap:2px !important; }}
  .st-key-rp5_tabbar :is([data-testid="stColumn"],[data-testid="column"]) {{ min-width:0 !important; flex:1 1 0 !important; width:auto !important; }}
  .st-key-rp5_tabbar button {{ flex-direction:column !important; height:50px !important; min-height:50px !important; padding:2px !important; gap:1px !important; border:0 !important; background:transparent !important; color:var(--rp-muted) !important; }}
  .st-key-rp5_tabbar button p {{ font-size:.68rem !important; }}
  .st-key-rp5_tabbar button[kind*="rimary"] {{ background:var(--rp-hover) !important; color:var(--rp-text) !important; }}
  [data-testid="stMainBlockContainer"],.main .block-container {{ padding:1rem .85rem 112px !important; }}
  .rp6-title {{ font-size:1.65rem; }} .rp6-meta {{ text-align:left; }} .rp6-trace {{ margin:12px 0 18px; }}
  [data-testid="stHorizontalBlock"]:has(> :is([data-testid="stColumn"],[data-testid="column"]) [data-testid="stMetric"]) {{ flex-wrap:wrap !important; }}
  [data-testid="stHorizontalBlock"]:has(> :is([data-testid="stColumn"],[data-testid="column"]) [data-testid="stMetric"]) > :is([data-testid="stColumn"],[data-testid="column"]) {{ flex:1 1 45% !important; min-width:45% !important; border-left:0 !important; }}
  [data-testid="stHorizontalBlock"]:has(> :is([data-testid="stColumn"],[data-testid="column"]) [data-testid="stMetric"]) > :is([data-testid="stColumn"],[data-testid="column"]):nth-child(n+3) {{ border-top:1px solid var(--rp-line2); }}
  [data-testid="stHorizontalBlock"]:has(> :is([data-testid="stColumn"],[data-testid="column"]) [data-testid="stMetric"]) > :is([data-testid="stColumn"],[data-testid="column"]):nth-child(even) {{ border-left:1px solid var(--rp-line2) !important; }}
  [data-testid="stMetric"] {{ padding:12px 14px !important; }}
  [data-testid="stMetricValue"],[data-testid="stMetricValue"] div {{ font-size:1.4rem !important; }}
  .stButton button,[data-testid="stFormSubmitButton"] button {{ min-height:44px !important; }}
  input,textarea {{ font-size:16px !important; }}  /* evita zoom automático no iPhone */
}}
@media (prefers-reduced-motion:reduce) {{ *,*::before,*::after {{ animation:none !important; transition:none !important; }} .rp6-trace path {{ stroke-dashoffset:0; }} }}
::-webkit-scrollbar {{ width:10px; height:10px; }} ::-webkit-scrollbar-thumb {{ background:var(--rp-border); border-radius:10px; border:2px solid transparent; background-clip:padding-box; }}

/* ================= 11.0 — FLUIDEZ, CELULAR E NOVOS MÓDULOS ================= */
html {{ scroll-behavior:smooth; -webkit-text-size-adjust:100%; }}
button,a,[role="tab"],[role="option"] {{ touch-action:manipulation; -webkit-tap-highlight-color:transparent; }}
@keyframes rpfade {{ from {{ opacity:0; transform:translateY(6px); }} to {{ opacity:1; transform:none; }} }}
[data-testid="stMainBlockContainer"] :is([data-testid="stVerticalBlockBorderWrapper"],[data-testid="stExpander"],.rp9-alert,.rp7-box,.sim-score) {{ animation:rpfade .22s ease-out both; }}
.stButton button,[data-testid="stExpander"] summary {{ transition:background .14s ease, border-color .14s ease, color .14s ease, box-shadow .14s ease, transform .06s ease !important; }}

/* Atalhos do painel */
.st-key-rpquick [data-testid="stHorizontalBlock"] {{ gap:10px !important; }}
.st-key-rpquick button {{ min-height:56px !important; justify-content:flex-start !important; padding:0 16px !important; border-radius:14px !important; box-shadow:var(--rp-shadow) !important; }}
.st-key-rpquick button p {{ font-weight:600 !important; }}
.st-key-rpquick [data-testid="stIconMaterial"] {{ color:var(--rp-brand) !important; }}

/* Linhas que nunca empilham no celular (✓ + texto + ação) */
[class*="st-key-rprow"] [data-testid="stHorizontalBlock"] {{ align-items:center !important; }}

/* Menu completo (tela "Menu") */
[class*="st-key-rpmenu_"] [data-testid="stHorizontalBlock"] {{ gap:10px !important; }}
[class*="st-key-rpmenu_"] button {{ min-height:60px !important; border-radius:14px !important; justify-content:flex-start !important; padding:0 16px !important; background:var(--rp-surface) !important; box-shadow:var(--rp-shadow) !important; }}
[class*="st-key-rpmenu_"] button[kind*="rimary"] {{ background:var(--rp-brand-soft) !important; color:var(--rp-brand) !important; border-color:var(--rp-brand) !important; }}
[class*="st-key-rpmenu_"] [data-testid="stIconMaterial"] {{ color:var(--rp-brand) !important; }}

/* Extensivo: calendário clicável */
.extcal-wd {{ display:grid; grid-template-columns:repeat(7,minmax(0,1fr)); gap:6px; margin:6px 0 4px; }}
.extcal-wd span {{ text-align:center; font-size:.72rem; font-weight:600; letter-spacing:.06em; text-transform:uppercase; color:var(--rp-muted); }}
.extcal-wd span.we {{ color:var(--rp-brand); }}
.st-key-extcal {{ gap:6px !important; }}
.st-key-extcal [data-testid="stHorizontalBlock"] {{ flex-wrap:nowrap !important; gap:6px !important; }}
.st-key-extcal :is([data-testid="stColumn"],[data-testid="column"]) {{ min-width:0 !important; flex:1 1 0 !important; width:auto !important; }}
.st-key-extcal .stButton button {{ position:relative; height:66px !important; min-height:66px !important; padding:7px 9px !important; align-items:flex-start !important; justify-content:flex-start !important;
  border-radius:10px !important; background:var(--rp-surface2) !important; border:1px solid var(--rp-line2) !important; box-shadow:none !important; color:var(--rp-text) !important; }}
.st-key-extcal .stButton button p {{ font-size:.88rem !important; font-weight:600 !important; font-variant-numeric:tabular-nums; }}
.st-key-extcal .stButton button:hover {{ border-color:var(--rp-brand) !important; background:var(--rp-hover) !important; color:var(--rp-text) !important; }}
.st-key-extcal .stButton button[kind*="rimary"] {{ background:var(--rp-brand-soft) !important; border:1.5px solid var(--rp-brand) !important; color:var(--rp-text) !important; filter:none !important; }}
.st-key-extcal .stButton button::after {{ position:absolute; right:7px; bottom:7px; min-width:20px; height:20px; padding:0 6px; border-radius:99px; box-sizing:border-box;
  font:700 .7rem/20px var(--rp-sans); text-align:center; }}
.extcal-out {{ height:66px; }}
.ext-leg {{ display:flex; flex-wrap:wrap; gap:6px 14px; font-size:.78rem; color:var(--rp-muted); margin:10px 0 4px; }}
.ext-leg span {{ display:inline-flex; align-items:center; gap:6px; }}
.ext-leg i {{ width:9px; height:9px; border-radius:50%; display:inline-block; }}
.ext-rev {{ display:flex; gap:12px; align-items:flex-start; }}
.ext-rev > i {{ flex:none; width:10px; height:10px; border-radius:50%; margin-top:6px; }}
.ext-rev > div {{ flex:1; min-width:0; }}
.ext-rev b {{ display:block; font-weight:600; font-size:.95rem; color:var(--rp-text); line-height:1.35; }}
.ext-rev small {{ color:var(--rp-muted); font-size:.8rem; }}
.ext-rev .ext-late {{ color:var(--rp-b-vermelho); font-weight:600; }}
.ext-mes {{ background:var(--rp-surface); border:1px solid var(--rp-border); border-radius:var(--rp-r-box); padding:12px 12px 10px; margin-bottom:6px; }}
.ext-mes.ext-mes-atual {{ border-color:var(--rp-brand); box-shadow:0 0 0 3px var(--rp-brand-soft); }}
.ext-mes b {{ display:block; font:600 .98rem var(--rp-cond); color:var(--rp-text); }}
.ext-mes small {{ display:block; color:var(--rp-muted); font-size:.74rem; margin:2px 0 8px; min-height:2.2em; }}
.ext-mini {{ display:grid; grid-template-columns:repeat(7,1fr); gap:3px; }}
.ext-mini i {{ aspect-ratio:1; border-radius:3px; background:var(--rp-line2); }}
.ext-mini i.x {{ background:transparent; }}
.ext-mini i.h1 {{ background:color-mix(in srgb, var(--rp-brand) 30%, var(--rp-surface)); }}
.ext-mini i.h2 {{ background:color-mix(in srgb, var(--rp-brand) 60%, var(--rp-surface)); }}
.ext-mini i.h3 {{ background:var(--rp-brand); }}
.ext-mini i.hj {{ outline:1.5px solid var(--rp-text); outline-offset:-1px; }}
.ext-faixas {{ display:grid; grid-template-columns:repeat(4,minmax(0,1fr)); gap:10px; margin:0 0 14px; }}
.ext-faixas div {{ background:color-mix(in srgb, var(--c) 9%, var(--rp-surface)); border:1px solid color-mix(in srgb, var(--c) 30%, var(--rp-border)); border-left:4px solid var(--c); border-radius:12px; padding:10px 12px; }}
.ext-faixas b {{ display:block; font:650 1.5rem/1.1 var(--rp-cond); color:var(--rp-text); }}
.ext-faixas span {{ font-size:.8rem; color:var(--rp-muted); }}

/* Simulados */
.sim-top {{ display:flex; flex-direction:column; gap:2px; padding-top:4px; }}
.sim-top b {{ font:600 1.05rem var(--rp-cond); color:var(--rp-text); }}
.sim-top span {{ color:var(--rp-muted); font-size:.84rem; }}
.st-key-simnav, .st-key-simnav > [data-testid="stVerticalBlock"] {{ display:flex !important; flex-direction:row !important; flex-wrap:wrap !important; gap:6px !important; margin:4px 0 12px !important; }}
.st-key-simnav :is([data-testid="stElementContainer"],.element-container,.stButton) {{ width:auto !important; flex:0 0 auto !important; margin:0 !important; }}
.st-key-simnav button {{ width:40px !important; min-width:40px !important; height:36px !important; min-height:36px !important; padding:0 !important; border-radius:9px !important; }}
.st-key-simnav button p {{ font-size:.84rem !important; font-variant-numeric:tabular-nums; }}
.sim-meta {{ display:flex; flex-wrap:wrap; align-items:center; gap:6px 10px; font-size:.8rem; color:var(--rp-muted); margin-bottom:8px; }}
.sim-meta span {{ font-weight:600; color:var(--rp-brand); }}
.sim-meta em {{ font-style:normal; }}
.sim-meta b {{ color:var(--rp-b-amarelo); font-weight:600; }}
[class*="st-key-simalts_"] {{ gap:8px !important; margin-top:6px; }}
[class*="st-key-simalts_"] .stButton button {{ height:auto !important; min-height:52px !important; padding:12px 16px !important; justify-content:flex-start !important; text-align:left !important;
  border-radius:12px !important; white-space:normal !important; background:var(--rp-surface) !important; color:var(--rp-text) !important; }}
[class*="st-key-simalts_"] .stButton button > div, [class*="st-key-simalts_"] .stButton button [data-testid="stMarkdownContainer"] {{ width:100% !important; text-align:left !important; justify-content:flex-start !important; }}
[class*="st-key-simalts_"] .stButton button p {{ text-align:left !important; white-space:normal !important; font-size:.95rem !important; line-height:1.45 !important; font-weight:450 !important; }}
[class*="st-key-simalts_"] .stButton button[kind*="rimary"] {{ background:var(--rp-brand-soft) !important; border:1.5px solid var(--rp-brand) !important; color:var(--rp-text) !important; filter:none !important; }}
[class*="st-key-simalts_"] .stButton button:disabled {{ opacity:1 !important; cursor:default !important; }}
.sim-score {{ display:flex; align-items:center; gap:18px; padding:18px 20px; margin:2px 0 14px; border-radius:var(--rp-r-box); background:color-mix(in srgb, var(--c) 10%, var(--rp-surface));
  border:1px solid color-mix(in srgb, var(--c) 35%, var(--rp-border)); border-left:5px solid var(--c); }}
.sim-score small {{ display:block; color:var(--rp-muted); font-size:.82rem; }}
.sim-score b {{ display:block; font:650 2.6rem/1.05 var(--rp-cond); color:var(--c); letter-spacing:-.03em; }}
.sim-score span {{ color:var(--rp-text); font-size:.9rem; }}
.sim-alt {{ display:flex; gap:10px; padding:8px 10px; border-radius:10px; border:1px solid var(--rp-line2); margin:5px 0; font-size:.92rem; }}
.sim-alt b {{ flex:none; width:22px; color:var(--rp-muted); }}
.sim-alt em {{ font-style:normal; color:var(--rp-muted); font-size:.8rem; }}
.sim-alt.ok {{ border-color:var(--rp-b-verde); background:color-mix(in srgb, var(--rp-b-verde) 12%, var(--rp-surface)); }}
.sim-alt.ok b {{ color:var(--rp-b-verde); }}
.sim-alt.bad {{ border-color:var(--rp-b-vermelho); background:color-mix(in srgb, var(--rp-b-vermelho) 10%, var(--rp-surface)); }}
.sim-alt.bad b {{ color:var(--rp-b-vermelho); }}
.sim-card {{ display:flex; justify-content:space-between; align-items:flex-start; gap:12px; margin-bottom:8px; }}
.sim-card b {{ display:block; font-weight:600; font-size:1rem; color:var(--rp-text); }}
.sim-card small {{ color:var(--rp-muted); font-size:.8rem; }}

/* ---------- Celular: tudo cabe na largura, nada se empilha à toa ---------- */
@media (max-width:768px) {{
  .rp6-head {{ padding-bottom:12px !important; margin-bottom:14px !important; gap:6px !important; }}
  .rp6-title {{ font-size:1.45rem !important; }}
  .rp6-title::after {{ margin-top:8px !important; height:3px !important; }}
  .rp6-sub {{ font-size:.86rem !important; margin-top:4px !important; }}
  .rp6-meta {{ font-size:.78rem !important; }}
  .rp6-meta br {{ display:none; }}
  .rp6-meta strong::before {{ content:" · "; font-weight:400; color:var(--rp-muted); }}
  [class*="st-key-secbar_"], [class*="st-key-secbar_"] > [data-testid="stVerticalBlock"] {{ flex-wrap:nowrap !important; overflow-x:auto !important; scrollbar-width:none; -webkit-overflow-scrolling:touch; padding-bottom:2px !important; margin-bottom:14px !important; }}
  [class*="st-key-secbar_"]::-webkit-scrollbar, [class*="st-key-secbar_"] > [data-testid="stVerticalBlock"]::-webkit-scrollbar {{ display:none; }}
  [class*="st-key-secbar_"] button {{ height:38px !important; min-height:38px !important; }}
  [class*="st-key-rprow"] [data-testid="stHorizontalBlock"] {{ flex-wrap:nowrap !important; gap:8px !important; }}
  [class*="st-key-rprow"] :is([data-testid="stColumn"],[data-testid="column"]) {{ min-width:0 !important; width:auto !important; flex:1 1 0 !important; }}
  [class*="st-key-rprow_"][class*="chk"] :is([data-testid="stColumn"],[data-testid="column"]):first-child {{ flex:0 0 44px !important; }}
  [class*="st-key-rprow_chk_rf"] :is([data-testid="stColumn"],[data-testid="column"]):nth-child(3) {{ flex:0 0 64px !important; }}
  .st-key-rpquick [data-testid="stHorizontalBlock"], [class*="st-key-rpmenu_"] [data-testid="stHorizontalBlock"], .st-key-extano [data-testid="stHorizontalBlock"] {{ flex-wrap:wrap !important; gap:8px !important; }}
  .st-key-rpquick :is([data-testid="stColumn"],[data-testid="column"]), [class*="st-key-rpmenu_"] :is([data-testid="stColumn"],[data-testid="column"]),
  .st-key-extano :is([data-testid="stColumn"],[data-testid="column"]) {{ flex:1 1 calc(50% - 8px) !important; min-width:calc(50% - 8px) !important; width:auto !important; }}
  .st-key-rpquick button, [class*="st-key-rpmenu_"] button {{ min-height:52px !important; padding:0 12px !important; }}
  .st-key-rpquick button p, [class*="st-key-rpmenu_"] button p {{ font-size:.86rem !important; }}
  .extcal-wd {{ gap:3px; }} .extcal-wd span {{ font-size:.62rem; letter-spacing:.02em; }}
  .st-key-extcal {{ gap:3px !important; }}
  .st-key-extcal [data-testid="stHorizontalBlock"] {{ gap:3px !important; }}
  .st-key-extcal .stButton button {{ height:46px !important; min-height:46px !important; padding:3px !important; justify-content:center !important; align-items:center !important; border-radius:8px !important; }}
  .st-key-extcal .stButton button p {{ font-size:.8rem !important; }}
  .st-key-extcal .stButton button::after {{ top:-4px; right:-3px; bottom:auto; min-width:16px; height:16px; padding:0 4px; font-size:.6rem; line-height:16px; }}
  .extcal-out {{ height:46px; }}
  .ext-faixas {{ grid-template-columns:repeat(2,minmax(0,1fr)); }}
  .st-key-simnav button {{ width:36px !important; min-width:36px !important; height:34px !important; min-height:34px !important; }}
  [class*="st-key-simalts_"] .stButton button {{ min-height:48px !important; padding:10px 12px !important; }}
  [class*="st-key-simalts_"] .stButton button p {{ font-size:.92rem !important; }}
  .sim-score {{ padding:14px 16px; }} .sim-score b {{ font-size:2.1rem; }}
  [data-testid="stExpander"] summary {{ padding:12px !important; }}
  [data-testid="stVerticalBlockBorderWrapper"] {{ border-radius:12px !important; }}
  .rpcal-wrap {{ padding:10px; }}
  .rp-tabela {{ font-size:.82rem; }}
  .rp-tabela th, .rp-tabela td {{ padding:8px 9px !important; white-space:nowrap; }}
  .js-plotly-plot, .plot-container {{ max-width:100% !important; }}
  [data-testid="stChatInput"] {{ margin-bottom:88px; }}
}}
/* Variação das métricas: texto sempre legível, pílula na cor da própria variação */
[data-testid="stMetricDelta"] {{ background:color-mix(in srgb, currentColor 13%, transparent) !important; border-radius:99px !important; padding:1px 9px 1px 6px !important; width:fit-content !important; max-width:100%; }}
[data-testid="stMetricDelta"] :is(p,[data-testid="stMarkdownContainer"]) {{ color:inherit !important; font-size:.78rem !important; font-weight:600 !important; }}
.rp8-month {{ white-space:nowrap; }}
@media (max-width:768px) {{
  .st-key-rp5_tabbar {{ width:auto !important; max-width:calc(100vw - 20px) !important; box-sizing:border-box !important; }}
  .st-key-rp5_tabbar button span[data-has-shortcut] {{ display:flex !important; flex-direction:column !important; align-items:center !important; gap:2px !important; }}
  .st-key-rp5_tabbar button [data-testid="stIconMaterial"] {{ font-size:1.25rem !important; margin:0 !important; }}
  .st-key-rp5_tabbar button :is([data-testid="stMarkdownContainer"],p) {{ overflow:visible !important; text-overflow:clip !important; white-space:nowrap !important; margin:0 !important; }}
  .st-key-rp5_tabbar button p {{ font-size:.66rem !important; font-weight:600 !important; letter-spacing:-.01em; }}
  .st-key-rp5_tabbar button[kind*="rimary"] [data-testid="stIconMaterial"] {{ color:var(--rp-brand) !important; }}
  .st-key-rprow_extbar :is([data-testid="stColumn"],[data-testid="column"]):nth-child(1),
  .st-key-rprow_extbar :is([data-testid="stColumn"],[data-testid="column"]):nth-child(3) {{ flex:0 0 46px !important; }}
  .st-key-rprow_extbar :is([data-testid="stColumn"],[data-testid="column"]):nth-child(4) {{ flex:0 0 74px !important; }}
  .st-key-rprow_extbar .rp8-month {{ font-size:1.02rem; padding-top:9px; }}
  .st-key-rpquick button p {{ white-space:nowrap !important; overflow:hidden; text-overflow:ellipsis; }}
}}
/* ================= 12.0 — VISUAL "PLATAFORMA" (sobrepõe o anterior) ================= */
body,button,input,textarea,select,.stMarkdown,p,li,label {{ font-family:'Inter','Geist',-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,sans-serif !important; }}
[data-testid="stMainBlockContainer"],.main .block-container {{ max-width:1320px !important; padding-top:1.6rem !important; }}
h1,h2,h3,h4 {{ letter-spacing:-.02em !important; }}

/* Barra lateral: fundo próprio, itens com ícone, item ativo preenchido com a cor de destaque */
[data-testid="stSidebar"] {{ background:var(--rp-side) !important; border-right:1px solid var(--rp-line2) !important; }}
[data-testid="stSidebar"] :is([class*="st-key-rp5nav_"],.st-key-rp5_footer) button {{ height:40px !important; min-height:40px !important; border-radius:10px !important; padding:0 12px !important; }}
[data-testid="stSidebar"] :is([class*="st-key-rp5nav_"],.st-key-rp5_footer) button span[data-has-shortcut] {{ display:flex !important; align-items:center !important; justify-content:flex-start !important; gap:11px !important; width:100% !important; }}
[data-testid="stSidebar"] :is([class*="st-key-rp5nav_"],.st-key-rp5_footer) button [data-testid="stIconMaterial"] {{ font-size:1.18rem !important; color:var(--rp-muted) !important; flex:none; }}
[data-testid="stSidebar"] :is([class*="st-key-rp5nav_"],.st-key-rp5_footer) button:hover [data-testid="stIconMaterial"] {{ color:var(--rp-text) !important; }}
[data-testid="stSidebar"] :is([class*="st-key-rp5nav_"],.st-key-rp5_footer) button[kind*="rimary"] {{ background:var(--rp-btn) !important; color:var(--rp-on-btn) !important;
  box-shadow:0 8px 22px -10px var(--rp-btn) !important; }}
[data-testid="stSidebar"] :is([class*="st-key-rp5nav_"],.st-key-rp5_footer) button[kind*="rimary"] [data-testid="stIconMaterial"] {{ color:var(--rp-on-btn) !important; }}
[data-testid="stSidebar"] :is([class*="st-key-rp5nav_"],.st-key-rp5_footer) button[kind*="rimary"] p {{ color:var(--rp-on-btn) !important; }}
.rp6-group {{ font-size:.66rem !important; letter-spacing:.09em !important; padding:16px 12px 6px !important; }}
.rp6-group.rp6-sep {{ border-top:0 !important; margin-top:4px !important; }}
.rp6-brand {{ padding:2px 8px 16px !important; }}
.rp6-brand svg rect {{ fill:var(--rp-btn) !important; }}
.rp6-brand svg path {{ stroke:#fff !important; }}

/* Cabeçalho: trilha, título enxuto e chips de contexto (ofensiva, revisões, data) */
.rp6-head {{ display:none !important; }}
.rp12-head {{ display:flex; justify-content:space-between; align-items:flex-end; gap:16px 24px; flex-wrap:wrap; margin:0 0 22px; }}
.rp12-crumb {{ font-size:.76rem; color:var(--rp-muted); font-weight:500; margin-bottom:6px; }}
.rp12-crumb i {{ font-style:normal; margin:0 7px; opacity:.6; }}
.rp12-title {{ font:700 1.75rem/1.15 'Inter','Geist',sans-serif; letter-spacing:-.03em; color:var(--rp-text); }}
.rp12-sub {{ color:var(--rp-muted); font-size:.9rem; margin-top:5px; }}
.rp12-chips {{ display:flex; flex-wrap:wrap; gap:8px; }}
.rp12-chip {{ display:inline-flex; align-items:center; gap:6px; height:34px; padding:0 13px; border-radius:99px; background:var(--rp-surface); border:1px solid var(--rp-border);
  color:var(--rp-muted); font-size:.8rem; font-weight:500; white-space:nowrap; }}
.rp12-chip b {{ color:var(--rp-text); font-weight:700; }}
.rp12-chip.rp12-fire {{ background:var(--rp-btn); border-color:var(--rp-btn); color:var(--rp-on-btn); }}
.rp12-chip.rp12-fire b {{ color:var(--rp-on-btn); }}
.rp12-chip.rp12-rev svg {{ color:var(--rp-brand); }}

/* Superfícies: cards separados, cantos maiores, borda fina */
[data-testid="stVerticalBlock"]:has(> [data-testid="stElementContainer"] .rpcard-m),
[data-testid="stVerticalBlock"]:has(> .element-container .rpcard-m) {{
  background:var(--rp-surface) !important; border:1px solid var(--rp-line2) !important; border-radius:16px !important; box-shadow:var(--rp-shadow) !important; }}
[data-testid="stElementContainer"]:has(.rpcard-m), .element-container:has(.rpcard-m) {{ display:none !important; }}
[data-testid="stVerticalBlockBorderWrapper"] {{ border-radius:16px !important; border-color:var(--rp-line2) !important; background:var(--rp-surface) !important; }}
[data-testid="stExpander"] details {{ border-radius:14px !important; border-color:var(--rp-line2) !important; }}
[data-testid="stForm"] {{ border-radius:16px !important; border-color:var(--rp-line2) !important; }}
.rp-dash-section {{ font:700 1rem 'Inter','Geist',sans-serif !important; letter-spacing:-.01em; margin:26px 0 12px !important; }}
.rp-dash-section::before {{ width:3px !important; height:16px !important; background:var(--rp-brand) !important; }}
.rp7-cardhead b {{ font:700 .98rem 'Inter','Geist',sans-serif !important; }}

/* Métricas: um card por número */
[data-testid="stHorizontalBlock"]:has(> :is([data-testid="stColumn"],[data-testid="column"]) [data-testid="stMetric"]) {{
  gap:12px !important; background:transparent !important; border:0 !important; box-shadow:none !important; overflow:visible !important; }}
[data-testid="stHorizontalBlock"]:has(> :is([data-testid="stColumn"],[data-testid="column"]) [data-testid="stMetric"]) > :is([data-testid="stColumn"],[data-testid="column"]):nth-child(n) {{
  background:var(--rp-surface) !important; border:1px solid var(--rp-line2) !important; border-radius:16px !important; box-shadow:var(--rp-shadow) !important; position:relative; overflow:hidden; }}
[data-testid="stHorizontalBlock"]:has(> :is([data-testid="stColumn"],[data-testid="column"]) [data-testid="stMetric"]) > :is([data-testid="stColumn"],[data-testid="column"]):nth-child(n)::before {{
  content:""; position:absolute; left:16px; top:16px; width:8px; height:8px; border-radius:50%; background:var(--mc); }}
[data-testid="stMetric"] {{ padding:16px 18px 16px 18px !important; }}
[data-testid="stMetricLabel"] {{ padding-left:14px !important; }}
[data-testid="stMetricValue"],[data-testid="stMetricValue"] div {{ font:700 1.75rem/1.15 'Inter','Geist',sans-serif !important; }}

/* Botões e abas de seção com a cor de destaque */
.stButton button[kind*="rimary"],[data-testid="stFormSubmitButton"] button {{ border-radius:10px !important; }}
.stButton button,.stDownloadButton button {{ border-radius:10px !important; }}
[class*="st-key-secbar_"] {{ background:var(--rp-surface) !important; border:1px solid var(--rp-line2) !important; border-radius:14px !important; padding:5px !important; gap:4px !important; width:fit-content !important; max-width:100% !important; }}
[class*="st-key-secbar_"] > [data-testid="stVerticalBlock"] {{ margin:0 !important; }}
[class*="st-key-secbar_"] button {{ border:0 !important; background:transparent !important; border-radius:10px !important; height:36px !important; min-height:36px !important; }}
[class*="st-key-secbar_"] button[kind*="rimary"] {{ background:var(--rp-btn) !important; color:var(--rp-on-btn) !important; }}

/* Opções (radio) na cor de destaque — o Streamlit usa vermelho por padrão */
[data-testid="stRadioOption"] > div > div:first-child:not([data-testid]) {{ background-color:var(--rp-surface) !important; border:1.5px solid var(--rp-muted) !important; }}
[data-testid="stRadioOption"][data-selected="true"] > div > div:first-child:not([data-testid]) {{ background-color:var(--rp-btn) !important; border-color:var(--rp-btn) !important; }}
[data-testid="stRadioOption"][data-selected="true"] > div > div:first-child:not([data-testid]) > div {{ background-color:#fff !important; }}
/* Alternativa marcada no simulado: destaque neutro (no tema vermelho não pode parecer "errada") */
[class*="st-key-simalts_"] .stButton button[kind*="rimary"] {{ background:color-mix(in srgb, var(--rp-text) 9%, var(--rp-surface)) !important;
  border:1.5px solid color-mix(in srgb, var(--rp-text) 70%, transparent) !important; box-shadow:none !important; }}
/* Barra inferior do celular na cor da superfície */
@media (max-width:768px) {{ .st-key-rp5_tabbar {{ background:color-mix(in srgb, var(--rp-surface) 90%, transparent) !important; border-color:var(--rp-line2) !important; }} }}

/* ================= Resolução de questões — padrão app premium ================= */
.simh-t b {{ display:block; font:700 1.38rem/1.2 'Inter','Geist',sans-serif; letter-spacing:-.02em; color:var(--rp-text); }}
.simh-t span {{ font-size:.78rem; color:var(--rp-muted); }}
.simh-prog {{ height:4px; border-radius:99px; background:var(--rp-line2); margin:8px 0 12px; overflow:hidden; }}
.simh-prog i {{ display:block; height:100%; background:var(--rp-btn); border-radius:99px; transition:width .35s ease; }}
:is(.st-key-sim_mapa_btn,.st-key-sim_prev,.st-key-sim_next) button [data-testid="stMarkdownContainer"] {{ display:none !important; }}
:is(.st-key-sim_mapa_btn,.st-key-sim_prev,.st-key-sim_next) button [data-testid="stIconMaterial"] {{ font-size:1.5rem !important; margin:0 !important; }}
.st-key-sim_mapa_btn button {{ height:42px !important; min-height:42px !important; border-radius:12px !important; }}
.st-key-rprow_simhead [data-testid="stHorizontalBlock"] {{ flex-wrap:nowrap !important; align-items:center !important; }}
.st-key-simtools, .st-key-simtools > [data-testid="stVerticalBlock"] {{ display:flex !important; flex-direction:row !important; flex-wrap:wrap !important; gap:4px !important; align-items:center !important; }}
.st-key-simtools {{ padding:2px 0 10px !important; margin-bottom:10px !important; border-bottom:1px solid var(--rp-line2); }}
.st-key-simtools :is([data-testid="stElementContainer"],.element-container,.stButton) {{ width:auto !important; flex:0 0 auto !important; margin:0 !important; }}
.st-key-simtools button {{ height:40px !important; min-height:40px !important; padding:0 12px !important; border:0 !important; background:transparent !important; border-radius:10px !important; box-shadow:none !important; color:var(--rp-brand) !important; }}
.st-key-simtools button p {{ font-weight:700 !important; font-size:.92rem !important; color:var(--rp-brand) !important; }}
.st-key-simtools button [data-testid="stIconMaterial"] {{ color:var(--rp-brand) !important; font-size:1.35rem !important; }}
.st-key-simtools button:hover {{ background:var(--rp-brand-soft) !important; }}
.st-key-simtools button[kind*="rimary"] {{ background:var(--rp-brand-soft) !important; filter:none !important; }}
.st-key-simq [data-testid="stMarkdownContainer"] :is(p,li) {{ font-size:calc(1.03rem * var(--simf, 1)) !important; line-height:1.68 !important; }}
.st-key-simq > [data-testid="stElementContainer"] [data-testid="stMarkdownContainer"] p {{ text-align:justify; hyphens:auto; -webkit-hyphens:auto; }}
.st-key-simq .sim-meta {{ margin-bottom:4px; }}
.sim-riscar-aviso {{ font-size:.8rem; color:var(--rp-brand); background:var(--rp-brand-soft); border-radius:10px; padding:6px 10px; margin:6px 0 2px; }}
[class*="st-key-simalts_"] {{ gap:6px !important; margin-top:18px !important; }}
[class*="st-key-simalts_"] .stButton button {{ background:transparent !important; border:0 !important; box-shadow:none !important; padding:10px 8px !important; min-height:66px !important; border-radius:16px !important; }}
[class*="st-key-simalts_"] .stButton button:hover:not(:disabled) {{ background:var(--rp-hover) !important; }}
[class*="st-key-simalts_"] .stButton button p {{ display:flex !important; align-items:center !important; gap:20px !important; text-align:left !important;
  font-size:calc(1rem * var(--simf, 1)) !important; line-height:1.45 !important; font-weight:400 !important; color:var(--rp-text) !important; }}
[class*="st-key-simalts_"] .stButton button p strong {{ flex:none; display:grid; place-items:center; width:50px; height:50px; border:1.5px solid color-mix(in srgb, var(--rp-text) 28%, transparent);
  border-radius:13px; font-weight:500; font-size:1.12rem; color:var(--rp-text); background:transparent; transition:background .15s ease, border-color .15s ease, color .15s ease; }}
[class*="st-key-simalts_"] .stButton button:hover:not(:disabled) p strong {{ border-color:var(--rp-brand); }}
[class*="st-key-simalts_"] .stButton button:disabled {{ color:var(--rp-text) !important; }}
.st-key-simbar {{ position:sticky; bottom:10px; z-index:60; background:color-mix(in srgb, var(--rp-surface) 92%, transparent); -webkit-backdrop-filter:blur(14px); backdrop-filter:blur(14px);
  border:1px solid var(--rp-line2); border-radius:20px; padding:10px 14px 12px !important; margin-top:18px !important; gap:6px !important; box-shadow:0 -10px 30px -18px rgba(0,0,0,.6); }}
.simbar-cont {{ text-align:center; font-size:.92rem; font-weight:600; color:var(--rp-text); font-variant-numeric:tabular-nums; }}
.st-key-rprow_simbarbtn [data-testid="stHorizontalBlock"] {{ flex-wrap:nowrap !important; align-items:center !important; gap:12px !important; }}
.st-key-rprow_simbarbtn :is([data-testid="stColumn"],[data-testid="column"]):nth-child(1),
.st-key-rprow_simbarbtn :is([data-testid="stColumn"],[data-testid="column"]):nth-child(3) {{ flex:0 0 58px !important; min-width:58px !important; width:58px !important; }}
.st-key-rprow_simbarbtn :is([data-testid="stColumn"],[data-testid="column"]):nth-child(2) {{ flex:1 1 auto !important; min-width:0 !important; }}
:is(.st-key-sim_prev,.st-key-sim_next) button {{ width:56px !important; height:56px !important; min-height:56px !important; border-radius:50% !important; padding:0 !important;
  border:1.5px solid color-mix(in srgb, var(--rp-text) 45%, transparent) !important; background:transparent !important; }}
.st-key-sim_responder .stButton button, .st-key-sim_responder button[kind] {{ height:56px !important; min-height:56px !important; border-radius:999px !important; }}
.st-key-simbar [data-testid="stMarkdownContainer"] {{ margin-bottom:0 !important; }}
.st-key-simbar .simbar-cont {{ padding:2px 0 6px; line-height:1.3; }}
.st-key-sim_pausar button {{ border-radius:999px !important; }}
.st-key-sim_responder button p {{ font-size:1.05rem !important; font-weight:700 !important; }}
@media (max-width:768px) {{
  .st-key-rprow_simhead :is([data-testid="stColumn"],[data-testid="column"]):nth-child(2) {{ flex:0 0 46px !important; }}
  .st-key-rprow_simhead :is([data-testid="stColumn"],[data-testid="column"]):nth-child(3) {{ flex:0 0 96px !important; }}
  :is(.st-key-sim_riscar,.st-key-sim_mark,.st-key-sim_img_btn) button [data-testid="stMarkdownContainer"] {{ display:none !important; }}
  .st-key-simtools {{ justify-content:space-between !important; }}
  .st-key-simtools > [data-testid="stVerticalBlock"] {{ justify-content:space-between !important; width:100%; }}
  [class*="st-key-simalts_"] .stButton button p {{ gap:16px !important; }}
  [class*="st-key-simalts_"] .stButton button p strong {{ width:46px; height:46px; }}
  .st-key-simbar {{ position:fixed !important; left:8px; right:8px; bottom:calc(8px + env(safe-area-inset-bottom)); margin:0 !important; width:auto !important; }}
  body:has(.st-key-simbar) .st-key-rp5_tabbar {{ display:none !important; }}
  body:has(.st-key-simbar) .rp12-head {{ display:none !important; }}
  .st-key-rprow_simtopo :is([data-testid="stColumn"],[data-testid="column"]):first-child {{ display:none !important; }}
  .st-key-sim_pausar button {{ height:36px !important; min-height:36px !important; width:auto !important; padding:0 14px !important; }}
  .st-key-rprow_simtopo [data-testid="stHorizontalBlock"] {{ justify-content:flex-start !important; }}
  .st-key-rprow_simtopo :is([data-testid="stColumn"],[data-testid="column"]):nth-child(2) {{ flex:0 0 auto !important; width:auto !important; }}
  body:has(.st-key-simbar) :is([data-testid="stMainBlockContainer"],.main .block-container) {{ padding-bottom:170px !important; }}
}}
/* Dicas (tooltip) legíveis em qualquer tema */
:is([data-testid="stTooltipContent"],[data-baseweb="tooltip"] > div) {{ background:var(--rp-surface2) !important; border:1px solid var(--rp-border) !important; border-radius:10px !important; }}
:is([data-testid="stTooltipContent"],[data-baseweb="tooltip"] > div) :is(*,p) {{ color:var(--rp-text) !important; font-size:.82rem !important; }}
/* Coluna lateral do painel */
.rp12-card {{ background:var(--rp-surface); border:1px solid var(--rp-line2); border-radius:16px; padding:14px 16px; margin-bottom:12px; box-shadow:var(--rp-shadow); animation:rpfade .22s ease-out both; }}
.rp12-ch {{ display:flex; justify-content:space-between; align-items:baseline; margin-bottom:10px; }}
.rp12-ch b {{ font:700 .95rem 'Inter','Geist',sans-serif; color:var(--rp-text); }}
.rp12-ch span {{ font-size:.76rem; color:var(--rp-muted); }}
.rp12-of {{ background:linear-gradient(135deg, color-mix(in srgb, var(--rp-btn) 22%, var(--rp-surface)), var(--rp-surface)); }}
.rp12-ofl {{ display:flex; align-items:center; gap:12px; color:var(--rp-brand); }}
.rp12-ofl svg {{ width:34px; height:34px; }}
.rp12-ofl b {{ display:block; font:800 1.7rem/1 'Inter','Geist',sans-serif; color:var(--rp-text); }}
.rp12-ofl span {{ font-size:.8rem; color:var(--rp-muted); }}
.rp12-week {{ display:grid; grid-template-columns:repeat(7,1fr); gap:5px; margin-top:12px; }}
.rp12-week i {{ font-style:normal; height:28px; border-radius:8px; display:grid; place-items:center; font-size:.68rem; font-weight:700; color:var(--rp-muted); background:var(--rp-surface2); }}
.rp12-week i.on {{ background:var(--rp-btn); color:var(--rp-on-btn); }}
.rp12-week i.hj {{ outline:1.5px solid var(--rp-brand); outline-offset:-1.5px; }}
.rp12-cal {{ display:grid; grid-template-columns:repeat(7,1fr); gap:3px; text-align:center; }}
.rp12-cal span {{ font-size:.64rem; font-weight:700; color:var(--rp-muted); padding-bottom:4px; }}
.rp12-cal i {{ font-style:normal; position:relative; height:30px; line-height:28px; border-radius:8px; font-size:.78rem; color:var(--rp-text); font-variant-numeric:tabular-nums; }}
.rp12-cal i.past {{ color:var(--rp-muted); opacity:.7; }}
.rp12-cal i.ev::after {{ content:""; position:absolute; left:50%; bottom:3px; width:5px; height:5px; margin-left:-2.5px; border-radius:50%; background:var(--c); }}
.rp12-cal i.hj {{ background:var(--rp-btn); color:var(--rp-on-btn); font-weight:700; opacity:1; }}
.rp12-cal i.hj::after {{ background:#fff; }}
.rp12-ev {{ display:flex; gap:10px; align-items:center; padding:8px 0; border-top:1px solid var(--rp-line2); }}
.rp12-ev:first-of-type {{ border-top:0; padding-top:0; }}
.rp12-ev .d {{ flex:none; width:44px; text-align:center; border-radius:10px; background:var(--rp-brand-soft); padding:5px 0; }}
.rp12-ev .d b {{ display:block; font:800 1rem/1.1 'Inter','Geist',sans-serif; color:var(--rp-brand); }}
.rp12-ev .d small {{ font-size:.6rem; text-transform:uppercase; letter-spacing:.06em; color:var(--rp-muted); }}
.rp12-ev .t {{ min-width:0; }}
.rp12-ev .t b {{ display:block; font-size:.86rem; font-weight:600; color:var(--rp-text); white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }}
.rp12-ev .t small {{ font-size:.74rem; color:var(--rp-muted); }}
.rp12-tag {{ display:inline-block; font-size:.66rem; font-weight:700; padding:1px 8px; border-radius:99px; background:var(--rp-brand-soft); color:var(--rp-brand); }}

/* Lista do dia e atalhos no novo estilo */
.rp7-dot {{ width:9px !important; height:9px !important; }}
.st-key-rpquick button {{ background:var(--rp-surface) !important; border:1px solid var(--rp-line2) !important; }}
.st-key-rpquick button:hover {{ border-color:var(--rp-brand) !important; }}
.rp9-pill {{ border-radius:99px; }}

@media (max-width:768px) {{
  [data-testid="stMainBlockContainer"],.main .block-container {{ padding-top:.9rem !important; }}
  .rp12-head {{ margin-bottom:14px; gap:10px; }}
  .rp12-crumb {{ display:none; }}
  .rp12-title {{ font-size:1.4rem; }}
  .rp12-sub {{ font-size:.84rem; margin-top:3px; }}
  .rp12-chips {{ gap:6px; flex-wrap:nowrap; overflow-x:auto; scrollbar-width:none; width:100%; }}
  .rp12-chips::-webkit-scrollbar {{ display:none; }}
  .rp12-chip {{ height:30px; padding:0 11px; font-size:.74rem; }}
  .rp12-chip.rp12-data {{ display:none; }}
  [data-testid="stHorizontalBlock"]:has(> :is([data-testid="stColumn"],[data-testid="column"]) [data-testid="stMetric"]) {{ gap:8px !important; }}
  [data-testid="stHorizontalBlock"]:has(> :is([data-testid="stColumn"],[data-testid="column"]) [data-testid="stMetric"]) > :is([data-testid="stColumn"],[data-testid="column"]):nth-child(n) {{
    flex:1 1 calc(50% - 8px) !important; min-width:calc(50% - 8px) !important; border:1px solid var(--rp-line2) !important; }}
  [data-testid="stMetric"] {{ padding:12px 14px !important; }}
  [data-testid="stMetricValue"],[data-testid="stMetricValue"] div {{ font-size:1.35rem !important; }}
  [class*="st-key-secbar_"] {{ width:100% !important; border-radius:12px !important; }}
  .rp12-cal i {{ height:34px; line-height:32px; }}
}}
@media (max-width:420px) {{
  [data-testid="stMainBlockContainer"],.main .block-container {{ padding:.8rem .7rem 108px !important; }}
  .st-key-rp5_tabbar button p {{ font-size:.62rem !important; }}
}}

/* ---------- 13.0 correções de celular: alertas, tabelas, calendários e navegação ---------- */
[data-testid="stAlertContainer"] {{ border-radius:12px !important; }}
.rp-tabela :is(th,td) {{ border-left:0 !important; border-right:0 !important; border-top:0 !important; }}
.rp-tabela table {{ border:0 !important; }}
.rp-tabela .rp-vz {{ color:var(--rp-muted); }}
[data-testid="stMarkdownContainer"] table {{ display:block; max-width:100%; overflow-x:auto; border-collapse:collapse; }}
[data-testid="stMarkdownContainer"] table :is(th,td) {{ border:0 !important; border-bottom:1px solid var(--rp-line2) !important; padding:6px 10px !important; }}
[class*="st-key-rprow_nav"] [data-testid="stHorizontalBlock"] {{ flex-wrap:nowrap !important; align-items:center !important; gap:10px !important; margin:2px 0 8px; }}
[class*="st-key-rprow_nav"] :is([data-testid="stColumn"],[data-testid="column"]):nth-child(1),
[class*="st-key-rprow_nav"] :is([data-testid="stColumn"],[data-testid="column"]):nth-child(3) {{ flex:0 0 46px !important; width:46px !important; min-width:46px !important; }}
[class*="st-key-rprow_nav"] :is([data-testid="stColumn"],[data-testid="column"]):nth-child(2) {{ flex:1 1 auto !important; min-width:0 !important; width:auto !important; }}
[class*="st-key-rprow_nav"] button {{ min-height:42px !important; padding:0 !important; border-radius:12px !important; }}
[class*="st-key-rprow_nav"] .rp8-month {{ margin:0 !important; padding:0 !important; text-align:center; }}
.rp-navtit {{ text-align:center; line-height:1.25; }}
.rp-navtit b {{ display:block; font-size:1rem; font-weight:650; color:var(--rp-text); }}
.rp-navtit small {{ color:var(--rp-muted); font-size:.76rem; }}
.st-key-rprow_rfatalhos [data-testid="stHorizontalBlock"] {{ flex-wrap:nowrap !important; gap:8px !important; }}
.st-key-rprow_rfatalhos :is([data-testid="stColumn"],[data-testid="column"]) {{ min-width:0 !important; flex:1 1 0 !important; width:auto !important; }}
@media (max-width:640px) {{
  /* calendário: grade compacta (pontos coloridos) + lista completa logo abaixo */
  .rpcal-wrap {{ display:block !important; overflow:visible; padding:8px; margin:2px 0 10px; }}
  .rpcal {{ min-width:0 !important; gap:3px; }}
  .rpcal-wd {{ font-size:.62rem; letter-spacing:.02em; padding:0 0 3px; }}
  .rpcal-d {{ min-height:46px; padding:4px 3px; border-radius:8px; flex-flow:row wrap; align-content:flex-start; justify-content:center; gap:2px; }}
  .rpcal-n {{ flex-basis:100%; justify-content:center; margin:0; }}
  .rpcal-n b {{ font-size:.78rem; }}
  .rpcal-today .rpcal-n b {{ min-width:20px; height:20px; font-size:.74rem; }}
  .rpcal-c {{ display:none; }}
  .rpcal-wrap .rpcal-ev {{ font-size:0 !important; line-height:0; width:7px; height:7px; padding:0 !important; border:0 !important; border-radius:50%; background:var(--c) !important; flex:none; }}
  .rpcal-wrap .rpcal-more {{ font-size:0; padding:0; gap:2px; }}
  .rpcal-wrap .rpcal-more span {{ font-size:.58rem; margin:0; }}
  .rpcal-wrap .rpcal-more i {{ display:none; }}
  .rpcal-d.rpcal-out {{ min-height:0; }}
  .rpcal-li {{ padding:8px 10px; }}
  .rpcal-lie {{ display:flex; flex-direction:column; gap:4px; min-width:0; flex:1; }}
  .rpcal-li .rpcal-ev {{ white-space:normal; }}
  [class*="st-key-rprow_simopt"] [data-testid="stHorizontalBlock"] {{ flex-wrap:wrap !important; row-gap:4px !important; }}
  [class*="st-key-rprow_simopt"] :is([data-testid="stColumn"],[data-testid="column"]):first-child {{ flex:1 1 100% !important; }}
  [class*="st-key-rprow_simopt"] :is([data-testid="stColumn"],[data-testid="column"]):not(:first-child) {{ flex:1 1 0 !important; }}
  [class*="st-key-rprow_simopt"] [data-testid="stRadio"] > div {{ flex-direction:row !important; }}
  /* tabelas viram cartões: cada linha um bloco "rótulo · valor" */
  .rp-tab-cards {{ border:0 !important; background:transparent !important; max-height:none !important; overflow:visible !important; }}
  .rp-tab-cards table, .rp-tab-cards tbody {{ display:block; width:100%; }}
  .rp-tab-cards thead {{ display:none; }}
  .rp-tab-cards tr {{ display:grid; grid-template-columns:repeat(auto-fit, minmax(92px, 1fr)); gap:6px 12px; padding:10px 12px; margin:0 0 8px; background:var(--rp-surface);
    border:1px solid var(--rp-border); border-radius:12px; }}
  .rp-tab-cards tbody tr:nth-child(even) td, .rp-tab-cards tbody tr:hover td {{ background:transparent !important; }}
  [data-testid="stMarkdownContainer"] .rp-tabela.rp-tab-cards td, .rp-tabela.rp-tab-cards td {{ border:0 !important; }}
  .rp-tab-cards td {{ display:flex; flex-direction:column; gap:1px; padding:0 !important; border:0 !important; min-width:0; font-size:.86rem; overflow-wrap:anywhere; }}
  .rp-tab-cards td::before {{ content:attr(data-l); font-size:.66rem; font-weight:600; letter-spacing:.04em; text-transform:uppercase; color:var(--rp-muted); }}
  .rp-tab-cards td:first-child {{ grid-column:1 / -1; font-weight:600; font-size:.92rem; }}
  .rp-tab-cards td.rp-pct span {{ align-self:flex-start; }}
}}
</style>"""
    st.markdown(css, unsafe_allow_html=True)
    try:  # gráficos seguem o mesmo sistema
        import plotly.io as pio
        nome = f"rp12_{'dark' if T['dark'] else 'light'}_{T['acento']}"
        if nome not in pio.templates:
            pio.templates[nome] = go.layout.Template(layout=dict(
                font=dict(family="Geist, Inter, sans-serif", color=T["muted"], size=12),
                paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
                colorway=T["serie"],
                xaxis=dict(gridcolor=T["line2"], linecolor=T["line"], zerolinecolor=T["line"]),
                yaxis=dict(gridcolor=T["line2"], linecolor=T["line"], zerolinecolor=T["line"]),
                legend=dict(font=dict(color=T["muted"])), hoverlabel=dict(font=dict(family="Geist, Inter, sans-serif"))))
        pio.templates.default = nome
    except Exception:
        pass


TRACE_SVG = ("<svg viewBox='0 0 132 26' width='132' height='26' aria-hidden='true'><path d='M0 15h34l5-4 5 4h8l3 4 6-17 6 22 4-9h10l6-5 7 5h38' "
             "fill='none' stroke-width='1.6' stroke-linecap='round' stroke-linejoin='round'/></svg>")


def rp_secoes(opcoes, chave):
    """Seletor de seção da página: botões em pílula, separados, com a seção ativa destacada.
    Usa botões comuns (mais estáveis entre versões do Streamlit que o segmented_control).
    Só a seção escolhida é desenhada."""
    atual = st.session_state.get(chave)
    if atual not in opcoes:
        atual = opcoes[0]
        st.session_state[chave] = atual
    def _definir(valor):
        st.session_state[chave] = valor
    try:
        caixa = st.container(key=f"secbar_{chave}")
    except TypeError:
        caixa = st.container()
    with caixa:
        for i, op in enumerate(opcoes):
            st.button(op, key=f"{chave}__op{i}", type="primary" if op == atual else "secondary", on_click=_definir, args=(op,))
    return atual


def rp_tabela(df, max_altura=440):
    """Tabela no padrão do app (o st.dataframe é desenhado em canvas e não segue o tema)."""
    rp_tabela_cor(df, coluna=None, max_altura=max_altura)


def rp_tabela_cor(df, coluna="% Acertos", max_altura=440):
    """Tabela do app com a coluna de % pintada pela faixa de desempenho."""
    """No celular cada linha vira um cartão (rótulo: valor), sem rolagem lateral nem colunas cortadas."""
    if df is None or len(df.columns) == 0:
        return
    cols = [str(c) for c in df.columns]
    cab = "".join(f"<th>{html.escape(c)}</th>" for c in cols)
    linhas = []
    for _, row in df.iterrows():
        tds = []
        for c, c_str in zip(df.columns, cols):
            try:
                v = "" if pd.isna(row[c]) else str(row[c])
            except (TypeError, ValueError):
                v = str(row[c])
            rot = html.escape(c_str, quote=True)
            if coluna is not None and c == coluna and v:
                tds.append(f"<td class='rp-pct' data-l='{rot}'><span style='--c:{cor_percentual_acerto(v)}'>{html.escape(v)}</span></td>")
            else:
                tds.append(f"<td data-l='{rot}'>{html.escape(v) if v else '<span class=rp-vz>—</span>'}</td>")
        linhas.append("<tr>" + "".join(tds) + "</tr>")
    classe = "rp-tabela rp-tab-cards" if len(cols) >= 3 else "rp-tabela"
    st.markdown(f"<div class='{classe}' style='max-height:{int(max_altura)}px'><table><thead><tr>{cab}</tr></thead><tbody>{''.join(linhas)}</tbody></table></div>", unsafe_allow_html=True)


def rp_plot(fig, **kw):
    """Desenha qualquer gráfico Plotly no padrão visual do app (fonte, cores, grade, tooltip)."""
    T = tokens()
    try:
        fig.update_layout(font=dict(family="Geist, Inter, sans-serif", color=T["muted"], size=12),
                          paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
                          hoverlabel=dict(bgcolor=T["surface"], bordercolor=T["line"], font=dict(color=T["text"], family="Geist, Inter, sans-serif", size=13)),
                          legend=dict(orientation="h", yanchor="bottom", y=1.0, xanchor="left", x=0, font=dict(color=T["muted"]), title_text="", bgcolor="rgba(0,0,0,0)"),
                          colorway=T["serie"])
        fig.update_xaxes(gridcolor=T["line2"], linecolor=T["line"], zeroline=False, tickfont=dict(color=T["muted"]), title_font=dict(color=T["muted"]))
        fig.update_yaxes(gridcolor=T["line2"], linecolor=T["line"], zeroline=False, tickfont=dict(color=T["muted"]), title_font=dict(color=T["muted"]))
    except Exception:
        pass
    kw.pop("theme", None)
    kw.setdefault("use_container_width", True)
    kw["config"] = {"displayModeBar": False, "displaylogo": False, "responsive": True}
    return st.plotly_chart(fig, theme=None, **kw)


ICONE_FOGO = ("<svg viewBox='0 0 24 24' width='16' height='16' aria-hidden='true'><path fill='currentColor' d='M13.5 2.5s.9 2.9-1.2 5.6C10.6 10.3 9 11.6 9 14.2 9 16.9 11 19 13.4 19c2.6 0 4.6-2 4.6-4.9 0-3.3-2.2-5.4-2.2-5.4s.2 2-1.2 3c.3-3.6-1.1-7.2-1.1-9.2zM7.2 9.6C5.3 11.4 4 13.6 4 16.2 4 19.9 7.3 22 11.6 22 7.9 20.7 6.6 17.9 7.2 9.6z'/></svg>")
ICONE_CAL = ("<svg viewBox='0 0 24 24' width='15' height='15' aria-hidden='true'><path fill='none' stroke='currentColor' stroke-width='2' stroke-linecap='round' "
             "d='M7 3v3M17 3v3M4 9h16M5 5h14a1 1 0 0 1 1 1v13a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1V6a1 1 0 0 1 1-1z'/></svg>")


def render_shell(menu, nome, modo, rev_hoje=None, streak=0, on_nav=None):
    """Cabeçalho único de cada tela: título, uma frase útil e o contexto do dia."""
    nomes = {
        "🏠 Dashboard": ("Visão geral", "Seu desempenho e o que fazer a seguir."),
        "🗓️ Cronograma IA": ("Plano de estudo", "As aulas da semana, por prioridade."),
        "🧠 Revisão Final": ("Revisão final", "A reta final organizada por semana e por área."),
        "⚡ Revisão HIIT": ("Revisão HIIT", "Blocos intensivos com revisões em calendário próprio."),
        "🎯 Questões": ("Questões", "Registre sessões e descubra onde você erra."),
        "📚 Registro de Aulas": ("Aulas", "O que você já assistiu, dia a dia."),
        "📝 Anotações Rápidas": ("Caderno", "Resumos por área, com imagens e revisão ativa."),
        "📅 Agenda de Revisões": ("Agenda", "Revisões de hoje, próximas e concluídas."),
        "✨ AI Tutor & Flashcards": ("Tutor e cartões", "Tire dúvidas e revise com repetição espaçada."),
        "📁 Materiais e Simulados": ("Biblioteca", "Seus PDFs de estudo, guardados na nuvem."),
        "🩻 Simulados": ("Simulados", "Gere provas com IA e imagens, e resolva tocando nas alternativas."),
        "📘 Extensivo Anual": ("Extensivo anual", "Questões do curso, revisões pela sua % de acerto e o calendário do ano."),
        "☰ Menu": ("Menu", "Todas as áreas do Residência PRO num só lugar."),
        "📍 GPS da Aprovação": ("GPS da aprovação", "Quão pronto você está e por onde seguir hoje."),
        "⏱️ Modo Foco": ("Modo foco", "Blocos de estudo sem interrupção."),
        "⚙️ Configurações": ("Configurações", "Perfil, aparência e integração com o Telegram."),
        "📱 Instalar App": ("Instalar app", "Tenha o Residência PRO na tela inicial."),
        "👑 Admin": ("Administração", "Contas, senhas e backup."),
    }
    titulo, subtitulo = nomes.get(menu, ("Residência PRO", ""))
    agora = get_agora()
    dias = ["segunda", "terça", "quarta", "quinta", "sexta", "sábado", "domingo"]
    meses = ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto", "setembro", "outubro", "novembro", "dezembro"]
    meta = f"{dias[agora.weekday()].capitalize()}, {agora.day} de {meses[agora.month - 1]}"
    if rev_hoje:
        meta += f"<br><strong>{rev_hoje} {'revisão' if rev_hoje == 1 else 'revisões'} para hoje</strong>"
    if menu == "🏠 Dashboard":
        saud = "Bom dia" if agora.hour < 12 else "Boa tarde" if agora.hour < 18 else "Boa noite"
        titulo = f"{saud}, {html.escape(str(nome or '').split(' ')[0].title())}"
    grupos = {"🏠 Dashboard": "Hoje", "🗓️ Cronograma IA": "Hoje", "📅 Agenda de Revisões": "Hoje", "🎯 Questões": "Praticar",
              "📘 Extensivo Anual": "Praticar", "⚡ Revisão HIIT": "Praticar", "🧠 Revisão Final": "Praticar", "🩻 Simulados": "Praticar",
              "✨ AI Tutor & Flashcards": "Praticar", "📚 Registro de Aulas": "Conteúdo", "📝 Anotações Rápidas": "Conteúdo",
              "📁 Materiais e Simulados": "Conteúdo", "📍 GPS da Aprovação": "Desempenho", "⏱️ Modo Foco": "Desempenho"}
    trilha = f"Residência PRO<i>/</i>{grupos.get(menu, 'Conta')}"
    chips = (f"<span class='rp12-chip rp12-fire' title='Dias seguidos com questões ou foco'>{ICONE_FOGO}<b>{int(streak or 0)}</b>"
             f"{'dia' if int(streak or 0) == 1 else 'dias'} de ofensiva</span>")
    if rev_hoje:
        chips += f"<span class='rp12-chip rp12-rev'>{ICONE_CAL}<b>{rev_hoje}</b>{'revisão' if rev_hoje == 1 else 'revisões'} hoje</span>"
    chips += f"<span class='rp12-chip rp12-data'>{dias[agora.weekday()].capitalize()}, {agora.day} de {meses[agora.month - 1]}</span>"
    st.markdown(f"<div class='rp12-head'><div class='rp12-hl'><div class='rp12-crumb'>{trilha}</div><div class='rp12-title'>{titulo}</div>"
                f"<div class='rp12-sub'>{subtitulo}</div></div><div class='rp12-chips'>{chips}</div></div>", unsafe_allow_html=True)


def preservar_posicao_caderno(chave="rp_caderno_scroll"):
    """Mantém o ponto exato do Caderno durante reruns causados por colar/remover imagens.

    Além do scroll global, guarda a posição do marcador do editor. Assim, quando o
    Streamlit reconstrói a página, o marcador volta para a mesma posição da tela,
    mesmo que a altura do conteúdo tenha mudado por causa de uma nova imagem.
    """
    js = f"""
    <script>
    (() => {{
      try {{
        const p = window.parent;
        const key = {json.dumps(chave)};
        const anchorSelector = '[data-rp-scroll-anchor="' + key + '"]';

        // Antes: a cada evento de rolagem o código media o estilo de TODOS os elementos da página
        // (milhares), o que travava a rolagem no Caderno. Agora a lista de áreas roláveis é guardada
        // e só é refeita de vez em quando, e a gravação da posição acontece no máximo 1x por quadro.
        let cacheRolaveis = null, cacheEm = 0;
        const getScrollable = () => {{
          const agora = Date.now();
          if (cacheRolaveis && agora - cacheEm < 4000) return cacheRolaveis;
          const raiz = p.document.querySelector('section.main, [data-testid="stMain"], [data-testid="stAppViewContainer"]') || p.document.body;
          cacheRolaveis = Array.from(raiz.querySelectorAll('div')).filter(el => {{
            try {{
              if (el.scrollHeight <= el.clientHeight + 20) return false;
              const st = p.getComputedStyle(el);
              return st.overflowY === 'auto' || st.overflowY === 'scroll';
            }} catch (_) {{ return false; }}
          }}).slice(0, 12);
          cacheEm = agora;
          return cacheRolaveis;
        }};

        const captureAgora = () => {{
          const anchor = p.document.querySelector(anchorSelector);
          const payload = {{
            windowY: Number(p.scrollY || 0),
            anchorTop: anchor ? Number(anchor.getBoundingClientRect().top) : null,
            containers: []
          }};
          getScrollable().forEach((el, i) => {{
            payload.containers.push({{i:i, top:Number(el.scrollTop || 0)}});
          }});
          try {{ p.sessionStorage.setItem(key, JSON.stringify(payload)); }} catch (_) {{}}
        }};
        let agendado = false;
        const capture = () => {{
          if (agendado) return;
          agendado = true;
          p.requestAnimationFrame(() => {{ agendado = false; captureAgora(); }});
        }};

        if (!p.__rpNoteScrollKeeperV5) {{
          p.__rpNoteScrollKeeperV5 = true;
          p.addEventListener('scroll', capture, {{passive:true}});
          p.document.addEventListener('scroll', capture, {{passive:true, capture:true}});
          p.addEventListener('beforeunload', captureAgora);
          p.document.addEventListener('mousedown', captureAgora, {{passive:true, capture:true}});
          p.document.addEventListener('touchstart', captureAgora, {{passive:true, capture:true}});
          p.document.addEventListener('focusin', (ev) => {{
            const el = ev.target;
            if (el && (el.tagName === 'IFRAME' || el.closest?.('iframe'))) captureAgora();
          }}, true);
        }}

        const restore = () => {{
          let saved = null;
          try {{ saved = JSON.parse(p.sessionStorage.getItem(key) || 'null'); }} catch (_) {{}}
          if (!saved) return;

          const anchor = p.document.querySelector(anchorSelector);
          if (anchor && Number.isFinite(saved.anchorTop)) {{
            const nowTop = Number(anchor.getBoundingClientRect().top);
            const delta = nowTop - Number(saved.anchorTop);
            if (Math.abs(delta) > 1) p.scrollBy(0, delta);
          }} else if (Number.isFinite(saved.windowY)) {{
            p.scrollTo(0, Number(saved.windowY));
          }}

          const containers = getScrollable();
          (saved.containers || []).forEach((item, i) => {{
            const el = containers[i];
            if (el && Number.isFinite(item.top)) el.scrollTop = item.top;
          }});
        }};

        // Restaura depois que os elementos e as imagens terminarem de ocupar espaço.
        [0, 60, 200, 500, 1100].forEach(ms => p.setTimeout(restore, ms));
      }} catch (_) {{}}
    }})();
    </script>
    """
    components.html(js, height=0)


def marcador_scroll_caderno(chave):
    """Ponto estável usado pelo restaurador de scroll do editor."""
    safe = html.escape(str(chave), quote=True)
    st.markdown(f"<div data-rp-scroll-anchor=\"{safe}\" style=\"height:1px;width:1px;margin:0;padding:0;opacity:0;pointer-events:none;\"></div>", unsafe_allow_html=True)


def remover_imagem_firestore(colecao, state_key, doc_id, imagens=None, indice=None, imagem_alvo=None):
    """Remove imagem do armazenamento separado ou, para registros antigos, do documento legado."""
    try:
        anexos_col = _colecao_anexos_para(colecao)
        docs = db.collection(anexos_col).where(filter=FieldFilter("anotacao_id", "==", str(doc_id))).get()
        candidatos = []
        for d in docs:
            item = d.to_dict() or {}
            if str(item.get("usuario_id")) == str(st.session_state.user_id):
                candidatos.append((d, item))
        candidatos.sort(key=lambda x: safe_int(x[1].get("ordem", 0)))

        alvo = imagem_alvo if isinstance(imagem_alvo, str) and imagem_alvo else None
        escolhido = None
        if alvo:
            for d, item in candidatos:
                if item.get("imagem_b64") == alvo:
                    escolhido = (d, item)
                    break
        elif indice is not None and 0 <= int(indice) < len(candidatos):
            escolhido = candidatos[int(indice)]

        if escolhido:
            doc_ref, _ = escolhido
            doc_ref.delete()
            restantes_qtd = max(0, len(candidatos) - 1)
            try:
                db.collection(colecao).document(str(doc_id)).update({"imagens_qtd": restantes_qtd})
            except Exception:
                pass
            for item in st.session_state.dados.get(state_key, []):
                if str(item.get("id")) == str(doc_id):
                    # Não mantém os base64 restantes na sessão; eles serão buscados
                    # novamente apenas se o usuário abrir o visualizador.
                    item["imagens_b64"] = []
                    item["imagens_qtd"] = restantes_qtd
                    item["_imagens_carregadas"] = False
                    item.pop("imagem_b64", None)
                    break
            return True

        # Compatibilidade com anotações antigas que guardam imagens dentro do doc.
        ref = db.collection(colecao).document(str(doc_id))
        snap = ref.get()
        if not snap.exists:
            return False
        doc = snap.to_dict() or {}
        atual = _lista_imagens_nota(doc.get("imagens_b64"))
        legado = doc.get("imagem_b64")
        if isinstance(legado, str) and legado and legado not in atual:
            atual.insert(0, legado)
        alvo = alvo or (atual[int(indice)] if indice is not None and 0 <= int(indice) < len(atual) else None)
        if not alvo or alvo not in atual:
            return False
        atual.remove(alvo)
        updates = {"imagens_b64": atual, "imagem_b64": firestore.DELETE_FIELD}
        ref.update(updates)
        for item in st.session_state.dados.get(state_key, []):
            if str(item.get("id")) == str(doc_id):
                item["imagens_b64"] = list(atual)
                item.pop("imagem_b64", None)
                break
        return True
    except Exception as exc:
        mostrar_erro("Não foi possível remover a imagem", exc)
        return False


def paste_e_novo(res, chave):
    """True apenas para uma imagem colada ainda não processada.
    O componente de colagem devolve a MESMA imagem em todo rerun; sem isso a imagem
    voltava a ser anexada depois de salvar a nota ou limpar a fila."""
    img = getattr(res, "image_data", None)
    if img is None:
        return False
    try:
        h = hashlib.md5(img.tobytes()).hexdigest()
    except Exception:
        return True
    k = f"_paste_ultimo_{chave}"
    if st.session_state.get(k) == h:
        return False
    st.session_state[k] = h
    return True


def safe_float(valor, padrao=0.0):
    try:
        return float(str(valor).replace("%", "").replace(",", ".").strip())
    except Exception:
        return padrao


def remover_imagem_temp(lista_key, indice):
    """Remove uma imagem temporária pelo índice e força uma nova renderização."""
    imagens = list(st.session_state.get(lista_key, []))
    if 0 <= indice < len(imagens):
        imagens.pop(indice)
        st.session_state[lista_key] = imagens
        return True
    return False

# ==========================================
# CHAVES DE ACESSO E CONEXÃO FIREBASE
# ==========================================
try:
    CHAVE_GROQ_FIXA = st.secrets.get("GROQ_KEY", st.secrets.get("GROQ_API_KEY", "")) 
except Exception:
    CHAVE_GROQ_FIXA = ""

@st.cache_resource
def init_firebase():
    if not firebase_admin._apps:
        try:
            firebase_secrets = st.secrets["textkey"] 
            schema = dict(firebase_secrets)
            if "private_key" in schema:
                pk = schema["private_key"].strip().replace('"', '').replace("'", "")
                schema["private_key"] = pk.replace("\\n", "\n")
            cred = credentials.Certificate(schema)
            firebase_admin.initialize_app(cred)
        except Exception as e:
            print(f"[firebase] {type(e).__name__}: {e}")
            st.error("Erro ao conectar ao banco de dados. Verifique se 'textkey' está configurado nos Secrets do Streamlit (o detalhe técnico está no log do app).")
            st.stop()
    return firestore.client()

db = init_firebase()

for d in ["materiais_estudo", "imagens_flashcards"]:
    if not os.path.exists(d): os.makedirs(d)

# ==========================================
# FUNÇÕES DE BANCO OTIMIZADAS (ZERO LATÊNCIA)
# ==========================================
def db_add(col_name, state_key, data):
    doc_ref = db.collection(col_name).document()
    doc_ref.set(data)
    data["id"] = doc_ref.id
    if state_key in st.session_state.dados:
        st.session_state.dados[state_key].append(data)
    return doc_ref

def db_update(col_name, state_key, doc_id, updates):
    # Cópia enviada para o Firebase Cloud
    db.collection(col_name).document(doc_id).update(updates)
    
    # Sincroniza a memória local blindada contra objetos Sentinel do Google
    if state_key in st.session_state.dados:
        for item in st.session_state.dados[state_key]:
            if str(item.get("id")) == str(doc_id):
                for k, v in updates.items():
                    if 'Sentinel' in str(type(v)):
                        item.pop(k, None)
                    else:
                        item[k] = v
                break

def db_delete(col_name, state_key, doc_id):
    db.collection(col_name).document(doc_id).delete()
    # Remove também os anexos armazenados separadamente pelas anotações.
    if col_name in ("anotacoes", "anotacoes_hiit"):
        try:
            anexos_col = "anotacoes_imagens_hiit" if col_name == "anotacoes_hiit" else "anotacoes_imagens"
            docs = db.collection(anexos_col).where(filter=FieldFilter("anotacao_id", "==", str(doc_id))).get()
            batch = db.batch()
            encontrou = False
            for d in docs:
                item = d.to_dict() or {}
                if str(item.get("usuario_id")) == str(st.session_state.user_id):
                    batch.delete(d.reference)
                    encontrou = True
            if encontrou:
                batch.commit()
        except Exception:
            pass
    if state_key in st.session_state.dados:
        st.session_state.dados[state_key] = [i for i in st.session_state.dados[state_key] if str(i.get("id")) != str(doc_id)]

def limpar_revisoes_orfas(col_rev, state_rev, state_q, subtema):
    """Ao excluir uma sessão de questões, remove as revisões PENDENTES do mesmo tema
    quando não resta nenhuma outra sessão desse tema. Histórico concluído é preservado."""
    tema = str(subtema or "").strip()
    if not tema:
        return 0
    if any(str(q.get("subtema", "")).strip() == tema for q in st.session_state.dados.get(state_q, [])):
        return 0
    alvo = [r for r in st.session_state.dados.get(state_rev, [])
            if str(r.get("tema", "")).strip() == tema and str(r.get("status", "")).lower() in ("pendente", "pendentes") and r.get("id")]
    if not alvo:
        return 0
    batch = db.batch()
    for r in alvo:
        batch.delete(db.collection(col_rev).document(str(r["id"])))
    batch.commit()
    ids = {str(r["id"]) for r in alvo}
    st.session_state.dados[state_rev] = [r for r in st.session_state.dados.get(state_rev, []) if str(r.get("id")) not in ids]
    return len(alvo)


# Materiais: o disco do Streamlit Cloud é apagado a cada reinício/deploy.
# O PDF passa a ser guardado também no Firestore, em partes (< 1 MiB por documento).
MAT_CHUNK = 700_000

def salvar_material_nuvem(mat_id, dados_bytes):
    b64 = base64.b64encode(dados_bytes).decode("utf-8")
    partes = [b64[i:i + MAT_CHUNK] for i in range(0, len(b64), MAT_CHUNK)]
    batch, n = db.batch(), 0
    for i, parte in enumerate(partes):
        batch.set(db.collection("materiais_arquivos").document(f"{mat_id}_{i:04d}"), {
            "material_id": str(mat_id), "usuario_id": str(st.session_state.user_id), "ordem": i, "dados": parte})
        n += 1
        if n >= 10:  # mantém cada commit bem abaixo do limite de 10 MiB
            batch.commit(); batch, n = db.batch(), 0
    if n:
        batch.commit()
    return len(partes)


def carregar_material_bytes(mat):
    """A cópia na nuvem é a fonte principal; o disco do servidor é só reserva para arquivos antigos."""
    n = safe_int(mat.get("partes"))
    caminho = str(mat.get("path", "") or "")
    if not n or not mat.get("id"):
        if caminho and os.path.exists(caminho):
            with open(caminho, "rb") as f:
                return f.read()
        return None
    refs = [db.collection("materiais_arquivos").document(f"{mat['id']}_{i:04d}") for i in range(n)]
    pedacos = {}
    for snap in db.get_all(refs):
        if snap.exists:
            d = snap.to_dict() or {}
            pedacos[safe_int(d.get("ordem"))] = d.get("dados", "")
    if len(pedacos) != n:
        return None
    return base64.b64decode("".join(pedacos[i] for i in range(n)))


def excluir_material_nuvem(mat):
    n = safe_int(mat.get("partes"))
    if not n or not mat.get("id"):
        return
    batch = db.batch()
    for i in range(n):
        batch.delete(db.collection("materiais_arquivos").document(f"{mat['id']}_{i:04d}"))
    batch.commit()


DEGRAUS_REVISAO = [1, 3, 7, 15, 30, 60]  # dias


def nome_faixa(pct):
    pct = safe_float(pct)
    if pct > 80: return "Domínio"
    if pct >= 70: return "Consolidação"
    if pct >= 60: return "Atenção"
    return "Recuperação"


def proximo_degrau(pct, degrau_atual=None):
    """Escada de revisão. Primeira vez: a % define onde o tema entra.
    Depois: >=80% sobe um degrau, 70–79% repete, 60–69% desce um, <60% volta ao início."""
    pct = safe_float(pct)
    if degrau_atual is None or str(degrau_atual).strip() == "":
        return 0 if pct < 60 else 1 if pct < 70 else 2 if pct < 80 else 3
    d = max(0, min(safe_int(degrau_atual), len(DEGRAUS_REVISAO) - 1))
    if pct >= 80: return min(d + 1, len(DEGRAUS_REVISAO) - 1)
    if pct >= 70: return d
    if pct >= 60: return max(d - 1, 0)
    return 0


def faixa_revisao(pct, degrau_atual=None):
    """Retorna (dias, ciclo, degrau) da próxima revisão."""
    deg = proximo_degrau(pct, degrau_atual)
    dias = DEGRAUS_REVISAO[deg]
    return dias, f"R{dias} · {nome_faixa(pct)} ({safe_float(pct):.0f}%)", deg


def _ajustar_data_revisao(base, dias, ocupacao=None):
    """Aplica as preferências do usuário: reta final (teto de 30 dias e nunca depois da prova)
    e limite diário (o excedente passa para o próximo dia livre)."""
    prefs = st.session_state.get("user_settings") or {}
    prova = parse_data(prefs.get("data_prova")) if prefs.get("data_prova") else None
    if prova and 0 <= (prova - base).days <= 60:
        dias = min(dias, 30)
    data_rev = base + timedelta(days=dias)
    if prova and base < prova <= data_rev:
        data_rev = max(base + timedelta(days=1), prova - timedelta(days=1))
    limite = safe_int(prefs.get("limite_revisoes_dia"))
    if limite > 0 and ocupacao is not None:
        for _ in range(21):
            if ocupacao.get(data_rev, 0) < limite: break
            data_rev += timedelta(days=1)
    return data_rev


def agendar_revisao_por_acerto(area, tema, pct, data_base, degrau_atual="auto", extra=None, manter_degrau=False,
                               colecao="revisoes", state_key="revisoes"):
    """Cria a PRÓXIMA revisão do tema pela escada de % de acertos e substitui a pendente anterior
    do mesmo tema. degrau_atual="auto" usa o degrau da revisão pendente do tema (se houver)."""
    tema = str(tema or "").strip()
    if not tema:
        return None
    chave_tema = limpar_texto(tema).casefold()
    pendentes_tema = [r for r in st.session_state.dados.get(state_key, [])
                      if str(r.get('status', '')).lower() in ('pendente', 'pendentes') and limpar_texto(r.get('tema')).casefold() == chave_tema and r.get('id')]
    if degrau_atual == "auto":
        degraus = [r.get("degrau") for r in pendentes_tema if r.get("degrau") is not None]
        degrau_atual = degraus[-1] if degraus else None
    dias, ciclo, deg = faixa_revisao(pct, degrau_atual)
    if manter_degrau and degrau_atual is not None:  # revisão concluída sem questões: repete o intervalo
        deg = max(0, min(safe_int(degrau_atual), len(DEGRAUS_REVISAO) - 1)); dias = DEGRAUS_REVISAO[deg]
        ciclo = f"R{dias} · {nome_faixa(pct)} ({safe_float(pct):.0f}%)"
    ids_del = {str(r['id']) for r in pendentes_tema}
    ocupacao = {}
    for r in st.session_state.dados.get(state_key, []):
        if str(r.get('status', '')).lower() in ('pendente', 'pendentes') and str(r.get('id')) not in ids_del:
            d_r = parse_data(r.get('data_agendada')); ocupacao[d_r] = ocupacao.get(d_r, 0) + 1
    base = parse_data(str(data_base))
    nova_data = _ajustar_data_revisao(base, dias, ocupacao)
    batch = db.batch()
    for rid in ids_del:
        batch.delete(db.collection(colecao).document(rid))
    ref = db.collection(colecao).document()
    nova = {"usuario_id": str(st.session_state.user_id), "area": area, "tema": tema, "ciclo": ciclo,
            "data_agendada": str(nova_data), "status": "Pendente", "percentual": round(safe_float(pct), 1),
            "cor_percentual": cor_percentual_acerto(pct), "origem": "acertos", "degrau": deg, "intervalo": dias}
    if extra: nova.update(extra)
    batch.set(ref, nova); batch.commit()
    nova["id"] = ref.id
    st.session_state.dados[state_key] = [r for r in st.session_state.dados.get(state_key, []) if str(r.get("id")) not in ids_del] + [nova]
    return nova


LIMITE_PADRAO_DIA = 8

def plano_redistribuicao(pendentes, hoje_ref, limite):
    """Espalha revisões acumuladas sem perder nenhuma.
    - Atrasadas (antes de hoje) e o excesso de qualquer dia acima do limite são realocadas.
    - Cada dia fica com no máximo `limite` revisões; as de menor % de acerto ficam primeiro.
    - Nada é antecipado: o excesso de um dia futuro só vai para o mesmo dia ou depois.
    Retorna {id: date} apenas para as revisões que mudam de data."""
    limite = max(1, safe_int(limite) or LIMITE_PADRAO_DIA)
    def _pct(r):
        try: return float(str(r.get("percentual", "")).replace("%", "").replace(",", "."))
        except Exception: return 101.0  # sem % registrada: depois das que têm % baixa
    por_dia = {}
    for r in pendentes:
        if not r.get("id"): continue
        por_dia.setdefault(parse_data(r.get("data_agendada")), []).append(r)
    ocupacao, mover = {}, []
    for dia, itens in por_dia.items():
        itens = sorted(itens, key=lambda r: (_pct(r), str(r.get("tema", ""))))
        if dia <= hoje_ref:
            # atrasadas e as de hoje disputam juntas os lugares a partir de hoje (menor % primeiro)
            mover += [(hoje_ref, dia, r) for r in itens]
        else:
            ocupacao[dia] = min(len(itens), limite)
            mover += [(dia, dia, r) for r in itens[limite:]]
    mover.sort(key=lambda x: (x[0], _pct(x[2]), x[1]))
    novo = {}
    for inicio, dia_orig, r in mover:
        d = inicio
        for _ in range(3660):
            if ocupacao.get(d, 0) < limite: break
            d += timedelta(days=1)
        ocupacao[d] = ocupacao.get(d, 0) + 1
        if d != dia_orig:
            novo[str(r["id"])] = d
    return novo


def painel_redistribuir(colecao, chave_estado, pendentes, hoje_ref, chave_ui):
    """Mostra o aviso de acúmulo e o botão que espalha as revisões pelos próximos dias."""
    prefs = st.session_state.get("user_settings") or {}
    limite_pref = safe_int(prefs.get("limite_revisoes_dia")) or LIMITE_PADRAO_DIA
    contagem = {}
    for r in pendentes:
        d = parse_data(r.get("data_agendada")); contagem[d] = contagem.get(d, 0) + 1
    atrasadas_n = sum(n for d, n in contagem.items() if d < hoje_ref)
    dia_cheio = max((n for d, n in contagem.items() if d >= hoje_ref), default=0)
    if not atrasadas_n and dia_cheio <= limite_pref:
        return
    with st.container(border=True):
        partes = []
        if atrasadas_n: partes.append(f"{atrasadas_n} atrasada(s)")
        if dia_cheio > limite_pref: partes.append(f"um dia com {dia_cheio} revisões")
        st.markdown(f"**Agenda acumulada:** {' e '.join(partes)}.")
        c1, c2 = st.columns([2, 1])
        limite_ui = c1.number_input("Máximo de revisões por dia", min_value=1, max_value=100, value=limite_pref, key=f"{chave_ui}_lim")
        plano = plano_redistribuicao(pendentes, hoje_ref, limite_ui)
        if plano:
            datas = sorted(plano.values())
            c1.caption(f"{len(plano)} revisão(ões) serão espalhadas entre {datas[0].strftime('%d/%m')} e {datas[-1].strftime('%d/%m')}. "
                       "As de menor % de acerto ficam primeiro. Nenhuma é apagada.")
            if c2.button("Distribuir pelos próximos dias", type="primary", key=f"{chave_ui}_btn", use_container_width=True):
                ops = [lambda b, rid=rid, d=d: b.update(db.collection(colecao).document(rid), {"data_agendada": str(d)}) for rid, d in plano.items()]
                _commit_em_lotes(ops)
                for r in st.session_state.dados.get(chave_estado, []):
                    if str(r.get("id")) in plano: r["data_agendada"] = str(plano[str(r["id"])])
                st.toast(f"{len(plano)} revisões redistribuídas.", icon="✅")
                st.rerun()


def confirmar_acao(chave, rotulo, aviso, alvo=None, ajuda=None):
    """Ações que apagam dados pedem um segundo clique. Devolve True só depois de confirmar."""
    alvo = alvo or st
    k = f"_conf_{chave}"
    if not st.session_state.get(k):
        if alvo.button(rotulo, key=f"{chave}_pedir", use_container_width=True, help=ajuda):
            st.session_state[k] = True
            st.rerun()
        return False
    alvo.warning(aviso)
    if alvo.button("Sim, confirmar", key=f"{chave}_ok", type="primary", use_container_width=True):
        st.session_state.pop(k, None)
        return True
    if alvo.button("Cancelar", key=f"{chave}_cancelar", use_container_width=True):
        st.session_state.pop(k, None)
        st.rerun()
    return False


def _commit_em_lotes(ops):
    """Executa operações de escrita em lotes de até 400 (limite do Firestore é 500)."""
    for i in range(0, len(ops), 400):
        b = db.batch()
        for op in ops[i:i + 400]: op(b)
        b.commit()


def invalidar_cache(colecoes=None):
    try:
        get_user_docs.clear()
    except Exception:
        pass
    if colecoes and 'dados' in st.session_state:
        if isinstance(colecoes, str): colecoes = [colecoes]
        for colecao in colecoes:
            col_db = colecao
            if colecao == "questoes": col_db = "questoes_sessoes"
            elif colecao == "focus": col_db = "focus_sessoes"
            st.session_state.dados[colecao] = get_user_docs(col_db, st.session_state.user_id)
            st.session_state.setdefault("colecoes_carregadas", set()).add(colecao)
    else:
        st.session_state.pop('dados', None)
        st.session_state.user_data_loaded = False

# ==========================================
# VISUALIZADOR DE IMAGENS — ISOLADO DO LAYOUT
# ==========================================
def render_imagem_zoom_seguro(img_b64, chave="rpzoom", altura=360):
    """Visualizador isolado com zoom + tela cheia.

    A imagem exibida usa exatamente o base64 armazenado, sem recompressão.
    A tela cheia é solicitada somente ao componente da imagem, sem alterar
    o DOM/CSS principal do Streamlit.
    """
    if not img_b64:
        return
    try:
        raw = str(img_b64)
        if raw.startswith("http://") or raw.startswith("https://"):
            src = raw
        else:
            if raw.startswith("data:") and "," in raw:
                raw = raw.split(",", 1)[1]
            mime = "image/png" if raw.startswith("iVBOR") else "image/webp" if raw.startswith("UklGR") else "image/gif" if raw.startswith("R0lG") else "image/jpeg"
            src = f"data:{mime};base64," + raw
        src_js = json.dumps(src)
        html_zoom = f"""
        <div id="rpz_{chave}" style="width:100%;height:{int(altura)}px;position:relative;overflow:hidden;border:1px solid {tokens()["line"]};border-radius:10px;background:{tokens()["surface2"]};box-sizing:border-box;font-family:'IBM Plex Sans',Arial,sans-serif;">
          <div id="rpv_{chave}" style="position:absolute;inset:0;display:flex;align-items:center;justify-content:center;overflow:hidden;touch-action:none;cursor:zoom-in;background:{tokens()["surface2"]};">
            <img id="rpi_{chave}" src={src_js} draggable="false" onerror="this.style.display='none';this.parentNode.insertAdjacentHTML('beforeend','<div style=&quot;color:#888;font:13px sans-serif;padding:20px;text-align:center&quot;>Não foi possível carregar a imagem agora. Verifique a conexão.</div>')" style="max-width:94%;max-height:88%;width:auto;height:auto;object-fit:contain;image-rendering:auto;transform:translate(0px,0px) scale(1);transform-origin:center center;user-select:none;-webkit-user-drag:none;" />
          </div>
          <div style="position:absolute;right:8px;top:8px;z-index:5;display:flex;gap:4px;">
            <button id="rzm_{chave}" title="Diminuir zoom" style="border:1px solid #cbd5e1;background:rgba(255,255,255,.97);border-radius:6px;width:30px;height:30px;font-size:18px;cursor:pointer;">−</button>
            <button id="rzr_{chave}" title="Voltar a 100%" style="border:1px solid #cbd5e1;background:rgba(255,255,255,.97);border-radius:6px;height:30px;padding:0 8px;font-size:11px;cursor:pointer;">100%</button>
            <button id="rzp_{chave}" title="Aumentar zoom" style="border:1px solid #cbd5e1;background:rgba(255,255,255,.97);border-radius:6px;width:30px;height:30px;font-size:18px;cursor:pointer;">+</button>
            <button id="rzf_{chave}" title="Tela cheia" style="border:1px solid #cbd5e1;background:rgba(255,255,255,.97);border-radius:6px;width:34px;height:30px;font-size:16px;cursor:pointer;">⛶</button>
          </div>
          <div id="rzhelp_{chave}" style="position:absolute;left:8px;bottom:7px;background:rgba(17,24,39,.68);color:#fff;border-radius:6px;padding:4px 7px;font-size:10px;pointer-events:none;">Roda/pinça: zoom · arraste: mover · ⛶: tela cheia</div>
        </div>
        <script>
        (() => {{
          const root=document.getElementById('rpz_{chave}');
          const img=document.getElementById('rpi_{chave}');
          const view=document.getElementById('rpv_{chave}');
          const plus=document.getElementById('rzp_{chave}');
          const minus=document.getElementById('rzm_{chave}');
          const reset=document.getElementById('rzr_{chave}');
          const full=document.getElementById('rzf_{chave}');
          const help=document.getElementById('rzhelp_{chave}');
          if(!root||!img||!view) return;
          ['rzm_{chave}','rzr_{chave}','rzp_{chave}','rzf_{chave}'].forEach(id=>{{const b=document.getElementById(id);if(b){{b.style.minWidth='36px';b.style.height='34px';b.style.color='#111';}}}});

          let scale=1,x=0,y=0,drag=false,sx=0,sy=0,ox=0,oy=0,lastDist=0;
          const clamp=(v,a,b)=>Math.max(a,Math.min(b,v));
          const paint=()=>{{
            img.style.transform=`translate(${{x}}px,${{y}}px) scale(${{scale}})`;
            img.style.cursor=scale>1?'grab':'zoom-in';
          }};
          const setScale=(v)=>{{
            scale=clamp(v,1,5);
            if(scale===1){{x=0;y=0;}}
            paint();
          }};

          plus.onclick=()=>setScale(scale*1.25);
          minus.onclick=()=>setScale(scale/1.25);
          reset.onclick=()=>setScale(1);

          view.addEventListener('wheel',e=>{{
            e.preventDefault();
            setScale(scale*(e.deltaY<0?1.15:1/1.15));
          }},{{passive:false}});

          view.addEventListener('dblclick',e=>{{
            e.preventDefault();
            setScale(scale>1?1:2.5);
          }});

          view.addEventListener('pointerdown',e=>{{
            if(scale<=1)return;
            drag=true;
            view.setPointerCapture(e.pointerId);
            sx=e.clientX; sy=e.clientY; ox=x; oy=y;
          }});
          view.addEventListener('pointermove',e=>{{
            if(!drag)return;
            x=ox+e.clientX-sx; y=oy+e.clientY-sy; paint();
          }});
          view.addEventListener('pointerup',e=>{{
            drag=false;
            try{{view.releasePointerCapture(e.pointerId);}}catch(_){{}}
            paint();
          }});
          view.addEventListener('pointercancel',()=>{{drag=false;paint();}});

          const dist=(a,b)=>Math.hypot(a.clientX-b.clientX,a.clientY-b.clientY);
          view.addEventListener('touchstart',e=>{{
            if(e.touches.length===2)lastDist=dist(e.touches[0],e.touches[1]);
          }},{{passive:true}});
          view.addEventListener('touchmove',e=>{{
            if(e.touches.length===2){{
              e.preventDefault();
              const d=dist(e.touches[0],e.touches[1]);
              if(lastDist)setScale(scale*(d/lastDist));
              lastDist=d;
            }}
          }},{{passive:false}});
          view.addEventListener('touchend',()=>{{lastDist=0;}});

          const setFullscreenButton=()=>{{
            const active=document.fullscreenElement===root;
            full.textContent=active?'⤢':'⛶';
            full.title=active?'Sair da tela cheia':'Tela cheia';
            if(help) help.style.display=active?'none':'';
          }};

          full.onclick=async()=>{{
            try{{
              if(document.fullscreenElement){{
                await document.exitFullscreen();
              }}else if(root.requestFullscreen){{
                await root.requestFullscreen();
              }}else{{
                // Fallback para navegadores móveis sem Fullscreen API.
                root.style.position='fixed';
                root.style.inset='0';
                root.style.width='100vw';
                root.style.height='100vh';
                root.style.zIndex='999999';
                root.style.borderRadius='0';
                root.style.background='#000';
                view.style.background='#000';
                img.style.maxWidth='96%';
                img.style.maxHeight='94%';
                full.textContent='⤢';
              }}
            }}catch(err){{
              // Se o navegador bloquear fullscreen, mantém o visualizador normal.
            }}
            setTimeout(setFullscreenButton,50);
          }};

          document.addEventListener('fullscreenchange',setFullscreenButton);
          paint();
        }})();
        </script>
        """
        components.html(html_zoom, height=int(altura), scrolling=False)
    except Exception:
        try:
            st.image(raw if str(raw).startswith("http") else base64.b64decode(raw), use_container_width=True)
        except Exception:
            pass

# ==========================================
# COMPRESSOR E EXTRATOR SEGURO DE JSON E IA
# ==========================================
# IMPORTANTE: não usamos response_format/json_schema nas chamadas;
# todo JSON é validado localmente para evitar HTTP 400 json_validate_failed.
def otimizar_imagem_para_api(img_data, max_size=500):
    if Image is None:
        try:
            if isinstance(img_data, bytes): return base64.b64encode(img_data).decode('utf-8')
            if hasattr(img_data, 'getvalue'): return base64.b64encode(img_data.getvalue()).decode('utf-8')
            if hasattr(img_data, 'read'): return base64.b64encode(img_data.read()).decode('utf-8')
        except: pass
        return ""
        
    try:
        # Processamento inteligente detectando a verdadeira classe do objeto
        if isinstance(img_data, Image.Image):
            img = img_data.copy()
        elif isinstance(img_data, bytes):
            img = Image.open(io.BytesIO(img_data))
        elif hasattr(img_data, 'getvalue'):
            img = Image.open(io.BytesIO(img_data.getvalue()))
        elif hasattr(img_data, 'read'):
            img_data.seek(0)
            img = Image.open(io.BytesIO(img_data.read()))
        else:
            img = Image.open(img_data)
            
        if img.mode != 'RGB': 
            img = img.convert('RGB')
            
        img.thumbnail((max_size, max_size), Image.Resampling.LANCZOS)
        
        buf = io.BytesIO()
        img.save(buf, format="JPEG", quality=65)
        return base64.b64encode(buf.getvalue()).decode('utf-8')
    except Exception:
        # Fallback de sobrevivência final
        try:
            if isinstance(img_data, Image.Image):
                buf = io.BytesIO()
                img_data.save(buf, format="PNG")
                return base64.b64encode(buf.getvalue()).decode('utf-8')
            if isinstance(img_data, bytes): return base64.b64encode(img_data).decode('utf-8')
            if hasattr(img_data, 'getvalue'): return base64.b64encode(img_data.getvalue()).decode('utf-8')
            if hasattr(img_data, 'read'):
                img_data.seek(0)
                return base64.b64encode(img_data.read()).decode('utf-8')
        except: pass
        return ""

def armazenar_imagem_nota_alta_qualidade(img_data):
    """Prepara imagem para o Caderno preservando o máximo de qualidade possível.

    IMPORTANTE: imagens de anotações são armazenadas em documentos separados.
    Ainda assim, cada imagem precisa respeitar o limite de um documento Firestore.
    O alvo de ~650 KB de bytes brutos deixa margem para base64 + metadados.
    A resolução só é reduzida como último recurso.
    """
    MAX_RAW = 650_000
    try:
        if Image is None:
            raw = None
            if isinstance(img_data, bytes): raw = img_data
            elif hasattr(img_data, 'getvalue'): raw = img_data.getvalue()
            if raw:
                return base64.b64encode(raw).decode('utf-8') if len(raw) <= MAX_RAW else ""
            return ""

        if isinstance(img_data, bytes):
            raw = img_data
            try:
                Image.open(io.BytesIO(raw)).verify()
                if len(raw) <= MAX_RAW:
                    return base64.b64encode(raw).decode('utf-8')
                img = Image.open(io.BytesIO(raw))
            except Exception:
                img = None
        elif hasattr(img_data, 'getvalue'):
            raw = img_data.getvalue()
            try:
                Image.open(io.BytesIO(raw)).verify()
                if len(raw) <= MAX_RAW:
                    return base64.b64encode(raw).decode('utf-8')
                img = Image.open(io.BytesIO(raw))
            except Exception:
                img = None
        elif isinstance(img_data, Image.Image):
            img = img_data.copy()
        elif hasattr(img_data, 'read'):
            img_data.seek(0)
            img = Image.open(io.BytesIO(img_data.read()))
        else:
            img = Image.open(img_data)

        if img is None:
            return ""
        img.load()
        if img.mode not in ('RGB', 'RGBA', 'L'):
            img = img.convert('RGBA' if 'A' in img.getbands() else 'RGB')

        # 1) PNG sem perdas: melhor para prints, tabelas e texto quando couber.
        png = io.BytesIO()
        img.save(png, format='PNG', optimize=True, compress_level=9)
        raw_png = png.getvalue()
        if len(raw_png) <= MAX_RAW:
            return base64.b64encode(raw_png).decode('utf-8')

        # 2) WebP lossless: normalmente reduz muito screenshots sem perda visual.
        try:
            webp_lossless = io.BytesIO()
            img.save(webp_lossless, format='WEBP', lossless=True, method=6)
            raw_webp = webp_lossless.getvalue()
            if len(raw_webp) <= MAX_RAW:
                return base64.b64encode(raw_webp).decode('utf-8')
        except Exception:
            pass

        # 3) JPEG de alta qualidade, sem reduzir a resolução inicialmente.
        rgb = img.convert('RGB')
        for quality in (98, 95, 92, 90, 88, 85, 82, 78):
            jpg = io.BytesIO()
            rgb.save(jpg, format='JPEG', quality=quality, subsampling=0, optimize=True)
            raw_jpg = jpg.getvalue()
            if len(raw_jpg) <= MAX_RAW:
                return base64.b64encode(raw_jpg).decode('utf-8')

        # 4) Último recurso: reduz dimensões proporcionalmente e mantém qualidade alta.
        original_w, original_h = rgb.size
        for fator in (0.92, 0.84, 0.76, 0.68, 0.60, 0.52, 0.45):
            novo = rgb.resize(
                (max(1, int(original_w * fator)), max(1, int(original_h * fator))),
                Image.Resampling.LANCZOS
            )
            for quality in (92, 88, 85, 80):
                jpg = io.BytesIO()
                novo.save(jpg, format='JPEG', quality=quality, subsampling=0, optimize=True)
                raw_jpg = jpg.getvalue()
                if len(raw_jpg) <= MAX_RAW:
                    return base64.b64encode(raw_jpg).decode('utf-8')
        return ""
    except Exception:
        return ""


def _lista_imagens_nota(valor):
    if isinstance(valor, list):
        return [x for x in valor if isinstance(x, str) and x]
    if isinstance(valor, str) and valor:
        return [valor]
    return []


def _colecao_anexos_para(colecao):
    return "anotacoes_imagens_hiit" if colecao == "anotacoes_hiit" else "anotacoes_imagens"


def obter_imagens_nota(colecao, nota, user_id=None):
    """Carrega imagens de UMA anotação somente quando elas realmente serão exibidas.

    A versão anterior hidratava todos os anexos de todas as anotações ao abrir a tela.
    Isso colocava centenas de MB de base64 na sessão e deixava cada rerun pesado.
    Aqui o documento principal fica leve e somente a nota aberta consulta seus anexos.
    """
    if not isinstance(nota, dict):
        return []
    if nota.get("_imagens_carregadas"):
        return list(nota.get("imagens_b64", []) or [])

    imagens = _lista_imagens_nota(nota.get("imagens_b64"))
    legado = nota.get("imagem_b64")
    if isinstance(legado, str) and legado and legado not in imagens:
        imagens.insert(0, legado)

    # Registros novos usam documentos separados. Consultamos apenas pelo ID da nota,
    # evitando a busca de todos os anexos do usuário.
    nota_id = str(nota.get("id", "")).strip()
    if nota_id:
        try:
            anexos_col = _colecao_anexos_para(colecao)
            docs = db.collection(anexos_col).where(
                filter=FieldFilter("anotacao_id", "==", nota_id)
            ).get()
            separados = []
            for d in docs:
                item = d.to_dict() or {}
                if user_id is not None and str(item.get("usuario_id")) != str(user_id):
                    continue
                img = item.get("imagem_b64")
                if isinstance(img, str) and img:
                    separados.append((safe_int(item.get("ordem", 0)), img))
            separados.sort(key=lambda x: x[0])
            if separados:
                imagens = [img for _, img in separados]
        except Exception:
            # Se a busca falhar, ainda exibimos imagens legadas que estejam no doc.
            pass

    nota["imagens_b64"] = imagens
    nota["imagens_qtd"] = len(imagens)
    nota["_imagens_carregadas"] = True
    return list(imagens)


def salvar_anotacao_com_imagens(colecao, state_key, data):
    """Salva a anotação sem colocar várias imagens dentro do mesmo documento.

    O texto/metadados ficam no documento principal e cada imagem fica em um
    documento próprio. Isso elimina o InvalidArgument causado pelo limite de
    tamanho do documento Firestore ao colar várias imagens de alta qualidade.
    """
    imagens_brutas = _lista_imagens_nota(data.get("imagens_b64"))
    imagens = []
    for img in imagens_brutas:
        # Estados antigos podem carregar base64 produzido por versões anteriores.
        # Se estiver acima do limite seguro, reprocessa mantendo a maior qualidade possível.
        if isinstance(img, str) and len(img) > 900_000:
            try:
                convertido = armazenar_imagem_nota_alta_qualidade(base64.b64decode(img))
                if convertido:
                    img = convertido
            except Exception:
                pass
        if isinstance(img, str) and len(img) <= 900_000:
            imagens.append(img)
    principal = dict(data)
    principal.pop("imagens_b64", None)
    principal.pop("imagem_b64", None)
    principal["imagens_qtd"] = len(imagens)
    doc_ref = db.collection(colecao).document()
    doc_ref.set(principal)
    doc_id = doc_ref.id
    principal["id"] = doc_id

    if imagens:
        batch = db.batch()
        anexos_col = _colecao_anexos_para(colecao)
        for ordem, img in enumerate(imagens):
            if ordem and ordem % 8 == 0:  # cada imagem tem até ~900 KB; 8 por envio fica abaixo de 10 MB
                batch.commit(); batch = db.batch()
            ref_img = db.collection(anexos_col).document()
            batch.set(ref_img, {
                "usuario_id": str(data.get("usuario_id", st.session_state.get("user_id", ""))),
                "anotacao_id": str(doc_id),
                "colecao_origem": colecao,
                "ordem": ordem,
                "imagem_b64": img,
                "data_criacao": data.get("data_criacao", str(get_agora().date()))
            })
        batch.commit()

    # Nunca mantém os bytes grandes na sessão só porque a anotação foi criada.
    # Eles serão buscados apenas quando o usuário abrir as imagens.
    principal["imagens_b64"] = []
    principal["imagens_qtd"] = len(imagens)
    principal["_imagens_carregadas"] = False

    if state_key in st.session_state.dados:
        st.session_state.dados[state_key].append(principal)
    return doc_ref


def carregar_imagens_separadas(colecao, notas, user_id):
    """Hidrata as anotações com imagens armazenadas em documentos separados."""
    try:
        anexos_col = _colecao_anexos_para(colecao)
        docs = db.collection(anexos_col).where(filter=FieldFilter("usuario_id", "==", str(user_id))).get()
        por_nota = {}
        for d in docs:
            item = d.to_dict() or {}
            aid = str(item.get("anotacao_id", ""))
            img = item.get("imagem_b64")
            if aid and isinstance(img, str) and img:
                por_nota.setdefault(aid, []).append((safe_int(item.get("ordem", 0)), img))
        for nota in notas:
            aid = str(nota.get("id", ""))
            pares = sorted(por_nota.get(aid, []), key=lambda x: x[0])
            separadas = [img for _, img in pares]
            antigas = _lista_imagens_nota(nota.get("imagens_b64"))
            legado = nota.get("imagem_b64")
            if isinstance(legado, str) and legado and legado not in antigas:
                antigas.insert(0, legado)
            # Se há anexos novos, eles são a fonte principal. Mantemos legado
            # apenas para documentos antigos que ainda não foram migrados.
            nota["imagens_b64"] = separadas if separadas else antigas
        return notas
    except Exception:
        return notas


def adicionar_imagem_anotacao(colecao, doc_id, imagem_b64, state_key):
    """Adiciona uma imagem sem aumentar o tamanho do documento da anotação."""
    if not imagem_b64:
        return False
    try:
        anexos_col = _colecao_anexos_para(colecao)
        # A ordem é apenas visual; não precisamos consultar todos os anexos do usuário.
        imagens_locais = []
        for item in st.session_state.dados.get(state_key, []):
            if str(item.get("id")) == str(doc_id):
                imagens_locais = item.get("imagens_b64", []) or []
                break
        ordem = len(imagens_locais)
        ref = db.collection(anexos_col).document()
        ref.set({
            "usuario_id": str(st.session_state.user_id),
            "anotacao_id": str(doc_id),
            "colecao_origem": colecao,
            "ordem": ordem,
            "imagem_b64": imagem_b64,
            "data_criacao": str(get_agora().date())
        })
        try:
            db.collection(colecao).document(str(doc_id)).update({"imagens_qtd": firestore.Increment(1)})
        except Exception:
            pass
        for item in st.session_state.dados.get(state_key, []):
            if str(item.get("id")) == str(doc_id):
                item["imagens_b64"] = []
                item["imagens_qtd"] = safe_int(item.get("imagens_qtd", 0)) + 1
                item["_imagens_carregadas"] = False
                break
        return True
    except Exception as exc:
        mostrar_erro("Não foi possível anexar a imagem", exc)
        return False


PROMPT_TUTOR = (
    "Você é um preceptor de residência médica experiente, ajudando um médico/estudante a se preparar para provas de residência no Brasil. "
    "Responda em português, de forma direta e didática, no estilo de prova: raciocínio clínico, diagnóstico diferencial, condutas e pegadinhas comuns. "
    "Regras de segurança, sem exceção: (1) nunca invente referências, diretrizes, artigos, números de estudo ou estatísticas; cite uma diretriz ou "
    "sociedade só quando tiver segurança e diga o ano quando souber; (2) doses, cálculos e prescrições só quando forem padrão consolidado, "
    "mostrando a conta e lembrando de conferir na bula/protocolo local; (3) quando houver incerteza, divergência entre fontes ou mudança recente "
    "de diretriz, diga isso claramente em vez de chutar; (4) o conteúdo é para estudo e não substitui avaliação clínica individual."
)


def mostrar_erro(contexto, exc):
    """Mensagem clara para o usuário; o detalhe técnico vai só para o log do servidor."""
    if type(exc).__name__ in ("RerunException", "StopException"):
        raise exc  # é o próprio Streamlit recarregando a tela, não um erro
    txt = f"{type(exc).__name__}: {exc}"
    print(f"[{contexto}] {txt}")
    baixo = txt.lower()
    if "429" in baixo or "rate" in baixo and "limit" in baixo:
        msg = "A IA atingiu o limite gratuito de uso por agora. Aguarde um minuto e tente de novo."
    elif "401" in baixo or "invalid api key" in baixo or "authentication" in baixo:
        msg = "A chave da IA (GROQ) é inválida ou expirou. Atualize nos Secrets do Streamlit."
    elif "timeout" in baixo or "timed out" in baixo or "connection" in baixo:
        msg = "Sem resposta do servidor. Verifique a internet e tente de novo."
    elif "413" in baixo or "too large" in baixo or "context_length" in baixo or "maximum context" in baixo:
        msg = "O conteúdo é grande demais para a IA. Tente um trecho menor."
    else:
        msg = "Algo deu errado nesta ação. Tente de novo; se continuar, recarregue a página."
    st.error(f"{contexto}: {msg}")


def get_ia_client():
    if "model_ia" not in st.session_state:
        if Groq and CHAVE_GROQ_FIXA:
            try:
                st.session_state.model_ia = Groq(api_key=CHAVE_GROQ_FIXA)
            except Exception as e:
                st.session_state.model_ia = None
                mostrar_erro("IA", e)
        else:
            st.session_state.model_ia = None
    return st.session_state.model_ia

def chamar_ia(client, *, modelo, **kwargs):
    """
    Faz a chamada Chat Completions com fallback automático de modelo.
    Mantém a mesma resposta compatível com client.chat.completions.create().
    """
    if client is None:
        raise RuntimeError("Cliente Groq não está conectado.")

    candidatos = MODELOS_VISAO_FALLBACK if modelo == MODELO_VISAO else MODELOS_TEXTO_FALLBACK
    ultimo_erro = None
    teto_tokens = st.session_state.get("_ia_teto_tokens", 4000)

    for modelo_tentativa in candidatos:
        try:
            call_kwargs = dict(kwargs)

            # A organização pode ter OTPM muito menor que o limite do modelo.
            # Nunca solicite mais que 900 tokens em uma única chamada: isso evita
            # o 429 "Requested XXXX > OTPM 1000" observado no plano on_demand.
            # Também usamos max_completion_tokens, que é o parâmetro atual da API.
            requested = call_kwargs.pop("max_completion_tokens", None)
            legacy = call_kwargs.pop("max_tokens", None)
            if requested is None:
                requested = legacy
            try:
                requested = int(requested) if requested is not None else 800
            except Exception:
                requested = 800
            # Antes o teto era fixo em 600 tokens: respostas do tutor e simulados vinham cortados.
            # Agora usa o tamanho pedido (até 4000) e só reduz se a conta da Groq recusar por limite.
            call_kwargs["max_completion_tokens"] = min(max(128, requested), teto_tokens)

            if modelo_tentativa == "qwen/qwen3.8-27b":
                call_kwargs.setdefault("reasoning_effort", "none")
                call_kwargs.setdefault("include_reasoning", False)
            elif modelo_tentativa in ("openai/gpt-oss-20b", "openai/gpt-oss-120b"):
                call_kwargs.setdefault("include_reasoning", False)
            call_kwargs.pop("response_format", None)
            try:
                return client.chat.completions.create(model=modelo_tentativa, **call_kwargs)
            except Exception as exc_tokens:
                erro_t = str(exc_tokens).lower()
                if call_kwargs["max_completion_tokens"] > 600 and ("requested" in erro_t or "max_tokens" in erro_t or "max_completion_tokens" in erro_t) \
                        and ("tpm" in erro_t or "tokens per minute" in erro_t or "limit" in erro_t or "too large" in erro_t):
                    st.session_state["_ia_teto_tokens"] = 600  # conta com limite baixo: lembra para as próximas chamadas
                    call_kwargs["max_completion_tokens"] = 600
                    return client.chat.completions.create(model=modelo_tentativa, **call_kwargs)
                raise
        except Exception as exc:
            ultimo_erro = exc
            erro = str(exc).lower()
            # Só troca de modelo quando o problema indica modelo indisponível/permissão.
            if any(token in erro for token in ("model_not_found", "does not exist", "do not have access", "404", "403")):
                continue
            raise

    raise RuntimeError(f"Nenhum modelo Groq disponível para esta operação. Último erro: {ultimo_erro}")


def chamar_ia_json_estrito(client, *, modelo, messages, schema_name=None, schema=None, max_completion_tokens=2000):
    """
    Chamada de IA sem response_format/json_schema.
    O JSON é validado e extraído localmente por extrair_json_seguro().
    Isso evita completamente o erro HTTP 400 json_validate_failed da Groq.
    """
    payload = dict(
        messages=messages,
        temperature=0.1,
        max_completion_tokens=int(max_completion_tokens or 1500),
    )
    # Qwen 3.8 permite desligar o raciocínio para respostas estruturadas simples.
    if modelo == MODELO_VISAO or modelo == MODELO_TEXTO:
        payload["reasoning_effort"] = "none"
        payload["include_reasoning"] = False
    return chamar_ia(client, modelo=modelo, **payload)


def extrair_json_seguro(texto):
    if not texto: return {}
    t = str(texto)
    # Limpeza nuclear de pensamento da IA
    t = re.sub(r'<think>.*?</think>', '', t, flags=re.DOTALL)
    t = re.sub(r'<think>.*', '', t, flags=re.DOTALL)
    
    # Remoção de crases de markdown
    crases = chr(96) * 3
    t = t.replace(crases + "json", "").replace(crases, "").strip()
    
    # Isolar escopo JSON e ignorar textos inúteis que a IA fala antes ou depois
    start_obj = t.find('{')
    start_arr = t.find('[')
    
    if start_obj == -1 and start_arr == -1:
        return {}
        
    is_obj = start_obj != -1 and (start_arr == -1 or start_obj < start_arr)
    t = t[start_obj:] if is_obj else t[start_arr:]
    
    try:
        parsed = json.loads(t)
        if isinstance(parsed, list): return {"tarefas": parsed, "questoes": parsed}
        return parsed
    except: pass
    
    # Isolar do lado direito se houver lixo
    end_idx = t.rfind('}') if is_obj else t.rfind(']')
    if end_idx != -1:
        try:
            parsed = json.loads(t[:end_idx+1])
            if isinstance(parsed, list): return {"tarefas": parsed, "questoes": parsed}
            return parsed
        except: pass
        
    # Reparo por pilha: fecha strings/colchetes/chaves na ORDEM correta. Se ainda
    # falhar, descarta o último item incompleto e tenta de novo (resposta cortada por tokens).
    def _fechar_json(txt):
        pilha, em_str, esc = [], False, False
        for ch in txt:
            if em_str:
                if esc: esc = False
                elif ch == '\\': esc = True
                elif ch == '"': em_str = False
            elif ch == '"': em_str = True
            elif ch in '{[': pilha.append('}' if ch == '{' else ']')
            elif ch in '}]' and pilha: pilha.pop()
        txt = (txt + ('"' if em_str else '')).rstrip()
        txt = re.sub(r'[,:]\s*$', '', txt)
        return txt + ''.join(reversed(pilha))
    tentativa = t
    for _ in range(40):
        try:
            parsed = json.loads(_fechar_json(tentativa))
            if isinstance(parsed, list): return {"tarefas": parsed, "questoes": parsed}
            return parsed
        except Exception:
            corte = tentativa.rfind(',')
            if corte <= 0: break
            tentativa = tentativa[:corte]

    # Auto-Reparo legado (mantido como última tentativa)
    fix = t
    if fix.count('"') % 2 != 0: fix += '"'
    fix = fix.strip()
    if fix.endswith(','): fix = fix[:-1]
    
    faltando_chaves = fix.count('{') - fix.count('}')
    faltando_colchetes = fix.count('[') - fix.count(']')
    
    if faltando_colchetes > 0: fix += ']' * faltando_colchetes
    if faltando_chaves > 0: fix += '}' * faltando_chaves
    
    try:
        parsed = json.loads(fix)
        if isinstance(parsed, list): return {"tarefas": parsed, "questoes": parsed}
        return parsed
    except:
        fix_alt = t
        if fix_alt.count('"') % 2 != 0: fix_alt += '"'
        fix_alt = fix_alt.strip()
        if fix_alt.endswith(','): fix_alt = fix_alt[:-1]
        if faltando_chaves > 0: fix_alt += '}' * faltando_chaves
        if faltando_colchetes > 0: fix_alt += ']' * faltando_colchetes
        try:
            parsed = json.loads(fix_alt)
            if isinstance(parsed, list): return {"tarefas": parsed, "questoes": parsed}
            return parsed
        except Exception:
            return {}

# ==========================================
# CONSTANTES E CORES
# ==========================================
AREAS_MED = ["Clínica Médica", "Cirurgia Geral", "Pediatria", "Ginecologia e Obstetrícia", "Medicina Preventiva", "Geral"]
SUB_CM = ["Geral", "Cardiologia", "Nefrologia", "Endocrinologia", "Pneumologia", "Gastroenterologia", "Reumatologia", "Hematologia", "Infectologia", "Neurologia"]
SUB_CG = ["Geral", "Cirurgia do Trauma", "Cirurgia Vascular", "Cirurgia Plástica", "Cirurgia Torácica", "Cirurgia Pediátrica", "Urologia", "Neurocirurgia", "Ortopedia", "Cirurgia Oncológica", "Cirurgia Cabeça e Pescoço"]
INSTITUICOES = ["USP-SP", "SUS-SP", "UNICAMP", "UNIFESP", "SCMSP", "IAMSPE", "UFRJ", "Hospital Albert Einstein", "Sírio-Libanês", "Outra"]
MESES_PT = ["", "Janeiro", "Fevereiro", "Março", "Abril", "Maio", "Junho", "Julho", "Agosto", "Setembro", "Outubro", "Novembro", "Dezembro"]
# Cores de área (identidade). Tons da paleta categórica validada para daltonismo, legíveis no claro e no escuro.
CORES_AREAS = {"Clínica Médica": "#2F86E6", "Pediatria": "#E5609A", "Ginecologia e Obstetrícia": "#7C62E8", "Medicina Preventiva": "#00A88A", "Cirurgia Geral": "#EC6A2A", "Geral": "#7B7B86"}

# Paleta EXCLUSIVA para percentual de acerto. Não reutilizar CORES_AREAS aqui.
def cor_percentual_acerto(valor):
    """Faixas preservadas: <60 vermelho | 60–69,9 azul | 70–80 amarelo | >80 verde (tom ajustado ao tema)."""
    try:
        T = tokens()
    except Exception:
        T = {"b_verde": "#22c55e", "b_amarelo": "#eab308", "b_azul": "#3b82f6", "b_vermelho": "#ef4444", "neutro": "#94a3b8"}
    try:
        pct = float(str(valor).replace("%", "").replace(",", "."))
    except Exception:
        return T["neutro"]
    if pct > 80:
        return T["b_verde"]     # verde = excelente
    if pct >= 70:
        return T["b_amarelo"]   # amarelo = bom
    if pct >= 60:
        return T["b_azul"]      # azul = atenção
    return T["b_vermelho"]      # vermelho = baixo
PRIORIDADES = {1: "💎 Azul", 2: "🟩 Verde", 3: "🟨 Amarelo", 4: "🟥 Vermelho", 5: "🟪 Roxo"}

# ==========================================
# SIMULADOS 2.0 — banco de imagens reais e motor de questões ABCDE
# ==========================================
# Imagens médicas de licença livre hospedadas no Wikimedia Commons. A IA recebe o ACHADO
# real de cada imagem e escreve um caso cuja resposta depende de interpretá-lo; o aluno vê
# só o tipo de exame. Se uma imagem não carregar, a questão continua resolvível pelo texto.
_WIKI_FP = "https://commons.wikimedia.org/wiki/Special:FilePath/"
BANCO_IMAGENS_SIM = {
    "rx_torax_normal": {"arquivo": "Chest_Xray_PA_3-8-2010.png", "tipo": "Radiografia de tórax (PA)",
                        "achado": "radiografia de tórax em PA sem alterações (exame normal)",
                        "areas": ["Clínica Médica", "Cirurgia Geral", "Pediatria"]},
    "rx_pneumotorax": {"arquivo": "Pneumothorax_CXR.jpg", "tipo": "Radiografia de tórax",
                       "achado": "pneumotórax volumoso, com hemitórax hipertransparente sem trama vascular e desvio da traqueia e do mediastino para o lado oposto (pneumotórax hipertensivo)",
                       "areas": ["Cirurgia Geral", "Clínica Médica"]},
    "rx_pneumonia_lobo_medio": {"arquivo": "PneumonisWedge09.JPG", "tipo": "Radiografia de tórax",
                                "achado": "consolidação no lobo médio do pulmão direito, compatível com pneumonia lobar",
                                "areas": ["Clínica Médica", "Pediatria"]},
    "rx_consolidacao": {"arquivo": "X-ray_lung_consolidation.jpg", "tipo": "Radiografia de tórax",
                        "achado": "consolidação pulmonar (opacidade alveolar) compatível com pneumonia",
                        "areas": ["Clínica Médica", "Pediatria"]},
    "rx_rigler": {"arquivo": "Double_wall_sign.jpg", "tipo": "Radiografia de abdome em decúbito dorsal",
                  "achado": "sinal de Rigler (paredes intestinais visíveis dos dois lados), indicando pneumoperitônio por perfuração de víscera oca",
                  "areas": ["Cirurgia Geral"]},
    "tc_pneumotorax": {"arquivo": "Pneumothorax_CT.jpg", "tipo": "Tomografia de tórax",
                       "achado": "pneumotórax com dreno torácico já posicionado",
                       "areas": ["Cirurgia Geral"]},
    "tc_hidropneumotorax": {"arquivo": "Hydro_pneumothorax.jpg", "tipo": "Tomografia de tórax",
                            "achado": "hidropneumotórax volumoso com nível hidroaéreo e espessamento pleural, sugestivo de empiema",
                            "areas": ["Clínica Médica", "Cirurgia Geral"]},
    "tc_hematoma_epidural": {"arquivo": "Epidural_hematoma.png", "tipo": "Tomografia de crânio sem contraste",
                             "achado": "coleção extra-axial hiperdensa biconvexa (em lente), típica de hematoma epidural agudo",
                             "areas": ["Cirurgia Geral"]},
    "tc_hematoma_subdural": {"arquivo": "Trauma_subdural_arrows.jpg", "tipo": "Tomografia de crânio",
                             "achado": "hematoma subdural em crescente com desvio da linha média",
                             "areas": ["Cirurgia Geral", "Clínica Médica"]},
    "ecg_iam_inferior": {"arquivo": "ECG_001.jpg", "tipo": "Eletrocardiograma de 12 derivações",
                         "achado": "supradesnivelamento do segmento ST em DII, DIII e aVF (infarto agudo de parede inferior)",
                         "areas": ["Clínica Médica"]},
    "ecg_iam_anterior": {"arquivo": "12_Lead_EKG_ST_Elevation_tracing_color_coded.jpg", "tipo": "Eletrocardiograma de 12 derivações",
                         "achado": "supradesnivelamento do segmento ST nas derivações precordiais anteriores com infradesnivelamento recíproco na parede inferior (IAM anterior com supra de ST)",
                         "areas": ["Clínica Médica"]},
}
_LETRAS_SIM = ["A", "B", "C", "D", "E"]
_RE_PREFIXO_ALT = re.compile(r"^\s*\(?[A-Ea-e]\s*[\)\.\-:]\s+")

PROMPT_SIM_BASE = (
    "Você é uma banca elaboradora de provas de Residência Médica no Brasil (estilo ENARE, USP, UNIFESP, SUS-SP). "
    "Escreva em português do Brasil. Cada questão traz um caso clínico objetivo, exatamente 5 alternativas (A a E) e UMA única correta. "
    "Baseie-se em diretrizes brasileiras e consensos consolidados; não invente estudos, números ou referências. "
    "No comentário, explique em até 4 frases por que a correta está certa e o erro principal das demais, SEM citar letras "
    "(fale do conteúdo da alternativa, porque as alternativas serão embaralhadas)."
)
_JSON_SIM = ('{"questoes":[{"area":"Clínica Médica","tema":"...","enunciado":"...",'
             '"alternativas":{"A":"...","B":"...","C":"...","D":"...","E":"..."},"correta":"C","comentario":"..."}]}')


try:
    import inspect as _inspect
    _metric_aceita_seta = "delta_arrow" in _inspect.signature(st.metric).parameters
except Exception:
    _metric_aceita_seta = False


def _caixa(chave, **kw):
    """Container com chave (para CSS por seção); cai para container comum em versões antigas."""
    try:
        return st.container(key=chave, **kw)
    except TypeError:
        return st.container(**kw)


def _md_esc(txt):
    """Texto puro dentro de rótulos/markdown do Streamlit (evita negrito, LaTeX e links acidentais)."""
    t = re.sub(r"\s+", " ", str(txt or "")).strip()
    return re.sub(r"([\\`*_\[\]<>#~$|])", r"\\\1", t)


def _sim_letra(v):
    m = re.search(r"[A-Ea-e]", str(v or ""))
    return m.group(0).upper() if m else ""


def sim_url_banco(chave):
    item = BANCO_IMAGENS_SIM.get(chave) or {}
    return f"{_WIKI_FP}{item.get('arquivo', '')}?width=1000" if item else ""


def sim_normalizar_questao(q, embaralhar=False, manter_letras=False):
    """Valida e padroniza uma questão vinda da IA. Devolve None se não for utilizável."""
    if not isinstance(q, dict):
        return None
    enun = str(q.get("enunciado") or q.get("texto") or q.get("pergunta") or "").strip()
    alts = q.get("alternativas") or q.get("opcoes") or q.get("options") or {}
    itens = []
    if isinstance(alts, dict):
        for k, v in alts.items():
            L = _sim_letra(k)
            if L and str(v or "").strip():
                itens.append((L, str(v).strip()))
        itens.sort(key=lambda x: x[0])
    elif isinstance(alts, list):
        for i, v in enumerate(alts[:5]):
            txt = str((v.get("texto") or v.get("text") or "") if isinstance(v, dict) else (v or "")).strip()
            if txt:
                itens.append((_LETRAS_SIM[i], txt))
    vistos, limpos = set(), []
    for L, t in itens:
        if L in vistos:
            continue
        vistos.add(L)
        limpos.append((L, _RE_PREFIXO_ALT.sub("", t).strip()))
    limpos = limpos[:5]
    correta = _sim_letra(q.get("correta") or q.get("gabarito") or q.get("resposta"))
    letras = [L for L, _ in limpos]
    if not enun or len(limpos) < 4 or correta not in letras:
        return None
    textos = [t for _, t in limpos]
    idx_c = letras.index(correta)
    if embaralhar:
        ordem = list(range(len(textos)))
        random.shuffle(ordem)
        textos = [textos[i] for i in ordem]
        idx_c = ordem.index(idx_c)
    tema = str(q.get("tema") or "").strip()
    chave_img = str(q.get("imagem") or "").strip()
    if manter_letras and not embaralhar:
        alternativas_n, correta_n = dict(limpos), correta  # letras da prova original (batem com o gabarito)
    else:
        alternativas_n, correta_n = {_LETRAS_SIM[i]: textos[i] for i in range(len(textos))}, _LETRAS_SIM[idx_c]
    saida_n = {
        "enunciado": enun,
        "alternativas": alternativas_n,
        "correta": correta_n,
        "comentario": str(q.get("comentario") or q.get("explicacao") or "").strip(),
        "area": normalizar_area(q.get("area")) if q.get("area") else "Geral",
        "tema": limpar_texto(tema) if tema else "",
        "imagem": chave_img if chave_img in BANCO_IMAGENS_SIM else "",
        "img_inline": bool(q.get("usa_imagem", True)),
    }
    if safe_int(q.get("num")):
        saida_n["num"] = safe_int(q.get("num"))
    return saida_n


def sim_acertou(q, resposta):
    """Questão anulada conta como acerto para todos, como nas provas."""
    return bool(q.get("anulada")) or (resposta is not None and resposta == q.get("correta"))


def _sim_lote_maximo():
    """Questões por chamada: 5 quando a conta da IA aceita respostas longas; 1 quando o limite é baixo."""
    return 5 if safe_int(st.session_state.get("_ia_teto_tokens", 4000)) >= 2500 else 1


def sim_gerar_lote_texto(client, areas_lote, temas, dificuldade, contexto=None):
    n = len(areas_lote)
    contagem = {}
    for a in areas_lote:
        contagem[a] = contagem.get(a, 0) + 1
    distrib = ", ".join(f"{v} de {k}" for k, v in contagem.items())
    prompt = (PROMPT_SIM_BASE + f"\nCrie {n} questão(ões) INÉDITA(S): {distrib}. Dificuldade: {dificuldade}. "
              + (f"Temas desejados: {temas}. " if temas else "Varie entre os temas mais cobrados nas provas. ")
              + "Varie a posição da resposta correta."
              + (f"\nUse SOMENTE o conteúdo do material abaixo como base.\nMATERIAL:\n{contexto}" if contexto else "")
              + "\nResponda SOMENTE com JSON válido, sem texto fora dele, neste formato: " + _JSON_SIM)
    r = chamar_ia(client, modelo=MODELO_TEXTO, messages=[{"role": "user", "content": prompt}],
                  temperature=0.55, max_tokens=min(4000, 780 * n + 300))
    dados = extrair_json_seguro(r.choices[0].message.content or "")
    brutas = dados.get("questoes") if isinstance(dados, dict) else None
    return [x for x in (sim_normalizar_questao(q, embaralhar=True) for q in (brutas or [])) if x]


def sim_gerar_questao_banco(client, chave, dificuldade):
    img = BANCO_IMAGENS_SIM[chave]
    prompt = (PROMPT_SIM_BASE + f"\nCrie 1 questão cujo caso clínico vem acompanhado de uma imagem: {img['tipo']}. "
              f"ACHADO REAL DA IMAGEM (o aluno NÃO verá esta descrição): {img['achado']}. "
              "O enunciado deve citar 'a imagem abaixo' e NÃO pode descrever nem nomear o achado: o aluno precisa interpretá-lo. "
              "A resposta correta deve depender dessa interpretação (diagnóstico ou conduta imediata). "
              f"Área: {img['areas'][0]}. Dificuldade: {dificuldade}."
              "\nResponda SOMENTE com JSON válido neste formato: " + _JSON_SIM)
    r = chamar_ia(client, modelo=MODELO_TEXTO, messages=[{"role": "user", "content": prompt}], temperature=0.5, max_tokens=1100)
    dados = extrair_json_seguro(r.choices[0].message.content or "")
    for bruta in (dados.get("questoes") or [] if isinstance(dados, dict) else []):
        q = sim_normalizar_questao(bruta, embaralhar=True)
        if q:
            q["imagem"] = chave
            q["img_inline"] = True
            if q["area"] == "Geral":
                q["area"] = img["areas"][0]
            return q
    return None


def sim_gerar_de_imagem(client, img_b64_api, n, area, dificuldade, contexto=""):
    prompt = (PROMPT_SIM_BASE + f"\nAnalise a imagem médica enviada (radiografia, tomografia, ECG, foto clínica, lâmina, tabela ou print). "
              f"Identifique os achados e crie {n} questão(ões) que exijam interpretar ESTA imagem. "
              "O enunciado deve citar 'a imagem abaixo' sem entregar o achado. "
              f"Área: {area}. Dificuldade: {dificuldade}. "
              + (f"Contexto clínico informado pelo aluno: {contexto}. " if contexto else "")
              + "Se a imagem não for médica ou não estiver legível, responda {\"questoes\": []}."
              "\nResponda SOMENTE com JSON válido neste formato: " + _JSON_SIM)
    msg = [{"role": "user", "content": [{"type": "text", "text": prompt},
                                        {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{img_b64_api}"}}]}]
    r = chamar_ia(client, modelo=MODELO_VISAO, messages=msg, temperature=0.4, max_tokens=min(4000, 900 * n + 300))
    dados = extrair_json_seguro(r.choices[0].message.content or "")
    saida = []
    for bruta in (dados.get("questoes") or [] if isinstance(dados, dict) else []):
        q = sim_normalizar_questao(bruta, embaralhar=True)
        if q:
            q["img_inline"] = True
            if q["area"] == "Geral" and area:
                q["area"] = area
            saida.append(q)
    return saida


def sim_extrair_de_pagina(client, img_b64_api):
    prompt = ("Esta é uma página de prova de Residência Médica. Extraia TODAS as questões objetivas visíveis, sem resumir o enunciado. "
              "Se o gabarito não estiver na página, indique a resposta correta pelo conhecimento médico atual e explique no comentário. "
              "Marque \"usa_imagem\": true quando a questão depender de uma figura, exame, tabela ou foto da página. "
              "Copie o enunciado e as alternativas INTEIROS, com todos os valores e dados de tabela, e informe o número da questão em \"num\". "
              "Responda SOMENTE com JSON válido: "
              '{"questoes":[{"num":1,"area":"...","tema":"...","enunciado":"...","alternativas":{"A":"...","B":"...","C":"...","D":"...","E":"..."},'
              '"correta":"B","comentario":"...","usa_imagem":false}]}')
    msg = [{"role": "user", "content": [{"type": "text", "text": prompt},
                                        {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{img_b64_api}"}}]}]
    r = chamar_ia(client, modelo=MODELO_VISAO, messages=msg, temperature=0.1, max_tokens=3500)
    dados = extrair_json_seguro(r.choices[0].message.content or "")
    saida = []
    for bruta in (dados.get("questoes") or [] if isinstance(dados, dict) else []):
        q = sim_normalizar_questao(bruta, embaralhar=False, manter_letras=True)
        if q:
            # Só mostra a página inteira dentro da questão quando ela depende de uma figura.
            q["img_inline"] = str(bruta.get("usa_imagem", "")).strip().lower() in ("true", "1", "sim", "yes")
            saida.append(q)
    return saida


# ==========================================
# IMPORTAÇÃO DE PROVA EM PDF — nada se perde
# 1) O texto nativo do PDF é a fonte do enunciado e das alternativas (a IA só organiza).
# 2) Cada questão ganha um recorte em alta resolução da prova original, com figuras,
#    tabelas, gráficos e ECGs exatamente como impressos (inclusive quando a questão
#    continua na outra coluna ou na página seguinte).
# 3) O gabarito oficial é lido do próprio PDF (ou de um arquivo/texto enviado à parte)
#    e é ele que corrige o simulado. Sem gabarito oficial, a IA indica a resposta e isso fica sinalizado.
# ==========================================
_RE_Q_FORTE = re.compile(r"^\s*(?:QUEST[ÃA]O|Quest[ãa]o|QUEST[ÕO]ES)\s*(?:N\s*[ºo°.]?\s*)?0*(\d{1,3})\b")
_RE_Q_NUM = re.compile(r"^\s*0*(\d{1,3})\s*(?:[\.\)\-–—:º°]\s*|\s{1,3})(?=[\"“'(A-ZÁÉÍÓÚÂÊÔÃÕÇa-záéíóúâêôãõç0-9])")
_RE_Q_SO_NUM = re.compile(r"^\s*0*(\d{1,3})\s*[\.\)\-–—:º°]?\s*$")
_RE_PAR_GAB = re.compile(r"^\s*0*\d{1,3}\s*[\.\)\-–—:]?\s*\(?[A-Ea-e]\)?\s*$")
_RE_ALT_LINHA = re.compile(r"^\s*\(?([A-Ea-e])\s*[\)\.\-–:]\s*(.*)$")
_RE_FIGURA = re.compile(r"\bfigura\b|\bimagem\b|\btabela\b|gr[aá]fico|radiografia|tomografia|eletrocardiograma|\becg\b|resson[aâ]ncia|\bfotografia\b|"
                        r"(?:observe|analise|veja)\s+(?:a|o|as|os)\b|exames?\s+(?:a seguir|abaixo)|imagem\s+(?:a seguir|abaixo)|tra[çc]ado", re.I)
_PALAVRAS_ANULADA = ("ANULADA", "ANULADO", "NULA", "*", "X", "#")


def _sim_marca_anulada(v):
    return str(v or "").strip().upper() in _PALAVRAS_ANULADA


def gabarito_de_texto(texto, exigir_titulo=True):
    """Lê pares número → letra. Aceita '1-B 2-C', '1) B', '01 B', 'Questão 1: B' e tabela em duas linhas
    (uma linha de números e, logo abaixo, uma de letras). Devolve {num: 'A'..'E' ou 'ANULADA'}."""
    t = str(texto or "")
    if exigir_titulo:
        pos = t.upper().find("GABARITO")
        if pos < 0:
            return {}
        t = t[pos:]
    gab = {}
    # 1º formato em tabela: uma linha de números e, logo abaixo, a linha de letras.
    linhas = [l.split() for l in t.splitlines() if l.strip()]
    for a, b in zip(linhas, linhas[1:]):
        if len(a) >= 3 and len(a) == len(b) and all(x.isdigit() for x in a) and all(re.fullmatch(r"[A-Ea-e]|\*|X|#|ANULADA|Anulada|anulada|NULA", x) for x in b):
            for n, v in zip(a, b):
                gab.setdefault(int(n), "ANULADA" if _sim_marca_anulada(v) else v.upper())
    # 2º pares na mesma linha: 1-B, 2) C, 03 D, Questão 4: anulada
    for n, v in re.findall(r"(?<![\d,.])(\d{1,3})[ \t]*(?:[\-–—\.:\)=]|[ \t])[ \t]*\(?([A-Ea-e]|ANULADA|Anulada|anulada|NULA|\*|#)\)?(?![A-Za-zÀ-ú])", t):
        n = int(n)
        if 0 < n <= 300 and n not in gab:
            gab[n] = "ANULADA" if _sim_marca_anulada(v) else v.upper()
    return gab if len(gab) >= 3 or not exigir_titulo else {}


def gabarito_por_imagem(client, img_b64_api):
    prompt = ("Esta imagem contém o GABARITO de uma prova (número da questão e letra correta; questões anuladas podem aparecer como "
              "'anulada', '*' ou 'X'). Transcreva TODOS os pares exatamente como estão, sem deduzir nada. "
              'Responda SOMENTE com JSON: {"gabarito": {"1": "B", "2": "ANULADA"}}. Se não houver gabarito, responda {"gabarito": {}}.')
    msg = [{"role": "user", "content": [{"type": "text", "text": prompt},
                                        {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{img_b64_api}"}}]}]
    r = chamar_ia(client, modelo=MODELO_VISAO, messages=msg, temperature=0.0, max_tokens=2000)
    dados = extrair_json_seguro(r.choices[0].message.content or "")
    gab = {}
    for k, v in ((dados or {}).get("gabarito") or {}).items() if isinstance(dados, dict) else []:
        n = safe_int(re.sub(r"\D", "", str(k)))
        if n > 0:
            gab[n] = "ANULADA" if _sim_marca_anulada(v) else (_sim_letra(v) or "")
    return {k: v for k, v in gab.items() if v}


def _md_texto(t):
    """Texto vindo do PDF exibido como texto (sem virar negrito, lista, título ou fórmula por acidente)."""
    t = re.sub(r"([\\`*_\[\]<>#~$|+])", r"\\\1", str(t or ""))
    t = re.sub(r"(?m)^(\s*)(\d+)\.(\s)", r"\1\2\\.\3", t)
    t = re.sub(r"(?m)^(\s*)-", r"\1\\-", t)
    return t.replace("\n", "  \n")


def sim_md_enunciado(q):
    enun = str(q.get("enunciado", ""))
    return _md_texto(enun) if q.get("texto_puro") else enun.replace("$", "\\$")


def _refluir(linhas):
    """Junta as linhas do PDF em parágrafos: desfaz hifenização e quebras no meio da frase."""
    txt = "\n".join(l.rstrip() for l in linhas)
    txt = re.sub(r"(\w)-\n(?=[a-zà-ú])", r"\1", txt)
    txt = re.sub(r"(?<![.:;?!])\n(?!\n)(?=[a-zà-ú0-9(,])", " ", txt)
    return re.sub(r"[ \t]+", " ", txt).strip()


def _parse_questao_local(texto):
    """Separa enunciado e alternativas direto do texto do PDF (rápido e fiel)."""
    linhas = str(texto or "").splitlines()
    enun, alts, atual = [], {}, None
    for ln in linhas:
        m = _RE_ALT_LINHA.match(ln)
        if m and ((atual is None and m.group(1).upper() == "A") or (atual and ord(m.group(1).upper()) == ord(atual) + 1)):
            atual = m.group(1).upper()
            alts[atual] = [m.group(2).strip()]
        elif atual:
            alts[atual].append(ln.strip())
        else:
            enun.append(ln)
    if enun:
        primeira = _RE_Q_FORTE.sub("", enun[0], count=1)
        primeira = _RE_Q_NUM.sub("", primeira, count=1) if primeira == enun[0] else primeira
        primeira = _RE_Q_SO_NUM.sub("", primeira, count=1)
        enun[0] = primeira
    corpo = _refluir([l for l in enun if l.strip() or True]).strip()
    alts = {L: re.sub(r"\s+", " ", " ".join(v)).strip() for L, v in alts.items()}
    return corpo, alts


def _jpeg_b64(dados, qualidade=82, lado_max=1700):
    """Imagem leve para o banco (JPEG), mantendo nitidez de texto e tabelas."""
    try:
        im = Image.open(io.BytesIO(dados)).convert("RGB")
        if max(im.size) > lado_max:
            im.thumbnail((lado_max, lado_max), Image.Resampling.LANCZOS)
        for q in (qualidade, 74, 66):
            buf = io.BytesIO()
            im.save(buf, format="JPEG", quality=q, optimize=True, progressive=True)
            if buf.tell() <= 650_000:
                return base64.b64encode(buf.getvalue()).decode("utf-8")
            im.thumbnail((int(im.width * 0.8), int(im.height * 0.8)), Image.Resampling.LANCZOS)
        return base64.b64encode(buf.getvalue()).decode("utf-8")
    except Exception:
        return ""


def _empilhar_jpeg(partes):
    imgs = [Image.open(io.BytesIO(p)).convert("RGB") for p in partes]
    larg = max(i.width for i in imgs)
    tela = Image.new("RGB", (larg, sum(i.height for i in imgs) + 14 * (len(imgs) - 1)), "white")
    y = 0
    for im in imgs:
        tela.paste(im, (0, y))
        y += im.height + 14
    buf = io.BytesIO()
    tela.save(buf, format="JPEG", quality=85)
    return buf.getvalue()


def _pix_jpeg(pg, ret, escala=1.7):
    pix = pg.get_pixmap(matrix=fitz.Matrix(escala, escala), clip=ret, alpha=False)
    try:
        return pix.tobytes("jpeg", jpg_quality=85)
    except TypeError:
        return pix.tobytes("jpeg")


def pdf_mapear_prova(pdf_bytes, max_pg=120):
    """Lê o PDF linha a linha e devolve um dicionário:
       questoes: [{num, texto, img (jpeg), tem_figura, pagina}], texto, paginas_imagem (sem texto),
       paginas_sem_questao (com texto, mas nenhuma questão reconhecida), total, pagina_de (num → página)."""
    doc = fitz.open(stream=pdf_bytes, filetype="pdf")
    total = len(doc)
    textos, paginas_imagem, paginas_sem_questao, slots, marcas = [], [], [], [], []
    figuras_pg = {}
    esperado, alts_desde = None, 0
    for n_pg in range(min(total, max_pg)):
        pg = doc.load_page(n_pg)
        W, H = pg.rect.width, pg.rect.height
        texto_pg = pg.get_text("text") or ""
        textos.append(texto_pg)
        if len(texto_pg.strip()) < 40:
            paginas_imagem.append(n_pg)
            continue
        linhas = []
        for bl in pg.get_text("dict").get("blocks", []):
            if bl.get("type") != 0:
                continue
            for ln in bl.get("lines", []):
                t = "".join(sp.get("text", "") for sp in ln.get("spans", [])).strip()
                if t:
                    x0, y0, x1, y1 = ln["bbox"]
                    if y0 > H * 0.035 and y1 < H * 0.965:
                        linhas.append((x0, y0, x1, y1, t))
        if not linhas:
            paginas_sem_questao.append(n_pg)
            continue
        e_gabarito = "GABARITO" in texto_pg.upper() and sum(1 for l in linhas if _RE_PAR_GAB.match(l[4]) or len(re.findall(r"\d{1,3}\s*[-–.:)]\s*[A-E]\b", l[4])) >= 3) >= 3
        if e_gabarito and not any(_RE_ALT_LINHA.match(l[4]) and len(l[4]) > 12 for l in linhas):
            continue  # página só de gabarito
        esq = [l for l in linhas if l[2] < W * 0.54]
        dir_ = [l for l in linhas if l[0] > W * 0.46]
        duas_col = len(dir_) >= 4 and sum(1 for r in dir_[:80] if any(l[1] < r[3] and r[1] < l[3] for l in esq)) >= 3
        colunas = [(0, W / 2), (W / 2, W)] if duas_col else [(0, W)]
        try:
            figs = [fitz.Rect(i["bbox"]) for i in pg.get_image_info()]
        except Exception:
            figs = []
        try:
            desenhos = pg.get_drawings()
            figs += [fitz.Rect(d["rect"]) for d in desenhos[:4000] if d["rect"].width > 30 and d["rect"].height > 8]
        except Exception:
            pass
        figuras_pg[n_pg] = figs
        achou = False
        for x_a, x_b in colunas:
            ln_c = [l for l in linhas if (l[0] < x_b - 8 and l[0] >= x_a - 2)] if duas_col else linhas
            if not ln_c:
                continue
            ln_c.sort(key=lambda l: (round(l[1], 1), l[0]))
            margem = sorted(l[0] for l in ln_c)[max(0, len(ln_c) // 10)]
            slot = {"pg": n_pg, "x0": x_a, "x1": x_b, "top": ln_c[0][1], "bottom": max(l[3] for l in ln_c), "linhas": ln_c}
            slots.append(slot)
            for l in ln_c:
                t = l[4]
                if _RE_PAR_GAB.match(t):
                    continue
                if _RE_ALT_LINHA.match(t):
                    alts_desde += 1
                m = _RE_Q_FORTE.match(t)
                forte = bool(m)
                if not m:
                    m = _RE_Q_NUM.match(t) or _RE_Q_SO_NUM.match(t)
                    if not m or l[0] > margem + 22:
                        continue
                    # número fraco ("12." ou "12" sozinho) só vale depois que a questão anterior já teve alternativas,
                    # e "12 texto" (sem pontuação) só se for exatamente o próximo número: evita confundir "15 mg" com a questão 15
                    if esperado is not None and alts_desde < 2:
                        continue
                    if not re.match(r"^\s*0*\d{1,3}\s*[\.\)\-–—:º°]", t) and not _RE_Q_SO_NUM.match(t) and esperado is not None and int(m.group(1)) != esperado:
                        continue
                num = int(m.group(1))
                if not (1 <= num <= 300):
                    continue
                if esperado is None:
                    ok = forte or num <= 3
                elif num == esperado:
                    ok = True
                else:
                    ok = esperado < num <= esperado + (25 if forte else 6)
                if ok:
                    marcas.append({"slot": len(slots) - 1, "y": l[1], "num": num})
                    esperado = num + 1
                    alts_desde = 0
                    achou = True
        if not achou:
            area_img = sum(f.width * f.height for f in figs[:50] if f.width > 80 and f.height > 60)
            n_alts = sum(1 for l in linhas if _RE_ALT_LINHA.match(l[4]))
            if n_alts >= 4 or area_img > 0.15 * W * H:
                paginas_sem_questao.append(n_pg)  # alternativas ou imagem grande sem numeração reconhecida: lê por imagem
    questoes, pagina_de = [], {}
    for i_m, mc in enumerate(marcas):
        prox = marcas[i_m + 1] if i_m + 1 < len(marcas) else None
        regioes, s_i, y_ini = [], mc["slot"], mc["y"]
        while s_i < len(slots) and len(regioes) < 3:
            sl = slots[s_i]
            fim_aqui = prox is not None and prox["slot"] == s_i
            y_fim = prox["y"] - 1 if fim_aqui else sl["bottom"]
            if y_fim - y_ini > 4:
                regioes.append((sl, y_ini, y_fim))
            if fim_aqui or (prox is None and s_i > mc["slot"]):
                break
            s_i += 1
            if s_i < len(slots):
                y_ini = slots[s_i]["top"]
        if not regioes:
            sl = slots[mc["slot"]]
            regioes = [(sl, mc["y"], sl["bottom"])]
        linhas_q, partes, tem_figura = [], [], False
        for sl, y0, y1 in regioes:
            pg = doc.load_page(sl["pg"])
            ln_r = [l for l in sl["linhas"] if l[1] >= y0 - 1 and l[3] <= y1 + 2]
            linhas_q += [l[4] for l in ln_r]
            x_dir = max([sl["x1"]] + [l[2] for l in ln_r])
            ret = fitz.Rect(max(0, sl["x0"] - 2), max(0, y0 - 4), min(pg.rect.width, x_dir + 4), min(pg.rect.height, y1 + 4))
            faixa = fitz.Rect(ret.x0, ret.y0 + 6, ret.x1, ret.y1)
            if any(f.intersects(faixa) for f in figuras_pg.get(sl["pg"], [])):
                tem_figura = True
            partes.append(_pix_jpeg(pg, ret))
        texto_final = "\n".join(linhas_q).strip()
        curtas_com_numero = sum(1 for t in linhas_q if len(t) < 28 and re.search(r"\d", t) and not _RE_ALT_LINHA.match(t))
        if _RE_FIGURA.search(texto_final) or curtas_com_numero >= 4:
            tem_figura = True  # figura citada no texto ou tabela de exames sem linhas desenhadas
        questoes.append({"num": mc["num"], "texto": texto_final, "img": partes[0] if len(partes) == 1 else _empilhar_jpeg(partes),
                         "tem_figura": tem_figura, "pagina": regioes[0][0]["pg"]})
        pagina_de[mc["num"]] = regioes[0][0]["pg"]
    doc.close()
    return {"questoes": questoes, "texto": "\n".join(textos), "paginas_imagem": paginas_imagem,
            "paginas_sem_questao": sorted(set(paginas_sem_questao)), "total": total, "pagina_de": pagina_de}


def pdf_paginas_jpeg(pdf_bytes, paginas, escala=1.6):
    doc = fitz.open(stream=pdf_bytes, filetype="pdf")
    saida = {}
    for n_pg in paginas:
        if 0 <= n_pg < len(doc):
            saida[n_pg] = _pix_jpeg(doc.load_page(n_pg), None, escala)
    doc.close()
    return saida


def rodar_em_paralelo(funcao, itens, workers=3):
    """Executa chamadas de IA em paralelo, mantendo o contexto do Streamlit nas threads.
    Devolve [(item, resultado ou Exception)] na ordem original."""
    try:
        from streamlit.runtime.scriptrunner import add_script_run_ctx, get_script_run_ctx
        ctx = get_script_run_ctx()
    except Exception:
        add_script_run_ctx, ctx = None, None
    import threading

    def _executar(item):
        if add_script_run_ctx and ctx:
            try:
                add_script_run_ctx(threading.current_thread(), ctx)
            except Exception:
                pass
        for tentativa in range(3):
            try:
                return funcao(item)
            except Exception as exc:
                if ("429" in str(exc) or "rate" in str(exc).lower()) and tentativa < 2:
                    time.sleep(12 * (tentativa + 1))
                    continue
                return exc
    with ThreadPoolExecutor(max_workers=max(1, workers)) as ex:
        return list(zip(itens, ex.map(_executar, itens)))


def sim_estruturar_textos(client, itens):
    """Organiza (num, texto nativo) em questões, copiando o texto fielmente. Devolve {num: dict bruto}."""
    blocos = "\n\n".join(f"### QUESTÃO {it['num']}\n{it['texto'][:4500]}" for it in itens)
    prompt = ("Abaixo estão questões extraídas do texto de um PDF de prova de Residência Médica (pode haver quebras de linha erradas, "
              "hifenização e restos de cabeçalho). Para CADA questão, devolva o enunciado COMPLETO e as alternativas COMPLETAS, copiando o texto "
              "fielmente: só corrija quebras de linha e hifenização. NÃO resuma, NÃO omita valores, unidades, exames, idades ou dados de tabela. "
              "Se houver tabela, mantenha os dados em tabela Markdown dentro do enunciado. Mantenha as letras originais das alternativas. "
              "Em 'correta', indique a resposta pelo seu conhecimento médico atual (será conferida com o gabarito oficial) e em 'comentario' explique em até 3 frases. "
              "Informe 'area' (Clínica Médica, Cirurgia Geral, Pediatria, Ginecologia e Obstetrícia ou Medicina Preventiva) e 'tema' curto.\n"
              'Responda SOMENTE com JSON: {"questoes":[{"num":1,"area":"...","tema":"...","enunciado":"...","alternativas":{"A":"...","B":"...","C":"...","D":"...","E":"..."},"correta":"B","comentario":"..."}]}\n\n'
              + blocos)
    r = chamar_ia(client, modelo=MODELO_TEXTO, messages=[{"role": "user", "content": prompt}], temperature=0.1,
                  max_tokens=min(4000, 950 * len(itens) + 300))
    dados = extrair_json_seguro(r.choices[0].message.content or "")
    saida = {}
    for q in (dados.get("questoes") or [] if isinstance(dados, dict) else []):
        if isinstance(q, dict) and safe_int(q.get("num")):
            saida[safe_int(q.get("num"))] = q
    return saida



def sim_montar_questao_importada(num, bruta_ia, texto_nativo, gab_oficial):
    """Junta texto do PDF (fonte principal) + IA (só quando precisou) + gabarito oficial. Nunca descarta a questão."""
    enun_loc, alts_loc = _parse_questao_local(texto_nativo)
    base = dict(bruta_ia or {})
    alts_ia = base.get("alternativas") if isinstance(base.get("alternativas"), dict) else {}
    usar_local = len(alts_loc) >= 4 and bool(enun_loc)
    if usar_local:
        base["enunciado"] = enun_loc
        base["alternativas"] = dict(alts_loc)
    else:
        if not str(base.get("enunciado") or "").strip() or (enun_loc and len(str(base.get("enunciado"))) < 0.6 * len(enun_loc)):
            base["enunciado"] = enun_loc or _refluir(str(texto_nativo or "").splitlines())
            base["texto_puro"] = True
        if len([v for v in alts_ia.values() if str(v).strip()]) < 4 and alts_loc:
            base["alternativas"] = dict(alts_loc)
    if len([v for v in (base.get("alternativas") or {}).values() if str(v).strip()]) < 4:
        # Último recurso: o aluno lê a questão no recorte original e marca a letra.
        base["alternativas"] = {L: f"Alternativa {L} (veja na questão original)" for L in _LETRAS_SIM}
        base["so_original"] = True
    correta_ia = _sim_letra(base.get("correta"))
    oficial = gab_oficial.get(num)
    anulada = oficial == "ANULADA"
    letras_ok = [L for L in _LETRAS_SIM if str((base.get("alternativas") or {}).get(L) or "").strip()]
    if oficial and not anulada:
        fonte = "oficial"
    elif anulada:
        fonte = "anulada"
    elif correta_ia:
        fonte = "ia"
    else:
        fonte = "pendente"
    base["correta"] = oficial if fonte == "oficial" else (correta_ia or (letras_ok[0] if letras_ok else "A"))
    if base["correta"] not in letras_ok:
        base["alternativas"] = dict(base.get("alternativas") or {})
        base["alternativas"][base["correta"]] = base["alternativas"].get(base["correta"]) or f"Alternativa {base['correta']} (veja na questão original)"
    base.setdefault("tema", "Prova importada")
    q = sim_normalizar_questao(base, embaralhar=False, manter_letras=True)
    if not q:
        return None
    q.update({"num": num, "correta_ia": correta_ia, "anulada": anulada, "fonte_gabarito": fonte})
    if usar_local or base.get("texto_puro"):
        q["texto_puro"] = True
    if base.get("so_original"):
        q["so_original"] = True
    return q


def sim_resumo_gabarito(prova):
    qs = sim_questoes(prova) if isinstance(prova, dict) and not isinstance(prova.get("questoes"), list) else (prova.get("questoes") or [])
    of = sum(1 for q in qs if q.get("fonte_gabarito") == "oficial")
    an = sum(1 for q in qs if q.get("anulada"))
    ia = sum(1 for q in qs if q.get("fonte_gabarito") == "ia")
    pend = sum(1 for q in qs if q.get("fonte_gabarito") == "pendente")
    man = sum(1 for q in qs if q.get("fonte_gabarito") == "manual")
    div = [q.get("num") for q in qs if q.get("fonte_gabarito") in ("oficial", "manual") and q.get("correta_ia") and q.get("correta_ia") != q.get("correta")]
    return {"total": len(qs), "oficial": of, "anuladas": an, "ia": ia, "pendentes": pend, "manual": man, "divergencias": div}


def sim_aplicar_gabarito(prova, gab):
    """Aplica um gabarito {num: letra|'ANULADA'} às questões do simulado e salva."""
    novas = []
    for q in sim_questoes(prova):
        q2 = dict(q)
        n = safe_int(q2.get("num"))
        v = gab.get(n)
        if v == "ANULADA":
            q2["anulada"], q2["fonte_gabarito"] = True, "anulada"
        elif v in _LETRAS_SIM:
            mudou = v != q.get("correta") or bool(q.get("anulada")) or q.get("fonte_gabarito") == "pendente"
            q2["anulada"] = False
            q2["correta"] = v
            if mudou:
                q2["fonte_gabarito"] = "manual"
            elif q.get("fonte_gabarito") == "anulada":
                q2["fonte_gabarito"] = "oficial"
            q2["alternativas"] = dict(q2.get("alternativas") or {})
            if v not in q2["alternativas"]:
                q2["alternativas"][v] = f"Alternativa {v} (veja na questão original)"
        novas.append(q2)
    return sim_atualizar_questoes(prova, novas)


def sim_painel_gabarito(prova, chave):
    """Resumo da importação + gabarito editável (sem mostrar as respostas até o aluno pedir)."""
    qs = sim_questoes(prova)
    r = sim_resumo_gabarito({"questoes": qs})
    st.markdown(f"<div class='rp7-cardhead'><b>Gabarito</b><span>{r['total']} questões</span></div>", unsafe_allow_html=True)
    linhas = []
    if r["oficial"] or r["manual"]:
        linhas.append(f"<div class='rp9-alert boa'><i></i><div><b>Gabarito oficial em {r['oficial'] + r['manual']} de {r['total']} questões</b><small>É ele que corrige o simulado.</small></div></div>")
    if r["anuladas"]:
        linhas.append(f"<div class='rp9-alert media'><i></i><div><b>{r['anuladas']} questão(ões) anulada(s)</b><small>Contam como acerto para todos, como na prova.</small></div></div>")
    if r["ia"]:
        linhas.append(f"<div class='rp9-alert media'><i></i><div><b>{r['ia']} questão(ões) sem gabarito oficial</b><small>A resposta foi indicada pela IA. Confira ou cole o gabarito abaixo.</small></div></div>")
    if r["pendentes"]:
        linhas.append(f"<div class='rp9-alert alta'><i></i><div><b>{r['pendentes']} questão(ões) sem gabarito</b><small>Cole o gabarito oficial abaixo para a correção ficar certa.</small></div></div>")
    if r["divergencias"]:
        linhas.append(f"<div class='rp9-alert alta'><i></i><div><b>A IA discordou do gabarito em {len(r['divergencias'])} questão(ões)</b>"
                      f"<small>Nº {', '.join(str(x) for x in r['divergencias'][:15])}{'…' if len(r['divergencias']) > 15 else ''}. Vale conferir: podem ser questões polêmicas ou recurso.</small></div></div>")
    if linhas:
        st.markdown("<div class='rp9-alerts'>" + "".join(linhas) + "</div>", unsafe_allow_html=True)
    with st.expander("Ver ou corrigir o gabarito (mostra as respostas)"):
        st.caption("Cole o gabarito oficial no formato 1-B, 2-C, 3-anulada… ou edite só as questões que quiser. As outras ficam como estão.")
        atual = " ".join(f"{q.get('num')}-{'anulada' if q.get('anulada') else ('?' if q.get('fonte_gabarito') == 'pendente' else q.get('correta'))}"
                         for q in qs if q.get("num"))
        txt = st.text_area("Gabarito", value=atual, height=110, key=f"{chave}_gab_txt")
        if st.button("Salvar gabarito", key=f"{chave}_gab_salvar", type="primary"):
            novo = gabarito_de_texto(txt, exigir_titulo=False)
            if not novo:
                st.error("Não reconheci nenhum par número-letra. Use, por exemplo: 1-B 2-C 3-anulada")
            else:
                sim_aplicar_gabarito(prova, novo)
                st.toast(f"Gabarito salvo ({len(novo)} questões).", icon="✅")
                st.rerun()
        tabela = [{"Nº": q.get("num") or i + 1,
                   "Gabarito": "Anulada" if q.get("anulada") else ("—" if q.get("fonte_gabarito") == "pendente" else q.get("correta")),
                   "Fonte": {"oficial": "Oficial", "manual": "Você", "anulada": "Oficial (anulada)", "pendente": "Falta"}.get(q.get("fonte_gabarito"), "IA"),
                   "IA indicou": q.get("correta_ia") or "—"} for i, q in enumerate(qs)]
        rp_tabela(pd.DataFrame(tabela), max_altura=360)


QUESTOES_POR_PARTE = 20


def sim_questoes(prova):
    """Questões de um simulado. Simulados novos guardam as questões em partes de 20 (evita o limite de 1 MiB
    por documento e deixa a lista de simulados leve); os antigos ainda têm tudo no próprio documento."""
    if not isinstance(prova, dict):
        return []
    if isinstance(prova.get("questoes"), list):
        return prova["questoes"]
    if isinstance(prova.get("_questoes"), list):
        return prova["_questoes"]
    pid, k = str(prova.get("id") or ""), safe_int(prova.get("partes"))
    if not pid or not k:
        return []
    refs = [db.collection("simulados_partes").document(f"{pid}_{i:03d}") for i in range(k)]
    partes = []
    for snap in db.get_all(refs):
        if snap.exists:
            d = snap.to_dict() or {}
            partes.append((safe_int(d.get("ordem")), d.get("questoes") or []))
    qs = [q for _, lote in sorted(partes, key=lambda x: x[0]) for q in lote]
    prova["_questoes"] = qs
    return qs


def _sim_gravar_partes(pid, questoes, partes_antigas=0):
    uid = str(st.session_state.user_id)
    lotes = [questoes[i:i + QUESTOES_POR_PARTE] for i in range(0, len(questoes), QUESTOES_POR_PARTE)] or [[]]
    ops = [lambda b, i=i, lote=lote: b.set(db.collection("simulados_partes").document(f"{pid}_{i:03d}"),
                                          {"usuario_id": uid, "prova_id": pid, "ordem": i, "questoes": lote})
           for i, lote in enumerate(lotes)]
    ops += [lambda b, i=i: b.delete(db.collection("simulados_partes").document(f"{pid}_{i:03d}"))
            for i in range(len(lotes), safe_int(partes_antigas))]
    _commit_em_lotes(ops)
    return len(lotes)


def _sim_campos_resumo(questoes):
    r = sim_resumo_gabarito({"questoes": questoes})
    return {"n": len(questoes), "com_imagem": sum(1 for q in questoes if q.get("imagem") or q.get("img_doc")),
            "gab_oficial": r["oficial"] + r["manual"], "gab_anuladas": r["anuladas"], "gab_ia": r["ia"], "gab_pendentes": r["pendentes"]}


def sim_atualizar_questoes(prova, novas):
    """Regrava as questões (em partes) e o resumo do simulado."""
    pid = str(prova["id"])
    k = _sim_gravar_partes(pid, novas, prova.get("partes"))
    campos = {"partes": k, **_sim_campos_resumo(novas)}
    if "questoes" in prova:
        campos["questoes"] = firestore.DELETE_FIELD  # simulado antigo passa para o formato em partes
    db_update("simulados_provas", "simulados_provas", pid, campos)
    prova.pop("questoes", None)
    prova.update({k_: v for k_, v in campos.items() if k_ != "questoes"})
    prova["_questoes"] = novas
    for p in st.session_state.dados.get("simulados_provas", []):
        if str(p.get("id")) == pid:
            p.pop("questoes", None)
            p["_questoes"] = novas
    return prova


def sim_salvar_questao(prova_id, idx, campos):
    """Atualiza uma única questão (ex.: comentário gerado pela IA depois)."""
    prova = next((p for p in st.session_state.dados.get("simulados_provas", []) if str(p.get("id")) == str(prova_id)), None)
    if not prova:
        return
    qs = [dict(q) for q in sim_questoes(prova)]
    if not (0 <= idx < len(qs)):
        return
    qs[idx].update(campos)
    if "questoes" in prova:
        sim_atualizar_questoes(prova, qs)
        return
    parte = idx // QUESTOES_POR_PARTE
    db.collection("simulados_partes").document(f"{prova_id}_{parte:03d}").update(
        {"questoes": qs[parte * QUESTOES_POR_PARTE:(parte + 1) * QUESTOES_POR_PARTE]})
    prova["_questoes"] = qs


def sim_salvar_prova(titulo, origem, questoes, imagens_temp=None):
    """Grava o simulado: metadados no documento principal, questões em partes e cada imagem em documento próprio."""
    uid = str(st.session_state.user_id)
    prova_ref = db.collection("simulados_provas").document()
    mapa_doc = {}
    usados = sorted({q.get("_img_tmp") for q in questoes if q.get("_img_tmp") is not None})
    if imagens_temp and usados:
        ops = []
        for i in usados:
            if not (0 <= i < len(imagens_temp)) or not imagens_temp[i]:
                continue
            ref = db.collection("simulados_imagens").document()
            ops.append(lambda b, ref=ref, img=imagens_temp[i]: b.set(ref, {"usuario_id": uid, "prova_id": prova_ref.id, "imagem_b64": img}))
            mapa_doc[i] = ref.id
        for i in range(0, len(ops), 12):  # ~12 imagens leves por envio (bem abaixo dos 10 MiB do Firestore)
            b = db.batch()
            for op in ops[i:i + 12]:
                op(b)
            b.commit()
    limpas = []
    for q in questoes[:300]:
        q2 = {k: v for k, v in q.items() if not str(k).startswith("_")}
        if q.get("_img_tmp") is not None:
            q2["img_doc"] = mapa_doc.get(q["_img_tmp"], "")
        limpas.append(q2)
    k = _sim_gravar_partes(prova_ref.id, limpas)
    doc = {"usuario_id": uid, "titulo": str(titulo or "Simulado").strip()[:90], "origem": origem, "partes": k,
           **_sim_campos_resumo(limpas), "criado_em": get_agora().strftime("%Y-%m-%d %H:%M:%S"),
           "tentativas": 0, "ultima_nota": None, "ultimas_erradas": []}
    prova_ref.set(doc)
    doc["id"] = prova_ref.id
    doc["_questoes"] = limpas
    st.session_state.setdefault("dados", {}).setdefault("simulados_provas", []).append(doc)
    return doc


def sim_excluir_prova(prova):
    pid = str(prova.get("id") or "")
    if not pid:
        return
    try:
        docs = db.collection("simulados_imagens").where(filter=FieldFilter("prova_id", "==", pid)).get()
        ops = [lambda b, r=d.reference: b.delete(r) for d in docs if str((d.to_dict() or {}).get("usuario_id")) == str(st.session_state.user_id)]
        ops += [lambda b, i=i: b.delete(db.collection("simulados_partes").document(f"{pid}_{i:03d}")) for i in range(safe_int(prova.get("partes")))]
        if ops:
            _commit_em_lotes(ops)
    except Exception:
        pass
    db_delete("simulados_provas", "simulados_provas", pid)


def sim_explicar_ia(q):
    """Comentário sob demanda (a importação não gasta tempo comentando todas as questões)."""
    client = get_ia_client()
    if not client:
        raise RuntimeError("IA não conectada")
    alts = "\n".join(f"{L}) {t}" for L, t in (q.get("alternativas") or {}).items())
    prompt = (PROMPT_TUTOR + "\n\nExplique esta questão de prova em até 6 frases, em português: por que a alternativa "
              f"{q.get('correta')} é a correta e o erro principal das outras. Se discordar do gabarito, diga isso com cuidado.\n\n"
              f"QUESTÃO:\n{q.get('enunciado', '')}\n\nALTERNATIVAS:\n{alts}\n\nGABARITO: {q.get('correta')}")
    r = chamar_ia(client, modelo=MODELO_TEXTO, messages=[{"role": "user", "content": prompt}], temperature=0.2, max_tokens=700)
    return (r.choices[0].message.content or "").strip()


def sim_imagem_b64(doc_id):
    """Busca uma imagem do simulado só quando a questão é aberta (cache curto na sessão)."""
    cache = st.session_state.setdefault("sim_img_cache", {})
    if doc_id in cache:
        return cache[doc_id]
    b64 = None
    try:
        snap = db.collection("simulados_imagens").document(str(doc_id)).get()
        if snap.exists:
            b64 = (snap.to_dict() or {}).get("imagem_b64")
    except Exception:
        b64 = None
    if len(cache) >= 12:
        cache.pop(next(iter(cache)))
    cache[doc_id] = b64
    return b64


def sim_mostrar_imagem(q, chave, altura=380):
    src, legenda = None, ""
    if q.get("imagem") in BANCO_IMAGENS_SIM:
        src = sim_url_banco(q["imagem"])
        legenda = f"{BANCO_IMAGENS_SIM[q['imagem']]['tipo']} · imagem de licença livre (Wikimedia Commons)"
    elif q.get("img_doc"):
        src = sim_imagem_b64(q["img_doc"])
        legenda = "Questão original da prova (toque para ampliar)" if q.get("tem_original") else "Imagem anexada ao simulado"
        if not src:
            st.caption("A imagem desta questão não foi encontrada.")
            return
        try:
            with Image.open(io.BytesIO(base64.b64decode(src))) as im_dim:
                altura = int(min(820, max(300, 760 * im_dim.height / max(1, im_dim.width))))
        except Exception:
            pass
    if not src:
        return
    if q.get("img_inline", True):
        render_imagem_zoom_seguro(src, chave=f"sim_{chave}", altura=altura)
        st.caption(legenda)
    else:
        with st.expander("Ver a questão como está na prova"):
            render_imagem_zoom_seguro(src, chave=f"simpg_{chave}", altura=altura)


def sim_iniciar(prova, modo="Prova", apenas_idx=None, dur_min=0):
    todas = list(sim_questoes(prova))
    idx = [i for i in (apenas_idx if apenas_idx is not None else range(len(todas))) if 0 <= safe_int(i) < len(todas)]
    if not idx:
        st.warning("Este simulado não tem questões para resolver.")
        return False
    st.session_state["sim_run"] = {
        "prova_id": prova.get("id"), "titulo": prova.get("titulo", "Simulado"),
        "questoes": [todas[safe_int(i)] for i in idx], "idx_orig": [safe_int(i) for i in idx],
        "respostas": {}, "marcadas": [], "atual": 0, "inicio": datetime.now(timezone.utc).isoformat(),
        "dur_min": safe_int(dur_min), "modo": modo, "finalizado": False, "salvo": False, "lancado": False,
    }
    st.session_state["sim_pausado"] = False
    st.session_state.pop("sim_conf_fim", None)
    return True


def _sim_timer(fim_ms):
    T = tokens()
    components.html(
        f"""<div id="t" style="font:600 22px/1.1 Geist,system-ui,sans-serif;text-align:right;color:{T['text']};font-variant-numeric:tabular-nums;padding-top:6px">--:--</div>
        <script>const f={int(fim_ms)};const el=document.getElementById('t');function u(){{const d=Math.max(0,f-Date.now());
        const h=Math.floor(d/3600000),m=Math.floor(d%3600000/60000),s=Math.floor(d%60000/1000);
        el.textContent=d<=0?'Tempo esgotado':(h?h+':':'')+String(m).padStart(2,'0')+':'+String(s).padStart(2,'0');
        el.style.color=d<300000?'{T['b_vermelho']}':'{T['text']}';}}u();setInterval(u,1000);</script>""", height=40)


def _sim_ir(j):
    run = st.session_state.get("sim_run")
    if run:
        run["atual"] = max(0, min(j, len(run["questoes"]) - 1))
        st.session_state.pop("sim_conf_fim", None)


def _sim_responder(i, letra):
    """Toque numa alternativa. Com 'Riscar' ligado, risca/desrisca; senão, seleciona.
    Modo Prova: a seleção já vale como resposta. Modo Estudo: a seleção só conta ao tocar em Responder."""
    run = st.session_state.get("sim_run")
    if not run or run.get("finalizado"):
        return
    if run.get("riscar"):
        risc = run.setdefault("riscadas", {}).setdefault(str(i), [])
        if letra in risc:
            risc.remove(letra)
        else:
            risc.append(letra)
            if run["respostas"].get(i) == letra and run.get("modo") != "Estudo":
                run["respostas"].pop(i, None)
            if run.setdefault("selecao", {}).get(i) == letra:
                run["selecao"].pop(i, None)
        return
    if letra in (run.get("riscadas", {}).get(str(i)) or []):
        run["riscadas"][str(i)].remove(letra)  # tocar numa riscada a devolve
    if run.get("modo") == "Estudo":
        if i in run["respostas"]:
            return  # já respondida: a primeira resposta vale
        sel = run.setdefault("selecao", {})
        if sel.get(i) == letra:
            sel.pop(i, None)
        else:
            sel[i] = letra
        return
    if run["respostas"].get(i) == letra:
        run["respostas"].pop(i, None)  # tocar de novo desmarca
    else:
        run["respostas"][i] = letra


def _sim_confirmar(i):
    """Botão Responder. Estudo: confirma e revela o gabarito; depois avança. Prova: avança (ou pede para finalizar na última)."""
    run = st.session_state.get("sim_run")
    if not run:
        return
    n = len(run["questoes"])
    if run.get("modo") == "Estudo" and i not in run["respostas"]:
        sel = (run.get("selecao") or {}).get(i)
        if not sel:
            st.toast("Escolha uma alternativa antes de responder.", icon="👆")
            return
        run["respostas"][i] = sel
        return
    if run.get("modo") != "Estudo" and i not in run["respostas"]:
        st.toast("Escolha uma alternativa antes de responder.", icon="👆")
        return
    if i < n - 1:
        run["atual"] = i + 1
    else:
        faltam = n - len(run["respostas"])
        if faltam or run.get("marcadas"):
            st.session_state["sim_conf_fim"] = True
        else:
            _sim_finalizar()


def _sim_fonte(delta):
    run = st.session_state.get("sim_run")
    if run:
        run["fonte"] = round(max(0.85, min(1.4, float(run.get("fonte", 1.0)) + delta)), 2)


def _sim_alternar(chave):
    run = st.session_state.get("sim_run")
    if run:
        run[chave] = not run.get(chave, chave == "ver_img")  # a imagem começa visível


def _sim_marcar(i):
    run = st.session_state.get("sim_run")
    if run:
        m = run.setdefault("marcadas", [])
        if i in m:
            m.remove(i)
        else:
            m.append(i)


def _sim_finalizar():
    run = st.session_state.get("sim_run")
    if run:
        run["finalizado"] = True
        run["fim"] = datetime.now(timezone.utc).isoformat()
    st.session_state.pop("sim_conf_fim", None)


def sim_tela_execucao():
    """Resolução do simulado, no padrão dos apps de questões: cabeçalho 'Questão N', barra de ferramentas,
    letra em quadrado ao lado do texto e barra inferior com '1 de 30', setas e Responder.
    Roda como fragmento: cada toque redesenha só esta área."""
    run = st.session_state.get("sim_run")
    if not run:
        return
    if run.get("finalizado"):
        sim_tela_resultado(run)
        return
    qs = run["questoes"]
    n = len(qs)
    fim_ms = None
    if run.get("dur_min"):
        fim_dt = datetime.fromisoformat(run["inicio"]) + timedelta(minutes=run["dur_min"])
        if datetime.now(timezone.utc) >= fim_dt:
            run["finalizado"] = True
            run["tempo_esgotado"] = True
            run["fim"] = fim_dt.isoformat()
            sim_tela_resultado(run)
            return
        fim_ms = fim_dt.timestamp() * 1000
    i = max(0, min(safe_int(run.get("atual")), n - 1))
    q = qs[i]
    resp = run["respostas"]
    marcadas = run.get("marcadas", [])
    estudo = run.get("modo") == "Estudo"
    riscadas = run.get("riscadas", {}).get(str(i)) or []
    selecionada = resp.get(i) if (not estudo or i in resp) else (run.get("selecao") or {}).get(i)
    revelar = estudo and i in resp
    T = tokens()
    css = [f".st-key-simq {{ --simf:{float(run.get('fonte', 1.0))}; }}"]

    # ---------- Cabeçalho: Questão N · mapa · finalizar ----------
    with _caixa("rprow_simhead"):
        h1, h2, h3 = st.columns([3.2, 0.8, 1.3])
        h1.markdown(f"<div class='simh-t'><b>Questão {i + 1}</b><span>{html.escape(run['titulo'])} · {len(resp)} de {n} respondidas</span></div>",
                    unsafe_allow_html=True)
        h2.button("Mapa", key="sim_mapa_btn", icon=":material/format_list_numbered:", on_click=_sim_alternar, args=("mapa",),
                  help="Mapa das questões", use_container_width=True, type="primary" if run.get("mapa") else "secondary")
        h3.button("Finalizar", key="sim_fim", use_container_width=True,
                  on_click=lambda: st.session_state.update(sim_conf_fim=True) if (n - len(resp) or marcadas) else _sim_finalizar())
    if fim_ms:
        _sim_timer(fim_ms)
    st.markdown(f"<div class='simh-prog'><i style='width:{len(resp) / n * 100 if n else 0:.1f}%'></i></div>", unsafe_allow_html=True)

    if st.session_state.get("sim_conf_fim"):
        em_branco = n - len(resp)
        with st.container(border=True):
            st.markdown(f"<div class='rp9-alert media'><i></i><div><b>Finalizar o simulado?</b><small>{em_branco} em branco"
                        f"{f' · {len(marcadas)} marcada(s) para revisar' if marcadas else ''}. Questões em branco contam como erro.</small></div></div>",
                        unsafe_allow_html=True)
            with _caixa("rprow_simconf"):
                f1, f2 = st.columns(2)
                f1.button("Sim, finalizar", key="sim_fim_ok", type="primary", on_click=_sim_finalizar, use_container_width=True)
                f2.button("Continuar resolvendo", key="sim_fim_cancel", on_click=lambda: st.session_state.pop("sim_conf_fim", None), use_container_width=True)

    # ---------- Mapa das questões (abre pelo ícone de lista) ----------
    if run.get("mapa"):
        with _caixa("simnav"):
            for j in range(n):
                st.button(str(j + 1), key=f"simnav_{j}", on_click=_sim_ir, args=(j,), type="primary" if j == i else "secondary")
                if j == i:
                    continue
                if j in resp:
                    if estudo:
                        cor = T["b_verde"] if sim_acertou(qs[j], resp[j]) else T["b_vermelho"]
                        css.append(f".st-key-simnav_{j} button{{background:color-mix(in srgb,{cor} 18%,var(--rp-surface))!important;border-color:{cor}!important}}")
                    else:
                        css.append(f".st-key-simnav_{j} button{{background:var(--rp-brand-soft)!important;border-color:var(--rp-brand)!important}}")
                if j in marcadas:
                    css.append(f".st-key-simnav_{j} button{{box-shadow:inset 0 -3px 0 {T['b_amarelo']}!important}}")
        st.markdown("<div class='ext-leg'><span><i style='background:var(--rp-brand)'></i>respondida</span>"
                    "<span><i style='background:var(--rp-b-amarelo)'></i>marcada para revisar</span></div>", unsafe_allow_html=True)

    # ---------- Ferramentas ----------
    with _caixa("simtools"):
        st.button("A−", key="sim_fmenos", on_click=_sim_fonte, args=(-0.08,), help="Diminuir letra")
        st.button("A+", key="sim_fmais", on_click=_sim_fonte, args=(0.08,), help="Aumentar letra")
        st.button("Riscar", key="sim_riscar", icon=":material/strikethrough_s:", on_click=_sim_alternar, args=("riscar",),
                  type="primary" if run.get("riscar") else "secondary", help="Ligado: tocar numa alternativa risca ou devolve")
        st.button("Marcada" if i in marcadas else "Marcar", key="sim_mark", icon=":material/bookmark:", on_click=_sim_marcar, args=(i,),
                  type="primary" if i in marcadas else "secondary", help="Marcar para revisar antes de finalizar")
        if q.get("img_doc") or q.get("imagem"):
            st.button("Imagem", key="sim_img_btn", icon=":material/image:", on_click=_sim_alternar, args=("ver_img",),
                      type="primary" if run.get("ver_img", True) else "secondary", help="Mostrar ou esconder a imagem / questão original")

    # ---------- Enunciado e alternativas ----------
    with _caixa("simq"):
        meta = " · ".join(x for x in [f"nº {q['num']} da prova" if q.get("num") else "", q.get("area"), q.get("tema")] if x and x != "Geral")
        if meta or i in marcadas:
            st.markdown(f"<div class='sim-meta'>{'<em>' + html.escape(meta) + '</em>' if meta else ''}{'<b>Marcada para revisar</b>' if i in marcadas else ''}</div>",
                        unsafe_allow_html=True)
        st.markdown(sim_md_enunciado(q))
        if run.get("ver_img", True):
            sim_mostrar_imagem(q, chave=f"{run.get('prova_id') or 'x'}_{run['idx_orig'][i] if i < len(run.get('idx_orig', [])) else i}")
        if run.get("riscar"):
            st.markdown("<div class='sim-riscar-aviso'>Modo riscar ligado: toque nas alternativas que quer eliminar.</div>", unsafe_allow_html=True)
        with _caixa(f"simalts_{i}"):
            for L, txt in q["alternativas"].items():
                st.button(f"**{L}**{_md_esc(txt)}", key=f"simopt_{i}_{L}", on_click=_sim_responder, args=(i, L),
                          use_container_width=True, disabled=revelar)
                k_ = f".st-key-simopt_{i}_{L}"
                if revelar and L == q["correta"] and not q.get("anulada"):
                    css.append(f"{k_} button p strong{{background:{T['b_verde']}!important;border-color:{T['b_verde']}!important;color:#fff!important}}"
                               f"{k_} button{{background:color-mix(in srgb,{T['b_verde']} 10%,transparent)!important}}")
                elif revelar and L == resp.get(i):
                    css.append(f"{k_} button p strong{{background:{T['b_vermelho']}!important;border-color:{T['b_vermelho']}!important;color:#fff!important}}"
                               f"{k_} button{{background:color-mix(in srgb,{T['b_vermelho']} 9%,transparent)!important}}")
                elif L == selecionada:
                    css.append(f"{k_} button p strong{{background:var(--rp-btn)!important;border-color:var(--rp-btn)!important;color:var(--rp-on-btn)!important}}"
                               f"{k_} button{{background:var(--rp-brand-soft)!important}}")
                if L in riscadas:
                    css.append(f"{k_} button p{{text-decoration:line-through;text-decoration-thickness:1.5px;opacity:.42}}")
        if revelar:
            ok = sim_acertou(q, resp[i])
            fonte_txt = {"oficial": "gabarito oficial", "manual": "seu gabarito", "anulada": "gabarito oficial"}.get(q.get("fonte_gabarito"), "indicada pela IA" if q.get("fonte_gabarito") == "ia" else "")
            titulo_fb = ("Questão anulada: conta como acerto" if q.get("anulada") else ("Você acertou" if ok else "Resposta: " + q["correta"])) + (f" · {fonte_txt}" if fonte_txt else "")
            st.markdown(f"<div class='rp9-alert {'boa' if ok else 'alta'}'><i></i><div><b>{titulo_fb}</b>"
                        f"<small>{html.escape(q.get('comentario') or 'Sem comentário ainda. Toque em “Explicar com IA”.')}</small></div></div>", unsafe_allow_html=True)
            if not q.get("comentario"):
                _sim_botao_explicar(run, i, "run")
    st.markdown("<style>" + "".join(css) + "</style>", unsafe_allow_html=True)

    # ---------- Barra inferior: 1 de 30 · ‹ · Responder · › ----------
    if estudo:
        rot_resp = ("Ver resultado" if i == n - 1 else "Próxima") if revelar else "Responder"
    else:
        rot_resp = "Responder" if i < n - 1 else "Responder e finalizar"
    with _caixa("simbar"):
        st.markdown(f"<div class='simbar-cont'>{i + 1} de {n}</div>", unsafe_allow_html=True)
        with _caixa("rprow_simbarbtn"):
            b1, b2, b3 = st.columns([1, 3.2, 1])
            b1.button("Anterior", key="sim_prev", icon=":material/chevron_left:", on_click=_sim_ir, args=(i - 1,), disabled=i == 0, use_container_width=True)
            b2.button(rot_resp, key="sim_responder", type="primary", on_click=_sim_confirmar, args=(i,), use_container_width=True)
            b3.button("Próxima", key="sim_next", icon=":material/chevron_right:", on_click=_sim_ir, args=(i + 1,), disabled=i == n - 1, use_container_width=True)


def _sim_botao_explicar(run, i, onde):
    """Comentário da IA só quando o aluno pede (deixa a importação rápida)."""
    if st.button("Explicar com IA", key=f"sim_expl_{onde}_{i}", icon=":material/auto_awesome:"):
        q = run["questoes"][i]
        try:
            with st.spinner("Escrevendo a explicação…"):
                txt = sim_explicar_ia(q)
        except Exception as e_x:
            mostrar_erro("Explicação", e_x)
            return
        if txt:
            q["comentario"] = txt
            orig = list(run.get("idx_orig") or [])
            if run.get("prova_id") and i < len(orig):
                try:
                    sim_salvar_questao(run["prova_id"], safe_int(orig[i]), {"comentario": txt})
                except Exception as e_s:
                    print(f"[sim] comentário não salvo: {e_s}")
            st.rerun()


def _sim_lancar_desempenho(run, destino):
    """Lança o resultado por tema no registro de Questões ou do Extensivo, gerando revisões pela % de acertos."""
    qs, resp = run["questoes"], run["respostas"]
    grupos = {}
    for i, q in enumerate(qs):
        tema = q.get("tema") or f"Simulado · {run['titulo'][:40]}"
        g = grupos.setdefault((q.get("area") or "Geral", tema), [0, 0])
        if sim_acertou(q, resp.get(i)):
            g[0] += 1
        else:
            g[1] += 1
    hoje_l = get_agora().date()
    uid = str(st.session_state.user_id)
    if destino == "Extensivo anual":
        col_q, st_q, col_r, st_r = "questoes_extensivo", "questoes_extensivo", "revisoes_extensivo", "revisoes_extensivo"
    else:
        col_q, st_q, col_r, st_r = "questoes_sessoes", "questoes", "revisoes", "revisoes"
    for (area, tema), (ac, er) in grupos.items():
        db_add(col_q, st_q, {"usuario_id": uid, "data": str(hoje_l), "area": area, "subtema": tema, "acertos": ac, "erros": er,
                             "conceito_chave": f"Simulado: {run['titulo'][:60]}", "origem": "simulado"})
        if ac + er:
            agendar_revisao_por_acerto(area, tema, ac / (ac + er) * 100, hoje_l, colecao=col_r, state_key=st_r)
    return len(grupos)


def sim_tela_resultado(run):
    qs, resp = run["questoes"], run["respostas"]
    n = len(qs)
    acertos = sum(1 for i, q in enumerate(qs) if sim_acertou(q, resp.get(i)))
    brancos = sum(1 for i, q in enumerate(qs) if i not in resp and not q.get("anulada"))
    erros = n - acertos - brancos
    pct = acertos / n * 100 if n else 0
    erradas_orig = [run["idx_orig"][i] for i, q in enumerate(qs) if not sim_acertou(q, resp.get(i)) and i < len(run.get("idx_orig", []))]

    if not run.get("salvo"):
        run["salvo"] = True
        try:
            db_add("simulados", "simulados", {"usuario_id": str(st.session_state.user_id), "instituicao": f"Simulado: {run['titulo'][:60]}",
                                              "ano": "", "data_realizacao": str(get_agora().date()), "nota_corte": 0,
                                              "minha_nota": round(pct, 1), "acertos": acertos, "total": n, "prova_id": run.get("prova_id") or ""})
            pid = run.get("prova_id")
            if pid:
                atual = next((p for p in st.session_state.dados.get("simulados_provas", []) if str(p.get("id")) == str(pid)), {})
                db_update("simulados_provas", "simulados_provas", str(pid), {
                    "ultima_nota": round(pct, 1), "tentativas": safe_int(atual.get("tentativas")) + 1,
                    "ultima_data": str(get_agora().date()), "ultimas_erradas": erradas_orig})
        except Exception as exc:
            mostrar_erro("Não foi possível salvar o resultado", exc)

    cor = cor_percentual_acerto(pct)
    try:
        dur = (datetime.fromisoformat(run.get("fim") or datetime.now(timezone.utc).isoformat()) - datetime.fromisoformat(run["inicio"])).total_seconds()
        tempo_txt = f"{int(dur // 60)} min {int(dur % 60):02d} s"
    except Exception:
        tempo_txt = "—"
    st.markdown(f"<div class='sim-score' style='--c:{cor}'><div><small>{html.escape(run['titulo'])}</small><b>{pct:.0f}%</b>"
                f"<span>{acertos} de {n} acertos · {nome_faixa(pct)}{' · tempo esgotado' if run.get('tempo_esgotado') else ''}</span></div></div>",
                unsafe_allow_html=True)
    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Acertos", acertos)
    m2.metric("Erros", erros)
    m3.metric("Em branco", brancos)
    m4.metric("Tempo", tempo_txt)

    por_area = {}
    for i, q in enumerate(qs):
        a = por_area.setdefault(q.get("area") or "Geral", [0, 0])
        a[0 if sim_acertou(q, resp.get(i)) else 1] += 1
    if len(por_area) > 1:
        st.markdown("<div class='rp-dash-section'>Por área</div>", unsafe_allow_html=True)
        rp_tabela_cor(pd.DataFrame([{"Área": a, "Questões": v[0] + v[1], "Acertos": v[0], "% Acertos": f"{v[0] / (v[0] + v[1]) * 100:.0f}%"}
                                    for a, v in sorted(por_area.items(), key=lambda kv: kv[1][0] / max(1, sum(kv[1])))]))

    with st.container(border=True):
        st.markdown("<div class='rp7-cardhead'><b>Levar para as revisões</b><span>cria sessões por tema e agenda a próxima revisão pela % de acertos</span></div>", unsafe_allow_html=True)
        if run.get("lancado"):
            st.caption(f"Resultado já lançado em {run.get('lancado_em', 'Questões')}.")
        else:
            l1, l2 = st.columns([2, 1])
            destino = l1.selectbox("Destino", ["Questões", "Extensivo anual"], key="sim_dest", label_visibility="collapsed")
            def _cb_lancar(dest):
                try:
                    k = _sim_lancar_desempenho(run, dest)
                    run["lancado"], run["lancado_em"] = True, dest
                    st.toast(f"{k} tema(s) lançados em {dest}, com revisões agendadas.", icon="📅")
                except Exception as exc:
                    mostrar_erro("Não foi possível lançar o resultado", exc)
            l2.button("Lançar resultado", key="sim_lancar", type="primary", use_container_width=True, on_click=_cb_lancar, args=(destino,))

    st.markdown("<div class='rp-dash-section'>Gabarito</div>", unsafe_allow_html=True)
    rs_g = sim_resumo_gabarito({"questoes": qs})
    partes_g = []
    if rs_g["oficial"]: partes_g.append(f"{rs_g['oficial']} pelo gabarito oficial")
    if rs_g["manual"]: partes_g.append(f"{rs_g['manual']} pelo gabarito que você informou")
    if rs_g["anuladas"]: partes_g.append(f"{rs_g['anuladas']} anulada(s), contadas como acerto")
    if rs_g["ia"]: partes_g.append(f"{rs_g['ia']} com resposta indicada pela IA")
    if partes_g:
        st.caption("Correção: " + "; ".join(partes_g) + ".")
    with st.expander("Gabarito completo e suas respostas", expanded=True):
        linhas_g = []
        for i, q in enumerate(qs):
            r_g = resp.get(i)
            linhas_g.append({"Nº": q.get("num") or i + 1, "Sua resposta": r_g or "—",
                             "Gabarito": "Anulada" if q.get("anulada") else q.get("correta"),
                             "% Acertos": "100%" if sim_acertou(q, r_g) else "0%",
                             "Fonte": {"oficial": "Oficial", "manual": "Você", "anulada": "Oficial"}.get(q.get("fonte_gabarito"), "IA" if q.get("fonte_gabarito") == "ia" else "Simulado")})
        df_g = pd.DataFrame(linhas_g)
        df_g["Resultado"] = ["Anulada" if q.get("anulada") else ("Certa" if sim_acertou(q, resp.get(i)) else ("Em branco" if resp.get(i) is None else "Errada")) for i, q in enumerate(qs)]
        rp_tabela_cor(df_g[["Nº", "Sua resposta", "Gabarito", "Resultado", "% Acertos", "Fonte"]], coluna="% Acertos", max_altura=420)

    st.markdown("<div class='rp-dash-section'>Correção</div>", unsafe_allow_html=True)
    filtro = st.radio("Mostrar", ["Erradas e em branco", "Todas", "Certas"], horizontal=True, key="sim_res_filtro", label_visibility="collapsed")
    for i, q in enumerate(qs):
        r_i = resp.get(i)
        certo = sim_acertou(q, r_i)
        if (filtro == "Certas" and not certo) or (filtro == "Erradas e em branco" and certo):
            continue
        rot = "⊘" if q.get("anulada") else ("✓" if certo else ("—" if r_i is None else "✗"))
        with st.expander(f"{rot}  Questão {i + 1}" + (f" (nº {q['num']})" if q.get("num") else "") + (f" · {q.get('tema')}" if q.get("tema") else "") + (" · anulada" if q.get("anulada") else "")):
            st.markdown(sim_md_enunciado(q))
            sim_mostrar_imagem(q, chave=f"res_{run.get('prova_id') or 'x'}_{i}", altura=320)
            linhas = []
            for L, t in q["alternativas"].items():
                cls = "ok" if L == q["correta"] else ("bad" if L == r_i else "")
                marca = " · sua resposta" if L == r_i else ""
                linhas.append(f"<div class='sim-alt {cls}'><b>{L}</b><span>{html.escape(t)}<em>{marca}</em></span></div>")
            st.markdown("".join(linhas), unsafe_allow_html=True)
            if q.get("comentario"):
                st.info(q["comentario"])
            else:
                _sim_botao_explicar(run, i, "res")
    if filtro == "Erradas e em branco" and acertos == n:
        st.success("Gabaritou! Nenhuma questão errada.")

    b1, b2, b3 = st.columns(3)
    base = {"id": run.get("prova_id"), "titulo": run["titulo"], "questoes": qs}
    mapa_orig = list(run.get("idx_orig") or range(n))

    def _refazer(indices, modo, dur):
        if sim_iniciar(base, modo, apenas_idx=indices, dur_min=dur):
            novo = st.session_state["sim_run"]
            novo["idx_orig"] = [mapa_orig[k] if k < len(mapa_orig) else k for k in novo["idx_orig"]]

    b1.button("Refazer tudo", key="sim_refazer", use_container_width=True, on_click=_refazer, args=(None, run.get("modo", "Prova"), run.get("dur_min", 0)))
    erradas_local = [i for i, q in enumerate(qs) if not sim_acertou(q, resp.get(i))]
    b2.button(f"Refazer só as erradas ({len(erradas_local)})", key="sim_refazer_err", use_container_width=True,
              disabled=not erradas_local, on_click=_refazer, args=(erradas_local, "Estudo", 0))
    if b3.button("Fechar", key="sim_fechar", type="primary", use_container_width=True):
        st.session_state.pop("sim_run", None)
        st.session_state["sim_pausado"] = False
        st.rerun()

# ==========================================
# FUNÇÕES GERAIS E DATA
# ==========================================
def get_agora(): 
    return datetime.now(timezone.utc) - timedelta(hours=3)

def hash_senha(senha):
    sal = os.urandom(16).hex()
    dk = hashlib.pbkdf2_hmac("sha256", str(senha).encode(), bytes.fromhex(sal), 200_000).hex()
    return f"pbkdf2${sal}${dk}"

def verificar_senha(senha, armazenado):
    """Aceita PBKDF2 novo e SHA-256 legado. Retorna (ok, precisa_migrar)."""
    armazenado = str(armazenado or "")
    if armazenado.startswith("pbkdf2$"):
        try:
            _, sal, dk = armazenado.split("$", 2)
            calc = hashlib.pbkdf2_hmac("sha256", str(senha).encode(), bytes.fromhex(sal), 200_000).hex()
            return hmac.compare_digest(calc, dk), False
        except Exception:
            return False, False
    legado = hashlib.sha256(str(senha).encode()).hexdigest()
    return (bool(armazenado) and hmac.compare_digest(legado, armazenado)), True

def hash_token(token):
    """O token de "manter conectado" é guardado só como hash (um vazamento do banco não dá acesso às contas)."""
    return hashlib.sha256(("rp-sessao:" + str(token or "")).encode()).hexdigest()

def problema_senha(senha):
    """Política para senhas novas. Contas existentes continuam entrando com a senha que já têm."""
    senha = str(senha or "")
    if len(senha) < 8:
        return "A senha precisa ter pelo menos 8 caracteres."
    if senha.isdigit() or senha.isalpha():
        return "Use letras e números na senha."
    return None

MAX_FALHAS_LOGIN = 6
BLOQUEIO_MIN = 15
SESSAO_DIAS = 30

def _login_bloqueado(dados):
    ate = str((dados or {}).get("bloqueado_ate") or "")
    try:
        return bool(ate) and datetime.fromisoformat(ate) > datetime.now(timezone.utc)
    except Exception:
        return False

def _registrar_falha_login(doc_id, dados):
    falhas = safe_int((dados or {}).get("falhas_login")) + 1
    upd = {"falhas_login": falhas}
    if falhas >= MAX_FALHAS_LOGIN:
        upd = {"falhas_login": 0, "bloqueado_ate": (datetime.now(timezone.utc) + timedelta(minutes=BLOQUEIO_MIN)).isoformat()}
    try:
        db.collection("usuarios").document(doc_id).update(upd)
    except Exception:
        pass

def _nome_chave(nome):
    t = unicodedata.normalize("NFKD", str(nome or "")).encode("ascii", "ignore").decode("ascii")
    return re.sub(r"\s+", " ", t).strip().casefold()

NOMES_ADMIN = {"joao", "joao victor"}
def is_super_admin(nome):
    try:
        ids = [x.strip() for x in str(st.secrets.get("ADMIN_IDS", "")).split(",") if x.strip()]
        if ids: return str(st.session_state.get("user_id", "")) in ids
    except Exception: pass
    return _nome_chave(nome) in NOMES_ADMIN

@lru_cache(maxsize=8192)
def _parse_data_str_cached(d_str):
    """Parser de datas puro e cacheado. Devolve None quando não reconhece a data:
    o "hoje" de reserva é decidido fora do cache (senão ficava congelado no dia em que o servidor subiu)."""
    if not d_str:
        return None
    d_str = str(d_str).strip()[:10]
    if len(d_str) == 10:
        if d_str[4] == '-' and d_str[7] == '-':
            try: return date(int(d_str[0:4]), int(d_str[5:7]), int(d_str[8:10]))
            except Exception: pass
        elif d_str[2] == '/' and d_str[5] == '/':
            try: return date(int(d_str[6:10]), int(d_str[3:5]), int(d_str[0:2]))
            except Exception: pass
    try:
        if '-' in d_str:
            parts = d_str.split('-')
            if len(parts[0]) == 4: return datetime.strptime(d_str, "%Y-%m-%d").date()
            return datetime.strptime(d_str, "%d-%m-%Y").date()
        if '/' in d_str:
            parts = d_str.split('/')
            if len(parts[0]) == 4: return datetime.strptime(d_str, "%Y/%m/%d").date()
            return datetime.strptime(d_str, "%d/%m/%Y").date()
    except Exception:
        pass
    return None

def parse_data(d):
    if not d: return get_agora().date()
    if isinstance(d, datetime): return d.date()
    if isinstance(d, date): return d
    convertido = _parse_data_str_cached(str(d))
    return convertido if convertido is not None else get_agora().date()

def formatar_data_br(d):
    if not d: return "-"
    try: return parse_data(d).strftime("%d/%m/%Y")
    except: return "-"

def safe_int(valor):
    try: return int(float(valor)) if valor else 0
    except: return 0

_RE_TAG_PERIGOSA = re.compile(r"<\s*(script|style|iframe|object|embed|form|input|button|textarea|select|link|meta|base|svg|math)\b[^>]*>.*?<\s*/\s*\1\s*>|<\s*/?\s*(script|style|iframe|object|embed|form|input|button|textarea|select|link|meta|base|svg|math)\b[^>]*>", re.I | re.S)
_RE_ATR_EVENTO = re.compile(r"\s+on[a-z]+\s*=\s*(\"[^\"]*\"|'[^']*'|[^\s>]+)", re.I)
_RE_URL_PERIGOSA = re.compile(r"(href|src|action|formaction|xlink:href)\s*=\s*([\"']?)\s*(javascript|vbscript|data:text/html)[^\"'>\s]*\2", re.I)

def sanitizar_html_nota(conteudo):
    """Mantém a formatação das anotações (markdown, negrito, cores, listas, tabelas)
    e remove o que pode executar código: <script>, iframes, formulários, on*= e javascript:."""
    txt = str(conteudo or "")
    if "<" not in txt:
        return txt
    anterior = None
    while anterior != txt:  # repete para pegar tags aninhadas/quebradas de propósito
        anterior = txt
        txt = _RE_TAG_PERIGOSA.sub("", txt)
        txt = _RE_ATR_EVENTO.sub("", txt)
        txt = _RE_URL_PERIGOSA.sub(r'\1="#"', txt)
    return txt

def limpar_texto(texto):
    if not texto: return "Sem título"
    return re.sub(r'^[A-Za-z0-9_-]{10,40}\s*\|\s*', '', str(texto)).strip()

def normalizar_area(valor, mapa_aulas=None):
    """Normaliza nomes e códigos antigos de área para os nomes oficiais do app."""
    if valor is None:
        return "Geral"
    raw = str(valor).strip()
    if not raw:
        return "Geral"
    # IDs de aulas antigas: resolve primeiro pelo documento relacionado.
    if mapa_aulas and raw in mapa_aulas:
        aula = mapa_aulas.get(raw, {})
        candidato = aula.get("area") or aula.get("especialidade") or aula.get("materia")
        if candidato:
            return _normalizar_area_texto(str(candidato).strip())
    return _normalizar_area_texto(raw)


@lru_cache(maxsize=4096)
def _normalizar_area_texto(raw):
    if not raw:
        return "Geral"
    limpo = limpar_texto(raw)
    chave = re.sub(r"[^a-z0-9]+", "", limpo.casefold())
    aliases = {
        "clinicamedica": "Clínica Médica", "cm": "Clínica Médica", "clinica": "Clínica Médica",
        "cirurgiageral": "Cirurgia Geral", "cg": "Cirurgia Geral", "cirurgia": "Cirurgia Geral",
        "pediatria": "Pediatria", "ped": "Pediatria", "peds": "Pediatria",
        "ginecologiaeobstetricia": "Ginecologia e Obstetrícia", "ginecologiaobstetricia": "Ginecologia e Obstetrícia",
        "go": "Ginecologia e Obstetrícia", "gineco": "Ginecologia e Obstetrícia", "obstetricia": "Ginecologia e Obstetrícia",
        "medicinapreventiva": "Medicina Preventiva", "preventiva": "Medicina Preventiva", "mp": "Medicina Preventiva",
        "geral": "Geral", "medicinageral": "Geral"
    }
    if chave in aliases:
        return aliases[chave]
    for area in AREAS_MED:
        if limpo.casefold() == area.casefold() or area.casefold() in limpo.casefold():
            return area
    # Códigos/IDs técnicos não vazam para a interface.
    if re.fullmatch(r"[A-Za-z0-9_-]{6,64}", limpo):
        return "Geral"
    return limpo or "Geral"

def resolver_area_grafico(valor, mapa_aulas=None):
    return normalizar_area(valor, mapa_aulas)

def cor_area(valor, mapa_aulas=None):
    return CORES_AREAS.get(normalizar_area(valor, mapa_aulas), CORES_AREAS["Geral"])

def normalizar_tema_comparacao(valor):
    """Normaliza temas apenas para identificar uma aula correspondente no cronograma."""
    txt = limpar_texto(valor or "")
    txt = unicodedata.normalize("NFKD", txt).encode("ascii", "ignore").decode("ascii")
    txt = re.sub(r"[^a-z0-9]+", " ", txt.casefold())
    return re.sub(r"\s+", " ", txt).strip()

def remover_aula_do_cronograma(area_aula, tema_aula):
    """Remove do cronograma a meta correspondente à aula recém-registrada."""
    tema_ref = normalizar_tema_comparacao(tema_aula)
    if not tema_ref:
        return 0
    removidos = []
    area_ref = normalizar_area(area_aula, mapa_aulas)
    for item in list(st.session_state.dados.get("cronogramas", [])):
        if bool(item.get("concluido")):
            continue
        tema_crono = normalizar_tema_comparacao(item.get("tema"))
        area_crono = normalizar_area(item.get("materia"), mapa_aulas)
        if not tema_crono:
            continue
        mesma_area = area_crono == area_ref or area_crono == "Geral" or area_ref == "Geral"
        # Aceita correspondência exata ou quando um tema é versão expandida do outro.
        # Temas curtos ("IVAS", "Choques") só valem se forem iguais: antes "Choque" apagava
        # do cronograma também "Choque séptico", "Choques no trauma" etc.
        menor = min(len(tema_crono), len(tema_ref))
        contido = (tema_crono in tema_ref or tema_ref in tema_crono) and menor >= 14
        mesmo_tema = tema_crono == tema_ref or contido
        if mesma_area and mesmo_tema:
            tid = str(item.get("id", "")).strip()
            if tid:
                db.collection("cronogramas").document(tid).delete()
                removidos.append(tid)
    if removidos:
        st.session_state.dados["cronogramas"] = [
            x for x in st.session_state.dados.get("cronogramas", [])
            if str(x.get("id", "")) not in set(removidos)
        ]
    return len(removidos)

@st.cache_data(ttl=30, max_entries=300, show_spinner=False)
def get_user_docs(collection_name, user_id):
    """Busca os documentos do usuário. Falhas de leitura nunca são convertidas em lista vazia."""
    ultimo_erro = None
    for tentativa in range(2):
        try:
            docs = db.collection(collection_name).where(
                filter=FieldFilter("usuario_id", "==", str(user_id))
            ).get()
            return [{"id": d.id, **(d.to_dict() or {})} for d in docs]
        except Exception as erro:
            ultimo_erro = erro
            if tentativa == 0:
                time.sleep(0.4)
    # Importante: lançar o erro evita que uma falha temporária pareça significar
    # que o usuário não tem registros. Exceções não são armazenadas como resultado
    # válido do cache do Streamlit.
    raise RuntimeError(
        f"Não foi possível carregar a coleção '{collection_name}' do Firestore."
    ) from ultimo_erro

def carregar_dados_usuario_em_paralelo(user_id):
    """Carrega as coleções em paralelo. Se alguma leitura falhar, não retorna dados parciais como se fossem completos."""
    mapa = {
        "aulas": "aulas",
        "revisoes": "revisoes",
        "flashcards": "flashcards",
        "questoes": "questoes_sessoes",
        "simulados": "simulados",
        "focus": "focus_sessoes",
        "materiais": "materiais",
        "cronogramas": "cronogramas",
        "anotacoes": "anotacoes",
        "questoes_hiit": "questoes_hiit",
        "revisoes_hiit": "revisoes_hiit",
        "anotacoes_hiit": "anotacoes_hiit",
        "flashcards_hiit": "flashcards_hiit",
        "revisoes_finais": "revisoes_finais",
        "questoes_extensivo": "questoes_extensivo",
        "revisoes_extensivo": "revisoes_extensivo",
        "simulados_provas": "simulados_provas",
    }
    resultado = {}
    falhas = []
    with ThreadPoolExecutor(max_workers=min(8, len(mapa))) as executor:
        futuros = {
            executor.submit(get_user_docs, colecao, user_id): (chave, colecao)
            for chave, colecao in mapa.items()
        }
        for futuro in as_completed(futuros):
            chave, colecao = futuros[futuro]
            try:
                resultado[chave] = futuro.result()
            except Exception as erro:
                falhas.append(f"{colecao}: {erro}")
    if falhas:
        # Não devolver coleções vazias para consultas que falharam: isso poderia
        # sobrescrever o estado válido da sessão e fazer os dados parecerem perdidos.
        raise RuntimeError("Falha ao carregar dados do Firestore — " + " | ".join(falhas))
    return resultado


def extrair_cronograma_pdf_textual_rf(pdf_bytes):
    """Extrai diretamente um cronograma PDF que possui texto nativo.

    A estrutura usada pelo cronograma final é: data/dia -> TEMA PRINCIPAL ->
    ÁREA COMPLEMENTAR -> GIRO NOTURNO. Quando essa estrutura existe no texto
    do PDF, não usamos visão da IA: isso preserva 100% da ordem e evita que a
    IA misture colunas/dias ou corte a resposta por limite de tokens.
    Retorna (tarefas, encontrou_estrutura).
    """
    if fitz is None:
        return [], False
    try:
        doc = fitz.open(stream=pdf_bytes, filetype="pdf")
    except Exception:
        return [], False

    try:
        texto = "\n".join((pg.get_text("text") or "") for pg in doc)
    finally:
        doc.close()

    texto = texto.replace("\x00", " ")
    texto = re.sub(r"\bPágina\s+\d+\b", " ", texto, flags=re.I)
    texto = re.sub(r"[ \t]+", " ", texto)

    dias = r"(?:Segunda-feira|Terça-feira|Quarta-feira|Quinta-feira|Sexta-feira|Sábado|Domingo)"
    padrao_data = re.compile(
        r"(?m)^\s*(" + dias + r")\s+[—-]\s+(\d{2}/\d{2}/\d{4})(?:[^\n]*)\n"
    )
    marcadores = list(padrao_data.finditer(texto))
    if not marcadores:
        return [], False

    aliases_area = {
        "g.o": "Ginecologia e Obstetrícia",
        "go": "Ginecologia e Obstetrícia",
        "gineco": "Ginecologia e Obstetrícia",
        "ginecologia e obstetrícia": "Ginecologia e Obstetrícia",
        "clínica": "Clínica Médica",
        "clinica": "Clínica Médica",
        "clínica médica": "Clínica Médica",
        "clinica medica": "Clínica Médica",
        "cirurgia": "Cirurgia Geral",
        "cirurgia geral": "Cirurgia Geral",
        "pediatria": "Pediatria",
        "preventiva": "Medicina Preventiva",
        "medicina preventiva": "Medicina Preventiva",
    }

    def limpar_bloco(valor):
        valor = re.sub(r"\s+", " ", valor or "").strip()
        valor = re.sub(r"^[-–—:]+\s*", "", valor)
        return valor.strip()

    def extrair_secao(bloco, inicio, proximo):
        pad = re.compile(
            r"\b" + inicio + r"\s*:\s*(.*?)(?=\n\s*" + proximo + r"\s*:|\Z)",
            flags=re.I | re.S,
        )
        m = pad.search(bloco)
        if not m:
            return ""
        valor = limpar_bloco(m.group(1))
        valor = re.split(r"\s*└\s*O que estudar\s*:", valor, maxsplit=1, flags=re.I)[0]
        return limpar_bloco(valor)

    def extrair_giro(bloco):
        m = re.search(
            r"\bGIRO\s+NOTURNO(?:\s*\([^)]*\))?\s*:\s*(.*?)(?=\n\s*" + dias + r"\s+[—-]|\Z)",
            bloco,
            flags=re.I | re.S,
        )
        return limpar_bloco(m.group(1)) if m else ""

    tarefas = []
    for idx, cab in enumerate(marcadores):
        fim = marcadores[idx + 1].start() if idx + 1 < len(marcadores) else len(texto)
        bloco = texto[cab.end():fim]
        dia = cab.group(1).strip()
        data = cab.group(2).strip()

        secoes = [
            ("principal", "TEMA PRINCIPAL", "ÁREA COMPLEMENTAR", "vermelho"),
            ("complementar", "ÁREA COMPLEMENTAR", "GIRO NOTURNO", "laranja"),
        ]
        for tipo, inicio, proximo, cor in secoes:
            valor = extrair_secao(bloco, inicio, proximo)
            if not valor:
                continue
            area = "Geral"
            m_area = re.search(r"\(([^()]*)\)\s*$", valor)
            if m_area:
                area_raw = limpar_bloco(m_area.group(1)).casefold()
                area = aliases_area.get(area_raw, "Geral")
                valor = limpar_bloco(re.sub(r"\s*\([^()]*\)\s*$", "", valor))
            tarefas.append({
                "materia": area,
                "tema": valor,
                "cor": cor,
                "data": data,
                "dia": dia,
                "tipo_cronograma": tipo,
            })

        giro = extrair_giro(bloco)
        if giro:
            tarefas.append({
                "materia": "Geral",
                "tema": giro.rstrip(". "),
                "cor": "verde",
                "data": data,
                "dia": dia,
                "tipo_cronograma": "giro",
            })

    # Só considera o parser confiável quando encontrou a estrutura diária esperada.
    esperado_minimo = max(1, len(marcadores) * 2)
    return tarefas, len(marcadores) >= 2 and len(tarefas) >= esperado_minimo


MENU_COLECOES = {
    "🏠 Dashboard": ["aulas", "revisoes", "questoes", "questoes_hiit", "revisoes_hiit", "flashcards", "flashcards_hiit", "simulados", "focus", "cronogramas", "revisoes_finais", "questoes_extensivo", "revisoes_extensivo"],
    "📘 Extensivo Anual": ["questoes_extensivo", "revisoes_extensivo", "aulas"],
    "🩻 Simulados": ["simulados", "simulados_provas", "materiais", "questoes", "revisoes", "questoes_extensivo", "revisoes_extensivo", "aulas"],
    "☰ Menu": [],
    "🗓️ Cronograma IA": ["cronogramas", "aulas"],
    "🧠 Revisão Final": ["revisoes_finais", "aulas"],
    "⚡ Revisão HIIT": ["questoes_hiit", "revisoes_hiit", "anotacoes_hiit", "flashcards_hiit", "aulas"],
    "🎯 Questões": ["questoes", "revisoes", "aulas"],
    "📚 Registro de Aulas": ["aulas"],
    "📝 Anotações Rápidas": ["anotacoes", "aulas"],
    "📅 Agenda de Revisões": ["revisoes", "questoes", "aulas"],
    "✨ AI Tutor & Flashcards": ["flashcards", "anotacoes", "flashcards_hiit", "anotacoes_hiit"],
    "📁 Materiais e Simulados": ["materiais", "simulados"],
    "📍 GPS da Aprovação": ["aulas", "questoes", "revisoes", "simulados", "focus"],
    "⏱️ Modo Foco": ["focus"],
    "⚙️ Configurações": [],
    "📱 Instalar App": [],
    "👑 Admin": [],
}

def garantir_dados_menu(user_id, menu):
    """Carrega somente o que a tela atual realmente usa.
    Isso reduz o pico de rede/CPU e evita que abrir uma tela espere por
    coleções que pertencem a outras áreas do aplicativo.
    """
    dados = st.session_state.setdefault("dados", {})
    carregados = st.session_state.setdefault("colecoes_carregadas", set())
    chaves = MENU_COLECOES.get(menu, [])
    faltantes = [k for k in chaves if k not in carregados]
    if not faltantes:
        return
    mapa_db = {
        "questoes": "questoes_sessoes", "focus": "focus_sessoes",
        "aulas": "aulas", "revisoes": "revisoes", "flashcards": "flashcards",
        "simulados": "simulados", "materiais": "materiais", "cronogramas": "cronogramas",
        "revisoes_finais": "revisoes_finais",
        "anotacoes": "anotacoes", "questoes_hiit": "questoes_hiit",
        "revisoes_hiit": "revisoes_hiit", "anotacoes_hiit": "anotacoes_hiit",
        "flashcards_hiit": "flashcards_hiit",
        "questoes_extensivo": "questoes_extensivo", "revisoes_extensivo": "revisoes_extensivo",
        "simulados_provas": "simulados_provas",
    }
    carregando = {k: mapa_db[k] for k in faltantes}
    with ThreadPoolExecutor(max_workers=min(5, len(carregando))) as executor:
        futuros = {executor.submit(get_user_docs, colecao, user_id): chave for chave, colecao in carregando.items()}
        for futuro in as_completed(futuros):
            chave = futuros[futuro]
            try:
                dados[chave] = futuro.result()
                carregados.add(chave)
            except Exception:
                # Não marca como carregada: a próxima interação tenta de novo.
                dados.setdefault(chave, [])
                st.toast(f"Não foi possível carregar '{chave}'. Tente 'Sincronizar'.", icon="⚠️")

_RE_COR_HEX = re.compile(r"^#(?:[0-9a-fA-F]{3}|[0-9a-fA-F]{6})$")

def _cor_valida(cor, reserva="#7B7B86"):
    """Só aceita cor em hexadecimal; registros antigos com valor estranho caem na cor de reserva."""
    cor = str(cor or "").strip()
    return cor if _RE_COR_HEX.match(cor) else reserva


def nav_linha(titulo_html, k_prev, k_next, ao_voltar, ao_avancar, dica=("Anterior", "Próximo")):
    """Linha ‹ título › que não empilha no celular (setas fixas nas laterais)."""
    with _caixa(f"rprow_nav_{k_prev}"):
        c1, c2, c3 = st.columns([1, 4, 1], vertical_alignment="center")
        c1.button("", key=k_prev, icon=":material/chevron_left:", on_click=ao_voltar, help=dica[0], use_container_width=True)
        c2.markdown(titulo_html, unsafe_allow_html=True)
        c3.button("", key=k_next, icon=":material/chevron_right:", on_click=ao_avancar, help=dica[1], use_container_width=True)


def nav_mes(k_mes, k_ano, k_prev, k_next):
    """Navegação de mês para os calendários (estado em session_state[k_mes]/[k_ano])."""
    def _mover(delta):
        m = st.session_state[k_mes] + delta
        a = st.session_state[k_ano]
        if m < 1:
            m, a = 12, a - 1
        elif m > 12:
            m, a = 1, a + 1
        st.session_state[k_mes], st.session_state[k_ano] = m, a
    nav_linha(f"<div class='rp8-month'>{MESES_PT[st.session_state[k_mes]]} {st.session_state[k_ano]}</div>",
              k_prev, k_next, lambda: _mover(-1), lambda: _mover(1), ("Mês anterior", "Próximo mês"))


def _calendario_grade_html(eventos_por_dia, ano, mes, max_por_dia=4):
    """Calendário mensal em grade (div + CSS do app). eventos_por_dia: {dia: [(texto, dica, cor_hex), ...]}.
    Mostra até `max_por_dia` itens por dia; o resto vira "+N" com a lista completa na dica."""
    hoje_cal = get_agora().date()
    partes = ["<div class='rpcal-wrap'><div class='rpcal'>"]
    for i_sem, dia_sem in enumerate(["Seg", "Ter", "Qua", "Qui", "Sex", "Sáb", "Dom"]):
        partes.append(f"<div class='rpcal-wd{' rpcal-we' if i_sem >= 5 else ''}'>{dia_sem}</div>")
    for semana in calendar.monthcalendar(ano, mes):
        for i_sem, dia in enumerate(semana):
            if dia == 0:
                partes.append("<div class='rpcal-d rpcal-out'></div>")
                continue
            evs = eventos_por_dia.get(dia, [])
            classes = "rpcal-d"
            if i_sem >= 5: classes += " rpcal-we"
            if evs: classes += " rpcal-has"
            if date(ano, mes, dia) == hoje_cal: classes += " rpcal-today"
            elif date(ano, mes, dia) < hoje_cal: classes += " rpcal-past"
            cont = f"<span class='rpcal-c'>{len(evs)}</span>" if len(evs) > 1 else ""
            partes.append(f"<div class='{classes}'><div class='rpcal-n'><b>{dia}</b>{cont}</div>")
            for texto, dica, cor in evs[:max_por_dia]:
                partes.append(f"<div class='rpcal-ev' style='--c:{_cor_valida(cor)}' title='{html.escape(dica, quote=True)}'>{html.escape(texto)}</div>")
            if len(evs) > max_por_dia:
                resto = evs[max_por_dia:]
                dica_resto = html.escape("\n".join(t for t, _d, _c in resto), quote=True)
                bolinhas = "".join(f"<i style='--c:{_cor_valida(c)}'></i>" for _t, _d, c in resto[:6])
                partes.append(f"<div class='rpcal-more' title='{dica_resto}'>{bolinhas}<span>+{len(resto)} mais</span></div>")
            partes.append("</div>")
    partes.append("</div></div>")
    # No celular a grade fica apertada: mostra uma lista só com os dias que têm itens (todos os itens, sem corte).
    nomes_sem = ["Seg", "Ter", "Qua", "Qui", "Sex", "Sáb", "Dom"]
    lista = ["<div class='rpcal-list'>"]
    for dia in sorted(eventos_por_dia):
        evs = eventos_por_dia[dia]
        if not evs: continue
        dt = date(ano, mes, dia)
        lista.append(f"<div class='rpcal-li{' rpcal-today' if dt == hoje_cal else ''}'><div class='rpcal-lid'><b>{dia:02d}</b><span>{nomes_sem[dt.weekday()]}</span></div><div class='rpcal-lie'>")
        for texto, dica, cor in evs:
            lista.append(f"<div class='rpcal-ev' style='--c:{_cor_valida(cor)}' title='{html.escape(dica, quote=True)}'>{html.escape(texto)}</div>")
        lista.append("</div></div>")
    if len(lista) == 1:
        lista.append("<div class='rpcal-vazio'>Nada agendado neste mês.</div>")
    lista.append("</div>")
    return "".join(partes) + "".join(lista)


def gerar_calendario_html(aulas_lista, ano, mes):
    eventos = {}
    for a in aulas_lista:
        d = parse_data(a.get('data_aula'))
        if d.year == ano and d.month == mes:
            tema = limpar_texto(a.get('tema', ''))
            area = normalizar_area(a.get('area'), mapa_aulas)
            eventos.setdefault(d.day, []).append((tema, f"{tema} · {area}", cor_area(area)))
    return _calendario_grade_html(eventos, ano, mes)


def gerar_calendario_revisoes_html(revisoes_lista, ano, mes):
    eventos = {}
    for r in revisoes_lista:
        d = parse_data(r.get('data_agendada_obj') if 'data_agendada_obj' in r else r.get('data_agendada'))
        if not (d and d.year == ano and d.month == mes):
            continue
        tema_exibicao = limpar_texto(r.get('tema', ''))
        cor_reserva = cor_area(r.get('area'), mapa_aulas)
        cor_evento = _cor_valida(r.get('cor_percentual'), cor_reserva)
        ciclo_evento = str(r.get('ciclo', ''))
        # A Revisão Final sempre calcula a cor e o nome pela % de acertos,
        # mesmo que o registro antigo não tenha esses campos salvos.
        if ciclo_evento == 'Revisão Final' and r.get('percentual') is not None:
            try:
                pct_evento = float(str(r.get('percentual')).replace('%', '').replace(',', '.'))
            except (TypeError, ValueError):
                pct_evento = 0.0
            if pct_evento > 80: faixa_evento = 'Domínio'
            elif pct_evento >= 70: faixa_evento = 'Consolidação'
            elif pct_evento >= 60: faixa_evento = 'Atenção'
            else: faixa_evento = 'Recuperação'
            cor_evento = cor_percentual_acerto(pct_evento)
            dica = f"{faixa_evento}: {tema_exibicao} · {pct_evento:.1f}%"
            texto = f"{tema_exibicao} · {pct_evento:.0f}%"
        else:
            dica = f"{tema_exibicao} ({ciclo_evento})" if ciclo_evento else tema_exibicao
            texto = tema_exibicao
        eventos.setdefault(d.day, []).append((texto, dica, cor_evento))
    return _calendario_grade_html(eventos, ano, mes)

def render_hiit_note_format_toolbar():
    """Barra de edição exclusiva do Caderno HIIT. Não altera o editor das outras telas."""
    toolbar_html = """
    <div class="hiit-note-toolbar">
        <div class="hiit-note-toolbar-title">Formatar</div>
        <button class="hiit-fmt" data-t1="**" data-t2="**" title="Negrito"><b>B</b></button>
        <button class="hiit-fmt" data-t1="<u>" data-t2="</u>" title="Sublinhado"><u>U</u></button>
        <button class="hiit-fmt hiit-fmt-wide" data-t1="<mark>" data-t2="</mark>" title="Destacar">🖍️ Destacar</button>
        <button class="hiit-fmt hiit-fmt-wide" data-t1="\\n- " data-t2="" title="Criar tópico">• Tópico</button>
        <span class="hiit-note-toolbar-hint">Selecione um trecho para formatar</span>
    </div>
    <script>
    (() => {
      const doc = window.parent.document;
      function getEditor() {
        const areas = doc.querySelectorAll('textarea');
        for (const ta of areas) {
          const label = ta.getAttribute('aria-label') || '';
          if (label === 'Anotação / Tópicos Chaves') return ta;
        }
        return null;
      }
      function applyFormat(start, end) {
        const ta = getEditor();
        if (!ta) return;
        const a = ta.selectionStart || 0;
        const b = ta.selectionEnd || 0;
        const value = ta.value || '';
        const selected = value.slice(a, b);
        const next = value.slice(0, a) + start + selected + end + value.slice(b);
        const setter = Object.getOwnPropertyDescriptor(window.HTMLTextAreaElement.prototype, 'value').set;
        setter.call(ta, next);
        ta.dispatchEvent(new Event('input', {bubbles:true}));
        ta.focus();
        ta.setSelectionRange(a + start.length, a + start.length + selected.length);
      }
      document.querySelectorAll('.hiit-fmt').forEach(btn => {
        const action = (ev) => {
          ev.preventDefault();
          applyFormat(btn.dataset.t1 || '', btn.dataset.t2 || '');
        };
        btn.addEventListener('mousedown', action);
        btn.addEventListener('touchstart', action, {passive:false});
      });
    })();
    </script>
    """
    T = tokens()
    components.html(f"""
    <style>
      .hiit-note-toolbar {{
        display:flex; align-items:center; gap:7px; flex-wrap:wrap;
        width:100%; padding:9px 10px; box-sizing:border-box;
        background:{T["surface"]}; border:1px solid {T["line"]}; border-radius:10px;
        font-family:"IBM Plex Sans",system-ui,sans-serif;
      }}
      .hiit-note-toolbar-title {{
        color:{T["muted"]}; font-size:12px; font-weight:500;
        margin:0 4px 0 2px;
      }}
      .hiit-fmt {{
        appearance:none; border:1px solid {T["line"]}; background:{T["surface2"]}; color:{T["text"]};
        min-width:34px; height:32px; padding:0 10px; border-radius:7px; cursor:pointer;
        font-size:12px; font-weight:750; line-height:32px; text-align:center;
      }}
      .hiit-fmt:hover {{ background:{T["hover"]}; }}
      .hiit-fmt:active {{ transform:translateY(1px); }}
      .hiit-fmt-wide {{ min-width:auto; }}
      .hiit-note-toolbar-hint {{ margin-left:auto; color:{T["muted"]}; font-size:11px; white-space:nowrap; }}
      @media(max-width:700px) {{
        .hiit-note-toolbar-hint {{ display:none; }}
        .hiit-note-toolbar {{ gap:5px; padding:8px; }}
        .hiit-fmt {{ height:34px; min-width:36px; }}
      }}
    </style>
    {toolbar_html}
    """, height=60)

def render_toolbar():
    """
    Motor definitivo de formatação à prova de mobile e iPad.
    Implementa a barra fixa com flex-wrap (que quebra de linha em telas pequenas)
    e o Real-Time Auto-Save local.
    """
    toolbar_html = """
    <style>
      #inline-toolbar{display:flex;flex-wrap:wrap;gap:6px;align-items:center;background:@SURF@;padding:8px 10px;border-radius:10px;border:1px solid @LINE@;width:100%;box-sizing:border-box;font-family:"IBM Plex Sans",system-ui,sans-serif}
      #inline-toolbar span{color:@MUTED@;font-size:12px;margin-right:4px}
      .inline-fmt-btn{padding:6px 11px !important;border-radius:6px !important;border:1px solid @LINE@ !important;background:@SURF2@ !important;color:@TEXT@ !important;cursor:pointer;font:500 13px "IBM Plex Sans",sans-serif}
      .inline-fmt-btn:hover{background:@HOVER@ !important}
    </style>
    <div id="inline-toolbar">
        <span>Formatar</span>
        <button class="inline-fmt-btn" data-t1="**" data-t2="**">B</button>
        <button class="inline-fmt-btn" data-t1="<u>" data-t2="</u>">U</button>
        <button class="inline-fmt-btn" data-t1="<mark>" data-t2="</mark>">Grifar</button>
        <button class="inline-fmt-btn" data-t1="\\n- " data-t2="">Tópico</button>
        <button class="inline-fmt-btn" data-t1="PASTE" data-t2="">Colar imagem</button>
    </div>
    
    <script>
    // --- LÓGICA LOCAL PARA A BARRA FIXA (COM SUPORTE A IPAD/MOBILE) ---
    function formatTextLocal(tagStart, tagEnd) {
        const parentDoc = window.parent.document;
        const textareas = parentDoc.querySelectorAll('textarea');
        if (textareas.length === 0) return;
        
        let ta = null;
        if (parentDoc.activeElement && parentDoc.activeElement.tagName === 'TEXTAREA') {
            ta = parentDoc.activeElement;
        } else {
            for(let i=textareas.length-1; i>=0; i--){
                let label = textareas[i].getAttribute('aria-label') || '';
                if(label.includes('Pontos') || label.includes('Anotação') || label.includes('Resumo') || label.includes('Tópicos') || label.includes('Chaves') || label.includes('Verso')) {
                    ta = textareas[i];
                    break;
                }
            }
            if(!ta) ta = textareas[textareas.length - 1];
        }

        if(ta) {
            const start = ta.selectionStart;
            const end = ta.selectionEnd;
            const text = ta.value;
            const selectedText = text.substring(start, end);
            const newText = text.substring(0, start) + tagStart + selectedText + tagEnd + text.substring(end);
            
            const nativeInputValueSetter = Object.getOwnPropertyDescriptor(window.HTMLTextAreaElement.prototype, "value").set;
            nativeInputValueSetter.call(ta, newText);
            ta.dispatchEvent(new Event('input', { bubbles: true }));
            
            ta.focus();
            ta.setSelectionRange(start + tagStart.length, start + tagStart.length + selectedText.length);
        }
    }

    function focusPasteLocal() {
        const parentDoc = window.parent.document;
        const pasteFrames = parentDoc.querySelectorAll('iframe[title*="paste"]');
        if (pasteFrames.length > 0) {
            const target = pasteFrames[pasteFrames.length - 1];
            target.focus();
            target.scrollIntoView({behavior: 'smooth', block: 'center'});
            const container = target.closest('div[data-testid="stElementContainer"]');
            if (container) {
                container.style.transition = 'box-shadow 0.3s, transform 0.3s';
                container.style.boxShadow = '0 0 20px 5px #10b981';
                container.style.transform = 'scale(1.02)';
                setTimeout(() => {
                    container.style.boxShadow = 'none';
                    container.style.transform = 'scale(1)';
                }, 1200);
            }
        } else {
            alert("⚠️ Área de colagem de imagem não encontrada.");
        }
    }

    // Configuração dos botões anti-perda-de-foco (PC + Mobile/iPad)
    document.querySelectorAll('.inline-fmt-btn').forEach(btn => {
        const action = (e) => {
            e.preventDefault(); // Impede a perda de foco da caixa de texto no mobile
            btn.style.transform = 'scale(0.95)';
            setTimeout(() => btn.style.transform = 'scale(1)', 100);
            
            let t1 = btn.getAttribute('data-t1');
            let t2 = btn.getAttribute('data-t2');
            
            if (t1 === "PASTE") {
                focusPasteLocal();
            } else {
                formatTextLocal(t1, t2);
            }
        };

        btn.addEventListener('mousedown', action);
        btn.addEventListener('touchstart', action, {passive: false}); // O segredo para o iPad e Celular
    });

    // --- AUTO-SAVE REAL TIME NO NAVEGADOR ---
    function initAutoSave() {
        const parentDoc = window.parent.document;
        const textareas = parentDoc.querySelectorAll('textarea');
        
        textareas.forEach((ta, index) => {
            const label = ta.getAttribute('aria-label') || '';
            if(label.includes('Pontos') || label.includes('Anotação') || label.includes('Resumo') || label.includes('Tópicos')) {
                const storageKey = 'autosave_nota_' + label.replace(/\\s+/g, '_') + '_' + index;
                
                const savedText = window.parent.localStorage.getItem(storageKey);
                if (savedText && ta.value === "") {
                    const nativeInputValueSetter = Object.getOwnPropertyDescriptor(window.HTMLTextAreaElement.prototype, "value").set;
                    nativeInputValueSetter.call(ta, savedText);
                    ta.dispatchEvent(new Event('input', { bubbles: true }));
                }

                ta.addEventListener('input', function() {
                    window.parent.localStorage.setItem(storageKey, ta.value);
                });
            }
        });
    }
    setTimeout(initAutoSave, 1000);
    </script>
    """
    T = tokens()
    for k, v in {"@SURF@": T["surface"], "@SURF2@": T["surface2"], "@LINE@": T["line"], "@MUTED@": T["muted"], "@TEXT@": T["text"], "@HOVER@": T["hover"]}.items():
        toolbar_html = toolbar_html.replace(k, v)
    components.html(toolbar_html, height=62)

# ==========================================
# GESTÃO DE LOGIN E SEGURANÇA
# ==========================================
if 'logado' not in st.session_state: 
    st.session_state.logado = False
    st.session_state.user_id = None
    st.session_state.user_nome = ""

saved_token = None
if hasattr(st, "context") and hasattr(st.context, "cookies"):
    saved_token = st.context.cookies.get("mr_token")
if not saved_token and cookie_controller:
    try: saved_token = cookie_controller.get("mr_token")
    except: pass

if not st.session_state.logado and saved_token:
    try:
        token_docs = list(db.collection("usuarios").where(filter=FieldFilter("token_sessao_hash", "==", hash_token(saved_token))).limit(1).get())
        legado = False
        if not token_docs:  # cookies criados antes desta versão (token guardado em texto)
            token_docs = list(db.collection("usuarios").where(filter=FieldFilter("token_sessao", "==", saved_token)).limit(1).get())
            legado = bool(token_docs)
        for doc in token_docs:
            dados_token = doc.to_dict() or {}
            expira = str(dados_token.get("token_expira") or "")
            vencido = False
            try:
                vencido = bool(expira) and datetime.fromisoformat(expira) < datetime.now(timezone.utc)
            except Exception:
                vencido = False
            if vencido:
                db.collection("usuarios").document(doc.id).update({"token_sessao_hash": None, "token_expira": None})
                break
            if legado:
                db.collection("usuarios").document(doc.id).update({
                    "token_sessao": None, "token_sessao_hash": hash_token(saved_token),
                    "token_expira": (datetime.now(timezone.utc) + timedelta(days=SESSAO_DIAS)).isoformat()})
            st.session_state.logado = True
            st.session_state.user_id = doc.id
            st.session_state.user_nome = dados_token.get("nome", "")
            st.rerun()
    except Exception:
        pass

if not st.session_state.logado:
    if "temp_theme" not in st.session_state: st.session_state.temp_theme = "Escuro"
    # O seletor de aparência é lido ANTES de desenhar o tema (antes a troca só aparecia no clique seguinte).
    if st.session_state.get("login_aparencia") in ("Escuro", "Claro"):
        st.session_state.temp_theme = st.session_state["login_aparencia"]
    aplicar_design(st.session_state.temp_theme)

    # Estilo e conteúdo em chamadas separadas e sem recuo: linhas recuadas com 4 espaços
    # viram "bloco de código" no Markdown e apareciam como texto cru na tela de entrada.
    st.markdown("""<style>
.main .block-container,[data-testid="stMainBlockContainer"]{max-width:440px !important;padding-top:8vh !important;margin:0 auto !important}
[data-testid="stSidebar"],[data-testid="stSidebarCollapsedControl"],.st-key-rp5_tabbar{display:none !important}
.rp-login{text-align:center;margin-bottom:22px}
.rp-login svg{width:52px;height:52px;filter:drop-shadow(0 10px 22px var(--rp-ring))}
.rp-login h2{font:650 2.15rem/1.1 var(--rp-cond) !important;letter-spacing:-.03em !important;margin:16px 0 8px !important;padding:0 !important}
.rp-login h2 span{background:linear-gradient(90deg,var(--rp-brand),var(--rp-s3));-webkit-background-clip:text;background-clip:text;color:transparent}
.rp-login p{color:var(--rp-muted) !important;margin:0 auto !important;max-width:34ch;font-size:.95rem !important}
.rp9-login-feats{justify-content:center}
.rp9-login-feats span{display:inline-flex;align-items:center;gap:6px}
.rp9-login-feats span::before{content:"";width:6px;height:6px;border-radius:50%;background:var(--c)}
.st-key-login_aparencia [role="radiogroup"]{justify-content:center}
.st-key-login_aparencia [data-testid="stWidgetLabel"]{display:none}
[data-testid="stTabs"] [data-baseweb="tab-list"]{justify-content:center}
.rp-login-rodape{text-align:center;color:var(--rp-muted);font-size:.78rem;margin-top:18px}
</style>""", unsafe_allow_html=True)
    st.markdown(
        f"<div class='rp-login'>{LOGO_SVG}<h2>Residência <span>PRO</span></h2>"
        "<p>O centro de comando da sua aprovação: questões, revisões e plano de estudo num só lugar.</p>"
        "<div class='rp9-login-feats'>"
        "<span style='--c:var(--rp-s1)'>Revisões pelo seu % de acerto</span>"
        "<span style='--c:var(--rp-s7)'>Cronograma com IA</span>"
        "<span style='--c:var(--rp-s3)'>Caderno e flashcards</span>"
        "<span style='--c:var(--rp-s2)'>Simulados com imagens</span>"
        "</div></div>", unsafe_allow_html=True)
    st.radio("Aparência", ["Escuro", "Claro"], horizontal=True, key="login_aparencia",
             index=0 if st.session_state.temp_theme == "Escuro" else 1,
             format_func=lambda x: "🌙 Escuro" if x == "Escuro" else "☀️ Claro")

    aba_l, aba_c = st.tabs(["Entrar", "Criar conta"])
    with aba_l:
        if cookie_controller is None: st.warning("⚠️ Biblioteca 'streamlit-cookies-controller' não detectada.")
        with st.form("login_form"):
            u, p, lembrar = st.text_input("Usuário"), st.text_input("Senha", type="password"), st.checkbox("Manter-me conectado")
            if st.form_submit_button("Entrar", use_container_width=True):
                try:
                    logou = False
                    u_limpo = u.strip()
                    p_limpo = p.strip()
                    candidatos_login = db.collection("usuarios").where(filter=FieldFilter("nome", "==", u_limpo)).limit(5).get()
                    if not candidatos_login and u_limpo:
                        # Compatibilidade com contas antigas/capitalização diferente.
                        candidatos_login = db.collection("usuarios").get()
                    bloqueado = False
                    for doc in candidatos_login:
                        dados_login = doc.to_dict() or {}
                        if _nome_chave(dados_login.get("nome")) != _nome_chave(u_limpo): continue
                        if _login_bloqueado(dados_login):
                            bloqueado = True
                            break
                        ok_p, migrar = verificar_senha(p, dados_login.get("senha"))
                        if not ok_p: ok_p, migrar = verificar_senha(p_limpo, dados_login.get("senha"))
                        if not ok_p:
                            _registrar_falha_login(doc.id, dados_login)
                            continue
                        upd_login = {"falhas_login": 0, "bloqueado_ate": None, "ultimo_login": datetime.now(timezone.utc).isoformat()}
                        if migrar: upd_login["senha"] = hash_senha(p_limpo or p)
                        if lembrar and cookie_controller:
                            novo_token = secrets.token_urlsafe(32)
                            upd_login.update({"token_sessao": None, "token_sessao_hash": hash_token(novo_token),
                                              "token_expira": (datetime.now(timezone.utc) + timedelta(days=SESSAO_DIAS)).isoformat()})
                            cookie_controller.set('mr_token', novo_token, max_age=SESSAO_DIAS*24*60*60, path='/')
                        db.collection("usuarios").document(doc.id).update(upd_login)
                        st.session_state.logado, st.session_state.user_id, st.session_state.user_nome = True, doc.id, dados_login.get('nome', '')
                        logou = True
                        st.rerun()
                    if bloqueado: st.error(f"Muitas tentativas incorretas. Por segurança, aguarde {BLOQUEIO_MIN} minutos e tente de novo.")
                    elif not logou: st.error("Usuário ou senha incorretos.")
                except Exception as e:
                    if type(e).__name__ in ("RerunException", "StopException"): raise
                    print(f"[login] falha: {type(e).__name__}: {e}")
                    st.error("Não foi possível entrar agora. Verifique sua conexão e tente novamente.")
    with aba_c:
        with st.form("cadastro_form"):
            nu, np = st.text_input("Novo Usuário"), st.text_input("Senha", type="password")
            if st.form_submit_button("Criar conta", use_container_width=True):
                nu_limpo = nu.strip()
                np_limpo = np.strip()
                existe = False
                candidatos_cadastro = db.collection("usuarios").where(filter=FieldFilter("nome", "==", nu_limpo)).limit(1).get()
                if candidatos_cadastro:
                    existe = True
                elif nu_limpo:
                    # Compatibilidade com contas antigas/capitalização diferente.
                    candidatos_cadastro = db.collection("usuarios").get()
                    existe = any(_nome_chave(doc.to_dict().get("nome", "")) == _nome_chave(nu_limpo) for doc in candidatos_cadastro)
                if existe or _nome_chave(nu_limpo) in NOMES_ADMIN: st.error("Usuário já existe ou nome indisponível.")
                elif not nu_limpo or not np_limpo:
                    st.error("Preencha o usuário e a senha para criar a conta.")
                elif problema_senha(np_limpo): st.error(problema_senha(np_limpo))
                else:
                    db.collection("usuarios").add({"nome": nu_limpo, "senha": hash_senha(np_limpo), "tema_modo": st.session_state.temp_theme})
                    st.toast("✅ Conta criada com sucesso!", icon="🎉")

# CORES DE % DE ACERTOS PRESERVADAS: <60 vermelho | 60-69 azul | 70-80 amarelo | >80 verde.
# ==========================================
# APLICATIVO LOGADO
# ==========================================
else:
    u_id, hoje = str(st.session_state.user_id), get_agora().date()
    
    if 'dados' not in st.session_state:
        st.session_state.dados = {
            "aulas": [], "revisoes": [], "flashcards": [],
            "questoes": [], "simulados": [], "focus": [],
            "materiais": [], "cronogramas": [], "anotacoes": [],
            "questoes_hiit": [], "revisoes_hiit": [], "anotacoes_hiit": [],
            "flashcards_hiit": [], "revisoes_finais": [],
            "questoes_extensivo": [], "revisoes_extensivo": [], "simulados_provas": []
        }

    if st.session_state.get('user_data_loaded') is not True:
        with st.spinner("Preparando seu ambiente de estudo..."):
            try:
                user_doc = db.collection("usuarios").document(u_id).get()
                st.session_state.user_settings = user_doc.to_dict() if user_doc.exists else {}

                # PRÉ-CARREGAMENTO ÚNICO: todas as coleções leves são buscadas em
                # paralelo durante a abertura da sessão. Assim, trocar de aba depois
                # disso não depende de nenhuma nova consulta ao Firestore.
                dados_precarregados = carregar_dados_usuario_em_paralelo(u_id)
                st.session_state.dados = dados_precarregados
                st.session_state.colecoes_carregadas = set(dados_precarregados.keys())

                # Imagens continuam sob demanda. Elas não entram neste pré-carregamento,
                # preservando memória, velocidade e a qualidade/resolução dos anexos.
                st.session_state.imagens_hidratadas = {"anotacoes": False, "anotacoes_hiit": False}
                if 'model_ia' not in st.session_state:
                    st.session_state.model_ia = get_ia_client()
                st.session_state.user_data_loaded = True
            except Exception as e:
                # Não marcar o carregamento como concluído e não substituir os dados
                # existentes por listas vazias quando o Firestore falhar.
                st.session_state.user_data_loaded = False
                st.error(
                    "🚨 Não foi possível carregar todos os seus dados do Firestore. "
                    "Nenhum registro foi apagado por esta tentativa. Verifique a conexão "
                    "e recarregue a página para tentar novamente."
                )
                print(f"[carga inicial] {type(e).__name__}: {e}")
                st.stop()

    user_settings = st.session_state.user_settings
    
    _dados_cache = st.session_state.get("dados", {})
    dados_aulas = _dados_cache.get("aulas", [])
    mapa_aulas = {str(a.get("id")).strip(): a for a in dados_aulas}
    dados_revisoes = _dados_cache.get("revisoes", [])
    dados_questoes = _dados_cache.get("questoes", [])
    dados_flashcards = _dados_cache.get("flashcards", [])
    dados_simulados = _dados_cache.get("simulados", [])
    dados_focus = _dados_cache.get("focus", [])
    dados_materiais = _dados_cache.get("materiais", [])
    dados_cronogramas = _dados_cache.get("cronogramas", [])
    dados_revisoes_finais = _dados_cache.get("revisoes_finais", [])
    dados_anotacoes = _dados_cache.get("anotacoes", [])
    dados_questoes_hiit = _dados_cache.get("questoes_hiit", [])
    dados_revisoes_hiit = _dados_cache.get("revisoes_hiit", [])
    dados_anotacoes_hiit = _dados_cache.get("anotacoes_hiit", [])
    dados_flashcards_hiit = _dados_cache.get("flashcards_hiit", [])

    # APLICA O TEMA DO USUARIO LOGADO
    modo_atual = user_settings.get("tema_modo", "Escuro")
    # Camada de desempenho: evita efeitos visuais que causam repaints durante reruns.
    aplicar_design(modo_atual)
    if not st.session_state.get("rp_performance_ready"):
        st.session_state.rp_performance_ready = True

    _dados_cache = st.session_state.get("dados", {})
    dados_aulas = _dados_cache.get("aulas", [])
    mapa_aulas = {str(a.get("id")).strip(): a for a in dados_aulas}
    dados_revisoes = _dados_cache.get("revisoes", [])
    dados_questoes = _dados_cache.get("questoes", [])
    dados_flashcards = _dados_cache.get("flashcards", [])
    dados_simulados = _dados_cache.get("simulados", [])
    dados_focus = _dados_cache.get("focus", [])
    dados_materiais = _dados_cache.get("materiais", [])
    dados_cronogramas = _dados_cache.get("cronogramas", [])
    dados_anotacoes = _dados_cache.get("anotacoes", [])
    dados_questoes_hiit = _dados_cache.get("questoes_hiit", [])
    dados_revisoes_hiit = _dados_cache.get("revisoes_hiit", [])
    dados_anotacoes_hiit = _dados_cache.get("anotacoes_hiit", [])
    dados_flashcards_hiit = _dados_cache.get("flashcards_hiit", [])

    # ==========================================
    # SHELL PREMIUM 5.0 — sidebar agrupada, perfil compacto, tab bar mobile
    # ==========================================
    def _rp_btn(alvo, label, icone=None, **kw):
        try: return alvo.button(label, icon=icone, **kw) if icone else alvo.button(label, **kw)
        except TypeError: return alvo.button(label, **kw)
    def _rp_box(chave, **kw):
        try: return st.container(key=chave, **kw)
        except TypeError: return st.container(**kw)

    NAV_GRUPOS = [
        ("Hoje", [("🏠 Dashboard", "Visão geral", ":material/space_dashboard:"), ("🗓️ Cronograma IA", "Plano de estudo", ":material/calendar_month:"), ("📅 Agenda de Revisões", "Agenda", ":material/event_repeat:")]),
        ("Praticar", [("🎯 Questões", "Questões", ":material/quiz:"), ("📘 Extensivo Anual", "Extensivo anual", ":material/school:"), ("⚡ Revisão HIIT", "Revisão HIIT", ":material/bolt:"), ("🧠 Revisão Final", "Revisão final", ":material/psychology:"), ("🩻 Simulados", "Simulados", ":material/assignment:"), ("✨ AI Tutor & Flashcards", "Tutor e cartões", ":material/auto_awesome:")]),
        ("Conteúdo", [("📚 Registro de Aulas", "Aulas", ":material/menu_book:"), ("📝 Anotações Rápidas", "Caderno", ":material/edit_note:"), ("📁 Materiais e Simulados", "Biblioteca", ":material/folder_open:")]),
        ("Desempenho", [("📍 GPS da Aprovação", "GPS da aprovação", ":material/explore:"), ("⏱️ Modo Foco", "Modo foco", ":material/timer:")]),
    ]
    if is_super_admin(st.session_state.user_nome):
        NAV_GRUPOS[-1][1].append(("👑 Admin", "Administração", ":material/admin_panel_settings:"))
    opcoes_internas = [k for _, itens in NAV_GRUPOS for k, _, _ in itens] + ["⚙️ Configurações", "📱 Instalar App", "☰ Menu"]

    def _selecionar_menu(destino):
        st.session_state["menu_navegacao"] = destino
        st.session_state.pop("menu_destino_v3", None)

    destino_pendente = st.session_state.pop("menu_destino_v3", None)
    if destino_pendente in opcoes_internas:
        st.session_state["menu_navegacao"] = destino_pendente
    if st.session_state.get("menu_navegacao") not in opcoes_internas:
        st.session_state["menu_navegacao"] = opcoes_internas[0]
    menu = st.session_state["menu_navegacao"]

    garantir_dados_menu(u_id, menu)
    _dados_cache = st.session_state.get("dados", {})
    dados_aulas = _dados_cache.get("aulas", [])
    mapa_aulas = {str(a.get("id")).strip(): a for a in dados_aulas}
    dados_revisoes = _dados_cache.get("revisoes", [])
    dados_questoes = _dados_cache.get("questoes", [])
    dados_flashcards = _dados_cache.get("flashcards", [])
    dados_simulados = _dados_cache.get("simulados", [])
    dados_focus = _dados_cache.get("focus", [])
    dados_materiais = _dados_cache.get("materiais", [])
    dados_cronogramas = _dados_cache.get("cronogramas", [])
    dados_anotacoes = _dados_cache.get("anotacoes", [])
    dados_questoes_hiit = _dados_cache.get("questoes_hiit", [])
    dados_revisoes_hiit = _dados_cache.get("revisoes_hiit", [])
    dados_anotacoes_hiit = _dados_cache.get("anotacoes_hiit", [])
    dados_flashcards_hiit = _dados_cache.get("flashcards_hiit", [])
    dados_revisoes_finais = _dados_cache.get("revisoes_finais", [])
    dados_questoes_extensivo = _dados_cache.get("questoes_extensivo", [])
    dados_revisoes_extensivo = _dados_cache.get("revisoes_extensivo", [])
    dados_simulados_provas = _dados_cache.get("simulados_provas", [])

    # Contadores para badges (só usa o que já está em memória; sem leituras extras)
    rev_hoje = sum(1 for r in dados_revisoes if str(r.get('status', '')).lower() in ['pendente', 'pendentes', ''] and parse_data(r.get('data_agendada')) <= hoje) if "revisoes" in _dados_cache else None
    dias_ativos = ({parse_data(x.get('data')) for x in list(dados_questoes) + list(dados_questoes_extensivo) + list(dados_questoes_hiit)}
                   | {parse_data(x.get('data_sessao')) for x in dados_focus})
    streak = 0
    while (hoje - timedelta(days=streak)) in dias_ativos: streak += 1

    with st.sidebar:
        nome_u = str(st.session_state.user_nome or "")
        iniciais = "".join(p[0] for p in nome_u.split()[:2]).upper() or "R"
        foto = user_settings.get('foto_perfil_b64')
        avatar = f'<img src="data:image/jpeg;base64,{foto}" class="rp6-av" alt="">' if foto else f'<div class="rp6-av">{html.escape(iniciais)}</div>'
        frase_streak = "Comece hoje sua sequência" if not streak else (f"{streak} dia seguido de estudo" if streak == 1 else f"{streak} dias seguidos de estudo")
        st.markdown(f"<div class='rp6-brand'>{LOGO_SVG}<b>Residência PRO</b></div>", unsafe_allow_html=True)
        st.text_input("Buscar", key="busca_global", placeholder="Buscar notas, cartões, aulas…", label_visibility="collapsed")
        for i_grupo, (grupo, itens) in enumerate(NAV_GRUPOS):
            st.markdown(f"<div class='rp6-group{' rp6-sep' if i_grupo else ''}'>{grupo}</div>", unsafe_allow_html=True)
            with _rp_box(f"rp5nav_{grupo}"):
                for interno, rotulo, ic in itens:
                    badge = ""  # a contagem do dia aparece no cabeçalho da página
                    _rp_btn(st, rotulo, ic, key=f"rp_nav_{interno}", use_container_width=True,
                            type="primary" if interno == menu else "secondary",
                            on_click=_selecionar_menu, args=(interno,))
        with _rp_box("rp5_footer"):
            st.markdown(f"<div class='rp8-user'>{avatar}<div><b>{html.escape(nome_u)}</b><small>{frase_streak}</small></div></div>", unsafe_allow_html=True)
            _rp_btn(st, "Configurações", ":material/settings:", key="rp_nav_cfg", use_container_width=True,
                    type="primary" if menu in ("⚙️ Configurações", "📱 Instalar App") else "secondary", on_click=_selecionar_menu, args=("⚙️ Configurações",))
            if _rp_btn(st, "Sincronizar dados", ":material/sync:", key="sync_dados_nuvem", use_container_width=True, help="Recarrega seus dados do Firestore (inclui revisões concluídas pelo Telegram)."):
                invalidar_cache(); st.rerun()
            if _rp_btn(st, "Sair", ":material/logout:", key="rp_logout", use_container_width=True):
                db.collection("usuarios").document(u_id).update({"token_sessao": None, "token_sessao_hash": None, "token_expira": None})
                if cookie_controller: cookie_controller.remove('mr_token')
                st.session_state.clear(); st.rerun()

    # Tab bar inferior (visível só no celular, como apps nativos)
    with _rp_box("rp5_tabbar"):
        tb = st.columns(5)
        for col, (interno, rot, ic) in zip(tb, [("🏠 Dashboard", "Início", ":material/home:"), ("📘 Extensivo Anual", "Extensivo", ":material/school:"), ("📅 Agenda de Revisões", "Agenda", ":material/event_repeat:"), ("🩻 Simulados", "Simulados", ":material/assignment:"), ("☰ Menu", "Menu", ":material/menu:")]):
            _rp_btn(col, rot, ic, key=f"rp_tab_{interno}", use_container_width=True, type="primary" if interno == menu else "secondary", on_click=_selecionar_menu, args=(interno,))

    render_shell(menu, st.session_state.user_nome, modo_atual, rev_hoje=rev_hoje, streak=streak, on_nav=_selecionar_menu)

    # ---------- Busca global: encontra conteúdo em qualquer parte do app ----------
    termo_busca = str(st.session_state.get("busca_global", "") or "").strip()
    if len(termo_busca) >= 2:
        _tb = termo_busca.casefold()
        _campo_busca = {"📝 Anotações Rápidas": "pesquisa_nota_premium", "⚡ Revisão HIIT": "pesq_hiit", "🗓️ Cronograma IA": "crono29_busca"}
        def _abrir_busca(destino, termo):
            st.session_state["menu_navegacao"] = destino
            st.session_state["busca_global"] = ""
            if destino in _campo_busca:
                st.session_state[_campo_busca[destino]] = termo
            secao = {"📝 Anotações Rápidas": ("sec_notas", "Meus resumos"), "⚡ Revisão HIIT": ("sec_hiit", "Caderno"),
                     "✨ AI Tutor & Flashcards": ("sec_tutor", "Cartões"), "🗓️ Cronograma IA": ("sec_crono", "Meu plano")}.get(destino)
            if secao:
                st.session_state[secao[0]] = secao[1]
                if destino == "⚡ Revisão HIIT": st.session_state["sec_hiit_notas"] = "Meus resumos"
        def _marcar(txt):
            txt = html.escape(str(txt or ""))[:110]
            return re.sub(re.escape(html.escape(termo_busca)), lambda m: f"<mark>{m.group(0)}</mark>", txt, flags=re.I)
        fontes_busca = [
            ("Caderno", "📝 Anotações Rápidas", dados_anotacoes, lambda n: limpar_texto(n.get('subtema')), lambda n: f"{n.get('subtema', '')} {n.get('pontos_chave', '')}"),
            ("Caderno HIIT", "⚡ Revisão HIIT", dados_anotacoes_hiit, lambda n: limpar_texto(n.get('subtema')), lambda n: f"{n.get('subtema', '')} {n.get('pontos_chave', '')}"),
            ("Cartões", "✨ AI Tutor & Flashcards", dados_flashcards, lambda c: c.get('frente', ''), lambda c: f"{c.get('frente', '')} {c.get('verso', '')} {c.get('tema', '')}"),
            ("Cartões HIIT", "⚡ Revisão HIIT", dados_flashcards_hiit, lambda c: c.get('frente', ''), lambda c: f"{c.get('frente', '')} {c.get('verso', '')} {c.get('tema', '')}"),
            ("Plano de estudo", "🗓️ Cronograma IA", dados_cronogramas, lambda c: limpar_texto(c.get('tema')), lambda c: f"{c.get('tema', '')} {c.get('materia', '')} {c.get('semana', '')}"),
            ("Aulas", "📚 Registro de Aulas", dados_aulas, lambda a: limpar_texto(a.get('tema')), lambda a: f"{a.get('tema', '')} {a.get('area', '')}"),
            ("Questões", "🎯 Questões", dados_questoes, lambda q: limpar_texto(q.get('subtema')), lambda q: f"{q.get('subtema', '')} {q.get('conceito_chave', '')}"),
            ("Extensivo", "📘 Extensivo Anual", dados_questoes_extensivo, lambda q: limpar_texto(q.get('subtema')), lambda q: f"{q.get('subtema', '')} {q.get('conceito_chave', '')} {q.get('modulo', '')}"),
        ]
        with st.container(border=True):
            st.markdown(f"<div class='rp7-cardhead'><b>Busca</b><span>resultados para “{html.escape(termo_busca)}”</span></div>", unsafe_allow_html=True)
            total_busca = 0
            for nome_f, destino_f, lista_f, titulo_f, texto_f in fontes_busca:
                achados = [x for x in (lista_f or []) if _tb in str(texto_f(x)).casefold()]
                if not achados:
                    continue
                total_busca += len(achados)
                cb1, cb2 = st.columns([5, 1])
                itens_b = "".join(f"<li>{_marcar(titulo_f(x))}</li>" for x in achados[:4])
                extra_b = f"<li style='list-style:none;margin-left:-18px;color:var(--rp-muted)'>e mais {len(achados) - 4}</li>" if len(achados) > 4 else ""
                cb1.markdown(f"<div class='rp7-sr'><b>{nome_f}</b><span>{len(achados)}</span><ul>{itens_b}{extra_b}</ul></div>", unsafe_allow_html=True)
                cb2.button("Abrir", key=f"busca_abrir_{nome_f}", on_click=_abrir_busca, args=(destino_f, termo_busca), use_container_width=True)
            if not total_busca:
                st.markdown("<div class='rp7-empty'>Nada encontrado. Tente outra palavra ou um termo mais curto.</div>", unsafe_allow_html=True)
            st.button("Fechar busca", key="busca_fechar", on_click=lambda: st.session_state.update(busca_global=""))

    # ==========================================
    # TELAS
    # ==========================================
    if menu == "🏠 Dashboard":
        T_ = tokens()
        nomes_dia = ["Segunda-feira", "Terça-feira", "Quarta-feira", "Quinta-feira", "Sexta-feira", "Sábado", "Domingo"]

        # ---------- Uma única lista de eventos (mesmas 4 fontes do cálculo original) ----------
        qs_sess_all = [dict(q) for q in dados_questoes]
        qs_revs_all = [dict(r) for r in dados_revisoes if str(r.get('status', '')).lower() in ["concluída", "concluida"]]
        qs_hiit_all = [dict(q) for q in dados_questoes_hiit] + [dict(q) for q in dados_questoes_extensivo]
        revs_hiit_all = [dict(r) for r in list(dados_revisoes_hiit) + list(dados_revisoes_extensivo) if str(r.get('status', '')).lower() in ["concluída", "concluida"]]
        eventos = []
        for q in qs_sess_all + qs_hiit_all:
            eventos.append((parse_data(q.get('data')), safe_int(q.get('acertos')), safe_int(q.get('erros')), normalizar_area(q.get('area'), mapa_aulas)))
        for r in qs_revs_all + revs_hiit_all:
            eventos.append((parse_data(r.get('data_conclusao') or r.get('data_agendada')), safe_int(r.get('acertos')), safe_int(r.get('erros')),
                            normalizar_area(r.get('area_aula', r.get('area')), mapa_aulas)))
        t_acertos_g = sum(e[1] for e in eventos)
        t_erros_g = sum(e[2] for e in eventos)
        t_questoes_g = t_acertos_g + t_erros_g
        taxa_geral = (t_acertos_g / t_questoes_g * 100) if t_questoes_g else 0

        def _pct_periodo(ini, fim):
            ac = sum(e[1] for e in eventos if ini <= e[0] <= fim); er = sum(e[2] for e in eventos if ini <= e[0] <= fim)
            return (ac / (ac + er) * 100) if (ac + er) else None, ac + er
        pct_30, vol_30 = _pct_periodo(hoje - timedelta(days=29), hoje)
        pct_ant, _ = _pct_periodo(hoje - timedelta(days=59), hoje - timedelta(days=30))
        _, vol_7 = _pct_periodo(hoje - timedelta(days=6), hoje)

        # ---------- O que está pendente hoje, de todas as origens ----------
        pend_hoje = []
        for r in dados_revisoes:
            if str(r.get('status', '')).lower() in ['pendente', 'pendentes'] and parse_data(r.get('data_agendada')) <= hoje:
                pend_hoje.append((parse_data(r.get('data_agendada')), limpar_texto(r.get('tema')), "Agenda", "📅 Agenda de Revisões"))
        for r in dados_revisoes_hiit:
            if str(r.get('status', '')).lower() in ['pendente', 'pendentes'] and parse_data(r.get('data_agendada')) <= hoje:
                pend_hoje.append((parse_data(r.get('data_agendada')), limpar_texto(r.get('tema')), "HIIT", "⚡ Revisão HIIT"))
        for r in dados_revisoes_extensivo:
            if str(r.get('status', '')).lower() in ['pendente', 'pendentes'] and parse_data(r.get('data_agendada')) <= hoje:
                pend_hoje.append((parse_data(r.get('data_agendada')), limpar_texto(r.get('tema')), "Extensivo", "📘 Extensivo Anual"))
        for q in dados_revisoes_finais:
            if str(q.get("tipo", "")) != "questoes": continue
            status_q = q.get("revisoes_status", {}) or {}
            for d_rev in (q.get("revisoes", []) or []):
                dt_rev = parse_data(d_rev)
                if dt_rev <= hoje and str(status_q.get(dt_rev.strftime("%Y-%m-%d"), "pendente")).lower() not in ("concluida", "concluída", "concluido", "concluído"):
                    pend_hoje.append((dt_rev, limpar_texto(q.get("tema")), "Revisão final", "🧠 Revisão Final"))
        pend_hoje.sort(key=lambda x: x[0])
        cards_hoje_n = sum(1 for c in dados_flashcards if parse_data(c.get('data_prox_revisao')) <= hoje)
        cards_hiit_n = sum(1 for c in dados_flashcards_hiit if parse_data(c.get('data_prox_revisao')) <= hoje)

        d1, d2, d3, d4, d5 = st.columns(5)
        d1.metric("Questões feitas", f"{t_questoes_g:,}".replace(",", "."), f"+{vol_7} nos últimos 7 dias" if vol_7 else None, delta_color="off")
        d2.metric("Acertos", f"{t_acertos_g:,}".replace(",", "."))
        d3.metric("Erros", f"{t_erros_g:,}".replace(",", "."))
        d4.metric("Aproveitamento", f"{taxa_geral:.1f}%".replace(".", ","),
                  (f"{pct_30 - pct_ant:+.1f} pts em 30 dias".replace(".", ",")) if (pct_30 is not None and pct_ant is not None) else None)
        d5.metric("Para revisar hoje", len(pend_hoje) + cards_hoje_n + cards_hiit_n)

        # Atalhos: o que mais se faz no dia, a um toque.
        with _rp_box("rpquick"):
            qa = st.columns(4)
            for col_qa, (rot_qa, dest_qa, ic_qa) in zip(qa, [
                    ("Registrar questões", "🎯 Questões", ":material/add_task:"),
                    ("Extensivo anual", "📘 Extensivo Anual", ":material/school:"),
                    ("Fazer simulado", "🩻 Simulados", ":material/assignment:"),
                    (f"Revisões ({len(pend_hoje)})", "📅 Agenda de Revisões", ":material/event_repeat:")]):
                _rp_btn(col_qa, rot_qa, ic_qa, key=f"qa_{dest_qa}", use_container_width=True, on_click=_selecionar_menu, args=(dest_qa,))

        # ---------- Hoje ----------
        st.markdown('<div class="rp-dash-section">Hoje</div>', unsafe_allow_html=True)
        h_a, h_b, h_c = st.columns([1.12, 1, 0.92])
        with h_c:
            # Ofensiva: últimos 7 dias
            letras_sem = ["S", "T", "Q", "Q", "S", "S", "D"]
            semana_of = "".join(
                f"<i class='{'on' if (hoje - timedelta(days=6 - k)) in dias_ativos else ''}{' hj' if k == 6 else ''}'>{letras_sem[(hoje - timedelta(days=6 - k)).weekday()]}</i>"
                for k in range(7))
            st.markdown(f"<div class='rp12-card rp12-of'><div class='rp12-ofl'>{ICONE_FOGO}<div><b>{streak}</b><span>{'dia' if streak == 1 else 'dias'} de ofensiva</span></div></div>"
                        f"<div class='rp12-week'>{semana_of}</div></div>", unsafe_allow_html=True)
            # Calendário do mês com as revisões pendentes de todas as origens
            eventos_mes = {}
            proximos = []
            for lista_ev, origem_ev in ((dados_revisoes, "Agenda"), (dados_revisoes_extensivo, "Extensivo"), (dados_revisoes_hiit, "HIIT")):
                for r_ev in lista_ev:
                    if str(r_ev.get("status", "")).lower() not in ("pendente", "pendentes"):
                        continue
                    d_ev = parse_data(r_ev.get("data_agendada"))
                    if d_ev.year == hoje.year and d_ev.month == hoje.month:
                        eventos_mes.setdefault(d_ev.day, []).append(r_ev)
                    if d_ev > hoje:
                        proximos.append((d_ev, limpar_texto(r_ev.get("tema")), origem_ev, r_ev.get("percentual")))
            cel_cal = "".join(f"<span>{x}</span>" for x in ["S", "T", "Q", "Q", "S", "S", "D"])
            for semana_c in calendar.monthcalendar(hoje.year, hoje.month):
                for dia_c in semana_c:
                    if not dia_c:
                        cel_cal += "<i class='x'></i>"; continue
                    evs_c = eventos_mes.get(dia_c, [])
                    pcts_c = [safe_float(e.get("percentual")) for e in evs_c if e.get("percentual") not in (None, "")]
                    cor_c = _cor_valida(cor_percentual_acerto(min(pcts_c)) if pcts_c else T_["brand"])
                    classes_c = ("hj " if dia_c == hoje.day else "") + ("ev " if evs_c else "") + ("past" if dia_c < hoje.day else "")
                    dica_c = f" title='{len(evs_c)} revisão(ões)'" if evs_c else ""
                    cel_cal += f"<i class='{classes_c.strip()}' style='--c:{cor_c}'{dica_c}>{dia_c}</i>"
            st.markdown(f"<div class='rp12-card'><div class='rp12-ch'><b>{MESES_PT[hoje.month]} {hoje.year}</b><span>{sum(len(v) for v in eventos_mes.values())} revisões</span></div>"
                        f"<div class='rp12-cal'>{cel_cal}</div></div>", unsafe_allow_html=True)
            proximos.sort(key=lambda x: x[0])
            meses_curtos = ["jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez"]
            itens_px = "".join(
                f"<div class='rp12-ev'><div class='d'><b>{d_p.day:02d}</b><small>{meses_curtos[d_p.month - 1]}</small></div>"
                f"<div class='t'><b>{html.escape(t_p)}</b><small><span class='rp12-tag'>{o_p}</span>"
                f"{f' · {safe_float(p_p):.0f}%' if p_p not in (None, '') else ''}</small></div></div>"
                for d_p, t_p, o_p, p_p in proximos[:5]) or "<div class='rp7-empty'>Nenhuma revisão futura agendada.</div>"
            st.markdown(f"<div class='rp12-card'><div class='rp12-ch'><b>Próximos eventos</b><span>{len(proximos)} agendados</span></div>{itens_px}</div>", unsafe_allow_html=True)
        with h_a:
            with st.container(border=True):
                st.markdown(f"<div class='rp7-cardhead'><b>Revisões</b><span>{len(pend_hoje)} pendente{'s' if len(pend_hoje) != 1 else ''}</span></div>", unsafe_allow_html=True)
                if not pend_hoje:
                    st.markdown("<div class='rp7-empty'>Nenhuma revisão para hoje. Bom momento para avançar no plano de estudo.</div>", unsafe_allow_html=True)
                else:
                    linhas = []
                    for dt_p, tema_p, origem_p, _dest in pend_hoje[:6]:
                        atraso = (hoje - dt_p).days
                        quando = "hoje" if atraso == 0 else (f"atrasada há {atraso} dia" + ("s" if atraso > 1 else ""))
                        linhas.append(f"<div class='rp7-row'><span class='rp7-dot{' rp7-late' if atraso else ''}'></span><div><b>{html.escape(tema_p)}</b><small>{origem_p}, {quando}</small></div></div>")
                    if len(pend_hoje) > 6:
                        linhas.append(f"<div class='rp7-more'>e mais {len(pend_hoje) - 6}</div>")
                    st.markdown("<div class='rp7-list'>" + "".join(linhas) + "</div>", unsafe_allow_html=True)
                    origens = {}
                    for _dt, _t, origem_p, dest_p in pend_hoje: origens.setdefault((origem_p, dest_p), 0); origens[(origem_p, dest_p)] += 1
                    with _rp_box("rprow_dash_origens"):
                        cols_o = st.columns(len(origens))
                    for col_o, ((origem_p, dest_p), n_o) in zip(cols_o, origens.items()):
                        col_o.button(f"Abrir {origem_p.lower()} ({n_o})", key=f"dash_ir_{origem_p}", on_click=_selecionar_menu, args=(dest_p,), use_container_width=True)
        with h_b:
            with st.container(border=True):
                hoje_nome = nomes_dia[hoje.weekday()]
                cand = [c for c in dados_cronogramas if not bool(c.get("concluido")) and str(c.get("dia", "")) == hoje_nome]
                if cand:
                    def _ordem_sem(c):
                        v = pd.to_datetime(c.get("criado_em") or c.get("data_importacao") or "", errors="coerce")
                        return v if not pd.isna(v) else pd.Timestamp.min
                    semana_atual = str(max(cand, key=_ordem_sem).get("semana") or "")
                    cand = sorted([c for c in cand if str(c.get("semana") or "") == semana_atual], key=lambda c: safe_int(c.get("prioridade", 3)))
                st.markdown(f"<div class='rp7-cardhead'><b>Plano de {hoje_nome.split('-')[0].lower()}</b><span>{len(cand)} aula{'s' if len(cand) != 1 else ''}</span></div>", unsafe_allow_html=True)
                cor_pri = {1: T_["b_azul"], 2: T_["b_verde"], 3: T_["b_amarelo"], 4: T_["b_vermelho"], 5: "#8E4EC6"}
                if not cand:
                    st.markdown("<div class='rp7-empty'>Nada planejado para hoje no cronograma.</div>", unsafe_allow_html=True)
                for c in cand[:5]:
                    cid = str(c.get("id", ""))
                    with _rp_box(f"rprow_chk_dash_{cid}"):
                        ca_, cb_ = st.columns([0.16, 1])
                        if ca_.button("✓", key=f"dash_done_{cid}", help="Marcar como assistida"):
                            db_update("cronogramas", "cronogramas", cid, {"concluido": True, "data_conclusao": get_agora().strftime("%Y-%m-%d %H:%M:%S")})
                            st.toast("Aula marcada como assistida.", icon="✅"); st.rerun()
                        cb_.markdown(f"<div class='rp7-row rp7-row-tight'><span class='rp7-dot' style='background:{cor_pri.get(safe_int(c.get('prioridade', 3)), '#94a3b8')}'></span><div><b>{html.escape(limpar_texto(c.get('tema')))}</b><small>{html.escape(normalizar_area(c.get('materia'), mapa_aulas))}</small></div></div>", unsafe_allow_html=True)
                if len(cand) > 5:
                    st.caption(f"e mais {len(cand) - 5} no plano de hoje")
                st.markdown(f"<div class='rp7-cardhead' style='margin-top:14px'><b>Cartões</b><span>{cards_hoje_n + cards_hiit_n} para revisar</span></div>", unsafe_allow_html=True)
                cc1, cc2 = st.columns(2)
                cc1.button(f"Cartões ({cards_hoje_n})", key="dash_fc", on_click=_selecionar_menu, args=("✨ AI Tutor & Flashcards",), use_container_width=True, disabled=not cards_hoje_n)
                cc2.button(f"Cartões HIIT ({cards_hiit_n})", key="dash_fch", on_click=_selecionar_menu, args=("⚡ Revisão HIIT",), use_container_width=True, disabled=not cards_hiit_n)

        # ---------- Pontos de atenção (calculados dos seus registros; só aparecem com dados suficientes) ----------
        alertas_dash = []
        por_area_dash = {}
        for _d, _ac, _er, _ar in eventos:
            a_ = por_area_dash.setdefault(_ar, [0, 0, None]); a_[0] += _ac; a_[1] += _er
            if _ac + _er and (a_[2] is None or _d > a_[2]): a_[2] = _d
        for _ar, (_ac, _er, _ult) in sorted(por_area_dash.items(), key=lambda kv: (kv[1][0] / max(kv[1][0] + kv[1][1], 1))):
            _tot = _ac + _er
            if _ar != "Geral" and _tot >= 20 and _ac / _tot * 100 < 70:
                alertas_dash.append(("alta" if _ac / _tot * 100 < 60 else "media", f"{_ar} abaixo da meta",
                                     f"{_ac / _tot * 100:.0f}% de acerto em {_tot} questões.", "🎯 Questões"))
        sessoes_tema = {}
        for q in sorted(dados_questoes, key=lambda x: parse_data(x.get('data')), reverse=True):
            tema_q = limpar_texto(q.get('subtema'))
            if tema_q == "Sem título": continue
            if safe_int(q.get('acertos')) + safe_int(q.get('erros')) > 0 and len(sessoes_tema.setdefault(tema_q, [])) < 3:
                sessoes_tema[tema_q].append((safe_int(q.get('acertos')), safe_int(q.get('erros'))))
        criticos = []
        for tema_q, sess in sessoes_tema.items():
            if len(sess) >= 2:
                _ac = sum(x[0] for x in sess); _tt = sum(x[0] + x[1] for x in sess)
                if _tt and _ac / _tt * 100 < 60: criticos.append((_ac / _tt * 100, tema_q))
        for pct_c, tema_c in sorted(criticos)[:3]:
            alertas_dash.append(("alta", f"Erros recorrentes em {tema_c}", f"{pct_c:.0f}% nas últimas sessões deste tema.", "🎯 Questões"))
        pct_14, vol_14 = _pct_periodo(hoje - timedelta(days=13), hoje)
        pct_14a, vol_14a = _pct_periodo(hoje - timedelta(days=27), hoje - timedelta(days=14))
        if pct_14 is not None and pct_14a is not None and vol_14 >= 30 and vol_14a >= 30:
            if pct_14 - pct_14a <= -5:
                alertas_dash.append(("alta", "Queda de desempenho", f"{pct_14:.0f}% nas últimas 2 semanas contra {pct_14a:.0f}% nas 2 anteriores.", "🎯 Questões"))
            elif pct_14 - pct_14a >= 5:
                alertas_dash.append(("boa", "Desempenho em alta", f"+{pct_14 - pct_14a:.0f} pontos nas últimas 2 semanas ({pct_14:.0f}%).", "🎯 Questões"))
        for _ar, (_ac, _er, _ult) in por_area_dash.items():
            if _ar in AREAS_MED and _ar != "Geral" and _ult and (hoje - _ult).days > 14:
                alertas_dash.append(("media", f"{_ar} parada há {(hoje - _ult).days} dias", "Sem questões registradas nas últimas duas semanas.", "🎯 Questões"))
        atrasadas_dash = sum(1 for p_ in pend_hoje if (hoje - p_[0]).days > 0)
        if atrasadas_dash:
            alertas_dash.append(("alta" if atrasadas_dash >= 5 else "media", f"{atrasadas_dash} revisão(ões) atrasada(s)",
                                 "Zere as atrasadas antes de conteúdo novo para não perder retenção.", "📅 Agenda de Revisões"))
        ordem_sev = {"alta": 0, "media": 1, "boa": 2}
        alertas_dash.sort(key=lambda a_: ordem_sev.get(a_[0], 3))
        if alertas_dash:
            st.markdown('<div class="rp-dash-section">Pontos de atenção</div>', unsafe_allow_html=True)
            with st.container(border=True):
                st.markdown("<div class='rp9-alerts'>" + "".join(
                    f"<div class='rp9-alert {sev}'><i></i><div><b>{html.escape(tit)}</b><small>{html.escape(det)}</small></div></div>"
                    for sev, tit, det, _dest in alertas_dash[:6]) + "</div>", unsafe_allow_html=True)

        # ---------- Desempenho ----------
        st.markdown('<div class="rp-dash-section">Desempenho</div>', unsafe_allow_html=True)
        df_ev = pd.DataFrame(eventos, columns=["data", "ac", "er", "area"])
        df_ev = df_ev[(df_ev["ac"] + df_ev["er"]) > 0] if not df_ev.empty else df_ev
        if df_ev.empty:
            st.markdown("<div class='rp7-empty rp7-box'>Seus gráficos aparecem aqui depois do primeiro registro de questões.</div>", unsafe_allow_html=True)
            st.button("Registrar questões", type="primary", on_click=_selecionar_menu, args=("🎯 Questões",), key="dash_primeiro")
        else:
            g_a, g_b = st.columns([1.35, 1])
            with g_a:
                with st.container(border=True):
                    st.markdown("<div class='rp7-cardhead'><b>Evolução semanal</b><span>% de acerto, últimas 12 semanas</span></div>", unsafe_allow_html=True)
                    dts = pd.to_datetime(df_ev["data"])
                    sem = df_ev.assign(semana=(dts - pd.to_timedelta(dts.dt.weekday, unit="D")).dt.normalize()).groupby("semana")[["ac", "er"]].sum().reset_index().sort_values("semana").tail(12)
                    sem["tot"] = sem["ac"] + sem["er"]
                    sem["pct"] = sem["ac"] / sem["tot"] * 100
                    fig_ev = go.Figure()
                    fig_ev.add_scatter(x=sem["semana"], y=sem["pct"], name="% de acerto", mode="lines+markers",
                                       line=dict(color=T_["brand"], width=2.6, shape="spline", smoothing=0.6), fill="tozeroy", fillcolor=T_["brand_soft"],
                                       marker=dict(size=10, color=[cor_percentual_acerto(v) for v in sem["pct"]], line=dict(color=T_["surface"], width=2)),
                                       customdata=sem["tot"], hovertemplate="%{y:.1f}% de acerto · %{customdata} questões<extra></extra>", showlegend=False)
                    for y_lim, c_lim in ((60, T_["b_vermelho"]), (70, T_["b_amarelo"]), (80, T_["b_verde"])):
                        fig_ev.add_hline(y=y_lim, line=dict(color=c_lim, width=1, dash="dot"), opacity=0.55,
                                         annotation_text=f"{y_lim}%", annotation_position="right", annotation_font=dict(size=10, color=T_["muted"]))
                    fig_ev.update_layout(height=250, margin=dict(l=0, r=28, t=10, b=0), hovermode="x unified",
                                         yaxis=dict(range=[0, 105], ticksuffix="%", title=None),
                                         xaxis=dict(tickformat="%d/%m", title=None))
                    rp_plot(fig_ev)
                    st.markdown("<div class='rp7-cardhead' style='margin-top:6px'><b>Volume</b><span>questões por semana</span></div>", unsafe_allow_html=True)
                    fig_vol = go.Figure()
                    fig_vol.add_bar(x=sem["semana"], y=sem["tot"], marker_color=T_["serie"][2], opacity=0.7, marker_line_width=0,
                                    hovertemplate="%{y} questões<extra></extra>", showlegend=False)
                    fig_vol.update_layout(height=140, margin=dict(l=0, r=28, t=4, b=0), bargap=0.45,
                                          yaxis=dict(rangemode="tozero", title=None, nticks=3), xaxis=dict(tickformat="%d/%m", title=None))
                    rp_plot(fig_vol)
            with g_b:
                with st.container(border=True):
                    st.markdown("<div class='rp7-cardhead'><b>Por matéria</b><span>barra na cor da matéria, % na cor do desempenho</span></div>", unsafe_allow_html=True)
                    df_g = df_ev.groupby("area")[["ac", "er"]].sum().reset_index()
                    df_g["tot"] = df_g["ac"] + df_g["er"]
                    df_g["pct"] = df_g["ac"] / df_g["tot"] * 100
                    df_g = df_g.sort_values("pct")
                    fig_ar = go.Figure()
                    fig_ar.add_bar(x=[100] * len(df_g), y=df_g["area"], orientation="h", marker_color=T_["line2"], hoverinfo="skip", showlegend=False)
                    fig_ar.add_bar(x=df_g["pct"], y=df_g["area"], orientation="h", showlegend=False, customdata=df_g["tot"],
                                   marker_color=[CORES_AREAS.get(a, "#64748b") for a in df_g["area"]],
                                   hovertemplate="<b>%{y}</b><br>%{x:.1f}% em %{customdata} questões<extra></extra>")
                    for _, row_g in df_g.iterrows():
                        fig_ar.add_annotation(x=101.5, y=row_g["area"], text=f"<b>{row_g['pct']:.0f}%</b>", showarrow=False, xanchor="left",
                                              font=dict(size=13, color=cor_percentual_acerto(row_g["pct"])))
                    for x_lim in (60, 70, 80):
                        fig_ar.add_vline(x=x_lim, line=dict(color=T_["muted"], width=1, dash="dot"), opacity=0.35)
                    fig_ar.update_layout(barmode="overlay", bargap=0.42, height=max(230, 50 * len(df_g) + 30), margin=dict(l=0, r=50, t=10, b=0),
                                         xaxis=dict(range=[0, 100], visible=False), yaxis=dict(title=None, ticks=""))
                    rp_plot(fig_ar)

            # ---------- Constância: mapa das últimas 18 semanas ----------
            por_dia = df_ev.assign(tot=df_ev["ac"] + df_ev["er"]).groupby("data")["tot"].sum().to_dict()
            n_sem = 26
            inicio_mapa = hoje - timedelta(days=hoje.weekday()) - timedelta(weeks=n_sem - 1)
            celulas, ativos, maior_seq, seq = [], 0, 0, 0
            for i_d in range(n_sem * 7):
                dia_m = inicio_mapa + timedelta(days=i_d)
                if dia_m > hoje:
                    celulas.append("<i class='rp7-h rp7-hf'></i>"); continue
                n_m = int(por_dia.get(dia_m, 0))
                ativos += bool(n_m); seq = seq + 1 if n_m else 0; maior_seq = max(maior_seq, seq)
                nivel = 0 if not n_m else 1 if n_m < 20 else 2 if n_m < 50 else 3 if n_m < 100 else 4
                celulas.append(f"<i class='rp7-h rp7-h{nivel}' title='{dia_m.strftime('%d/%m')}: {n_m} questões'></i>")
            with st.container(border=True):
                st.markdown(f"""<div class='rp7-cardhead'><b>Constância</b><span>{ativos} dias com questões nas últimas {n_sem} semanas, maior sequência de {maior_seq} dias</span></div>
                <div class='rp7-heatwrap'><div class='rp7-heatdays'><span>seg</span><span></span><span>qua</span><span></span><span>sex</span><span></span><span>dom</span></div>
                <div class='rp7-heat'>{''.join(celulas)}</div></div>
                <div class='rp7-heatleg'>menos <i class='rp7-h rp7-h0'></i><i class='rp7-h rp7-h1'></i><i class='rp7-h rp7-h2'></i><i class='rp7-h rp7-h3'></i><i class='rp7-h rp7-h4'></i> mais</div>""", unsafe_allow_html=True)

            with st.expander("Ver uma matéria em detalhe"):
                filtro_dash = st.selectbox("Matéria", AREAS_MED, key="dash_area_filtro")
                df_f = df_ev[df_ev["area"] == filtro_dash]
                t_acertos_f, t_erros_f = int(df_f["ac"].sum()), int(df_f["er"].sum())
                t_questoes_f = t_acertos_f + t_erros_f
                taxa_f = (t_acertos_f / t_questoes_f * 100) if t_questoes_f else 0
                c1_f, c2_f, c3_f = st.columns(3)
                c1_f.metric("Questões", t_questoes_f)
                c2_f.metric("Acertos", t_acertos_f)
                c3_f.metric("Aproveitamento", f"{taxa_f:.1f}%")
                if t_questoes_f:
                    st.progress(min(max(taxa_f / 100, 0), 1), text=f"{taxa_f:.1f}% de aproveitamento em {filtro_dash}")
                else:
                    st.info("Nenhuma questão registrada para esta matéria ainda.")

    elif menu == "☰ Menu":
        grupos_menu = NAV_GRUPOS + [("Conta", [("⚙️ Configurações", "Configurações", ":material/settings:"), ("📱 Instalar App", "Instalar app", ":material/install_mobile:")])]
        for grupo_m, itens_m in grupos_menu:
            st.markdown(f"<div class='rp8-group'>{html.escape(grupo_m)}</div>", unsafe_allow_html=True)
            with _rp_box(f"rpmenu_{re.sub(r'[^a-z]', '', grupo_m.lower())}"):
                for ini_m in range(0, len(itens_m), 4):
                    cols_m = st.columns(4)
                    for col_m, (interno_m, rot_m, ic_m) in zip(cols_m, itens_m[ini_m:ini_m + 4]):
                        _rp_btn(col_m, rot_m, ic_m, key=f"menu_{interno_m}", use_container_width=True, on_click=_selecionar_menu, args=(interno_m,))
        st.markdown("<div class='rp8-group'>Sessão</div>", unsafe_allow_html=True)
        with _rp_box("rpmenu_sessao"):
            sm1, sm2 = st.columns(2)
            if _rp_btn(sm1, "Sincronizar dados", ":material/sync:", key="menu_sync", use_container_width=True):
                invalidar_cache(); st.rerun()
            if _rp_btn(sm2, "Sair", ":material/logout:", key="menu_sair", use_container_width=True):
                db.collection("usuarios").document(u_id).update({"token_sessao": None, "token_sessao_hash": None, "token_expira": None})
                if cookie_controller: cookie_controller.remove('mr_token')
                st.session_state.clear(); st.rerun()

    elif menu == "📱 Instalar App":
        col1, col2 = st.columns(2)
        with col1: 
            with st.container(border=True):
                st.subheader("No Android (Chrome)"); st.markdown("1. Toque nos **3 pontinhos**.\n2. Selecione **Adicionar à tela inicial**.\n3. Confirme.")
        with col2: 
            with st.container(border=True):
                st.subheader("No iPhone (Safari)"); st.markdown("1. Toque no botão **Compartilhar**.\n2. Selecione **Adicionar à Tela de Início**.\n3. Confirme.")

    elif menu == "🧠 Revisão Final":
        # =============================================================
        # REVISÃO FINAL — MÓDULO ADITIVO
        # Não altera o Cronograma IA existente. Este módulo usa uma
        # coleção própria para a reta final e mantém tudo separado.
        # =============================================================
        registros_rf = list(dados_revisoes_finais or [])
        temas_rf = [x for x in registros_rf if str(x.get("tipo", "tema")) == "tema"]
        questoes_rf = [x for x in registros_rf if str(x.get("tipo", "")) == "questoes"]
        total_rf = len(temas_rf)
        concl_rf = [x for x in temas_rf if bool(x.get("concluido"))]
        pend_rf = [x for x in temas_rf if not bool(x.get("concluido"))]
        pct_rf = (len(concl_rf) / total_rf * 100) if total_rf else 0

        st.markdown(f"""
        <div class="rp-simple-crono-head">
          <div>
            <div class="rp-kicker">RETA FINAL</div>
            <div class="rp-simple-crono-title">Revisão Final</div>
            <div class="rp-simple-crono-sub">Transforme os prints do seu cronograma em uma lista objetiva de revisão e acompanhe seu avanço em tempo real.</div>
          </div>
          <div class="rp-simple-crono-progress"><strong>{pct_rf:.0f}%</strong><span>revisado</span></div>
        </div>""", unsafe_allow_html=True)

        if total_rf:
            st.progress(min(max(pct_rf / 100, 0), 1), text=f"{len(concl_rf)} de {total_rf} temas revisados ({pct_rf:.0f}%), {sum(safe_int(x.get('questoes')) for x in questoes_rf)} questões registradas")

        _sec_rf = rp_secoes(['Resumo', 'Cronograma final', 'Importar', 'Registrar questões', 'Agenda de revisões'], "sec_rf")

        if _sec_rf == "Resumo":
            # =========================================================
            # DASHBOARD EXCLUSIVO DA REVISÃO FINAL
            # Usa SOMENTE os registros de questões desta coleção.
            # =========================================================
            st.caption("Indicadores calculados exclusivamente a partir das questões registradas nesta Revisão Final.")

            qf_dash = [x for x in questoes_rf if safe_int(x.get("questoes")) > 0]
            total_questoes_dash = sum(safe_int(x.get("questoes")) for x in qf_dash)
            total_acertos_dash = sum(safe_int(x.get("acertos")) for x in qf_dash)
            total_erros_dash = sum(safe_int(x.get("erros")) for x in qf_dash)
            aproveitamento_dash = (total_acertos_dash / (total_acertos_dash + total_erros_dash) * 100) if (total_acertos_dash + total_erros_dash) else 0

            d1, d2, d3, d4 = st.columns(4)
            d1.metric("Questões feitas", total_questoes_dash)
            d2.metric("Acertos", total_acertos_dash)
            d3.metric("Erros", total_erros_dash)
            cor_dash = cor_percentual_acerto(aproveitamento_dash)
            d4.markdown(f"<div style='padding-top:2px'><div style='color:var(--rp-muted);font-size:.78rem'>APROVEITAMENTO</div><div style='font-size:2rem;font-weight:850;color:{cor_dash}'>{aproveitamento_dash:.1f}%</div></div>", unsafe_allow_html=True)

            st.progress(min(max(aproveitamento_dash / 100, 0), 1), text=f"Aproveitamento geral · {aproveitamento_dash:.1f}%")

            if not qf_dash:
                st.info("Ainda não há questões registradas na Revisão Final. Use **Registrar questões** para lançar seu desempenho.")
            else:
                # Desempenho consolidado por tema.
                por_tema_dash = {}
                for q in qf_dash:
                    tema_dash = limpar_texto(q.get("tema", "Sem tema")) or "Sem tema"
                    por_tema_dash.setdefault(tema_dash, {"questoes": 0, "acertos": 0, "erros": 0})
                    por_tema_dash[tema_dash]["questoes"] += safe_int(q.get("questoes"))
                    por_tema_dash[tema_dash]["acertos"] += safe_int(q.get("acertos"))
                    por_tema_dash[tema_dash]["erros"] += safe_int(q.get("erros"))

                ranking_dash = []
                for tema_dash, vals_dash in por_tema_dash.items():
                    tot_dash = vals_dash["acertos"] + vals_dash["erros"]
                    pct_tema_dash = vals_dash["acertos"] / tot_dash * 100 if tot_dash else 0
                    ranking_dash.append({"Tema": tema_dash, "Questões": vals_dash["questoes"], "Acertos": vals_dash["acertos"], "Erros": vals_dash["erros"], "%": pct_tema_dash})
                ranking_dash.sort(key=lambda x: (x["%"], -x["Questões"]))

                if ranking_dash:
                    pior_dash = ranking_dash[0]
                    melhor_dash = ranking_dash[-1]
                    cda, cdb = st.columns(2)
                    with cda:
                        cor_pior = cor_percentual_acerto(pior_dash["%"])
                        st.markdown(f"<div style='border-left:4px solid {cor_pior};padding:12px 14px;border-radius:8px;background:var(--rp-surface)'><div style='font-size:.72rem;color:var(--rp-muted);text-transform:uppercase'>Maior necessidade de revisão</div><strong>{html.escape(pior_dash['Tema'])}</strong><div style='font-size:1.35rem;font-weight:850;color:{cor_pior}'>{pior_dash['%']:.1f}%</div></div>", unsafe_allow_html=True)
                    with cdb:
                        cor_melhor = cor_percentual_acerto(melhor_dash["%"])
                        st.markdown(f"<div style='border-left:4px solid {cor_melhor};padding:12px 14px;border-radius:8px;background:var(--rp-surface)'><div style='font-size:.72rem;color:var(--rp-muted);text-transform:uppercase'>Melhor desempenho</div><strong>{html.escape(melhor_dash['Tema'])}</strong><div style='font-size:1.35rem;font-weight:850;color:{cor_melhor}'>{melhor_dash['%']:.1f}%</div></div>", unsafe_allow_html=True)

                    df_dash = pd.DataFrame(ranking_dash)
                    df_dash["Aproveitamento"] = df_dash["%"].round(1).astype(str) + "%"
                    st.markdown("### Desempenho por tema")
                    rp_tabela(df_dash[["Tema", "Questões", "Acertos", "Erros", "Aproveitamento"]])

                    datas_dash = []
                    for q in qf_dash:
                        dt_dash = pd.to_datetime(q.get("data_realizacao"), errors="coerce")
                        if not pd.isna(dt_dash):
                            datas_dash.append({"Data": dt_dash, "Questões": safe_int(q.get("questoes")), "Acertos": safe_int(q.get("acertos")), "Erros": safe_int(q.get("erros"))})
                    if datas_dash:
                        df_evol_dash = pd.DataFrame(datas_dash).groupby("Data")[["Questões", "Acertos", "Erros"]].sum().reset_index().sort_values("Data")
                        df_evol_dash["Data"] = df_evol_dash["Data"].dt.strftime("%d/%m")
                        fig_dash = px.bar(df_evol_dash, x="Data", y=["Acertos", "Erros"], barmode="group", color_discrete_map={"Acertos": tokens()["b_verde"], "Erros": tokens()["b_vermelho"]})
                        fig_dash.update_layout(paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)", margin=dict(t=10,b=10,l=0,r=0), legend_title_text="")
                        st.markdown("### Evolução das questões")
                        rp_plot(fig_dash, use_container_width=True, config={"displayModeBar": False, "displaylogo": False, "responsive": True}, theme=None)

        if _sec_rf == "Cronograma final":
            if not temas_rf:
                st.info("Seu cronograma final está vazio. Use **Importar** para começar.")
            else:
                areas_rf = sorted(set(normalizar_area(x.get("materia"), mapa_aulas) for x in temas_rf))
                datas_rf = sorted(set(str(x.get("data") or "").strip() for x in temas_rf if str(x.get("data") or "").strip()))
                f1, f2, f3 = st.columns([1.3, 1.3, 2.2])
                filtro_rf_status = f1.selectbox("Status", ["Todos", "Pendentes", "Revisados"], key="rf_status")
                filtro_rf_area = f2.selectbox("Área", ["Todas"] + areas_rf, key="rf_area")
                busca_rf = f3.text_input("Buscar tema", placeholder="Ex.: insuficiência cardíaca", key="rf_busca")
                filtrados_rf = temas_rf
                if filtro_rf_status == "Pendentes":
                    filtrados_rf = [x for x in filtrados_rf if not bool(x.get("concluido"))]
                elif filtro_rf_status == "Revisados":
                    filtrados_rf = [x for x in filtrados_rf if bool(x.get("concluido"))]
                if filtro_rf_area != "Todas":
                    filtrados_rf = [x for x in filtrados_rf if normalizar_area(x.get("materia"), mapa_aulas) == filtro_rf_area]
                if busca_rf:
                    q = busca_rf.casefold()
                    filtrados_rf = [x for x in filtrados_rf if q in str(x.get("tema", "")).casefold() or q in normalizar_area(x.get("materia"), mapa_aulas).casefold()]

                # =========================================================
                # ORGANIZAÇÃO POR SEMANA — EXCLUSÃO INDEPENDENTE
                # Cada semana da Revisão Final é agrupada pela semana de
                # calendário (segunda a domingo). Se o print já trouxer
                # "semana"/"bloco", esse identificador é preservado.
                # =========================================================
                def _rf_semana_chave(item):
                    valor_semana = str(item.get("semana") or item.get("bloco") or "").strip()
                    if valor_semana:
                        return valor_semana
                    valor_data = str(item.get("data") or "").strip()
                    if valor_data:
                        dt = pd.to_datetime(valor_data, dayfirst=True, errors="coerce")
                        if not pd.isna(dt):
                            dt = dt.to_pydatetime()
                            inicio = dt - timedelta(days=dt.weekday())
                            fim = inicio + timedelta(days=6)
                            return f"Semana · {inicio.strftime('%d/%m/%Y')} — {fim.strftime('%d/%m/%Y')}"
                    return "Semana sem data definida"

                # Agrupa primeiro por semana para que seja possível excluir
                # uma semana inteira sem tocar nas demais.
                semanas_rf = {}
                for item in filtrados_rf:
                    chave_sem = _rf_semana_chave(item)
                    semanas_rf.setdefault(chave_sem, []).append(item)

                # Semanas sempre em ordem cronológica, nunca na ordem em que a IA respondeu.
                def _rf_inicio_semana(chave, itens):
                    datas = []
                    for x in itens:
                        v = str(x.get("data") or "").strip()
                        if v:
                            dt = pd.to_datetime(v, dayfirst=True, errors="coerce")
                            if not pd.isna(dt):
                                datas.append(dt.to_pydatetime())
                    return min(datas) if datas else datetime.max

                semanas_rf_ordenadas = sorted(
                    semanas_rf.items(),
                    key=lambda par: _rf_inicio_semana(par[0], par[1])
                )

                for semana_rf, itens_semana_rf in semanas_rf_ordenadas:
                    feitos_semana_rf = sum(bool(x.get("concluido")) for x in itens_semana_rf)
                    pct_semana_rf = (feitos_semana_rf / len(itens_semana_rf) * 100) if itens_semana_rf else 0
                    with st.container(border=True):
                        cab_rf_a, cab_rf_b = st.columns([5.2, 1.3])
                        with cab_rf_a:
                            st.markdown(f"### {html.escape(semana_rf)}")
                            st.caption(f"{len(itens_semana_rf)} temas · {feitos_semana_rf} revisados · {pct_semana_rf:.0f}% concluído")
                        with cab_rf_b:
                            if confirmar_acao(f"rf_del_sem_{hashlib.md5(semana_rf.encode()).hexdigest()[:10]}", "Excluir semana",
                                              f"Apagar os {len(itens_semana_rf)} temas desta semana? Não dá para desfazer.", ajuda="Excluir todos os temas desta semana da Revisão Final"):
                                ids_rf_del = [str(x.get("id")) for x in itens_semana_rf if str(x.get("id"))]
                                if ids_rf_del:
                                    batch_rf_del = db.batch()
                                    for rid_rf_del in ids_rf_del:
                                        batch_rf_del.delete(db.collection("revisoes_finais").document(rid_rf_del))
                                    batch_rf_del.commit()
                                    st.session_state.dados["revisoes_finais"] = [
                                        x for x in st.session_state.dados.get("revisoes_finais", [])
                                        if str(x.get("id")) not in ids_rf_del
                                    ]
                                    st.toast(f"Semana '{semana_rf}' excluída da Revisão Final.", icon="🗑️")
                                    st.rerun()
                        st.progress(min(max(pct_semana_rf / 100, 0), 1))

                        # Dentro da semana, mantém a organização original por data/bloco.
                        grupos_rf = {}
                        for item in itens_semana_rf:
                            chave = str(item.get("data") or item.get("bloco") or item.get("dia") or "Sem data definida").strip() or "Sem data definida"
                            grupos_rf.setdefault(chave, []).append(item)

                        def _rf_grupo_data_ordem(valor):
                            dt = pd.to_datetime(str(valor), dayfirst=True, errors="coerce")
                            return dt.to_pydatetime() if not pd.isna(dt) else datetime.max

                        grupos_rf_ordenados = sorted(grupos_rf.items(), key=lambda par: _rf_grupo_data_ordem(par[0]))
                        ordem_dias_tela_rf = {
                            "segunda": 0, "segunda-feira": 0,
                            "terça": 1, "terça-feira": 1, "terca": 1, "terca-feira": 1,
                            "quarta": 2, "quarta-feira": 2,
                            "quinta": 3, "quinta-feira": 3,
                            "sexta": 4, "sexta-feira": 4,
                            "sábado": 5, "sabado": 5,
                            "domingo": 6,
                        }
                        for grupo, itens in grupos_rf_ordenados:
                            itens = sorted(
                                itens,
                                key=lambda x: ordem_dias_tela_rf.get(
                                    re.sub(r"\s+", " ", str(x.get("dia") or "").strip().casefold()), 99
                                )
                            )
                            feitos = sum(bool(x.get("concluido")) for x in itens)
                            pct_grupo = feitos / len(itens) * 100 if itens else 0
                            with st.container(border=True):
                                st.markdown(f"### {html.escape(grupo)}")
                                st.caption(f"{feitos}/{len(itens)} revisados · {pct_grupo:.0f}%")
                                st.progress(min(max(pct_grupo / 100, 0), 1))
                                for item in itens:
                                    rid = str(item.get("id", ""))
                                    mat = normalizar_area(item.get("materia"), mapa_aulas)
                                    cor = cor_area(mat)
                                    tema = html.escape(limpar_texto(item.get("tema", "Sem tema")))
                                    col_a, col_b, col_c, col_d = st.columns([0.65, 3.0, 1.45, 0.95])
                                    with col_a:
                                        if bool(item.get("concluido")):
                                            st.markdown("<div style='padding-top:8px;color:var(--rp-muted)'>✓</div>", unsafe_allow_html=True)
                                        elif st.button("✓", key=f"rf_done_{rid}", help="Marcar como revisado"):
                                            agora = get_agora().strftime("%Y-%m-%d %H:%M:%S")
                                            db_update("revisoes_finais", "revisoes_finais", rid, {"concluido": True, "data_conclusao": agora})
                                            for local in st.session_state.dados.get("revisoes_finais", []):
                                                if str(local.get("id")) == rid:
                                                    local.update({"concluido": True, "data_conclusao": agora})
                                            st.rerun()
                                    with col_b:
                                        estilo = "text-decoration:line-through;opacity:.65" if bool(item.get("concluido")) else ""
                                        st.markdown(f"<div style='padding:5px 0;{estilo}'><span style='color:{cor};font-weight:900'>●</span> <strong>{tema}</strong></div>", unsafe_allow_html=True)
                                    with col_c:
                                        area_atual_rf = normalizar_area(item.get("materia"), mapa_aulas)
                                        idx_area_rf = AREAS_MED.index(area_atual_rf) if area_atual_rf in AREAS_MED else AREAS_MED.index("Geral")
                                        area_edit_rf = st.selectbox("Área", AREAS_MED, index=idx_area_rf, key=f"rf_area_edit_{rid}", label_visibility="collapsed")
                                        if area_edit_rf != area_atual_rf:
                                            db_update("revisoes_finais", "revisoes_finais", rid, {"materia": area_edit_rf})
                                            item["materia"] = area_edit_rf
                                            mat = area_edit_rf
                                    with col_d:
                                        p = safe_int(item.get("prioridade", 3))
                                        st.markdown(f"<div style='text-align:right;padding-top:8px;font-weight:700;color:{cor}'>{PRIORIDADES.get(p, 'Revisão')}</div>", unsafe_allow_html=True)
                                    st.caption(f"{mat}")
        if _sec_rf == "Importar":
            st.markdown("### Extrair seu cronograma final")
            st.caption("Cole um ou vários prints exatamente como você faz no Cronograma IA. A IA extrai matéria, tema, cor e, quando estiver visível, data/dia.")
            nome_rf = st.text_input("Bloco / semana da reta final", placeholder="Ex.: Semana Final · 06 a 12/10", key="rf_nome_bloco")
            ca, cb = st.columns(2)
            with ca:
                st.markdown("**📋 Colar prints**")
                if paste_image_button is not None:
                    pr_rf = paste_image_button(label="Colar imagem (Ctrl+V)", background_color=tokens()["ink"], hover_background_color=tokens()["muted"], key="paste_rf")
                    if paste_e_novo(pr_rf, "paste_rf"):
                        buf = io.BytesIO(); pr_rf.image_data.save(buf, format="PNG")
                        h = hashlib.md5(buf.getvalue()).hexdigest()
                        fila_rf = st.session_state.setdefault("prints_revisao_final", [])
                        if not any(isinstance(x, dict) and x.get("hash") == h for x in fila_rf):
                            fila_rf.append({"hash": h, "img": pr_rf.image_data, "bytes": buf.getvalue()})
                            st.rerun()
                if st.session_state.get("prints_revisao_final"):
                    st.success(f"{len(st.session_state['prints_revisao_final'])} print(s) na fila")
            with cb:
                uploads_rf = st.file_uploader("Enviar imagens", type=["png", "jpg", "jpeg"], accept_multiple_files=True, key="rf_upload")
                pdf_rf = st.file_uploader("Ou enviar PDF do cronograma", type=["pdf"], accept_multiple_files=True, key="rf_pdf_upload")
                if pdf_rf:
                    st.caption(f"{len(pdf_rf)} PDF(s) selecionado(s). Todas as páginas serão analisadas visualmente.")

            if st.session_state.get("prints_revisao_final"):
                if st.button("Limpar fila", key="rf_clear_queue"):
                    st.session_state["prints_revisao_final"] = []
                    st.rerun()

            if (uploads_rf or pdf_rf or st.session_state.get("prints_revisao_final")) and st.button("Extrair cronograma final", use_container_width=True, type="primary", key="rf_extract"):
                tem_imagem_rf = bool(uploads_rf or st.session_state.get("prints_revisao_final"))
                client_rf = get_ia_client() if tem_imagem_rf else None
                if tem_imagem_rf and not client_rf:
                    st.error("IA não conectada. Configure a GROQ_KEY nos Secrets para extrair imagens. PDFs com texto nativo não precisam de IA.")
                else:
                    # LEITURA DO PRINT INTEIRO — UMA CHAMADA POR PRINT
                    # Não cortar em faixas/colunas: os recortes anteriores faziam a IA
                    # perder a relação espacial entre cabeçalho, dia, data e aula.
                    # Cada print é enviado inteiro, preservando exatamente o layout visual.
                    imagens_rf = []
                    fontes_originais_rf = []
                    total_paginas_pdf_rf = 0
                    textos_pdf_rf = []

                    # Imagens coladas/enviadas.
                    for im in (uploads_rf or []):
                        fontes_originais_rf.append(("imagem", im))
                    for x in st.session_state.get("prints_revisao_final", []):
                        if isinstance(x, dict) and x.get("img") is not None:
                            fontes_originais_rf.append(("imagem", x["img"]))

                    for tipo_fonte_rf, origem_rf in fontes_originais_rf:
                        try:
                            if hasattr(origem_rf, "seek"):
                                origem_rf.seek(0)
                            if isinstance(origem_rf, Image.Image):
                                img_rf = origem_rf.copy()
                            else:
                                img_rf = Image.open(origem_rf).copy()
                            if img_rf.mode not in ("RGB", "RGBA"):
                                img_rf = img_rf.convert("RGB")
                            elif img_rf.mode == "RGBA":
                                fundo_rf = Image.new("RGB", img_rf.size, "white")
                                fundo_rf.paste(img_rf, mask=img_rf.getchannel("A"))
                                img_rf = fundo_rf
                            imagens_rf.append((f"imagem", otimizar_imagem_para_api(img_rf, max_size=1100)))
                        except Exception as exc_img_rf:
                            st.warning(f"Não foi possível preparar uma imagem para leitura: {exc_img_rf}")

                    # =========================================================
                    # PDF TEXTUAL — EXTRAÇÃO DETERMINÍSTICA, SEM IA
                    # =========================================================
                    # O cronograma PDF usado na Revisão Final possui texto nativo
                    # e uma estrutura explícita de 67 dias, com TEMA PRINCIPAL,
                    # ÁREA COMPLEMENTAR e GIRO NOTURNO. Ler o PDF diretamente é
                    # muito mais preciso do que transformar cada página em imagem
                    # e pedir à visão para reconstruir a tabela.
                    # Acumuladores da importação inteira.
                    # Precisam existir antes do processamento dos PDFs porque tanto
                    # a leitura textual quanto o fallback por visão alimentam a mesma lista.
                    tarefas_rf = []
                    pdf_textuais_rf = []
                    pdf_visao_rf = []
                    if pdf_rf:
                        for pdf_idx, pdf_file_rf in enumerate(pdf_rf, start=1):
                            try:
                                pdf_file_rf.seek(0)
                                pdf_bytes_rf = pdf_file_rf.read()
                                tarefas_pdf_rf, estrutura_pdf_rf = extrair_cronograma_pdf_textual_rf(pdf_bytes_rf)
                                if estrutura_pdf_rf:
                                    for tarefa_pdf_rf in tarefas_pdf_rf:
                                        tarefa_pdf_rf["origem"] = f"PDF {pdf_idx}"
                                        tarefas_rf.append(tarefa_pdf_rf)
                                    pdf_textuais_rf.append((pdf_idx, len(tarefas_pdf_rf)))
                                else:
                                    # PDF escaneado ou com texto insuficiente: cai para
                                    # a visão apenas nesse arquivo.
                                    if fitz is not None and Image is not None:
                                        doc_rf = fitz.open(stream=pdf_bytes_rf, filetype="pdf")
                                        total_paginas_pdf_rf += len(doc_rf)
                                        for page_num_rf in range(len(doc_rf)):
                                            page_rf = doc_rf.load_page(page_num_rf)
                                            pix_rf = page_rf.get_pixmap(matrix=fitz.Matrix(1.8, 1.8), alpha=False)
                                            img_bytes_rf = pix_rf.tobytes("jpeg")
                                            img_rf = Image.open(io.BytesIO(img_bytes_rf)).convert("RGB")
                                            imagens_rf.append((f"PDF {pdf_idx} · página {page_num_rf + 1}", otimizar_imagem_para_api(img_rf, max_size=1400)))
                                        doc_rf.close()
                                    elif PyPDF2 is not None:
                                        leitor_pdf_rf = PyPDF2.PdfReader(io.BytesIO(pdf_bytes_rf))
                                        for page_num_rf, page_rf in enumerate(leitor_pdf_rf.pages, start=1):
                                            txt_rf = page_rf.extract_text() or ""
                                            if txt_rf.strip():
                                                textos_pdf_rf.append((f"PDF {pdf_idx} · página {page_num_rf}", txt_rf))
                            except Exception as exc_pdf_rf:
                                st.warning(f"Não foi possível ler o PDF {pdf_idx}: {exc_pdf_rf}")

                    if pdf_textuais_rf:
                        total_extraido_pdf_rf = sum(qtd for _, qtd in pdf_textuais_rf)
                        st.success(f"📄 PDF lido diretamente: {total_extraido_pdf_rf} tarefas estruturadas encontradas, sem depender da IA.")

                    # =========================================================
                    # IMAGENS / PDFs ESCANEADOS — VISÃO COMO FALLBACK
                    # =========================================================
                    if imagens_rf:
                        if client_rf is None:
                            st.error("Há imagens para extrair, mas a IA não está conectada. O PDF textual já foi processado diretamente.")
                        else:
                            prog_rf = st.progress(0)
                            total_prints_rf = max(1, len(imagens_rf))
                            prompt_rf = (
                                "ANALISE O PRINT INTEIRO DO CRONOGRAMA. "
                                "PRESERVE A ESTRUTURA VISUAL DA IMAGEM. NÃO CORTE, NÃO REORGANIZE E NÃO INVENTE INFORMAÇÕES. "
                                "Identifique todos os cabeçalhos de dia/data e percorra visualmente cada coluna/célula sem mover itens entre dias. "
                                "Extraia TODAS as aulas/temas/tarefas visíveis. "
                                "Retorne SOMENTE JSON válido no formato {\"tarefas\":[[\"materia\",\"tema_ou_aula\",\"cor\",\"data\",\"dia\"]]}. "
                                "materia: Clínica Médica, Cirurgia Geral, Pediatria, Ginecologia e Obstetrícia, Medicina Preventiva ou Geral. "
                                "cor: azul, verde, amarelo, vermelho ou roxo. Não adivinhe dia/data."
                            )
                            for i, (origem_desc_rf, b64) in enumerate(imagens_rf):
                                try:
                                    msg_rf = [{"role":"user","content":[
                                        {"type":"text","text":prompt_rf},
                                        {"type":"image_url","image_url":{"url":f"data:image/jpeg;base64,{b64}"}}
                                    ]}]
                                    r_rf = chamar_ia(client_rf, modelo=MODELO_VISAO, messages=msg_rf, temperature=.05, max_tokens=1400)
                                    bruto_rf = r_rf.choices[0].message.content or ""
                                    dados_rf = extrair_json_seguro(bruto_rf)
                                    linhas_rf = dados_rf.get("tarefas", []) if isinstance(dados_rf, dict) else []
                                    for linha_rf in linhas_rf:
                                        if isinstance(linha_rf, dict):
                                            tarefas_rf.append(linha_rf)
                                        elif isinstance(linha_rf, (list, tuple)) and len(linha_rf) >= 2:
                                            tarefas_rf.append({
                                                "materia": str(linha_rf[0] or "Geral").strip(),
                                                "tema": str(linha_rf[1] or "Sem tema").strip(),
                                                "cor": str(linha_rf[2] or "azul").strip(),
                                                "data": str(linha_rf[3] or "").strip(),
                                                "dia": str(linha_rf[4] or "").strip(),
                                            })
                                except Exception as exc:
                                    st.warning(f"{origem_desc_rf}: erro na extração — {exc}")
                                prog_rf.progress((i + 1) / total_prints_rf)

                    # Fallback textual antigo para instalações sem PyMuPDF.
                    if textos_pdf_rf and client_rf is not None:
                        prompt_text_pdf_rf = (
                            "Extraia TODAS as aulas/temas/tarefas do texto de cronograma abaixo. "
                            "Preserve a ordem. Retorne SOMENTE JSON válido no formato "
                            "{\"tarefas\":[[\"materia\",\"tema_ou_aula\",\"cor\",\"data\",\"dia\"]]}. "
                            "Não invente datas."
                        )
                        for origem_desc_text_rf, texto_pag_rf in textos_pdf_rf:
                            try:
                                r_text_pdf_rf = chamar_ia(client_rf, modelo=MODELO_TEXTO, messages=[{"role":"user","content":prompt_text_pdf_rf + "\n\n" + texto_pag_rf}], temperature=.05, max_tokens=900)
                                dados_text_pdf_rf = extrair_json_seguro(r_text_pdf_rf.choices[0].message.content or "")
                                for linha_rf in (dados_text_pdf_rf.get("tarefas", []) if isinstance(dados_text_pdf_rf, dict) else []):
                                    if isinstance(linha_rf, dict):
                                        tarefas_rf.append(linha_rf)
                                    elif isinstance(linha_rf, (list, tuple)) and len(linha_rf) >= 2:
                                        tarefas_rf.append({"materia":str(linha_rf[0] or "Geral"),"tema":str(linha_rf[1] or "Sem tema"),"cor":str(linha_rf[2] or "azul"),"data":str(linha_rf[3] or ""),"dia":str(linha_rf[4] or "")})
                            except Exception as exc_text_pdf_rf:
                                st.warning(f"{origem_desc_text_rf}: erro na extração textual — {exc_text_pdf_rf}")

                    if tarefas_rf:
                        # Evita duplicatas dentro da mesma importação.
                        vistos = set()
                        novas_rf = []
                        for t in tarefas_rf:
                            tema = str(t.get("tema", "Sem tema")).strip() or "Sem tema"
                            chave = (normalizar_area(t.get("materia"), mapa_aulas), tema.casefold(), str(t.get("data", "")).strip().casefold(), str(t.get("dia", "")).strip().casefold())
                            if chave in vistos:
                                continue
                            vistos.add(chave)
                            novas_rf.append(t)

                        # Preserva a ordem visual retornada pela leitura do print.
                        # A associação de dia/data é feita pela IA olhando o layout inteiro;
                        # não tentamos "corrigir" isso depois com uma ordenação que poderia
                        # esconder uma associação visual incorreta.
                        novas_rf = novas_rf

                        batch_rf = db.batch()
                        for i_rf, t in enumerate(novas_rf):
                            if i_rf and i_rf % 400 == 0:  # Firestore aceita até 500 gravações por envio
                                batch_rf.commit(); batch_rf = db.batch()
                            ref_rf = db.collection("revisoes_finais").document()
                            item_rf = {
                                "usuario_id": u_id,
                                "tipo": "tema",
                                "bloco": nome_rf.strip() or "Reta final",
                                "data": str(t.get("data", "")).strip(),
                                "dia": str(t.get("dia", "")).strip(),
                                "materia": normalizar_area(t.get("materia"), mapa_aulas),
                                "tema": str(t.get("tema", "Sem tema")).strip() or "Sem tema",
                                "prioridade": 1 if "azul" in str(t.get("cor", "")).casefold() else 2 if "verde" in str(t.get("cor", "")).casefold() else 3 if "amarelo" in str(t.get("cor", "")).casefold() else 4 if "vermelho" in str(t.get("cor", "")).casefold() else 5,
                                "concluido": False,
                                "data_conclusao": None,
                                "criado_em": get_agora().strftime("%Y-%m-%d %H:%M:%S.%f"),
                            }
                            batch_rf.set(ref_rf, item_rf)
                            item_rf["id"] = ref_rf.id
                            st.session_state.dados.setdefault("revisoes_finais", []).append(item_rf)
                        batch_rf.commit()
                        st.session_state["prints_revisao_final"] = []
                        st.toast(f"{len(novas_rf)} temas extraídos para a reta final!", icon="🎯")
                        st.rerun()
                    else:
                        st.warning("Nenhuma tarefa foi identificada. PDFs textuais são lidos diretamente; se você enviou uma imagem ou PDF escaneado, verifique a legibilidade e a conexão da IA.")

        if _sec_rf == "Agenda de revisões":
            # =========================================================
            # CRONOGRAMA EXCLUSIVO DE REVISÕES DA RETA FINAL
            # As revisões são derivadas somente das questões da Revisão Final.
            # =========================================================
            st.markdown("### Cronograma de Revisões — Revisão Final")
            st.caption("Intervalos por aproveitamento: vermelho <60% começa em 1 dia; azul 60–69,9% em 2 dias; amarelo 70–80% em 3 dias; verde >80% em 7 dias. O nome e a cor no calendário identificam a faixa de aproveitamento.")

            # Migração opcional dos desempenhos já salvos para o novo espaçamento.
            # Não altera os temas importados do cronograma final; atualiza apenas
            # registros do tipo 'questoes' e preserva, por ordem, revisões concluídas.
            if questoes_rf:
                st.info(f"Há {len(questoes_rf)} registro(s) de desempenho. Use o botão abaixo para atualizar os registros antigos conforme a faixa de aproveitamento: vermelho (1, 7, 14, 30, 45, 60 dias), azul (2, 7, 14, 30, 45, 60), amarelo (3, 14, 30, 45, 60) e verde (7, 30, 45, 60).")
                if st.button("Atualizar revisões já cadastradas", key="rf_migrar_revisoes_existentes", use_container_width=True):
                    batch_migracao_rf = db.batch()
                    atualizados_rf = []
                    erros_migracao_rf = []
                    for registro_rf in questoes_rf:
                        try:
                            registro_id_rf = str(registro_rf.get("id", ""))
                            if not registro_id_rf:
                                continue
                            pct_migracao_rf = safe_float(registro_rf.get("percentual", 0))
                            if pct_migracao_rf > 80:
                                nivel_migracao_rf = "🟢 Domínio — desempenho excelente"
                                intervalos_migracao_rf = [7, 30, 45, 60]
                            elif pct_migracao_rf >= 70:
                                nivel_migracao_rf = "🟡 Bom desempenho — consolidar"
                                intervalos_migracao_rf = [3, 14, 30, 45, 60]
                            elif pct_migracao_rf >= 60:
                                nivel_migracao_rf = "🔵 Atenção — reforçar pontos fracos"
                                intervalos_migracao_rf = [2, 7, 14, 30, 45, 60]
                            else:
                                nivel_migracao_rf = "🔴 Baixo desempenho — prioridade alta"
                                intervalos_migracao_rf = [1, 7, 14, 30, 45, 60]

                            data_base_salva_rf = registro_rf.get("data_realizacao")
                            if data_base_salva_rf:
                                base_migracao_rf = parse_data(data_base_salva_rf)
                            else:
                                datas_antigas_rf = sorted([parse_data(x) for x in (registro_rf.get("revisoes", []) or []) if x])
                                if datas_antigas_rf:
                                    base_migracao_rf = datas_antigas_rf[0] - timedelta(days=1)
                                else:
                                    base_migracao_rf = hoje
                            if hasattr(base_migracao_rf, "date"):
                                base_migracao_rf = base_migracao_rf.date()

                            revisoes_novas_rf = [str(base_migracao_rf + timedelta(days=d)) for d in intervalos_migracao_rf]
                            status_antigo_rf = registro_rf.get("revisoes_status", {}) or {}
                            datas_antigas_ordenadas_rf = sorted([parse_data(x) for x in (registro_rf.get("revisoes", []) or []) if parse_data(x)])
                            status_novo_rf = {}
                            for indice_rf, data_nova_rf in enumerate(revisoes_novas_rf):
                                if indice_rf < len(datas_antigas_ordenadas_rf):
                                    data_antiga_rf = datas_antigas_ordenadas_rf[indice_rf]
                                    if hasattr(data_antiga_rf, "date"):
                                        data_antiga_rf = data_antiga_rf.date()
                                    chave_antiga_rf = data_antiga_rf.strftime("%Y-%m-%d")
                                    status_valor_rf = status_antigo_rf.get(chave_antiga_rf)
                                    if status_valor_rf:
                                        status_novo_rf[data_nova_rf] = status_valor_rf

                            atualizacao_rf = {
                                "revisoes": revisoes_novas_rf,
                                "nivel": nivel_migracao_rf,
                                "revisoes_status": status_novo_rf,
                            }
                            batch_migracao_rf.update(db.collection("revisoes_finais").document(registro_id_rf), atualizacao_rf)
                            copia_rf = dict(registro_rf)
                            copia_rf.update(atualizacao_rf)
                            atualizados_rf.append(copia_rf)
                        except Exception as erro_rf:
                            erros_migracao_rf.append(f"{registro_rf.get('tema', 'Registro')}: {erro_rf}")
                    if atualizados_rf:
                        try:
                            batch_migracao_rf.commit()
                            ids_atualizados_rf = {str(x.get("id", "")) for x in atualizados_rf}
                            st.session_state.dados["revisoes_finais"] = [
                                next((novo_rf for novo_rf in atualizados_rf if str(novo_rf.get("id", "")) == str(item_rf.get("id", ""))), item_rf)
                                if str(item_rf.get("id", "")) in ids_atualizados_rf else item_rf
                                for item_rf in st.session_state.dados.get("revisoes_finais", [])
                            ]
                            st.toast(f"{len(atualizados_rf)} registro(s) atualizado(s) conforme a faixa de aproveitamento.", icon="✅")
                            if erros_migracao_rf:
                                st.warning("Alguns registros não foram preparados: " + "; ".join(erros_migracao_rf[:3]))
                            st.rerun()
                        except Exception as erro_commit_rf:
                            mostrar_erro("Não foi possível salvar a atualização", erro_commit_rf)
                    else:
                        st.warning("Nenhum registro antigo pôde ser atualizado.")

            agenda_rf = []
            for q in questoes_rf:
                tema_ag = limpar_texto(q.get("tema", "Sem tema")) or "Sem tema"
                # Remove classificações antigas já gravadas no início do tema para evitar duplicidade.
                tema_ag = re.sub(r"^(?:(?:🔴|🔵|🟡|🟢)\s*)?(?:Recuperação|Atenção|Consolidação|Domínio)\s*:\s*(?:(?:🔴|🔵|🟡|🟢)\s*)?", "", tema_ag, flags=re.IGNORECASE).strip()
                tema_ag = re.sub(r"^(?:(?:🔴|🔵|🟡|🟢)\s*)?(?:Recuperação|Atenção|Consolidação|Domínio)\s*[-—:]\s*", "", tema_ag, flags=re.IGNORECASE).strip()
                pct_ag = safe_float(q.get("percentual", 0))
                data_base_ag = parse_data(q.get("data_realizacao")) if q.get("data_realizacao") else None
                datas_ag = q.get("revisoes", []) or []
                status_ag = q.get("revisoes_status", {}) or {}
                for data_ag in datas_ag:
                    dt_ag = parse_data(data_ag)
                    if dt_ag:
                        chave_ag = dt_ag.strftime("%Y-%m-%d")
                        dias_revisao_ag = (dt_ag - data_base_ag).days if data_base_ag else 0
                        rotulo_revisao_ag = f"R{dias_revisao_ag}" if dias_revisao_ag > 0 else "Revisão"
                        agenda_rf.append({
                            "id": str(q.get("id", "")),
                            "tema": tema_ag,
                            "rotulo_revisao": rotulo_revisao_ag,
                            "percentual": pct_ag,
                            "data": dt_ag,
                            "status": str(status_ag.get(chave_ag, "pendente")).lower(),
                            "nivel": str(q.get("nivel", "")),
                            "questoes": safe_int(q.get("questoes")),
                            "acertos": safe_int(q.get("acertos")),
                            "erros": safe_int(q.get("erros")),
                        })

            hoje_rf = hoje
            pend_ag = [r for r in agenda_rf if r["status"] not in ("concluida", "concluída", "concluido", "concluído")]
            hoje_ag = [r for r in pend_ag if r["data"] == hoje_rf]
            futuras_ag = sorted([r for r in pend_ag if r["data"] > hoje_rf], key=lambda x: x["data"])
            atrasadas_ag = [r for r in pend_ag if r["data"] < hoje_rf]

            a1, a2, a3, a4 = st.columns(4)
            a1.metric("Para hoje", len(hoje_ag))
            a2.metric("Atrasadas", len(atrasadas_ag))
            a3.metric("Próximas", len(futuras_ag))
            a4.metric("Total pendente", len(pend_ag))

            # =========================================================
            # CALENDÁRIO MENSAL — VISÃO AMPLA DA REVISÃO FINAL
            # =========================================================
            st.markdown("#### Calendário da Revisão Final")
            st.caption("Visão mensal completa para você enxergar toda a reta final de uma só vez. Cada data mostra as revisões programadas e o desempenho dos temas.")

            calendario_rf = []
            for r in agenda_rf:
                pct_cal_rf = float(r["percentual"] or 0)
                if pct_cal_rf > 80:
                    faixa_cal_rf = "🟢 Domínio"
                elif pct_cal_rf >= 70:
                    faixa_cal_rf = "🟡 Consolidação"
                elif pct_cal_rf >= 60:
                    faixa_cal_rf = "🔵 Atenção"
                else:
                    faixa_cal_rf = "🔴 Recuperação"
                feita_rf = r["status"] in ("concluida", "concluída", "concluido", "concluído")
                calendario_rf.append({
                    "id": r["id"] + "_" + r["data"].strftime("%Y%m%d"),
                    "tema": f"{'✓ ' if feita_rf else ''}{r.get('rotulo_revisao', 'Revisão')} · {r['tema']}",
                    "area": "Geral",
                    "cor_percentual": cor_percentual_acerto(pct_cal_rf),
                    "ciclo": "Revisão Final",
                    "data_agendada_obj": r["data"],
                    "status": "Concluída" if r["status"] in ("concluida", "concluída", "concluido", "concluído") else "Pendente",
                    "percentual": pct_cal_rf,
                })
            if "rf_cal_mes" not in st.session_state:
                st.session_state.rf_cal_mes = hoje.month
            if "rf_cal_ano" not in st.session_state:
                st.session_state.rf_cal_ano = hoje.year

            nav_mes("rf_cal_mes", "rf_cal_ano", "rf_prev_mes_principal", "rf_next_mes_principal")

            # Resumo visual do mês selecionado.
            cal_mes_itens = [r for r in agenda_rf if r["data"].year == st.session_state.rf_cal_ano and r["data"].month == st.session_state.rf_cal_mes]
            cal_mes_concl = [r for r in cal_mes_itens if r["status"] in ("concluida", "concluída", "concluido", "concluído")]
            st.caption(f"Neste mês: {len(cal_mes_itens)} revisões, {len(cal_mes_concl)} concluídas, {len(cal_mes_itens) - len(cal_mes_concl)} pendentes" + (f", aproveitamento médio de {sum(r['percentual'] for r in cal_mes_itens) / len(cal_mes_itens):.1f}%" if cal_mes_itens else ""))
            media_mes = sum(r["percentual"] for r in cal_mes_itens) / len(cal_mes_itens) if cal_mes_itens else 0

            st.markdown(gerar_calendario_revisoes_html(calendario_rf, st.session_state.rf_cal_ano, st.session_state.rf_cal_mes), unsafe_allow_html=True)
            st.caption("🔴 <60% · 🔵 60–69% · 🟡 70–80% · 🟢 >80% — a cor indica a faixa de aproveitamento; ✓ = revisão já feita")

            # =========================================================
            # CRONOGRAMA DIÁRIO — REVISÃO FINAL
            # Mostra explicitamente DIA DA SEMANA + DATA, como o
            # Cronograma IA, mas usando somente as revisões da reta final.
            # =========================================================
            st.markdown("#### Detalhamento por dia")
            st.caption("Cada revisão aparece no dia exato em que deverá ser feita. A organização é independente do Cronograma IA.")

            if not agenda_rf:
                st.info("Ainda não existem revisões programadas. Registre seu desempenho em **Registrar questões**.")
            else:
                # Semana selecionada: começa sempre na segunda-feira.
                datas_agenda = [r["data"] for r in agenda_rf]
                primeira_data = min(datas_agenda)
                ultima_data = max(datas_agenda)

                if "rf_semana_inicio" not in st.session_state:
                    base_sem = hoje_rf - timedelta(days=hoje_rf.weekday())
                    # Se houver revisões futuras antes/depois, começamos pela semana atual.
                    st.session_state.rf_semana_inicio = base_sem

                inicio_sem = st.session_state.rf_semana_inicio
                fim_sem = inicio_sem + timedelta(days=6)

                def _rf_sem_mover(dias):
                    st.session_state.rf_semana_inicio = st.session_state.rf_semana_inicio + timedelta(days=dias)
                nav_linha(f"<div class='rp-navtit'><b>{inicio_sem.strftime('%d/%m')} – {fim_sem.strftime('%d/%m/%Y')}</b><small>Semana da Revisão Final</small></div>",
                          "rf_sem_prev", "rf_sem_next", lambda: _rf_sem_mover(-7), lambda: _rf_sem_mover(7), ("Semana anterior", "Próxima semana"))

                # Atalho para a semana atual e para a primeira semana com conteúdo.
                with _caixa("rprow_rfatalhos"):
                    at1, at2 = st.columns(2)
                    if at1.button("Semana atual", key="rf_sem_hoje", use_container_width=True):
                        st.session_state.rf_semana_inicio = hoje_rf - timedelta(days=hoje_rf.weekday())
                        st.rerun()
                    primeira_semana = primeira_data - timedelta(days=primeira_data.weekday())
                    if at2.button("Primeira revisão", key="rf_sem_primeira", use_container_width=True):
                        st.session_state.rf_semana_inicio = primeira_semana
                        st.rerun()

                nomes_dias_rf = [
                    "Segunda-feira", "Terça-feira", "Quarta-feira", "Quinta-feira",
                    "Sexta-feira", "Sábado", "Domingo"
                ]
                agenda_semana = [r for r in agenda_rf if inicio_sem <= r["data"] <= fim_sem]
                concl_semana = [r for r in agenda_semana if r["status"] in ("concluida", "concluída", "concluido", "concluído")]
                pct_semana = (len(concl_semana) / len(agenda_semana) * 100) if agenda_semana else 0

                st.progress(min(max(pct_semana / 100, 0), 1), text=f"Semana: {len(concl_semana)} de {len(agenda_semana)} revisões concluídas ({pct_semana:.0f}%)")

                ordem_prioridade_rf = {"🔴": 0, "🟠": 1, "🟡": 2, "🟢": 3, "🔵": 4}
                for indice_dia in range(7):
                    data_dia = inicio_sem + timedelta(days=indice_dia)
                    nome_dia = nomes_dias_rf[indice_dia]
                    itens_dia = [r for r in agenda_semana if r["data"] == data_dia]
                    itens_dia.sort(key=lambda x: (x["status"] in ("concluida", "concluída", "concluido", "concluído"), x["tema"].casefold()))

                    eh_hoje = data_dia == hoje_rf
                    marcador = " · HOJE" if eh_hoje else ""
                    if itens_dia:
                        st.markdown(
                            f"<div style='margin-top:14px;padding:10px 14px;border-left:4px solid var(--rp-accent);background:var(--rp-surface);border-radius:8px 8px 0 0'>"
                            f"<strong style='font-size:1.02rem'>{nome_dia.upper()}</strong> · <strong>{data_dia.strftime('%d/%m/%Y')}</strong>"
                            f"<span style='color:var(--rp-accent);font-weight:800'>{html.escape(marcador)}</span>"
                            f"<br><small style='color:var(--rp-muted)'>{len(itens_dia)} revisão(ões) programada(s)</small></div>",
                            unsafe_allow_html=True
                        )
                        for rev_dia in itens_dia:
                            concluida_dia = rev_dia["status"] in ("concluida", "concluída", "concluido", "concluído")
                            cor_dia = cor_percentual_acerto(rev_dia["percentual"])
                            situacao_dia = "✅ Concluída" if concluida_dia else ("📆 Hoje" if eh_hoje else ("⚠️ Atrasada" if data_dia < hoje_rf else "🗓️ Programada"))
                            with _caixa(f"rprow_chk_rf_{rev_dia['id']}_{data_dia.strftime('%Y%m%d')}", border=True):
                                d1, d2, d3 = st.columns([0.08, 3.5, 0.9])
                                with d1:
                                    if not concluida_dia:
                                        if st.button("✓", key=f"rf_day_done_{rev_dia['id']}_{data_dia.strftime('%Y%m%d')}", help="Concluir esta revisão"):
                                            atual = next((x for x in questoes_rf if str(x.get("id")) == rev_dia["id"]), None)
                                            if atual is not None:
                                                status_atual = dict(atual.get("revisoes_status", {}) or {})
                                                status_atual[data_dia.strftime("%Y-%m-%d")] = "concluida"
                                                db_update("revisoes_finais", "revisoes_finais", rev_dia["id"], {"revisoes_status": status_atual})
                                                atual["revisoes_status"] = status_atual
                                                st.toast("Revisão concluída!", icon="✅")
                                                st.rerun()
                                    else:
                                        st.markdown("<div style='padding-top:5px'>✅</div>", unsafe_allow_html=True)
                                with d2:
                                    tema_dia = html.escape(f"{rev_dia.get('rotulo_revisao', 'Revisão')} · {rev_dia['tema']}")
                                    texto_extra = f"{situacao_dia} · {rev_dia['questoes']} questões · {rev_dia['acertos']} acertos · {rev_dia['erros']} erros"
                                    st.markdown(
                                        f"<div style='padding:3px 0'><span style='color:{cor_dia};font-weight:900'>●</span> "
                                        f"<strong>{tema_dia}</strong><br><small style='color:var(--rp-muted)'>{texto_extra}</small></div>",
                                        unsafe_allow_html=True
                                    )
                                with d3:
                                    st.markdown(
                                        f"<div style='text-align:right;padding-top:4px'><small style='color:var(--rp-muted)'>ACERTO</small><br><strong style='font-size:1.12rem;color:{cor_dia}'>{rev_dia['percentual']:.1f}%</strong></div>",
                                        unsafe_allow_html=True
                                    )
                    else:
                        # Mantém os 7 dias visíveis, mesmo quando não há revisão.
                        st.markdown(
                            f"<div style='margin-top:8px;padding:9px 14px;border-left:3px solid var(--rp-border);color:var(--rp-muted)'>"
                            f"<strong>{nome_dia}</strong> · {data_dia.strftime('%d/%m/%Y')} · <span>Sem revisões programadas</span></div>",
                            unsafe_allow_html=True
                        )

                st.divider()

            _sec_rf_ag = rp_secoes(['Pendentes', 'Histórico'], "sec_rf_ag")

            if _sec_rf_ag == "Pendentes":
                f1_ag, f2_ag = st.columns(2)
                vis_ag = f1_ag.radio("Filtro rápido", ["📆 Para Hoje", "⚠️ Atrasadas", "🗓️ Próximos 7 Dias", "♾️ Todas Futuras"], horizontal=True, key="rf_ag_vis")
                ord_ag = f2_ag.radio("Ordem", ["🚨 Urgência", "🕰️ Mais Antigas", "🆕 Mais Recentes"], horizontal=True, key="rf_ag_ord")

                if vis_ag == "📆 Para Hoje":
                    lista_ag = list(hoje_ag)
                elif vis_ag == "⚠️ Atrasadas":
                    lista_ag = list(atrasadas_ag)
                elif vis_ag == "🗓️ Próximos 7 Dias":
                    limite_ag = hoje_rf + timedelta(days=7)
                    lista_ag = [r for r in pend_ag if hoje_rf <= r["data"] <= limite_ag]
                else:
                    lista_ag = [r for r in pend_ag if r["data"] >= hoje_rf]

                if "Mais Antigas" in ord_ag:
                    lista_ag.sort(key=lambda x: x["data"])
                elif "Mais Recentes" in ord_ag:
                    lista_ag.sort(key=lambda x: x["data"], reverse=True)
                else:
                    lista_ag.sort(key=lambda x: (x["data"] < hoje_rf, x["data"]))

                if not lista_ag:
                    st.success("🎉 Nenhuma revisão pendente para este filtro.")
                for rev_ag in lista_ag:
                    cor_ag = cor_percentual_acerto(rev_ag["percentual"])
                    if rev_ag["data"] < hoje_rf:
                        situacao_ag = "⚠️ Atrasada"
                    elif rev_ag["data"] == hoje_rf:
                        situacao_ag = "📆 Hoje"
                    else:
                        situacao_ag = "🗓️ Futura"
                    with st.container(border=True):
                        c_ag1, c_ag2 = st.columns([0.76, 0.24])
                        with c_ag1:
                            st.markdown(f"<h5 style='margin-bottom:2px'><span style='color:{cor_ag}'>⬤</span> {html.escape(str(rev_ag.get('rotulo_revisao', 'Revisão')) + ' · ' + str(rev_ag['tema']))}</h5>", unsafe_allow_html=True)
                            st.caption(f"{situacao_ag} · **{rev_ag['data'].strftime('%d/%m/%Y')}** · Desempenho original: **{rev_ag['percentual']:.1f}%** · {rev_ag['questoes']} questões ({rev_ag['acertos']} acertos / {rev_ag['erros']} erros)")
                        with c_ag2:
                            st.markdown(f"<div style='text-align:right;padding-top:6px'><span style='font-size:.72rem;color:var(--rp-muted)'>APROVEITAMENTO</span><br><strong style='font-size:1.25rem;color:{cor_ag}'>{rev_ag['percentual']:.1f}%</strong></div>", unsafe_allow_html=True)
                        if st.button("Concluir revisão", key=f"rf_ag_done_{rev_ag['id']}_{rev_ag['data'].strftime('%Y%m%d')}", use_container_width=True):
                            atual = next((x for x in questoes_rf if str(x.get("id")) == rev_ag["id"]), None)
                            if atual is not None:
                                status_atual = dict(atual.get("revisoes_status", {}) or {})
                                status_atual[rev_ag["data"].strftime("%Y-%m-%d")] = "concluida"
                                db_update("revisoes_finais", "revisoes_finais", rev_ag["id"], {"revisoes_status": status_atual})
                                atual["revisoes_status"] = status_atual
                                st.toast("Revisão concluída!", icon="✅")
                                st.rerun()

            if _sec_rf_ag == "Histórico":
                concl_ag = [r for r in agenda_rf if r["status"] in ("concluida", "concluída", "concluido", "concluído")]
                if not concl_ag:
                    st.info("Nenhuma revisão da Revisão Final foi concluída ainda.")
                else:
                    concl_ag.sort(key=lambda x: x["data"], reverse=True)
                    for rev_ag in concl_ag:
                        cor_ag = cor_percentual_acerto(rev_ag["percentual"])
                        st.markdown(f"<div style='padding:10px 12px;border:1px solid var(--rp-border);border-left:4px solid {cor_ag};border-radius:7px;margin:6px 0'><strong>✅ {html.escape(str(rev_ag.get('rotulo_revisao', 'Revisão')) + ' · ' + str(rev_ag['tema']))}</strong> · <span style='color:{cor_ag};font-weight:800'>{rev_ag['percentual']:.1f}%</span><br><small>Revisão de {rev_ag['data'].strftime('%d/%m/%Y')} · {rev_ag['questoes']} questões · {rev_ag['acertos']} acertos · {rev_ag['erros']} erros</small></div>", unsafe_allow_html=True)

        if _sec_rf == "Registrar questões":
            st.markdown("### Desempenho → próximas revisões")
            st.caption("Informe questões, acertos e erros. A porcentagem é calculada automaticamente e o sistema define o intervalo de revisão.")
            cq1, cq2 = st.columns(2)
            with cq1:
                area_qf = st.selectbox("Área / matéria", AREAS_MED, key="rf_q_area")
                sub_qf = ""
                if area_qf == "Clínica Médica":
                    sub_qf = st.selectbox("Subespecialidade", SUB_CM, key="rf_q_sub_cm")
                elif area_qf == "Cirurgia Geral":
                    sub_qf = st.selectbox("Subespecialidade", SUB_CG, key="rf_q_sub_cg")
                tema_qf = st.text_input("Tema / bloco", placeholder="Ex.: Sepse", key="rf_q_tema")
                total_qf = st.number_input("Questões feitas", min_value=0, step=1, value=0, key="rf_q_total")
                acertos_qf = st.number_input("Acertos", min_value=0, step=1, value=0, key="rf_q_acertos")
                erros_qf = st.number_input("Erros", min_value=0, step=1, value=0, key="rf_q_erros")
            with cq2:
                data_base_qf = st.date_input("Data da realização", value=hoje, key="rf_q_data")
                calculo_qf = acertos_qf + erros_qf
                pct_qf = (acertos_qf / calculo_qf * 100) if calculo_qf else 0
                if calculo_qf:
                    if calculo_qf != total_qf:
                        st.warning(f"Acertos + erros = {calculo_qf}, mas você informou {total_qf} questões.")
                    cor_qf = cor_percentual_acerto(pct_qf)
                    st.markdown(f"<div style='border:1px solid {cor_qf};border-left:4px solid {cor_qf};padding:14px;border-radius:8px;margin-top:8px'><div style='color:var(--rp-muted);font-size:.72rem;text-transform:uppercase'>Aproveitamento</div><div style='font-size:2rem;font-weight:800;color:{cor_qf}'>{pct_qf:.1f}%</div></div>", unsafe_allow_html=True)
                    # O primeiro intervalo depende da faixa de aproveitamento.
                    if pct_qf > 80:
                        nivel = "🟢 Domínio — desempenho excelente"
                        intervalo = [7, 30, 45, 60]
                    elif pct_qf >= 70:
                        nivel = "🟡 Bom desempenho — consolidar"
                        intervalo = [3, 14, 30, 45, 60]
                    elif pct_qf >= 60:
                        nivel = "🔵 Atenção — reforçar pontos fracos"
                        intervalo = [2, 7, 14, 30, 45, 60]
                    else:
                        nivel = "🔴 Baixo desempenho — prioridade alta"
                        intervalo = [1, 7, 14, 30, 45, 60]
                    st.markdown(f"**{nivel}**")
                    st.markdown("**Próximas revisões**")
                    for dias_rev in intervalo:
                        d_rev = data_base_qf + timedelta(days=dias_rev)
                        st.markdown(f"• **+{dias_rev} dia(s)** → {d_rev.strftime('%d/%m/%Y')}")
                    if tema_qf.strip() and total_qf == calculo_qf and st.button("Salvar desempenho e revisões", use_container_width=True, type="primary", key="rf_q_save"):
                        ref_qf = db.collection("revisoes_finais").document()
                        item_qf = {
                            "usuario_id": u_id, "tipo": "questoes", "tema": tema_qf.strip(),
                            "area": area_qf, "subespecialidade": sub_qf,
                            "questoes": int(total_qf), "acertos": int(acertos_qf), "erros": int(erros_qf),
                            "percentual": round(pct_qf, 1), "nivel": nivel,
                            "data_realizacao": str(data_base_qf),
                            "revisoes": [str(data_base_qf + timedelta(days=d)) for d in intervalo],
                            "criado_em": get_agora().strftime("%Y-%m-%d %H:%M:%S.%f")
                        }
                        ref_qf.set(item_qf)
                        item_qf["id"] = ref_qf.id
                        st.session_state.dados.setdefault("revisoes_finais", []).append(item_qf)
                        st.toast("Desempenho salvo! Revisões programadas conforme sua faixa de aproveitamento.", icon="📅")
                        st.rerun()
                else:
                    st.info("Informe acertos e erros para calcular seu aproveitamento.")

            if questoes_rf:
                st.divider()
                st.markdown("#### Histórico de desempenho")
                for qf in sorted(questoes_rf, key=lambda x: str(x.get("criado_em", "")), reverse=True):
                    pct_hist = safe_float(qf.get("percentual", 0))
                    cor_hist = cor_percentual_acerto(pct_hist)
                    revs_hist = qf.get("revisoes", [])
                    id_hist = str(qf.get("id", ""))
                    hist_col, del_col = st.columns([6, 1.2])
                    with hist_col:
                        st.markdown(
                            f"<div style='padding:10px 12px;border:1px solid var(--rp-border);border-left:4px solid {cor_hist};border-radius:7px;margin:6px 0'>"
                            f"<strong>{html.escape(str(qf.get('tema','Tema')))}</strong> · <span style='color:{cor_hist};font-weight:800'>{pct_hist:.1f}%</span><br>"
                            f"<small>{html.escape(str(qf.get('area','Geral')))}" + (f" · {html.escape(str(qf.get('subespecialidade')))}" if qf.get('subespecialidade') else "") + f" · {safe_int(qf.get('questoes'))} questões · {safe_int(qf.get('acertos'))} acertos · {safe_int(qf.get('erros'))} erros · Revisões: {', '.join(formatar_data_br(x) for x in (revs_hist or []))}</small></div>",
                            unsafe_allow_html=True
                        )
                    with del_col:
                        if id_hist and st.button("Excluir", key=f"rf_excluir_questoes_{id_hist}", help="Excluir este registro de questões e remover suas revisões da agenda", use_container_width=True):
                            st.session_state["rf_confirmar_exclusao_questoes_id"] = id_hist
                    if st.session_state.get("rf_confirmar_exclusao_questoes_id") == id_hist:
                        st.warning(f"Excluir o registro de questões de '{qf.get('tema', 'Tema')}'? As revisões vinculadas a este registro também sairão da agenda da Revisão Final.")
                        conf_col, canc_col = st.columns(2)
                        with conf_col:
                            if st.button("Confirmar exclusão", key=f"rf_confirmar_excluir_questoes_{id_hist}", type="primary", use_container_width=True):
                                try:
                                    db.collection("revisoes_finais").document(id_hist).delete()
                                    st.session_state.dados["revisoes_finais"] = [
                                        reg for reg in st.session_state.dados.get("revisoes_finais", [])
                                        if str(reg.get("id", "")) != id_hist
                                    ]
                                    st.session_state.pop("rf_confirmar_exclusao_questoes_id", None)
                                    st.toast("Registro excluído; revisões removidas da agenda.", icon="🗑️")
                                    st.rerun()
                                except Exception as erro_exclusao_rf:
                                    mostrar_erro("Não foi possível excluir o registro", erro_exclusao_rf)
                        with canc_col:
                            if st.button("Cancelar", key=f"rf_cancelar_excluir_questoes_{id_hist}", use_container_width=True):
                                st.session_state.pop("rf_confirmar_exclusao_questoes_id", None)
                                st.rerun()

    elif menu == "🗓️ Cronograma IA":
        # =============================================================
        # CRONOGRAMA 2.9 — PLANEJADOR SIMPLES E DIRETO
        # =============================================================
        meu_crono = list(dados_cronogramas or [])
        total_crono = len(meu_crono)
        concluidos_crono = [t for t in meu_crono if bool(t.get("concluido"))]
        pendentes_crono = [t for t in meu_crono if not bool(t.get("concluido"))]
        taxa_crono = (len(concluidos_crono) / total_crono * 100) if total_crono else 0

        st.markdown(f"""
        <div class="rp-simple-crono-head">
          <div><div class="rp-kicker">PLANEJAMENTO</div>
          <div class="rp-simple-crono-title">Meu cronograma</div>
          <div class="rp-simple-crono-sub">Um lugar para saber exatamente o que estudar hoje e o que vem depois.</div></div>
          <div class="rp-simple-crono-progress"><strong>{taxa_crono:.0f}%</strong><span>concluído</span></div>
        </div>""", unsafe_allow_html=True)

        if total_crono:
            st.progress(min(max(taxa_crono/100,0),1), text=f"{len(concluidos_crono)} de {total_crono} metas concluídas ({taxa_crono:.0f}%)")

        _sec_crono = rp_secoes(['Meu plano', 'Nova meta', 'Importar com IA'], "sec_crono")

        if _sec_crono == "Meu plano":
            if not meu_crono:
                st.info("Seu cronograma está vazio. Crie uma meta ou importe seu cronograma com IA.")
            else:
                # Ordem das semanas: a ÚLTIMA SEMANA INSERIDA aparece primeiro.
                # Usa criado_em quando disponível e data_importacao como fallback para
                # cronogramas antigos. A ordem é calculada por semana, não pela ordem
                # em que o Firestore devolveu os documentos.
                semanas_info = {}
                for c in meu_crono:
                    sem = str(c.get("semana") or "Sem semana").strip() or "Sem semana"
                    bruto = c.get("criado_em") or c.get("data_importacao") or ""
                    try:
                        ordem_dt = pd.to_datetime(bruto, errors="coerce")
                        if pd.isna(ordem_dt): ordem_dt = pd.Timestamp.min
                    except Exception:
                        ordem_dt = pd.Timestamp.min
                    if sem not in semanas_info or ordem_dt > semanas_info[sem]:
                        semanas_info[sem] = ordem_dt

                def chave_semana_num(x):
                    nums = re.findall(r"\d+", x)
                    return int(nums[-1]) if nums else -1

                # Principal: inserção mais recente.
                # Desempate: maior número da semana; depois nome.
                semanas = sorted(
                    semanas_info.keys(),
                    key=lambda x: (semanas_info[x], chave_semana_num(x), x.casefold()),
                    reverse=True
                )
                f1,f2,f3 = st.columns([1.2,1.2,2])
                filtro_sem = f1.selectbox("Semana", ["Todas"]+semanas, key="crono29_sem")
                filtro_status = f2.selectbox("Status", ["Todos","Pendentes","Concluídas"], key="crono29_status")
                busca = f3.text_input("Buscar tema", placeholder="Ex.: insuficiência cardíaca", key="crono29_busca")
                filtradas=meu_crono
                if filtro_sem!="Todas": filtradas=[x for x in filtradas if str(x.get("semana") or "Sem semana")==filtro_sem]
                if filtro_status=="Pendentes": filtradas=[x for x in filtradas if not bool(x.get("concluido"))]
                elif filtro_status=="Concluídas": filtradas=[x for x in filtradas if bool(x.get("concluido"))]
                if busca:
                    q=busca.casefold(); filtradas=[x for x in filtradas if q in str(x.get("tema","")).casefold() or q in normalizar_area(x.get("materia"), mapa_aulas).casefold()]

                if not filtradas:
                    st.warning("Nenhuma meta encontrada com esses filtros.")
                else:
                    dias=["Segunda-feira","Terça-feira","Quarta-feira","Quinta-feira","Sexta-feira","Sábado","Domingo"]
                    semanas_exibir=semanas if filtro_sem=="Todas" else [filtro_sem]
                    for sem in semanas_exibir:
                        itens_sem=[x for x in filtradas if str(x.get("semana") or "Sem semana")==sem]
                        if not itens_sem: continue
                        done=sum(bool(x.get("concluido")) for x in itens_sem)
                        pct=done/len(itens_sem)*100
                        with st.container(border=True):
                            cab_sem_a, cab_sem_b = st.columns([5.5, 1.2])
                            with cab_sem_a:
                                st.markdown(f"### {sem}")
                                st.caption(f"{done} de {len(itens_sem)} metas concluídas · {pct:.0f}%")
                            with cab_sem_b:
                                if confirmar_acao(f"crono29_del_sem_top_{sem}", "Excluir", f"Apagar as {len(itens_sem)} metas da semana '{sem}'? Não dá para desfazer.", ajuda="Excluir todos os temas desta semana"):
                                    batch_del = db.batch(); ids_del = []
                                    for t_del in [x for x in meu_crono if str(x.get("semana") or "Sem semana") == sem]:
                                        tid_del = str(t_del.get("id", ""))
                                        if tid_del:
                                            batch_del.delete(db.collection("cronogramas").document(tid_del)); ids_del.append(tid_del)
                                    batch_del.commit()
                                    st.session_state.dados["cronogramas"] = [x for x in st.session_state.dados["cronogramas"] if str(x.get("id")) not in ids_del]
                                    st.toast(f"Semana '{sem}' excluída.", icon="🗑️")
                                    st.rerun()
                            st.progress(pct/100)
                            # Dentro de cada dia, sempre ordenar pela prioridade visual:
                            # Azul -> Verde -> Amarelo -> Vermelho -> Roxo.
                            # Aulas concluídas não permanecem na lista principal do dia:
                            # elas são movidas para o tópico "Aulas assistidas" no fim da semana.
                            ordem_prioridade = {1: 0, 2: 1, 3: 2, 4: 3, 5: 4}
                            for dia in dias:
                                itens=[x for x in itens_sem if str(x.get("dia",""))==dia and not bool(x.get("concluido"))]
                                if not itens: continue
                                itens.sort(key=lambda x: ordem_prioridade.get(safe_int(x.get("prioridade", 3)), 2))
                                st.markdown(f"**{dia}**")
                                for t in itens:
                                    tid=str(t.get("id","")); mat=normalizar_area(t.get("materia"), mapa_aulas); cor=cor_area(mat); tema=html.escape(limpar_texto(t.get("tema","Sem tema")));
                                    with _rp_box(f"rprow_chk_crono_{tid}"):
                                        a,b,c=st.columns([0.08,3.4,0.8])
                                    with a:
                                        # O botão de check conclui a aula e a move para
                                        # "Aulas assistidas" no final desta semana.
                                        if st.button("✓", key=f"crono29_done_{tid}", help="Marcar aula como assistida"):
                                            agora = get_agora().strftime("%Y-%m-%d %H:%M:%S")
                                            db_update("cronogramas","cronogramas",tid,{"concluido":True,"data_conclusao":agora})
                                            # Mantém o registro no Firestore para preservar o histórico
                                            # e permitir que a aula apareça no tópico de assistidas.
                                            st.toast("Aula assistida! Ela foi movida para o histórico da semana.", icon="✅")
                                            st.rerun()
                                    with b:
                                        st.markdown(f"<div style='padding:5px 0'><span style='color:{cor};font-weight:800'>●</span> <strong>{tema}</strong><br><small style='color:var(--rp-muted)'>{html.escape(str(mat))}</small></div>", unsafe_allow_html=True)
                                    with c:
                                        p=safe_int(t.get("prioridade",3)); novo=st.selectbox("Prioridade",[1,2,3,4,5],index=max(0,min(4,p-1)),format_func=lambda x: PRIORIDADES.get(x),key=f"crono29_pri_{tid}",label_visibility="collapsed")
                                        if novo!=p: db_update("cronogramas","cronogramas",tid,{"prioridade":novo}); st.rerun()

                            # =====================================================
                            # HISTÓRICO DA SEMANA — aulas que já foram assistidas
                            # =====================================================
                            aulas_assistidas = [x for x in itens_sem if bool(x.get("concluido"))]
                            if filtro_status in ("Todos", "Concluídas") and aulas_assistidas:
                                with st.expander(f"✅ Aulas assistidas · {len(aulas_assistidas)}", expanded=False):
                                    st.caption("As aulas marcadas com ✓ ficam aqui para você visualizar o que já estudou nesta semana.")
                                    aulas_assistidas.sort(
                                        key=lambda x: (
                                            str(x.get("data_conclusao") or ""),
                                            ordem_prioridade.get(safe_int(x.get("prioridade", 3)), 2)
                                        ),
                                        reverse=True
                                    )
                                    for t in aulas_assistidas:
                                        tid=str(t.get("id", ""))
                                        mat=normalizar_area(t.get("materia"), mapa_aulas); cor=cor_area(mat); tema=html.escape(limpar_texto(t.get("tema","Sem tema")))
                                        data_conc=limpar_texto(t.get("data_conclusao", ""))
                                        a,b=st.columns([0.45,4.15])
                                        with a:
                                            # Permite desfazer o check e devolver a aula à lista pendente.
                                            if st.button("Desfazer", key=f"crono29_uncheck_{tid}", help="Desmarcar como assistida e devolver ao cronograma"):
                                                db_update("cronogramas","cronogramas",tid,{"concluido":False,"data_conclusao":None})
                                                st.toast("Aula devolvida ao cronograma.", icon="↩️")
                                                st.rerun()
                                        with b:
                                            detalhe=f"<small style='color:{cor};font-weight:700'>{html.escape(mat)}</small>"
                                            if data_conc:
                                                detalhe += f"<small style='color:var(--rp-muted)'> · Assistida em {html.escape(data_conc)}</small>"
                                            st.markdown(f"<div style='padding:5px 0'><span style='color:{cor};font-weight:900'>●</span> <span style='color:{cor};font-weight:900'>✅</span> <strong style='text-decoration:line-through'>{tema}</strong><br>{detalhe}</div>", unsafe_allow_html=True)

                            with st.expander("⚙️ Gerenciar semana"):
                                if confirmar_acao(f"crono29_del_sem_{sem}", "Excluir esta semana", f"Apagar todas as metas da semana '{sem}'? Não dá para desfazer."):
                                    batch=db.batch(); ids=[]
                                    for t in [x for x in meu_crono if str(x.get("semana") or "Sem semana")==sem]:
                                        tid=str(t.get("id",""))
                                        if tid: batch.delete(db.collection("cronogramas").document(tid)); ids.append(tid)
                                    batch.commit(); st.session_state.dados["cronogramas"]=[x for x in st.session_state.dados["cronogramas"] if str(x.get("id")) not in ids]; st.rerun()

        if _sec_crono == "Nova meta":
            with st.form("form_crono_manual_29", clear_on_submit=True):
                st.markdown("### Criar uma meta")
                st.caption("Preencha apenas o necessário: semana, dia, matéria e tema.")
                c1,c2=st.columns(2)
                m_sem=c1.text_input("Semana / bloco",placeholder="Ex.: Semana 1")
                m_dia=c2.selectbox("Dia",["Segunda-feira","Terça-feira","Quarta-feira","Quinta-feira","Sexta-feira","Sábado","Domingo"])
                c3,c4=st.columns(2)
                m_mat=c3.selectbox("Matéria",AREAS_MED,key="crono29_mat")
                sub=""
                if m_mat=="Clínica Médica": sub=c4.selectbox("Subespecialidade",SUB_CM,key="crono29_subcm")
                elif m_mat=="Cirurgia Geral": sub=c4.selectbox("Subespecialidade",SUB_CG,key="crono29_subcg")
                m_tema=st.text_input("Tema",placeholder="Ex.: Insuficiência cardíaca — tratamento")
                m_prio=st.select_slider("Prioridade",options=[1,2,3,4,5],value=3,format_func=lambda x: PRIORIDADES.get(x))
                if st.form_submit_button("Adicionar ao cronograma",use_container_width=True,type="primary"):
                    if not m_sem.strip() or not m_tema.strip(): st.error("Preencha a semana e o tema.")
                    else:
                        tema=f"{sub} - {m_tema.strip()}" if sub and sub!="Geral" else m_tema.strip()
                        db_add("cronogramas","cronogramas",{"usuario_id":u_id,"semana":m_sem.strip(),"dia":m_dia,"materia":m_mat,"tema":tema,"prioridade":m_prio,"concluido":False,"data_importacao":str(hoje),"criado_em":get_agora().strftime("%Y-%m-%d %H:%M:%S.%f"),"data_conclusao":None}); st.toast("Meta adicionada!",icon="🎯"); st.rerun()

        if _sec_crono == "Importar com IA":
            st.markdown("### Transformar seu cronograma em metas")
            st.caption("Envie prints. A IA extrai as tarefas sem alterar o restante do seu cronograma.")
            nome_semana=st.text_input("Nome da semana / bloco",placeholder="Ex.: Semana 1 · Reta final",key="crono29_nome")
            ca,cb=st.columns(2)
            with ca:
                st.markdown("**📋 Colar prints**")
                if paste_image_button is not None:
                    pr=paste_image_button(label="Colar imagem (Ctrl+V)",background_color=tokens()["ink"], hover_background_color=tokens()["muted"],key="paste_crono29")
                    if paste_e_novo(pr, "paste_crono29"):
                        buf=io.BytesIO(); pr.image_data.save(buf,format="PNG"); h=hashlib.md5(buf.getvalue()).hexdigest()
                        fila_prints = st.session_state.setdefault('prints_colados', [])
                        if not any(isinstance(x, dict) and x.get('hash') == h for x in fila_prints):
                            fila_prints.append({'hash': h, 'img': pr.image_data, 'bytes': buf.getvalue()})
                            st.rerun()
                if st.session_state.get('prints_colados'): st.success(f"{len(st.session_state.get('prints_colados', []))} print(s) na fila")
            with cb:
                imgs=st.file_uploader("Enviar imagens",type=['png','jpg','jpeg'],accept_multiple_files=True,key="crono29_upload")
            if (imgs or st.session_state.get('prints_colados')) and nome_semana and st.button("Extrair metas com IA",use_container_width=True,key="crono29_extract"):
                client=get_ia_client()
                if not client: st.error("IA não conectada. Configure a GROQ_KEY nos Secrets.")
                else:
                    imagens=[]
                    for im in (imgs or []): imagens.append(otimizar_imagem_para_api(im,max_size=720))
                    for x in st.session_state.get('prints_colados',[]): imagens.append(otimizar_imagem_para_api(x['img'],max_size=720))
                    tarefas=[]; prog=st.progress(0)
                    prompt="Extraia TODAS as tarefas visíveis. Retorne somente JSON: {\"tarefas\":[{\"materia\":\"Clínica Médica\",\"tema\":\"...\",\"cor\":\"azul\"}]} Use somente nomes oficiais de matéria: Clínica Médica, Cirurgia Geral, Pediatria, Ginecologia e Obstetrícia, Medicina Preventiva, Geral."
                    for i,b64 in enumerate(imagens):
                        try:
                            r=chamar_ia(client,modelo=MODELO_VISAO,messages=[{"role":"user","content":[{"type":"text","text":prompt},{"type":"image_url","image_url":{"url":f"data:image/jpeg;base64,{b64}"}}]}],temperature=.1,max_tokens=480)
                            for _t in (extrair_json_seguro(r.choices[0].message.content).get('tarefas', []) or []):
                                if isinstance(_t, dict): tarefas.append(_t)
                                elif isinstance(_t, (list, tuple)) and len(_t) >= 2:
                                    tarefas.append({"materia": _t[0], "tema": _t[1], "cor": _t[2] if len(_t) > 2 else "amarelo"})
                        except Exception as e: st.warning(f"Imagem {i+1}: {e}")
                        prog.progress((i+1)/max(1,len(imagens)))
                    if tarefas:
                        # =========================================================
                        # DISTRIBUIÇÃO SEMANAL EM CICLOS 2-2-1
                        # 2 diamantes, 2 verdes e 1 amarelo por dia. Quando uma
                        # cor acaba, seus espaços passam à próxima cor disponível
                        # na ordem azul, verde, amarelo, vermelho e roxo.
                        # Mantém até 5 temas/dia, de segunda a sábado, sem perder temas.
                        # =========================================================
                        dias=["Segunda-feira","Terça-feira","Quarta-feira","Quinta-feira","Sexta-feira","Sábado"]
                        prioridade_cor = {
                            "azul": 1,
                            "verde": 2,
                            "amarelo": 3,
                            "vermelho": 4,
                            "roxo": 5,
                        }
                        ordem_cores = [1, 2, 3, 4, 5]

                        def prioridade_tarefa(t):
                            cor = str(t.get('cor','')).casefold().strip()
                            for nome_cor, valor in prioridade_cor.items():
                                if nome_cor in cor:
                                    return valor
                            return 3

                        # Filas por cor preservam a ordem original extraída pela IA.
                        filas = {p: [] for p in ordem_cores}
                        for indice_original, tarefa in enumerate(tarefas):
                            filas[prioridade_tarefa(tarefa)].append((indice_original, tarefa))

                        # Sequência diária: 2 azul + 2 verde + 1 amarelo.
                        # Slot vazio procura a próxima cor disponível; se não houver
                        # cores posteriores, usa a primeira ainda disponível.
                        padrao_diario = [1, 1, 2, 2, 3]
                        tarefas_distribuidas = []
                        while any(filas[p] for p in ordem_cores):
                            for dia in dias:
                                if not any(filas[p] for p in ordem_cores):
                                    break
                                for prioridade_slot in padrao_diario:
                                    if not any(filas[p] for p in ordem_cores):
                                        break
                                    candidatos = [p for p in ordem_cores if p >= prioridade_slot and filas[p]]
                                    if not candidatos:
                                        candidatos = [p for p in ordem_cores if filas[p]]
                                    p_escolhida = candidatos[0]
                                    tarefas_distribuidas.append((dia, p_escolhida, filas[p_escolhida].pop(0)))

                        batch=db.batch()
                        for pos, (dia, p, (_indice_original, t)) in enumerate(tarefas_distribuidas):
                            if pos and pos % 400 == 0:
                                batch.commit(); batch=db.batch()
                            ref=db.collection('cronogramas').document()
                            item={
                                "usuario_id":u_id,
                                "semana":nome_semana.strip(),
                                "dia":dia,
                                "materia":normalizar_area(t.get('materia'), mapa_aulas),
                                "tema":str(t.get('tema','Sem tema')).strip(),
                                "prioridade":p,
                                "concluido":False,
                                "data_importacao":str(hoje),
                                "criado_em":get_agora().strftime("%Y-%m-%d %H:%M:%S.%f"),
                                "data_conclusao":None
                            }
                            batch.set(ref,item)
                            item['id']=ref.id
                            st.session_state.dados['cronogramas'].append(item)
                        batch.commit(); st.session_state['prints_colados'] = []; st.toast(f"{len(tarefas)} metas importadas por prioridade!",icon="🎯"); st.rerun()
                    else: st.warning("Não foi possível encontrar metas nas imagens.")

    elif menu == "📘 Extensivo Anual":
        # =============================================================
        # EXTENSIVO ANUAL — mesma escada de revisão das Questões
        # (1 → 3 → 7 → 15 → 30 → 60 dias, guiada pela % de acertos),
        # com coleções próprias e um calendário clicável do ano.
        # =============================================================
        COL_QE, COL_RE = "questoes_extensivo", "revisoes_extensivo"
        _ST_PEND, _ST_CONC = ("pendente", "pendentes"), ("concluída", "concluida")
        ss = st.session_state
        revs_ext = list(dados_revisoes_extensivo or [])
        sess_ext = list(dados_questoes_extensivo or [])
        pend_ext = [r for r in revs_ext if str(r.get("status", "")).lower() in _ST_PEND and r.get("id")]
        conc_ext = [r for r in revs_ext if str(r.get("status", "")).lower() in _ST_CONC]
        atras_ext = sorted([r for r in pend_ext if parse_data(r.get("data_agendada")) < hoje], key=lambda r: parse_data(r.get("data_agendada")))
        hoje_ext = [r for r in pend_ext if parse_data(r.get("data_agendada")) == hoje]
        prox_ext = sorted([r for r in pend_ext if parse_data(r.get("data_agendada")) > hoje], key=lambda r: parse_data(r.get("data_agendada")))
        ac_ext = sum(safe_int(q.get("acertos")) for q in sess_ext) + sum(safe_int(r.get("acertos")) for r in conc_ext)
        er_ext = sum(safe_int(q.get("erros")) for q in sess_ext) + sum(safe_int(r.get("erros")) for r in conc_ext)
        tot_ext = ac_ext + er_ext
        pct_ext = ac_ext / tot_ext * 100 if tot_ext else 0

        m1, m2, m3, m4 = st.columns(4)
        m1.metric("Questões no extensivo", f"{tot_ext:,}".replace(",", "."))
        m2.metric("Aproveitamento", f"{pct_ext:.1f}%".replace(".", ",") if tot_ext else "—")
        if _metric_aceita_seta:
            m3.metric("Revisões para hoje", len(hoje_ext) + len(atras_ext), f"{len(atras_ext)} atrasada(s)" if atras_ext else None, delta_color="off", delta_arrow="off")
        else:
            m3.metric("Revisões para hoje" + (f" ({len(atras_ext)} atrasada{'s' if len(atras_ext) > 1 else ''})" if atras_ext else ""), len(hoje_ext) + len(atras_ext))
        m4.metric("Próxima revisão", parse_data(prox_ext[0].get("data_agendada")).strftime("%d/%m") if prox_ext else "—")

        def _ext_pct(r):
            v = r.get("percentual")
            return safe_float(v) if v is not None and str(v).strip() != "" else None

        def _ext_cor(r):
            p = _ext_pct(r)
            return cor_percentual_acerto(p) if p is not None else tokens()["neutro"]

        def _ext_concluir(r, ac, er):
            ac, er = int(ac), int(er)
            tot = ac + er
            db_update(COL_RE, "revisoes_extensivo", str(r["id"]), {
                "status": "Concluída", "acertos": ac, "erros": er, "questoes_feitas": tot,
                "data_conclusao": get_agora().strftime("%Y-%m-%d %H:%M:%S")})
            pct_base = ac / tot * 100 if tot else _ext_pct(r)
            if pct_base is None:
                return None
            return agendar_revisao_por_acerto(r.get("area"), r.get("tema"), pct_base, hoje, degrau_atual=r.get("degrau"),
                                              manter_degrau=(tot == 0), colecao=COL_RE, state_key="revisoes_extensivo",
                                              extra={"modulo": r.get("modulo", "")})

        def _ext_card(r, prefixo):
            """Cartão de revisão com concluir e remarcar. Usado no calendário e na lista."""
            rid = str(r["id"])
            dt_r = parse_data(r.get("data_agendada"))
            atraso = (hoje - dt_r).days
            quando = "hoje" if atraso == 0 else (f"atrasada há {atraso} dia{'s' if atraso > 1 else ''}" if atraso > 0 else dt_r.strftime("%d/%m"))
            p, cor = _ext_pct(r), _ext_cor(r)
            modulo = str(r.get("modulo") or "").strip()
            with st.container(border=True):
                st.markdown(
                    f"<div class='ext-rev'><i style='background:{_cor_valida(cor)}'></i><div><b>{html.escape(limpar_texto(r.get('tema')))}</b>"
                    f"<small>{html.escape(normalizar_area(r.get('area'), mapa_aulas))}{' · ' + html.escape(modulo) if modulo else ''} · "
                    f"{html.escape(str(r.get('ciclo') or ''))} · <span class='{'ext-late' if atraso > 0 else ''}'>{quando}</span></small></div>"
                    f"<span class='rp9-pill' style='--c:{_cor_valida(cor)}'>{f'{p:.0f}%' if p is not None else '—'}</span></div>",
                    unsafe_allow_html=True)
                with st.expander("Concluir ou remarcar"):
                    with st.form(f"ext_f_{prefixo}_{rid}", clear_on_submit=True):
                        f1, f2 = st.columns(2)
                        ac_f = f1.number_input("Acertos", min_value=0, step=1, key=f"ext_ac_{prefixo}_{rid}")
                        er_f = f2.number_input("Erros", min_value=0, step=1, key=f"ext_er_{prefixo}_{rid}")
                        st.caption("Fez a revisão sem questões? Deixe 0 e 0: o tema repete o mesmo intervalo.")
                        if st.form_submit_button("Concluir revisão", type="primary", use_container_width=True):
                            prox = _ext_concluir(r, ac_f, er_f)
                            if prox:
                                st.toast(f"Concluída. {prox['ciclo']}: próxima em {formatar_data_br(prox['data_agendada'])}", icon="✅")
                            else:
                                st.toast("Revisão concluída.", icon="✅")
                            st.rerun()
                    with _rp_box(f"rprow_extrm_{prefixo}_{rid}"):
                        r1, r2 = st.columns([1.6, 1])
                        nova_d = r1.date_input("Remarcar para", value=max(dt_r, hoje), format="DD/MM/YYYY", key=f"ext_rm_{prefixo}_{rid}", label_visibility="collapsed")
                        if r2.button("Remarcar", key=f"ext_rmb_{prefixo}_{rid}", use_container_width=True):
                            db_update(COL_RE, "revisoes_extensivo", rid, {"data_agendada": str(nova_d)})
                            st.toast(f"Revisão remarcada para {nova_d.strftime('%d/%m')}.", icon="📅")
                            st.rerun()

        _sec_ext = rp_secoes(["Calendário", "Registrar", "Revisões", "Desempenho", "Histórico"], "sec_ext")

        # ---------------------------- CALENDÁRIO ----------------------------
        if _sec_ext == "Calendário":
            def _ext_calendario():
                ss.setdefault("ext_cal_ano", hoje.year)
                ss.setdefault("ext_cal_mes", hoje.month)
                ss.setdefault("ext_dia", hoje)
                if ss.get("ext_cal_vis") not in ("Mês", "Ano"):
                    ss["ext_cal_vis"] = "Mês"

                def _mover(delta):
                    if ss.get("ext_cal_vis") == "Ano":
                        ss.ext_cal_ano += 1 if delta > 0 else -1
                        return
                    m_, a_ = ss.ext_cal_mes + delta, ss.ext_cal_ano
                    if m_ < 1: m_, a_ = 12, a_ - 1
                    if m_ > 12: m_, a_ = 1, a_ + 1
                    ss.ext_cal_mes, ss.ext_cal_ano = m_, a_

                def _ir_hoje():
                    ss.ext_cal_mes, ss.ext_cal_ano, ss.ext_dia, ss.ext_cal_vis = hoje.month, hoje.year, hoje, "Mês"

                def _sel_dia(d_):
                    ss.ext_dia = d_

                def _abrir_mes(m_):
                    ss.ext_cal_mes, ss.ext_cal_vis = m_, "Mês"

                pend_dia, feitas_dia, sess_dia = {}, {}, {}
                for r in pend_ext:
                    pend_dia.setdefault(parse_data(r.get("data_agendada")), []).append(r)
                for r in conc_ext:
                    feitas_dia.setdefault(parse_data(str(r.get("data_conclusao") or r.get("data_agendada") or "")[:10]), []).append(r)
                for q in sess_ext:
                    sess_dia.setdefault(parse_data(q.get("data")), []).append(q)

                vis = st.radio("Visão", ["Mês", "Ano"], horizontal=True, key="ext_cal_vis", label_visibility="collapsed")
                with _rp_box("rprow_extbar"):
                    b1, b2, b3, b4 = st.columns([0.6, 2, 0.6, 0.9])
                    b1.button("‹", key="ext_prev", on_click=_mover, args=(-1,), use_container_width=True, help="Anterior")
                    b2.markdown(f"<div class='rp8-month'>{(MESES_PT[ss.ext_cal_mes] + ' ') if vis == 'Mês' else ''}{ss.ext_cal_ano}</div>", unsafe_allow_html=True)
                    b3.button("›", key="ext_next", on_click=_mover, args=(1,), use_container_width=True, help="Próximo")
                    b4.button("Hoje", key="ext_hoje", on_click=_ir_hoje, use_container_width=True)

                T_c = tokens()
                if vis == "Mês":
                    a_c, m_c = ss.ext_cal_ano, ss.ext_cal_mes
                    st.markdown("<div class='extcal-wd'>" + "".join(
                        f"<span class='{'we' if i_ >= 5 else ''}'>{d_}</span>" for i_, d_ in enumerate(["Seg", "Ter", "Qua", "Qui", "Sex", "Sáb", "Dom"])) + "</div>",
                        unsafe_allow_html=True)
                    css_c = []
                    with _rp_box("extcal"):
                        for semana in calendar.monthcalendar(a_c, m_c):
                            cols_c = st.columns(7)
                            for col_c, dnum in zip(cols_c, semana):
                                if not dnum:
                                    col_c.markdown("<div class='extcal-out'></div>", unsafe_allow_html=True)
                                    continue
                                d_c = date(a_c, m_c, dnum)
                                k_c = f"extd_{d_c.strftime('%Y%m%d')}"
                                col_c.button(str(dnum), key=k_c, on_click=_sel_dia, args=(d_c,), use_container_width=True,
                                             type="primary" if d_c == ss.ext_dia else "secondary")
                                p_d, f_d = pend_dia.get(d_c, []), feitas_dia.get(d_c, [])
                                if p_d:
                                    pcts = [x for x in (_ext_pct(r) for r in p_d) if x is not None]
                                    cor_d = _cor_valida(cor_percentual_acerto(min(pcts)) if pcts else T_c["neutro"])
                                    css_c.append(f".st-key-{k_c} button{{box-shadow:inset 0 -3px 0 {cor_d}!important}}"
                                                 f".st-key-{k_c} button::after{{content:'{len(p_d)}';background:{cor_d};color:#fff}}")
                                elif f_d:
                                    css_c.append(f".st-key-{k_c} button::after{{content:'✓';background:var(--rp-surface);color:var(--rp-b-verde);border:1px solid var(--rp-border)}}")
                                if d_c == hoje:
                                    css_c.append(f".st-key-{k_c} button{{outline:2px solid var(--rp-brand);outline-offset:-2px}}")
                                elif d_c < hoje:
                                    css_c.append(f".st-key-{k_c} button p{{opacity:.62}}")
                    if css_c:
                        st.markdown("<style>" + "".join(css_c) + "</style>", unsafe_allow_html=True)
                    st.markdown("<div class='ext-leg'><span><i style='background:var(--rp-b-vermelho)'></i>&lt;60%</span><span><i style='background:var(--rp-b-azul)'></i>60–69%</span>"
                                "<span><i style='background:var(--rp-b-amarelo)'></i>70–80%</span><span><i style='background:var(--rp-b-verde)'></i>&gt;80%</span>"
                                "<span>número = revisões pendentes · ✓ = dia concluído · toque num dia para ver</span></div>", unsafe_allow_html=True)
                else:
                    a_c = ss.ext_cal_ano
                    with _rp_box("extano"):
                        for linha in range(3):
                            cols_a = st.columns(4)
                            for k_m in range(4):
                                mm = linha * 4 + k_m + 1
                                dias_m = calendar.monthrange(a_c, mm)[1]
                                p_m = sum(len(pend_dia.get(date(a_c, mm, dd), [])) for dd in range(1, dias_m + 1))
                                f_m = sum(len(feitas_dia.get(date(a_c, mm, dd), [])) for dd in range(1, dias_m + 1))
                                q_m = sum(safe_int(q.get("acertos")) + safe_int(q.get("erros")) for dd in range(1, dias_m + 1) for q in sess_dia.get(date(a_c, mm, dd), []))
                                celulas = ["<i class='x'></i>"] * calendar.monthrange(a_c, mm)[0]
                                for dd in range(1, dias_m + 1):
                                    dt_ = date(a_c, mm, dd)
                                    n_ = len(pend_dia.get(dt_, [])) + len(feitas_dia.get(dt_, []))
                                    nv = 0 if not n_ else 1 if n_ < 3 else 2 if n_ < 6 else 3
                                    celulas.append(f"<i class='h{nv}{' hj' if dt_ == hoje else ''}' title='{dd:02d}/{mm:02d}: {n_} revisão(ões)'></i>")
                                atual = " ext-mes-atual" if (a_c, mm) == (hoje.year, hoje.month) else ""
                                cols_a[k_m].markdown(
                                    f"<div class='ext-mes{atual}'><b>{MESES_PT[mm]}</b><small>{p_m} pendente(s) · {f_m} feita(s)"
                                    f"{' · ' + str(q_m) + ' questões' if q_m else ''}</small><div class='ext-mini'>{''.join(celulas)}</div></div>",
                                    unsafe_allow_html=True)
                                cols_a[k_m].button("Abrir mês", key=f"ext_ano_{mm}", on_click=_abrir_mes, args=(mm,), use_container_width=True)

                # ---- Painel do dia selecionado ----
                d_s = ss.ext_dia if isinstance(ss.get("ext_dia"), date) else hoje
                nomes_sem = ["Segunda-feira", "Terça-feira", "Quarta-feira", "Quinta-feira", "Sexta-feira", "Sábado", "Domingo"]
                st.markdown(f"<div class='rp-dash-section'>{nomes_sem[d_s.weekday()]}, {d_s.day} de {MESES_PT[d_s.month].lower()}"
                            f"{' · hoje' if d_s == hoje else ''}</div>", unsafe_allow_html=True)
                lista_d = sorted(pend_dia.get(d_s, []), key=lambda r: (_ext_pct(r) if _ext_pct(r) is not None else 101))
                if d_s == hoje and atras_ext:
                    st.caption(f"Inclui {len(atras_ext)} revisão(ões) atrasada(s), das mais antigas para as mais novas.")
                    lista_d = atras_ext + lista_d
                feitas_d = feitas_dia.get(d_s, [])
                sess_d = sess_dia.get(d_s, [])
                if not lista_d and not feitas_d and not sess_d:
                    st.markdown("<div class='rp7-empty rp7-box'>Nada agendado para este dia.</div>", unsafe_allow_html=True)
                for r in lista_d[:30]:
                    _ext_card(r, "cal")
                if len(lista_d) > 30:
                    st.caption(f"e mais {len(lista_d) - 30}. Veja todas em **Revisões**.")
                if feitas_d or sess_d:
                    itens_h = [f"<div class='rp7-row'><span class='rp7-dot' style='background:var(--rp-b-verde)'></span><div><b>{html.escape(limpar_texto(r.get('tema')))}</b>"
                               f"<small>Revisão concluída · {safe_int(r.get('acertos'))} acertos, {safe_int(r.get('erros'))} erros</small></div></div>" for r in feitas_d]
                    for q in sess_d:
                        tq = safe_int(q.get("acertos")) + safe_int(q.get("erros"))
                        pq = safe_int(q.get("acertos")) / tq * 100 if tq else 0
                        itens_h.append(f"<div class='rp7-row'><span class='rp7-dot' style='background:{_cor_valida(cor_percentual_acerto(pq))}'></span><div><b>{html.escape(limpar_texto(q.get('subtema')))}</b>"
                                       f"<small>Sessão registrada · {tq} questões · {pq:.0f}%</small></div></div>")
                    with st.container(border=True):
                        st.markdown("<div class='rp7-cardhead'><b>Feito neste dia</b></div><div class='rp7-list'>" + "".join(itens_h) + "</div>", unsafe_allow_html=True)

                if st.button(f"Registrar questões em {d_s.strftime('%d/%m')}", key="ext_reg_dia", use_container_width=True):
                    ss["sec_ext"] = "Registrar"
                    ss["ext_data"] = d_s
                    st.rerun()  # recarrega a página inteira (a seção fica fora do calendário)

            if hasattr(st, "fragment"):
                st.fragment(_ext_calendario)()
            else:
                _ext_calendario()

        # ---------------------------- REGISTRAR ----------------------------
        if _sec_ext == "Registrar":
            st.caption("Mesma regra das Questões: revisões em escada pela % de acertos (1 → 3 → 7 → 15 → 30 → 60 dias). "
                       "Primeira sessão do tema: abaixo de 60% revisa em 1 dia, 60–69% em 3, 70–79% em 7 e 80% ou mais em 15. "
                       "Nas revisões seguintes: 80%+ sobe um degrau, 70–79% repete, 60–69% desce um e abaixo de 60% volta para 1 dia.")
            if ss.pop("_ext_limpar", False):
                for _k in ("ext_tema", "ext_ac", "ext_er", "ext_conceito"):
                    ss.pop(_k, None)
            with st.container(border=True):
                c1, c2 = st.columns(2)
                area_e = c1.selectbox("Área", AREAS_MED, key="ext_area")
                sub_e = ""
                if area_e == "Clínica Médica":
                    sub_e = c2.selectbox("Subespecialidade", SUB_CM, key="ext_sub_cm")
                elif area_e == "Cirurgia Geral":
                    sub_e = c2.selectbox("Subespecialidade", SUB_CG, key="ext_sub_cg")
                else:
                    c2.markdown("<div style='height:4px'></div>", unsafe_allow_html=True)
                c3, c4 = st.columns(2)
                tema_e = c3.text_input("Tema / aula", key="ext_tema", placeholder="Ex.: Insuficiência cardíaca")
                modulo_e = c4.text_input("Módulo do curso (opcional)", key="ext_modulo", placeholder="Ex.: Módulo 4 · Cardiologia")
                if not isinstance(ss.get("ext_data"), date):
                    ss["ext_data"] = hoje
                c5, c6, c7 = st.columns(3)
                data_e = c5.date_input("Data", format="DD/MM/YYYY", key="ext_data")
                ac_e = c6.number_input("Acertos", min_value=0, step=1, key="ext_ac")
                er_e = c7.number_input("Erros", min_value=0, step=1, key="ext_er")
                conceito_e = st.text_input("Conceito-chave do erro (opcional)", key="ext_conceito", placeholder="O que você precisa lembrar na revisão")

                tot_e = int(ac_e) + int(er_e)
                tema_final_e = f"{sub_e} - {tema_e.strip()}" if sub_e and sub_e != "Geral" and tema_e.strip() else tema_e.strip()
                if tot_e:
                    pct_e = int(ac_e) / tot_e * 100
                    chave_e = limpar_texto(tema_final_e).casefold() if tema_final_e else ""
                    pend_tema_e = [r for r in pend_ext if chave_e and limpar_texto(r.get("tema")).casefold() == chave_e]
                    deg_atual_e = next((r.get("degrau") for r in reversed(pend_tema_e) if r.get("degrau") is not None), None)
                    dias_e, _ciclo_e, _deg_e = faixa_revisao(pct_e, deg_atual_e)
                    data_prev_e = _ajustar_data_revisao(data_e, dias_e)
                    origem_txt = (f"Tema já está em revisão (R{DEGRAUS_REVISAO[max(0, min(safe_int(deg_atual_e), len(DEGRAUS_REVISAO) - 1))]}). "
                                  if deg_atual_e is not None else "Primeira sessão deste tema. ")
                    st.markdown(f"<div class='rp9-alert' style='--c:{_cor_valida(cor_percentual_acerto(pct_e))}'><i style='background:var(--c)'></i>"
                                f"<div><b>{pct_e:.1f}% · {nome_faixa(pct_e)}</b><small>{origem_txt}Próxima revisão em {dias_e} dia(s): "
                                f"{data_prev_e.strftime('%d/%m/%Y')}.</small></div></div>", unsafe_allow_html=True)
                else:
                    st.caption("Informe acertos e erros para ver a faixa e a data da próxima revisão.")

                if st.button("Registrar e agendar revisão", type="primary", use_container_width=True, key="ext_salvar"):
                    if not tema_e.strip():
                        st.error("Informe o tema.")
                    elif not tot_e:
                        st.error("Informe acertos e erros: é a % que define a revisão.")
                    else:
                        db_add(COL_QE, "questoes_extensivo", {"usuario_id": u_id, "data": str(data_e), "area": area_e, "subtema": tema_final_e,
                                                             "modulo": modulo_e.strip(), "acertos": int(ac_e), "erros": int(er_e),
                                                             "conceito_chave": conceito_e.strip()})
                        nova_e = agendar_revisao_por_acerto(area_e, tema_final_e, int(ac_e) / tot_e * 100, data_e, colecao=COL_RE,
                                                            state_key="revisoes_extensivo", extra={"modulo": modulo_e.strip()})
                        if nova_e:
                            st.toast(f"{nova_e['ciclo']}: revisão em {formatar_data_br(nova_e['data_agendada'])}", icon="📅")
                        ss["_ext_limpar"] = True
                        st.rerun()

            ultimas = sorted(sess_ext, key=lambda x: (parse_data(x.get("data")), str(x.get("id", ""))), reverse=True)[:5]
            if ultimas:
                st.markdown("<div class='rp-dash-section'>Últimos registros</div>", unsafe_allow_html=True)
                rp_tabela_cor(pd.DataFrame([{
                    "Data": formatar_data_br(q.get("data")), "Área": normalizar_area(q.get("area"), mapa_aulas), "Tema": limpar_texto(q.get("subtema")),
                    "Acertos": safe_int(q.get("acertos")), "Erros": safe_int(q.get("erros")),
                    "% Acertos": f"{safe_int(q.get('acertos')) / max(1, safe_int(q.get('acertos')) + safe_int(q.get('erros'))) * 100:.1f}%"} for q in ultimas]))

        # ---------------------------- REVISÕES ----------------------------
        if _sec_ext == "Revisões":
            painel_redistribuir(COL_RE, "revisoes_extensivo", pend_ext, hoje, "redist_ext")
            filtro_e = st.radio("Mostrar", ["Hoje e atrasadas", "Próximos 7 dias", "Todas pendentes"], horizontal=True, key="ext_filtro", label_visibility="collapsed")
            if filtro_e == "Hoje e atrasadas":
                lista_e = atras_ext + hoje_ext
            elif filtro_e == "Próximos 7 dias":
                lista_e = [r for r in pend_ext if hoje <= parse_data(r.get("data_agendada")) <= hoje + timedelta(days=7)]
            else:
                lista_e = list(pend_ext)
            lista_e.sort(key=lambda r: (parse_data(r.get("data_agendada")), _ext_pct(r) if _ext_pct(r) is not None else 101))
            if not lista_e:
                st.success("Tudo em dia no extensivo.")
            lim_e = ss.get("ext_lim", 20)
            for r in lista_e[:lim_e]:
                _ext_card(r, "lst")
            if len(lista_e) > lim_e and st.button(f"Mostrar mais ({len(lista_e) - lim_e})", key="ext_mais", use_container_width=True):
                ss["ext_lim"] = lim_e + 20
                st.rerun()

        # ---------------------------- DESEMPENHO ----------------------------
        if _sec_ext == "Desempenho":
            ev_e = [(parse_data(q.get("data")), safe_int(q.get("acertos")), safe_int(q.get("erros")), normalizar_area(q.get("area"), mapa_aulas)) for q in sess_ext]
            ev_e += [(parse_data(str(r.get("data_conclusao") or r.get("data_agendada") or "")[:10]), safe_int(r.get("acertos")), safe_int(r.get("erros")),
                      normalizar_area(r.get("area"), mapa_aulas)) for r in conc_ext]
            ev_e = [e for e in ev_e if e[1] + e[2] > 0]
            if not ev_e:
                st.markdown("<div class='rp7-empty rp7-box'>Seus gráficos do extensivo aparecem depois do primeiro registro.</div>", unsafe_allow_html=True)
            else:
                T_e = tokens()
                df_e = pd.DataFrame(ev_e, columns=["data", "ac", "er", "area"])
                df_e["mes"] = pd.to_datetime(df_e["data"]).dt.to_period("M").dt.to_timestamp()
                g_m = df_e.groupby("mes")[["ac", "er"]].sum().reset_index().sort_values("mes").tail(12)
                g_m["tot"] = g_m["ac"] + g_m["er"]
                g_m["pct"] = g_m["ac"] / g_m["tot"] * 100
                ga, gb = st.columns([1.35, 1])
                with ga:
                    with st.container(border=True):
                        st.markdown("<div class='rp7-cardhead'><b>Evolução no ano</b><span>% de acerto por mês</span></div>", unsafe_allow_html=True)
                        fig_m = go.Figure()
                        fig_m.add_bar(x=g_m["mes"], y=g_m["tot"], name="Questões", marker_color=T_e["line"], yaxis="y2", opacity=0.9,
                                      hovertemplate="%{y} questões<extra></extra>")
                        fig_m.add_scatter(x=g_m["mes"], y=g_m["pct"], name="% de acerto", mode="lines+markers",
                                          line=dict(color=T_e["brand"], width=2.6, shape="spline", smoothing=0.5),
                                          marker=dict(size=10, color=[cor_percentual_acerto(v) for v in g_m["pct"]], line=dict(color=T_e["surface"], width=2)),
                                          hovertemplate="%{y:.1f}%<extra></extra>")
                        fig_m.update_layout(height=280, margin=dict(l=0, r=0, t=10, b=0), hovermode="x unified",
                                            yaxis=dict(range=[0, 105], ticksuffix="%", title=None),
                                            yaxis2=dict(overlaying="y", side="right", showgrid=False, rangemode="tozero", title=None),
                                            xaxis=dict(tickformat="%b/%y", title=None))
                        rp_plot(fig_m)
                with gb:
                    with st.container(border=True):
                        st.markdown("<div class='rp7-cardhead'><b>Por área</b><span>% de acerto</span></div>", unsafe_allow_html=True)
                        g_a = df_e.groupby("area")[["ac", "er"]].sum().reset_index()
                        g_a["tot"] = g_a["ac"] + g_a["er"]
                        g_a["pct"] = g_a["ac"] / g_a["tot"] * 100
                        g_a = g_a.sort_values("pct")
                        fig_a2 = go.Figure(go.Bar(x=g_a["pct"], y=g_a["area"], orientation="h", customdata=g_a["tot"],
                                                  marker_color=[CORES_AREAS.get(a, "#64748b") for a in g_a["area"]],
                                                  hovertemplate="<b>%{y}</b><br>%{x:.1f}% em %{customdata} questões<extra></extra>"))
                        for _, row_a in g_a.iterrows():
                            fig_a2.add_annotation(x=min(row_a["pct"] + 2, 104), y=row_a["area"], text=f"<b>{row_a['pct']:.0f}%</b>", showarrow=False, xanchor="left",
                                                  font=dict(size=12, color=cor_percentual_acerto(row_a["pct"])))
                        fig_a2.update_layout(height=max(220, 46 * len(g_a) + 30), margin=dict(l=0, r=36, t=10, b=0),
                                             xaxis=dict(range=[0, 112], visible=False), yaxis=dict(title=None))
                        rp_plot(fig_a2)

                # Situação atual de cada tema: última % e degrau da escada.
                temas_e = {}
                for q in sorted(sess_ext, key=lambda x: parse_data(x.get("data"))):
                    tq = safe_int(q.get("acertos")) + safe_int(q.get("erros"))
                    if tq:
                        temas_e[limpar_texto(q.get("subtema")).casefold()] = {"Tema": limpar_texto(q.get("subtema")), "Área": normalizar_area(q.get("area"), mapa_aulas),
                                                                             "pct": safe_int(q.get("acertos")) / tq * 100}
                for r in sorted(conc_ext, key=lambda x: str(x.get("data_conclusao") or "")):
                    tq = safe_int(r.get("acertos")) + safe_int(r.get("erros"))
                    k_t = limpar_texto(r.get("tema")).casefold()
                    if tq and k_t in temas_e:
                        temas_e[k_t]["pct"] = safe_int(r.get("acertos")) / tq * 100
                for r in pend_ext:
                    k_t = limpar_texto(r.get("tema")).casefold()
                    if k_t in temas_e:
                        temas_e[k_t]["Próxima"] = parse_data(r.get("data_agendada"))
                        temas_e[k_t]["Degrau"] = f"R{safe_int(r.get('intervalo')) or DEGRAUS_REVISAO[max(0, min(safe_int(r.get('degrau')), 5))]}"
                faixas_e = {"Recuperação": 0, "Atenção": 0, "Consolidação": 0, "Domínio": 0}
                for t_ in temas_e.values():
                    faixas_e[nome_faixa(t_["pct"])] += 1
                cores_f = {"Recuperação": "var(--rp-b-vermelho)", "Atenção": "var(--rp-b-azul)", "Consolidação": "var(--rp-b-amarelo)", "Domínio": "var(--rp-b-verde)"}
                st.markdown("<div class='rp-dash-section'>Temas por faixa</div><div class='ext-faixas'>" + "".join(
                    f"<div style='--c:{cores_f[f_]}'><b>{n_}</b><span>{f_}</span></div>" for f_, n_ in faixas_e.items()) + "</div>", unsafe_allow_html=True)
                if temas_e:
                    df_t = pd.DataFrame([{"Tema": v["Tema"], "Área": v["Área"], "% Acertos": f"{v['pct']:.0f}%",
                                          "Degrau": v.get("Degrau", "—"), "Próxima revisão": v["Próxima"].strftime("%d/%m/%Y") if v.get("Próxima") else "—",
                                          "_ord": v["pct"]} for v in temas_e.values()]).sort_values("_ord").drop(columns=["_ord"])
                    rp_tabela_cor(df_t, max_altura=520)

        # ---------------------------- HISTÓRICO ----------------------------
        if _sec_ext == "Histórico":
            if not sess_ext and not conc_ext:
                st.info("Nenhum registro no extensivo ainda. Comece em **Registrar**.")
            if sess_ext:
                st.markdown("<div class='rp-dash-section'>Sessões de questões</div>", unsafe_allow_html=True)
                df_s = pd.DataFrame([{"_d": parse_data(q.get("data")), "Data": formatar_data_br(q.get("data")), "Área": normalizar_area(q.get("area"), mapa_aulas),
                                      "Tema": limpar_texto(q.get("subtema")), "Módulo": str(q.get("modulo") or ""), "Acertos": safe_int(q.get("acertos")),
                                      "Erros": safe_int(q.get("erros")),
                                      "% Acertos": f"{safe_int(q.get('acertos')) / max(1, safe_int(q.get('acertos')) + safe_int(q.get('erros'))) * 100:.1f}%"}
                                     for q in sess_ext]).sort_values("_d", ascending=False).drop(columns=["_d"])
                rp_tabela_cor(df_s)
                with st.expander("Editar ou excluir uma sessão"):
                    opcoes_s = {f"{formatar_data_br(q.get('data'))} | {limpar_texto(q.get('subtema'))} (ID {str(q.get('id', ''))[:4]})": q
                                for q in sorted(sess_ext, key=lambda x: parse_data(x.get("data")), reverse=True) if q.get("id")}
                    if opcoes_s:
                        sel_s = st.selectbox("Sessão", list(opcoes_s.keys()), key="ext_hist_sel")
                        q_s = opcoes_s[sel_s]
                        qid = str(q_s["id"])
                        e1, e2 = st.columns(2)
                        n_ac = e1.number_input("Acertos", min_value=0, value=safe_int(q_s.get("acertos")), key=f"ext_eac_{qid}")
                        n_er = e2.number_input("Erros", min_value=0, value=safe_int(q_s.get("erros")), key=f"ext_eer_{qid}")
                        e3, e4 = st.columns(2)
                        if e3.button("Salvar e reagendar", key=f"ext_esv_{qid}", use_container_width=True, type="primary"):
                            db_update(COL_QE, "questoes_extensivo", qid, {"acertos": int(n_ac), "erros": int(n_er)})
                            if n_ac + n_er:
                                agendar_revisao_por_acerto(q_s.get("area"), q_s.get("subtema"), n_ac / (n_ac + n_er) * 100, q_s.get("data") or hoje,
                                                           colecao=COL_RE, state_key="revisoes_extensivo", extra={"modulo": q_s.get("modulo", "")})
                            st.toast("Sessão atualizada.", icon="✅")
                            st.rerun()
                        if confirmar_acao(f"ext_del_{qid}", "Excluir sessão", "Excluir esta sessão? Se for a única do tema, a revisão pendente dele sai da agenda.", alvo=e4):
                            db_delete(COL_QE, "questoes_extensivo", qid)
                            limpar_revisoes_orfas(COL_RE, "revisoes_extensivo", "questoes_extensivo", q_s.get("subtema"))
                            st.toast("Sessão excluída.", icon="🗑️")
                            st.rerun()
            if conc_ext:
                st.markdown("<div class='rp-dash-section'>Revisões concluídas</div>", unsafe_allow_html=True)
                df_c = pd.DataFrame([{"_d": str(r.get("data_conclusao") or ""), "Concluída em": formatar_data_br(str(r.get("data_conclusao") or "")[:10]),
                                      "Tema": limpar_texto(r.get("tema")), "Ciclo": str(r.get("ciclo") or ""), "Acertos": safe_int(r.get("acertos")),
                                      "Erros": safe_int(r.get("erros")),
                                      "% Acertos": (f"{safe_int(r.get('acertos')) / (safe_int(r.get('acertos')) + safe_int(r.get('erros'))) * 100:.1f}%"
                                                    if safe_int(r.get("acertos")) + safe_int(r.get("erros")) else "")}
                                     for r in conc_ext]).sort_values("_d", ascending=False).drop(columns=["_d"])
                rp_tabela_cor(df_c)
                with st.expander("Desfazer uma revisão concluída"):
                    opcoes_c = {f"{limpar_texto(r.get('tema'))} · {formatar_data_br(str(r.get('data_conclusao') or '')[:10])} (ID {str(r.get('id', ''))[:4]})": r
                                for r in sorted(conc_ext, key=lambda x: str(x.get("data_conclusao") or ""), reverse=True) if r.get("id")}
                    if opcoes_c:
                        sel_c = st.selectbox("Revisão", list(opcoes_c.keys()), key="ext_desf_sel")
                        if st.button("Voltar para pendente", key="ext_desf_btn", use_container_width=True):
                            alvo_c = opcoes_c[sel_c]
                            tema_c = limpar_texto(alvo_c.get("tema")).casefold()
                            for x in [x for x in pend_ext if limpar_texto(x.get("tema")).casefold() == tema_c]:
                                db_delete(COL_RE, "revisoes_extensivo", str(x["id"]))
                            db_update(COL_RE, "revisoes_extensivo", str(alvo_c["id"]), {"status": "Pendente", "acertos": 0, "erros": 0, "questoes_feitas": 0, "data_conclusao": None})
                            st.toast("Revisão voltou para pendente.", icon="↩️")
                            st.rerun()

    elif menu == "⚡ Revisão HIIT":
        _sec_hiit = rp_secoes(['Resumo', 'Registrar', 'Calendário', 'Caderno', 'Cartões'], "sec_hiit")

        if _sec_hiit == "Resumo":
            st.markdown("### Desempenho Exclusivo HIIT")
            
            qs_hiit_all = [dict(q) for q in dados_questoes_hiit]
            revs_hiit_all = [dict(r) for r in dados_revisoes_hiit if str(r.get('status', '')).lower() in ["concluída", "concluida"]]
            
            t_acertos_h = sum(safe_int(q.get('acertos')) for q in qs_hiit_all) + sum(safe_int(r.get('acertos')) for r in revs_hiit_all)
            t_erros_h = sum(safe_int(q.get('erros')) for q in qs_hiit_all) + sum(safe_int(r.get('erros')) for r in revs_hiit_all)
            t_questoes_h = t_acertos_h + t_erros_h
            
            c1_h, c2_h, c3_h, c4_h = st.columns(4)
            taxa_hiit_geral = (t_acertos_h / t_questoes_h * 100) if t_questoes_h > 0 else 0
            c1_h.metric("Questões HIIT", t_questoes_h)
            c2_h.metric("Acertos", t_acertos_h)
            c3_h.metric("Erros", t_erros_h)
            c4_h.markdown(
                f"<div style='padding-top:6px'><div style='font-size:14px;opacity:.75'>🎯 Taxa HIIT</div>"
                f"<div style='font-size:30px;font-weight:700;color:{cor_percentual_acerto(taxa_hiit_geral)}'>{taxa_hiit_geral:.1f}%</div></div>",
                unsafe_allow_html=True
            )
            
            st.divider()
            col_gh1, col_gh2 = st.columns([1, 1.5])
            
            modo_grafico_font = "#f8fafc" if st.session_state.get('user_settings', {}).get('tema_modo', 'Escuro') == 'Escuro' else "#0f172a"
            
            with col_gh1:
                if t_questoes_h > 0: 
                    fig_pie_h = px.pie(names=['Acertos', 'Erros'], values=[t_acertos_h, t_erros_h], hole=0.6, color_discrete_sequence=[tokens()['b_verde'], tokens()['b_vermelho']])
                    fig_pie_h.update_layout(paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)", font_color=modo_grafico_font, margin=dict(t=0, b=0, l=0, r=0))
                    rp_plot(fig_pie_h, use_container_width=True, config={'displayModeBar': False, 'displaylogo': False, 'responsive': True}, theme=None)
            with col_gh2:
                todas_questoes_hiit_grafico = [{"area": normalizar_area(q.get('area'), mapa_aulas), "acertos": safe_int(q.get('acertos')), "erros": safe_int(q.get('erros'))} for q in qs_hiit_all] + [{"area": normalizar_area(r.get('area'), mapa_aulas), "acertos": safe_int(r.get('acertos')), "erros": safe_int(r.get('erros'))} for r in revs_hiit_all]
                df_rh = pd.DataFrame(todas_questoes_hiit_grafico, columns=['area', 'acertos', 'erros']).dropna(subset=['area'])
                if not df_rh.empty:
                    df_gh = df_rh.groupby('area')[['acertos', 'erros']].sum().reset_index()
                    df_gh['Taxa'] = np.where((df_gh['acertos'] + df_gh['erros']) > 0, df_gh['acertos'] / (df_gh['acertos'] + df_gh['erros']).replace(0, 1) * 100, 0)
                    df_gh = df_gh.sort_values('Taxa')
                    # A barra mantém a cor da MATÉRIA; o percentual usa exclusivamente a escala de DESEMPENHO.
                    fig_bar_h = go.Figure(go.Bar(
                        x=df_gh['Taxa'], y=df_gh['area'], orientation='h',
                        marker_color=[CORES_AREAS.get(str(a), '#64748b') for a in df_gh['area']],
                        marker_line_width=0,
                        hovertemplate="<b>%{y}</b><br>Aproveitamento: %{x:.1f}%<extra></extra>",
                        cliponaxis=False
                    ))
                    for _, row in df_gh.iterrows():
                        taxa_area_h = float(row['Taxa'])
                        fig_bar_h.add_annotation(
                            x=min(taxa_area_h + 2.2, 108), y=row['area'],
                            text=f"<b>{taxa_area_h:.1f}%</b>", showarrow=False,
                            xanchor='left', yanchor='middle',
                            font=dict(size=12, color=cor_percentual_acerto(taxa_area_h)),
                            bgcolor='rgba(0,0,0,0)', borderwidth=0
                        )
                    fig_bar_h.update_xaxes(range=[0, 110], ticksuffix='%', gridcolor='rgba(128,128,128,.12)')
                    fig_bar_h.update_layout(paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)", font_color=modo_grafico_font, showlegend=False, margin=dict(t=0, b=0, l=0, r=48))
                    rp_plot(fig_bar_h, use_container_width=True, config={'displayModeBar': False, 'displaylogo': False, 'responsive': True}, theme=None)
                    st.markdown(
                        "<div style='font-size:11px;line-height:1.7'>"
                        "<span style='color:var(--rp-b-vermelho);font-weight:700'>● &lt;60%</span> · "
                        "<span style='color:var(--rp-b-azul);font-weight:700'>● 60–69%</span> · "
                        "<span style='color:var(--rp-b-amarelo);font-weight:700'>● 70–80%</span> · "
                        "<span style='color:var(--rp-b-verde);font-weight:700'>● &gt;80%</span>"
                        "</div>", unsafe_allow_html=True
                    )

        if _sec_hiit == "Registrar":
            col_a, col_sub = st.columns(2)
            a = col_a.selectbox("Área", AREAS_MED, key="hiit_area")
            sub_q = ""
            if a == "Clínica Médica":
                sub_q = col_sub.selectbox("Subespecialidade", SUB_CM, key="hiit_sub_cm")
            elif a == "Cirurgia Geral":
                sub_q = col_sub.selectbox("Subespecialidade", SUB_CG, key="hiit_sub_cg")

            # Campos fora de formulário: assim a prévia de desempenho acompanha o que você digita
            # (dentro de st.form ela ficava parada em 0% até salvar).
            if st.session_state.pop("_hiit_limpar_form", False):
                for _k in ("hiit_tema_reg", "hiit_acc_reg", "hiit_err_reg"):
                    st.session_state.pop(_k, None)
            with st.container(border=True):
                st.caption("Registre o desempenho do seu bloco HIIT. As revisões são agendadas num calendário separado do sistema tradicional.")
                c1, c2 = st.columns(2)
                s = c1.text_input("Tema da Revisão HIIT", key="hiit_tema_reg")
                d = c2.date_input("Data", hoje, format="DD/MM/YYYY", key="hiit_data_reg")
                ac, er = st.columns(2)
                acc = ac.number_input("Acertos", min_value=0, step=1, key="hiit_acc_reg")
                err = er.number_input("Erros", min_value=0, step=1, key="hiit_err_reg")

                total_preview = int(acc) + int(err)
                taxa_preview_pct = (int(acc) / total_preview * 100) if total_preview > 0 else 0.0
                if total_preview > 0:
                    ciclo_preview, intervalo_preview = (("HIIT Alerta", "7 dias") if taxa_preview_pct < 60 else
                                                        ("HIIT Reforço", "14 dias") if taxa_preview_pct < 80 else ("HIIT Domínio", "30 dias"))
                    st.markdown(
                        f"<div class='rp9-alert' style='--c:{cor_percentual_acerto(taxa_preview_pct)}'><i style='background:var(--c)'></i>"
                        f"<div><b>{taxa_preview_pct:.1f}% · {ciclo_preview}</b><small>Próxima revisão em {intervalo_preview}.</small></div></div>",
                        unsafe_allow_html=True)
                else:
                    st.caption("Informe acertos e erros para ver a faixa e a próxima revisão.")

                if st.button("Registrar e Agendar HIIT", use_container_width=True, type="primary", key="hiit_reg_btn"):
                    if not str(s).strip():
                        st.error("Informe o tema da revisão HIIT.")
                    else:
                        s_final = f"{sub_q} - {s.strip()}" if sub_q and sub_q != "Geral" else s.strip()
                        acc, err = int(acc), int(err)
                        db_add("questoes_hiit", "questoes_hiit", {"usuario_id": u_id, "data": str(d), "area": a, "subtema": s_final, "acertos": acc, "erros": err})
                        total_q = acc + err
                        if total_q > 0:
                            taxa_acerto = acc / total_q
                            if taxa_acerto < 0.60:
                                ciclo_nome, dias_prox = "🔴 HIIT Alerta (7d)", 7
                            elif taxa_acerto < 0.80:
                                ciclo_nome, dias_prox = "🟡 HIIT Reforço (14d)", 14
                            else:
                                ciclo_nome, dias_prox = "🟢 HIIT Domínio (30d)", 30
                            nova_data = parse_data(str(d)) + timedelta(days=dias_prox)
                            batch = db.batch()
                            ids_del = set()
                            for r_pend in st.session_state.dados.get("revisoes_hiit", []):
                                if str(r_pend.get('status')).lower() in ['pendente', 'pendentes'] and str(r_pend.get('tema')) == s_final and r_pend.get('id'):
                                    batch.delete(db.collection("revisoes_hiit").document(r_pend['id']))
                                    ids_del.add(r_pend['id'])
                            doc_rev = db.collection("revisoes_hiit").document()
                            nova_rev = {"usuario_id": u_id, "area": a, "tema": s_final, "ciclo": ciclo_nome,
                                        "data_agendada": str(nova_data), "status": "Pendente", "percentual": round(taxa_acerto * 100, 1),
                                        "cor_percentual": cor_percentual_acerto(taxa_acerto * 100)}
                            batch.set(doc_rev, nova_rev)
                            batch.commit()
                            st.session_state.dados["revisoes_hiit"] = [r for r in st.session_state.dados.get("revisoes_hiit", []) if r.get('id') not in ids_del]
                            nova_rev['id'] = doc_rev.id
                            st.session_state.dados["revisoes_hiit"].append(nova_rev)
                            st.toast(f"Revisão HIIT agendada para {formatar_data_br(nova_data)}!", icon="⚡")
                        else:
                            st.toast("Sessão HIIT registrada.", icon="⚡")
                        st.session_state["_hiit_limpar_form"] = True
                        st.rerun()

            if dados_questoes_hiit:
                st.write("---")
                st.markdown("#### Histórico de Sessões HIIT")
                lista_hiit = []
                for b in dados_questoes_hiit:
                    acertos = safe_int(b.get('acertos'))
                    erros = safe_int(b.get('erros'))
                    total = acertos + erros
                    porcentagem = f"{(acertos / total * 100):.1f}%" if total > 0 else "0.0%"
                    lista_hiit.append({
                        "Data_obj": parse_data(b.get('data')),
                        "Data": formatar_data_br(b.get('data')),
                        "Área": normalizar_area(b.get('area'), mapa_aulas),
                        "Subtema": limpar_texto(b.get('subtema')),
                        "Acertos": acertos,
                        "Erros": erros,
                        "% Acertos": porcentagem,
                        "ID": b.get('id')
                    })
                df_h = pd.DataFrame(lista_hiit).sort_values(by="Data_obj", ascending=False).drop(columns=["Data_obj", "ID"], errors='ignore')
                
                rp_tabela_cor(df_h, "% Acertos")

                st.write("---")
                with st.expander("✏️ Editar ou Excluir Histórico HIIT"):
                    opcoes_edicao_h = {}
                    for q_item in dados_questoes_hiit:
                        data_formatada = formatar_data_br(q_item.get('data'))
                        q_id = str(q_item.get('id', '0000'))
                        chave = f"{data_formatada} | {normalizar_area(q_item.get('area'), mapa_aulas)} - {limpar_texto(q_item.get('subtema'))} (ID: {q_id[:4]})"
                        opcoes_edicao_h[chave] = q_item
                        
                    if opcoes_edicao_h:
                        qh_selec = st.selectbox("Selecione o registro HIIT que deseja alterar:", list(opcoes_edicao_h.keys()))
                        qh_dados = opcoes_edicao_h[qh_selec]
                        qh_id_alvo = str(qh_dados.get('id', '0000'))
                        
                        col_e1h, col_e2h = st.columns(2)
                        novo_ac_h = col_e1h.number_input("Editar Acertos HIIT", min_value=0, value=safe_int(qh_dados.get('acertos')), key=f"ac_h_{qh_id_alvo}")
                        novo_er_h = col_e2h.number_input("Editar Erros HIIT", min_value=0, value=safe_int(qh_dados.get('erros')), key=f"er_h_{qh_id_alvo}")
                        
                        col_btn1h, col_btn2h = st.columns(2)
                        if col_btn1h.button("Salvar Alterações", use_container_width=True, key=f"sv_h_{qh_id_alvo}"):
                            if qh_dados.get('id'):
                                db_update("questoes_hiit", "questoes_hiit", qh_id_alvo, {"acertos": novo_ac_h, "erros": novo_er_h})
                                st.toast("Registro HIIT atualizado com sucesso!", icon="✅")
                                st.rerun()
                            
                        if confirmar_acao(f"dl_h_{qh_id_alvo}", "Excluir Registro", "Excluir esta sessão HIIT? Não dá para desfazer.", alvo=col_btn2h):
                            if qh_dados.get('id'):
                                db_delete("questoes_hiit", "questoes_hiit", qh_id_alvo)
                                limpar_revisoes_orfas("revisoes_hiit", "revisoes_hiit", "questoes_hiit", qh_dados.get('subtema'))
                                st.toast("Registro HIIT excluído!", icon="🗑️")
                                st.rerun()

        if _sec_hiit == "Calendário":
            todas_pendentes_hiit_cru = [r for r in dados_revisoes_hiit if str(r.get('status', '')).lower() in ['pendente', 'pendentes']]
            atrasadas_h = [r for r in todas_pendentes_hiit_cru if parse_data(r.get('data_agendada')) < hoje]
            hoje_h = [r for r in todas_pendentes_hiit_cru if parse_data(r.get('data_agendada')) == hoje]
            futuras_h = sorted([r for r in todas_pendentes_hiit_cru if parse_data(r.get('data_agendada')) > hoje], key=lambda x: parse_data(x.get('data_agendada')))
            
            col_h1, col_h2, col_h3 = st.columns(3)
            with col_h1: st.metric("HIITs Atrasados", len(atrasadas_h))
            with col_h2: st.metric("HIITs Para Hoje", len(hoje_h))
            with col_h3: st.metric("Próximo HIIT", formatar_data_br(futuras_h[0].get('data_agendada')) if futuras_h else "Nenhum")
            painel_redistribuir("revisoes_hiit", "revisoes_hiit", todas_pendentes_hiit_cru, hoje, "redist_hiit")

            if atrasadas_h:
                if confirmar_acao("hiit_limpar_atrasados", "Apagar HIITs atrasados",
                                  f"Apagar as {len(atrasadas_h)} revisões HIIT atrasadas? Prefira 'Distribuir pelos próximos dias' acima, que não apaga nada."):
                    with st.spinner("Limpando..."):
                        batch = db.batch()
                        ids_del = set()
                        for r in atrasadas_h:
                            batch.delete(db.collection("revisoes_hiit").document(r['id']))
                            ids_del.add(r['id'])
                        batch.commit()
                        st.session_state.dados["revisoes_hiit"] = [r for r in st.session_state.dados.get("revisoes_hiit", []) if r['id'] not in ids_del]
                        st.rerun()
            st.divider()

            c_v_h, c_o_h = st.columns(2)
            visao_h = c_v_h.radio("Filtro:", ["📆 Para Hoje", "🗓️ Próximos 7 Dias", "♾️ Todas Futuras"], horizontal=True, key="vh")
            ordem_h = c_o_h.radio("Ordem:", ["🚨 Urgência", "🆕 Mais Atuais", "🕰️ Mais Antigas"], horizontal=True, key="oh")

            todas_pendentes_hiit = []
            for r_orig in dados_revisoes_hiit:
                if str(r_orig.get('status', '')).lower() not in ['pendente', 'pendentes']: continue
                r = dict(r_orig)
                r['data_agendada_obj'] = parse_data(r.get('data_agendada'))
                r['tema'] = limpar_texto(r.get('tema', 'Sem título'))
                r['area'] = normalizar_area(r.get('area', 'Geral'), mapa_aulas)
                todas_pendentes_hiit.append(r)

            if 'cal_mes_hiit' not in st.session_state: st.session_state.cal_mes_hiit = hoje.month
            if 'cal_ano_hiit' not in st.session_state: st.session_state.cal_ano_hiit = hoje.year
            nav_mes("cal_mes_hiit", "cal_ano_hiit", "prev_hiit", "next_hiit")

            st.markdown(gerar_calendario_revisoes_html(todas_pendentes_hiit, st.session_state.cal_ano_hiit, st.session_state.cal_mes_hiit), unsafe_allow_html=True)
            st.divider()

            if visao_h == "📆 Para Hoje":
                lista_pendentes_h = [r for r in todas_pendentes_hiit if r['data_agendada_obj'] == hoje]
            elif visao_h == "🗓️ Próximos 7 Dias":
                lista_pendentes_h = [r for r in todas_pendentes_hiit if hoje <= r['data_agendada_obj'] <= (hoje + timedelta(days=7))]
            else:
                lista_pendentes_h = [r for r in todas_pendentes_hiit if r['data_agendada_obj'] >= hoje]
            
            if "Urgência" in ordem_h: lista_pendentes_h.sort(key=lambda x: x['data_agendada_obj'])
            else: lista_pendentes_h.sort(key=lambda x: x['data_agendada_obj'], reverse=("Atuais" in ordem_h))

            if not lista_pendentes_h: st.success("🎉 Tudo em dia no seu projeto HIIT!")
            for r in lista_pendentes_h:
                with st.container(border=True):
                    st.markdown(f"**<span style='color:{cor_area(r['area'], mapa_aulas)};'>⬤</span> {html.escape(str(r['tema']))}**", unsafe_allow_html=True)
                    st.caption(f"Status: {r.get('ciclo','')} | Agendado: {formatar_data_br(r['data_agendada_obj'])}")
                    with st.expander("✅ Registrar Desempenho e Concluir"):
                        with st.form(f"form_concluir_hiit_{r['id']}", clear_on_submit=True):
                            st.info("Registre seus acertos para gerar a próxima meta de revisão.")
                            col_ac, col_er = st.columns(2)
                            acertos_h = col_ac.number_input("Acertos", min_value=0, key=f"ac_{r['id']}")
                            erros_h = col_er.number_input("Erros", min_value=0, key=f"er_{r['id']}")
                            
                            if st.form_submit_button("Marcar Concluída e Agendar Próxima", use_container_width=True):
                                original_doc = next((doc for doc in st.session_state.dados["revisoes_hiit"] if str(doc['id']) == str(r['id'])), r)
                                tema_salvar = original_doc.get('tema', r.get('tema'))
                                area_salvar = original_doc.get('area', normalizar_area(r.get('area'), mapa_aulas))
                                
                                db_update("revisoes_hiit", "revisoes_hiit", r['id'], {
                                    "status": "Concluída", 
                                    "data_conclusao": get_agora().strftime("%Y-%m-%d %H:%M:%S"),
                                    "acertos": acertos_h,
                                    "erros": erros_h
                                })
                                
                                total_h = acertos_h + erros_h
                                if total_h > 0:
                                    taxa = acertos_h / total_h
                                    if taxa < 0.60:
                                        ciclo_nome = "🔴 HIIT Alerta (7d)"
                                        dias_prox = 7
                                    elif taxa < 0.80:
                                        ciclo_nome = "🟡 HIIT Reforço (14d)"
                                        dias_prox = 14
                                    else:
                                        ciclo_nome = "🟢 HIIT Domínio (30d)"
                                        dias_prox = 30
                                        
                                    nova_data = parse_data(str(get_agora().date())) + timedelta(days=dias_prox)
                                    
                                    doc_rev = db.collection("revisoes_hiit").document()
                                    nova_rev = {
                                        "usuario_id": u_id,
                                        "area": area_salvar,
                                        "tema": tema_salvar,
                                        "ciclo": ciclo_nome,
                                        "data_agendada": str(nova_data),
                                        "status": "Pendente",
                                        "percentual": round(taxa * 100, 1),
                                        "cor_percentual": cor_percentual_acerto(taxa * 100),
                                    }
                                    doc_rev.set(nova_rev)
                                    nova_rev['id'] = doc_rev.id
                                    st.session_state.dados["revisoes_hiit"].append(nova_rev)
                                    
                                    st.toast(f"✅ Concluído! Próxima revisão agendada para {formatar_data_br(nova_data)}", icon="🚀")
                                else:
                                    st.toast("✅ Sessão Concluída!", icon="🚀")
                                st.rerun()

        if _sec_hiit == "Caderno":
            preservar_posicao_caderno("rp_caderno_scroll_hiit")
            if 'hiit_nota_imgs_temp' not in st.session_state: st.session_state.hiit_nota_imgs_temp = []
            
            # GATILHO PARA LIMPAR O CACHE DO NAVEGADOR
            if st.session_state.get('limpar_nova_nota_hiit', False):
                st.session_state.hiit_nota_imgs_temp = []
                st.session_state.limpar_nova_nota_hiit = False
                st.session_state.pop("draft_hiit_txt_key", None)  # editor volta vazio após salvar
                st.session_state.pop("hiit_input_tema", None)
                components.html("<script>Object.keys(window.parent.localStorage).forEach(k => { if(k.startsWith('autosave_nota_')) window.parent.localStorage.removeItem(k); });</script>", height=0)
                st.toast("✅ Anotação salva no Caderno HIIT!", icon="📝")
                
            total_h_notas = len(dados_anotacoes_hiit)
            h_com_imagem = sum(1 for n in dados_anotacoes_hiit if n.get('imagens_b64') or n.get('imagem_b64') or safe_int(n.get('imagens_qtd')))
            h_areas = len(set(normalizar_area(n.get('area', 'Geral'), mapa_aulas) for n in dados_anotacoes_hiit)) if dados_anotacoes_hiit else 0
            st.caption(f"{total_h_notas} resumos em {h_areas} áreas, {h_com_imagem} com imagens")
            _sec_hiit_notas = rp_secoes(['Novo resumo', 'Meus resumos'], "sec_hiit_notas")
            if _sec_hiit_notas == "Novo resumo":
                st.markdown("""<style>textarea[aria-label="Anotação / Tópicos Chaves"]{min-height:320px !important;font-size:15px !important;line-height:1.7 !important;padding:16px !important}</style>""", unsafe_allow_html=True)

                col_ah, col_sh = st.columns(2)
                area_h = col_ah.selectbox("Grande Área", AREAS_MED, key="sel_bloco_hiit")
                sub_ah = ""
                if area_h == "Clínica Médica":
                    sub_ah = col_sh.selectbox("Subespecialidade", SUB_CM, key="hiit_sub_cm_nota")
                elif area_h == "Cirurgia Geral":
                    sub_ah = col_sh.selectbox("Subespecialidade", SUB_CG, key="hiit_sub_cg_nota")

                sub_h = st.text_input("Tema / Assunto", key="hiit_input_tema", placeholder="Ex.: Insuficiência cardíaca — tratamento")

                st.markdown("<div class='hiit-editor-image-head'><div class='hiit-editor-image-title'>Anexo visual</div><div class='hiit-editor-image-help'>Prints, tabelas, fluxogramas ou questões</div></div>", unsafe_allow_html=True)
                paste_col, info_col = st.columns([1, 3])
                with paste_col:
                    marcador_scroll_caderno("rp_caderno_scroll_hiit")
                    if paste_image_button is not None:
                        res_paste_hiit = paste_image_button(
                            label="📎 Colar imagem (Ctrl+V)",
                            background_color=tokens()["ink"], hover_background_color=tokens()["muted"],
                            key="paste_hiit_nota"
                        )
                        if paste_e_novo(res_paste_hiit, "paste_hiit_nota"):
                            ib64 = armazenar_imagem_nota_alta_qualidade(res_paste_hiit.image_data)
                            if ib64 and ib64 not in st.session_state.hiit_nota_imgs_temp:
                                st.session_state.setdefault('hiit_nota_imgs_temp', []).append(ib64)
                                # O próprio componente de colagem já provoca o rerun.
                                # Não forçar um segundo rerun: ele era a causa principal do salto da tela.
                    else:
                        st.warning("Biblioteca de colar imagem não detectada.")
                with info_col:
                    if st.session_state.hiit_nota_imgs_temp:
                        st.markdown(f"<div class='hiit-editor-image-help' style='padding:9px 0'>✓ {len(st.session_state.hiit_nota_imgs_temp)} imagem(ns) anexada(s). Você pode removê-las abaixo.</div>", unsafe_allow_html=True)
                    else:
                        st.markdown("<div class='hiit-editor-image-help' style='padding:9px 0'>O botão fica aqui, junto do editor — não é preciso voltar ao topo da página.</div>", unsafe_allow_html=True)

                if st.session_state.hiit_nota_imgs_temp:
                    cols = st.columns(min(3, len(st.session_state.hiit_nota_imgs_temp)))
                    for idx, img_b64 in enumerate(st.session_state.hiit_nota_imgs_temp):
                        with cols[idx % len(cols)]:
                            if isinstance(img_b64, str) and len(img_b64) > 50:
                                try:
                                    st.image(base64.b64decode(img_b64), use_container_width=True)
                                except Exception:
                                    pass
                            if st.button("Remover imagem", key=f"rm_hiit_img_{idx}", use_container_width=True):
                                if remover_imagem_temp("hiit_nota_imgs_temp", idx):
                                    st.toast("Imagem removida.", icon="🗑️")
                                    st.rerun()

                st.markdown("<div class='hiit-editor-canvas'><div class='hiit-editor-canvas-label'><strong>Conteúdo da anotação</strong><span>Use os controles abaixo para formatar</span></div></div>", unsafe_allow_html=True)
                render_hiit_note_format_toolbar()
                txt_h = st.text_area(
                    "Anotação / Tópicos Chaves", height=330, key="draft_hiit_txt_key",
                    label_visibility="collapsed",
                    placeholder="Comece pela informação principal…\n\n• Diagnóstico / definição\n• Conduta mais importante\n• Pegadinha de prova\n• O que você errou ou precisa revisar"
                )

                st.markdown("<div style='height:8px'></div>", unsafe_allow_html=True)
                if st.button("Salvar resumo HIIT", use_container_width=True, type="primary", key="save_hiit_note_v4"):
                    if sub_h and txt_h:
                        s_final_h = f"{sub_ah} - {sub_h}" if sub_ah and sub_ah != "Geral" else sub_h
                        salvar_anotacao_com_imagens("anotacoes_hiit", "anotacoes_hiit", {
                            "usuario_id": u_id, "area": area_h, "subtema": s_final_h, "pontos_chave": txt_h,
                            "imagens_b64": list(st.session_state.hiit_nota_imgs_temp), "data_criacao": str(hoje)
                        })
                        st.session_state.limpar_nova_nota_hiit = True
                        st.rerun()
                    else:
                        st.error("Preencha o tema e a anotação.")

            if _sec_hiit_notas == "Meus resumos":
                st.markdown("<div class='note-section-label'><span>02</span> · Biblioteca HIIT</div>", unsafe_allow_html=True)
                if not dados_anotacoes_hiit:
                    st.info("Nenhum resumo HIIT cadastrado.")
                else:
                    hf1, hf2 = st.columns([2.2, 1])
                    with hf1:
                        pesq_h = st.text_input("Buscar no HIIT", key="pesq_hiit", placeholder="Tema, erro, conceito ou palavra-chave...")
                    with hf2:
                        filtro_area_h = st.selectbox("Área", ["Todas"] + sorted(list(set(normalizar_area(n.get('area', 'Geral'), mapa_aulas) for n in dados_anotacoes_hiit))), key="filtro_area_hiit_premium")
                    notas_h_exibir = list(dados_anotacoes_hiit)
                    if pesq_h:
                        t_low = pesq_h.casefold().strip()
                        notas_h_exibir = [n for n in notas_h_exibir if t_low in str(n.get('subtema','')).casefold() or t_low in str(n.get('pontos_chave','')).casefold()]
                    if filtro_area_h != "Todas":
                        notas_h_exibir = [n for n in notas_h_exibir if normalizar_area(n.get('area', 'Geral'), mapa_aulas) == filtro_area_h]
                    st.markdown(f"<div class='notes-toolbar'><div><div class='notes-toolbar-title'>Biblioteca HIIT</div><div class='notes-toolbar-sub'>Resumos recentes, organizados por área.</div></div><div class='notes-count'>{len(notas_h_exibir)} encontrados</div></div>", unsafe_allow_html=True)
                    notas_h_exibir.sort(key=lambda x: parse_data(x.get('data_criacao')), reverse=True)
                    
                    blocos_presentes = sorted(list(set([normalizar_area(n.get('area'), mapa_aulas) for n in notas_h_exibir])))
                    if not notas_h_exibir:
                        st.warning("Nada encontrado.")
                    else:
                        abas_b = [st.container() for _ in blocos_presentes]
                        for i, bl in enumerate(blocos_presentes):
                            with abas_b[i]:
                                st.markdown(f"<div class='rp8-group'>{html.escape(bl)}</div>", unsafe_allow_html=True)
                                _notas_bl = [x for x in notas_h_exibir if normalizar_area(x.get('area'), mapa_aulas) == bl]
                                _k_lim_h = f"lim_notas_h_{bl}"
                                _lim_h = st.session_state.get(_k_lim_h, 15)
                                if len(_notas_bl) > _lim_h:
                                    st.caption(f"Mostrando os {_lim_h} mais recentes de {len(_notas_bl)}. Use a busca para achar um resumo específico.")
                                    if st.button(f"Mostrar mais {bl} ({len(_notas_bl) - _lim_h})", key=f"mais_{_k_lim_h}"):
                                        st.session_state[_k_lim_h] = _lim_h + 15
                                        st.rerun()
                                for nh in _notas_bl[:_lim_h]:
                                    id_nh = str(nh.get('id', '00'))
                                    with st.expander(f"📝 {limpar_texto(nh.get('subtema'))} - {formatar_data_br(nh.get('data_criacao'))}"):
                                        c_d1, c_d2 = st.columns([0.85, 0.15])
                                        with c_d2:
                                            if confirmar_acao(f"del_h_{id_nh}", "Excluir", "Apagar este resumo e as imagens dele?"):
                                                db_delete("anotacoes_hiit", "anotacoes_hiit", id_nh)
                                                st.toast("Anotação excluída!", icon="🗑️")
                                                st.rerun()
                                                
                                        st.markdown(f"<div style='border-left: 3px solid var(--rp-border); padding-left: 15px; margin-top: 10px; margin-bottom: 20px;'>\n\n{sanitizar_html_nota(nh.get('pontos_chave', ''))}\n\n</div>", unsafe_allow_html=True)
                                        
                                        qtd_img_h = safe_int(nh.get("imagens_qtd", 0))
                                        if st.button(
                                            "🖼️ Ver imagens" + (f" ({qtd_img_h})" if qtd_img_h else ""),
                                            key=f"ver_img_h_{id_nh}", use_container_width=True
                                            ):
                                            st.session_state["nota_hiit_visualizando"] = id_nh
                                            st.rerun()

                                        if st.session_state.get("nota_hiit_visualizando") == id_nh:
                                            imgs_exibir = obter_imagens_nota("anotacoes_hiit", nh, u_id)
                                            if imgs_exibir:
                                                st.write("")
                                                cols_view = st.columns(max(1, min(len(imgs_exibir), 3)))
                                                for idx_v, img_b64_v in enumerate(imgs_exibir):
                                                    with cols_view[idx_v % 3]:
                                                        if isinstance(img_b64_v, str) and len(img_b64_v) > 50:
                                                            try:
                                                                render_imagem_zoom_seguro(img_b64_v, chave=f"hiit_view_{id_nh}_{idx_v}", altura=360)
                                                            except Exception:
                                                                pass
                                            else:
                                                st.info("Nenhuma imagem encontrada nesta anotação.")

                                        st.divider()
                                        
                                        with st.container(border=True):
                                            st.markdown("#### Gerar Revisão Ativa (IA)")
                                            col_ia1, col_ia2 = st.columns(2)
                                            with col_ia1:
                                                if st.button("Extrair Flashcards Atômicos", key=f"fc_ia_{id_nh}", use_container_width=True):
                                                    client_ia = get_ia_client()
                                                    if client_ia:
                                                        with st.spinner("Gerando flashcards atômicos..."):
                                                            try:
                                                                prompt_fc = f"""[SISTEMA NÍVEL 5] Transforme TODA a anotação abaixo em flashcards. Crie um flashcard para CADA tópico, conceito ou detalhe presente no texto, garantindo que absolutamente NADA fique de fora. Crie um objeto JSON: {{"flashcards": [{{"frente": "...", "verso": "..."}}]}}
                                                                Retorne APENAS o JSON puro. Não explique.
                                                                Resumo: {nh.get('pontos_chave', '')}"""
                                                                r_fc = chamar_ia_json_estrito(
                                                                    client_ia,
                                                                    modelo=MODELO_TEXTO,
                                                                    messages=[{"role": "user", "content": prompt_fc}],
                                                                    max_completion_tokens=2000
                                                                )
                                                                fcs = [fc for fc in (extrair_json_seguro(r_fc.choices[0].message.content).get("flashcards", []) or [])
                                                                       if isinstance(fc, dict) and str(fc.get("frente") or "").strip() and str(fc.get("verso") or "").strip()]
                                                                if fcs:
                                                                    batch = db.batch()
                                                                    for fc in fcs:
                                                                        doc_ref = db.collection("flashcards_hiit").document()
                                                                        n_fc = {"usuario_id": u_id, "area": normalizar_area(nh.get('area'), mapa_aulas), "tema": limpar_texto(nh.get('subtema')), "frente": fc.get('frente'), "verso": fc.get('verso'), "path_imagem": None, "data_prox_revisao": str(get_agora().date()), "intervalo": 0, "facilidade": 2.5}
                                                                        batch.set(doc_ref, n_fc)
                                                                        n_fc["id"] = doc_ref.id
                                                                        st.session_state.dados["flashcards_hiit"].append(n_fc)
                                                                    batch.commit()
                                                                    st.success(f"✅ {len(fcs)} Flashcards HIIT gerados e adicionados ao deck HIIT!")
                                                                else:
                                                                    st.warning("IA não conseguiu extrair cartões válidos.")
                                                            except Exception as e: mostrar_erro("IA", e)
                                            with col_ia2:
                                                if st.button("Criar Bateria de Questões", key=f"q_ia_{id_nh}", use_container_width=True):
                                                    client_ia = get_ia_client()
                                                    if client_ia:
                                                        with st.spinner("Construindo caso clínico estilo banca..."):
                                                            try:
                                                                prompt_q = f"[SISTEMA NÍVEL 5] Você é banca de residência médica. Use os conceitos DESTE resumo para criar um mini-simulado de 3 questões de caso clínico. Inclua alternativas e gabarito comentado focado em explicar o conceito.\nResumo: {nh.get('pontos_chave', '')}"
                                                                r_q = chamar_ia(client_ia, modelo=MODELO_TEXTO, messages=[{"role": "user", "content": prompt_q}], temperature=0.4, max_tokens=3000)
                                                                st.session_state[f"q_gerada_{id_nh}"] = r_q.choices[0].message.content
                                                            except Exception as e: mostrar_erro("IA", e)
                                            if st.session_state.get(f"q_gerada_{id_nh}"):
                                                st.markdown(st.session_state[f"q_gerada_{id_nh}"])

                                        st.divider()
                                        
                                        # --- BOTÃO DE EDITAR INDIVIDUAL (HIIT) ---
                                        if st.session_state.get('nota_hiit_em_edicao') != id_nh:
                                            if st.button("Editar esta Anotação", key=f"btn_abrir_edit_h_{id_nh}"):
                                                st.session_state.nota_hiit_em_edicao = id_nh
                                                st.rerun()
                                        else:
                                            if st.button("Cancelar Edição", key=f"btn_cancel_edit_h_{id_nh}"):
                                                st.session_state.nota_hiit_em_edicao = None
                                                st.rerun()
                                                
                                            st.markdown("#### Imagens da Anotação")
                                            # Carrega as imagens desta anotação antes do botão de colagem.
                                            # Isso evita depender de uma variável criada apenas no bloco
                                            # de visualização e elimina NameError após o primeiro rerun.
                                            imgs_edicao_h = obter_imagens_nota("anotacoes_hiit", nh, u_id)
                                            imgs_exibir_edit_h = imgs_edicao_h or []
                                            col_ebtn, col_eimg = st.columns([1, 2])
                                            with col_ebtn:
                                                st.markdown("➕ **Adicionar Mais Imagens:**")
                                                marcador_scroll_caderno("rp_caderno_scroll_hiit")
                                                if paste_image_button is not None:
                                                    res_paste_edit = paste_image_button(
                                                        label="Colar Imagem (Ctrl+V)",
                                                        background_color=tokens()["ink"], hover_background_color=tokens()["muted"],
                                                        key=f"paste_edit_h_{id_nh}" 
                                                    )
                                                    if paste_e_novo(res_paste_edit, f"paste_edit_h_{id_nh}"):
                                                        img_eb64 = armazenar_imagem_nota_alta_qualidade(res_paste_edit.image_data)
                                                        if img_eb64 and img_eb64 not in imgs_exibir_edit_h:
                                                            if adicionar_imagem_anotacao("anotacoes_hiit", id_nh, img_eb64, "anotacoes_hiit"):
                                                                # O componente já dispara o rerun; não forçar outro.
                                                                pass
                                            with col_eimg:
                                                if imgs_edicao_h:
                                                    cols_e = st.columns(max(1, min(len(imgs_edicao_h), 3)))
                                                    for idx_e, img_b64_e in enumerate(imgs_edicao_h):
                                                        with cols_e[idx_e % 3]:
                                                            if isinstance(img_b64_e, str) and len(img_b64_e) > 50:
                                                                try: render_imagem_zoom_seguro(img_b64_e, chave=f"hiit_edit_{id_nh}_{idx_e}", altura=360)
                                                                except: pass
                                                            if st.button("Remover", key=f"rmv_medit_h_{id_nh}_{idx_e}", use_container_width=True):
                                                                if remover_imagem_firestore("anotacoes_hiit", "anotacoes_hiit", id_nh, imgs_edicao_h, idx_e, img_b64_e):
                                                                    st.toast("Imagem removida da anotação.", icon="🗑️"); st.rerun()

                                            st.markdown("#### Editar Texto")
                                            
                                            col_eah, col_esh = st.columns(2)
                                            edit_ah = col_eah.selectbox("Grande Área", AREAS_MED, index=AREAS_MED.index(normalizar_area(nh.get('area'), mapa_aulas)) if normalizar_area(nh.get('area'), mapa_aulas) in AREAS_MED else 0, key=f"ea_h_{id_nh}")
                                            sub_eah = ""
                                            if edit_ah == "Clínica Médica":
                                                sub_eah = col_esh.selectbox("Subespecialidade", SUB_CM, key=f"sub_eah_cm_{id_nh}")
                                            elif edit_ah == "Cirurgia Geral":
                                                sub_eah = col_esh.selectbox("Subespecialidade", SUB_CG, key=f"sub_eah_cg_{id_nh}")

                                            s_puro_h = nh.get('subtema', '')
                                            if " - " in s_puro_h and s_puro_h.split(" - ")[0] in SUB_CM:
                                                s_puro_h = " - ".join(s_puro_h.split(" - ")[1:])
                                            elif " - " in s_puro_h and s_puro_h.split(" - ")[0] in SUB_CG:
                                                s_puro_h = " - ".join(s_puro_h.split(" - ")[1:])
                                                
                                            with st.form(f"form_edicao_h_{id_nh}", clear_on_submit=False):
                                                edit_sh = st.text_input("Subtema", value=s_puro_h)
                                                
                                                with st.container(border=True):
                                                    render_toolbar()
                                                    edit_ph = st.text_area("Anotação / Tópicos Chaves", value=nh.get('pontos_chave', ''), height=200)
                                                
                                                if st.form_submit_button("Salvar Alterações", use_container_width=True):
                                                    if edit_sh and edit_ph:
                                                        edit_sh_final = f"{sub_eah} - {edit_sh}" if sub_eah and sub_eah != "Geral" else edit_sh
                                                        db_update("anotacoes_hiit", "anotacoes_hiit", id_nh, {"area": edit_ah, "subtema": edit_sh_final, "pontos_chave": edit_ph})
                                                        st.session_state.nota_hiit_em_edicao = None
                                                        st.toast("✅ Anotação atualizada!", icon="📝")
                                                        st.rerun()
                                                    else:
                                                        st.error("Preencha o subtema e a anotação para salvar.")

        if _sec_hiit == "Cartões":
            st.markdown("### Modo Estudo - Flashcards HIIT")
            
            # --- LÓGICA DE ORGANIZAÇÃO EM CASCATA ---
            cards_vencidos = [d for d in dados_flashcards_hiit if parse_data(d.get('data_prox_revisao')) <= hoje]
            
            if not cards_vencidos:
                st.success("🎉 Você zerou o deck HIIT de hoje. Parabéns!")
            else:
                # Agrupa os cartões vencidos por Grande Área e depois por Tema
                deck_organizado = {}
                for card in cards_vencidos:
                    area = normalizar_area(card.get('area', 'Geral'), mapa_aulas)
                    tema = limpar_texto(card.get('tema', 'Sem Tema'))
                    if area not in deck_organizado: deck_organizado[area] = {}
                    if tema not in deck_organizado[area]: deck_organizado[area][tema] = []
                    deck_organizado[area][tema].append(card)
                
                areas_pendentes = sorted(list(deck_organizado.keys()))
                abas_areas_fc = st.tabs(areas_pendentes)
                
                for idx_aba, area_atual in enumerate(areas_pendentes):
                    with abas_areas_fc[idx_aba]:
                        st.markdown(f"#### <span style='color:{CORES_AREAS.get(area_atual, '#64748b')};'>⬤</span> Cartões de {area_atual}", unsafe_allow_html=True)
                        temas_da_area = sorted(list(deck_organizado[area_atual].keys()))
                        
                        # Pegamos sempre o primeiro cartão do primeiro tema disponível nesta área
                        tema_ativo = temas_da_area[0]
                        cartoes_do_tema = deck_organizado[area_atual][tema_ativo]
                        c_data_h = cartoes_do_tema[0]
                        c_data_id_h = str(c_data_h.get("id", "000"))
                        
                        st.caption(f"**Progresso na Área:** Restam {sum(len(deck_organizado[area_atual][t]) for t in temas_da_area)} cartões hoje.")
                        
                        with st.container(border=True):
                            st.markdown(f"**Tema:** {tema_ativo}")
                            st.markdown(f"### {c_data_h.get('frente', '')}")
                            
                            chave_ans = f"ans_hiit_{c_data_id_h}"
                            if chave_ans not in st.session_state: st.session_state[chave_ans] = False
                            
                            if st.button("Revelar Resposta", key=f"rev_ans_hiit_{c_data_id_h}"): 
                                st.session_state[chave_ans] = True
                                st.rerun()
                                
                            if st.session_state[chave_ans]:
                                st.info(f"**💡 Resposta:** {c_data_h.get('verso', '')}")
                                b1_h, b2_h, b3_h = st.columns(3)
                                
                                def avaliar_hiit(peso, cid=c_data_id_h, c_dict=c_data_h, k_ans=chave_ans): 
                                    facil, interv = safe_float(c_dict.get('facilidade'), 2.5) or 2.5, safe_int(c_dict.get('intervalo'))
                                    if peso == 'err': ni, nf = 1, max(1.3, facil - 0.2)
                                    elif peso == 'bom': ni, nf = max(1, int((interv or 1) * facil)), facil
                                    else: ni, nf = max(1, int((interv or 1) * facil * 1.3)), facil + 0.15
                                    db_update("flashcards_hiit", "flashcards_hiit", cid, {"intervalo": ni, "facilidade": nf, "data_prox_revisao": str(get_agora().date() + timedelta(days=ni))})
                                    st.session_state[k_ans] = False
                                    
                                if b1_h.button("Errei (1d)", use_container_width=True, key=f"btn_err_h_{c_data_id_h}"): 
                                    avaliar_hiit('err')
                                    st.rerun()
                                if b2_h.button("Bom", use_container_width=True, key=f"btn_bom_h_{c_data_id_h}"): 
                                    avaliar_hiit('bom')
                                    st.rerun()
                                if b3_h.button("Fácil", use_container_width=True, key=f"btn_facil_h_{c_data_id_h}"): 
                                    avaliar_hiit('facil')
                                    st.rerun()
            
            st.divider()
            with st.expander("Gerenciar Flashcards HIIT"):
                if dados_flashcards_hiit:
                    df_fcs_h = pd.DataFrame(dados_flashcards_hiit)
                    rp_tabela(df_fcs_h.reindex(columns=['area', 'tema', 'frente', 'data_prox_revisao']).rename(columns={'area': 'Área', 'tema': 'Tema', 'frente': 'Frente', 'data_prox_revisao': 'Próxima revisão'}))
                    del_fc_h = st.selectbox("Selecione para excluir:", [f"{f.get('id')} | {str(f.get('frente') or '')[:30]}..." for f in dados_flashcards_hiit], key="del_fc_hiit_sel")
                    if st.button("Excluir Flashcard", key="btn_del_fc_h"):
                        db_delete("flashcards_hiit", "flashcards_hiit", del_fc_h.split(" | ")[0])
                        st.toast("Excluído!", icon="🗑️")
                        st.rerun()

    elif menu == "🎯 Questões":
        _sec_q = rp_secoes(['Registrar', 'Caderno de erros', 'Alvos críticos'], "sec_q")
        
        if _sec_q == "Registrar":
            col_a, col_sub = st.columns(2)
            a = col_a.selectbox("Área", AREAS_MED, key="q_area")
            sub_q = ""
            if a == "Clínica Médica":
                sub_q = col_sub.selectbox("Subespecialidade", SUB_CM, key="q_sub_cm")
            elif a == "Cirurgia Geral":
                sub_q = col_sub.selectbox("Subespecialidade", SUB_CG, key="q_sub_cg")
                
            with st.form("q_form", clear_on_submit=True):
                st.caption("Revisões em escada pela % de acertos (1 → 3 → 7 → 15 → 30 → 60 dias). Primeira sessão: <60% revisa em 1 dia, 60–69% em 3, 70–79% em 7, 80%+ em 15. A cada revisão: 80%+ sobe um degrau, 70–79% repete, 60–69% desce um, <60% volta para 1 dia.")
                c1, c2 = st.columns(2)
                s = c1.text_input("Subtema (Ex: Insuficiência Cardíaca)")
                d = c2.date_input("Data", hoje, format="DD/MM/YYYY")
                ac, er = st.columns(2)
                acc, err = ac.number_input("Acertos", min_value=0), er.number_input("Erros", min_value=0)
                cc = st.text_input("Conceito Chave (Motivo de algum erro)")
                
                if st.form_submit_button("Registrar e Agendar Revisão Inteligente", use_container_width=True):
                    if not str(s).strip():
                        st.error("Informe o subtema para registrar as questões.")
                    else:
                        s = s.strip()
                        s_final = f"{sub_q} - {s}" if sub_q and sub_q != "Geral" else s
                        db_add("questoes_sessoes", "questoes", {"usuario_id": u_id, "data": str(d), "area": a, "subtema": s_final, "acertos": acc, "erros": err, "conceito_chave": cc})
                        # Próxima revisão definida pela % de acertos (escada de revisão)
                        if acc + err > 0:
                            nova_rev = agendar_revisao_por_acerto(a, s_final, acc / (acc + err) * 100, d)
                            if nova_rev:
                                st.toast(f"{nova_rev['ciclo']}: revisão em {formatar_data_br(nova_rev['data_agendada'])}", icon="📅")
                        st.toast("Questões registradas!", icon="✅")
                        st.rerun()
            
            if dados_questoes: 
                lista_q = []
                for b in dados_questoes:
                    acertos = safe_int(b.get('acertos'))
                    erros = safe_int(b.get('erros'))
                    total = acertos + erros
                    porcentagem = f"{(acertos / total * 100):.1f}%" if total > 0 else "0.0%"
                    
                    lista_q.append({
                        "Data_obj": parse_data(b.get('data')),
                        "Data": formatar_data_br(b.get('data')),
                        "Área": normalizar_area(b.get('area'), mapa_aulas),
                        "Subtema": limpar_texto(b.get('subtema')),
                        "Acertos": acertos,
                        "Erros": erros,
                        "% Acertos": porcentagem,
                        "ID": b.get('id')
                    })
                df_q = pd.DataFrame(lista_q).sort_values(by="Data_obj", ascending=False).drop(columns=["Data_obj", "ID"], errors='ignore')
                
                def colorir_porcentagem(val):
                    try:
                        num = float(str(val).replace('%', ''))
                        if num > 80:
                            return f'color: {tokens()["b_verde"]} !important; font-weight: bold !important;'
                        elif num >= 70:
                            return f'color: {tokens()["b_amarelo"]} !important; font-weight: bold !important;'
                        elif num >= 60:
                            return f'color: {tokens()["b_azul"]} !important; font-weight: bold !important;'
                        else:
                            return f'color: {tokens()["b_vermelho"]} !important; font-weight: bold !important;'
                    except:
                        return ''

                if hasattr(df_q.style, "map"):
                    rp_tabela_cor(df_q)
                else:
                    rp_tabela_cor(df_q)
                
                st.write("---")
                with st.expander("✏️ Editar ou Excluir Registro de Questões"):
                    opcoes_edicao = {}
                    for q_item in dados_questoes:
                        data_formatada = formatar_data_br(q_item.get('data'))
                        q_id = str(q_item.get('id', '0000'))
                        chave = f"{data_formatada} | {normalizar_area(q_item.get('area'), mapa_aulas)} - {limpar_texto(q_item.get('subtema'))} (ID: {q_id[:4]})"
                        opcoes_edicao[chave] = q_item
                        
                    if opcoes_edicao:
                        q_selec = st.selectbox("Selecione o registro que deseja alterar:", list(opcoes_edicao.keys()))
                        q_dados = opcoes_edicao[q_selec]
                        q_id_alvo = str(q_dados.get('id', '0000'))
                        
                        col_e1, col_e2 = st.columns(2)
                        novo_ac = col_e1.number_input("Editar Acertos", min_value=0, value=safe_int(q_dados.get('acertos')), key=f"ac_{q_id_alvo}")
                        novo_er = col_e2.number_input("Editar Erros", min_value=0, value=safe_int(q_dados.get('erros')), key=f"er_{q_id_alvo}")
                        
                        col_btn1, col_btn2 = st.columns(2)
                        if col_btn1.button("Salvar Alterações", use_container_width=True, key=f"sv_{q_id_alvo}"):
                            if q_dados.get('id'):
                                db_update("questoes_sessoes", "questoes", q_id_alvo, {"acertos": novo_ac, "erros": novo_er})
                                if novo_ac + novo_er > 0:
                                    agendar_revisao_por_acerto(q_dados.get('area'), q_dados.get('subtema'), novo_ac / (novo_ac + novo_er) * 100, q_dados.get('data') or hoje)
                                st.toast("Registro atualizado com sucesso!", icon="✅")
                                st.rerun()
                            else:
                                st.error("Erro: Registro sem ID.")
                            
                        if confirmar_acao(f"dl_{q_id_alvo}", "Excluir Registro", "Excluir esta sessão de questões? Não dá para desfazer.", alvo=col_btn2):
                            if q_dados.get('id'):
                                db_delete("questoes_sessoes", "questoes", q_id_alvo)
                                limpar_revisoes_orfas("revisoes", "revisoes", "questoes", q_dados.get('subtema'))
                                st.toast("Registro excluído!", icon="🗑️")
                                st.rerun()
                            else:
                                st.error("Erro: Registro sem ID.")
                
        if _sec_q == "Caderno de erros":
            baterias_erros = [b for b in dados_questoes if safe_int(b.get('erros')) > 0 and b.get('conceito_chave')]
            if baterias_erros:
                _mapa_erros = {f"{normalizar_area(b.get('area'), mapa_aulas)} - {limpar_texto(b.get('subtema'))}: {b.get('conceito_chave')}": b for b in reversed(baterias_erros)}
                erro_escolhido = st.selectbox("Escolha um conceito que você errou:", list(_mapa_erros.keys()))
                _b_err = _mapa_erros[erro_escolhido]
                conceito_alvo = str(_b_err.get('conceito_chave', ''))
                area_alvo = normalizar_area(_b_err.get('area'), mapa_aulas)
                tema_alvo = limpar_texto(_b_err.get('subtema'))

                if st.button("Gerar Questão Inédita via IA", use_container_width=True):
                    client_ia = get_ia_client()
                    if client_ia:
                        with st.spinner("Construindo caso clínico..."):
                            try:
                                prompt_clonagem = f"[SISTEMA NÍVEL 5] Você é banca de residência médica. O aluno errou o conceito: '{conceito_alvo}'. Crie uma questão INÉDITA de caso clínico para testar isso, com alternativas e gabarito comentado. Siga as diretrizes do MS."
                                resposta_clone = chamar_ia(client_ia, modelo=MODELO_TEXTO, messages=[{"role": "user", "content": prompt_clonagem}], temperature=0.4, max_tokens=2500)
                                with st.container(border=True): st.markdown(resposta_clone.choices[0].message.content)
                            except Exception as e: mostrar_erro("IA", e)
                
                st.write("---")
                st.write("**Transformar Conceito Errado em Flashcard**")
                frente_erro = st.text_input("Frente da Carta", value=f"O que devo lembrar sobre: {conceito_alvo}")
                verso_erro = st.text_area("Verso (Resposta correta)")
                if st.button("Salvar direto no Deck"):
                    db_add("flashcards", "flashcards", {"usuario_id": u_id, "area": area_alvo, "tema": tema_alvo, "frente": frente_erro, "verso": verso_erro, "path_imagem": None, "data_prox_revisao": str(get_agora().date()), "intervalo": 0, "facilidade": 2.5})
                    st.toast("Flashcard adicionado aos estudos!", icon="🧠")
            else: st.success("Nenhum erro registrado com Conceito Chave.")

        if _sec_q == "Alvos críticos":
            st.markdown("### Mapeamento de Pontos Cegos")
            st.caption("O sistema calcula a sua média nas últimas 3 baterias de questões de cada subtema. Abaixo de 60%, o tema entra na zona vermelha e a IA pode intervir.")
            
            historico_dict = {}
            for q in sorted(dados_questoes, key=lambda x: parse_data(x.get('data')), reverse=True):
                t_str = f"{normalizar_area(q.get('area'), mapa_aulas)} - {limpar_texto(q.get('subtema'))}"
                if t_str not in historico_dict: historico_dict[t_str] = []
                if len(historico_dict[t_str]) < 3:
                    historico_dict[t_str].append({"ac": safe_int(q.get('acertos')), "er": safe_int(q.get('erros'))})
            
            alvos_criticos = []
            for t_str, sessoes in historico_dict.items():
                t_ac = sum(s['ac'] for s in sessoes)
                t_er = sum(s['er'] for s in sessoes)
                t_total = t_ac + t_er
                if t_total > 0:
                    media = t_ac / t_total
                    if media < 0.6:
                        alvos_criticos.append({"Tema": t_str, "Média": media, "Total": t_total})
                        
            if not alvos_criticos:
                st.success("🎉 Você não tem nenhum Alvo Crítico no momento. Seu desempenho está excelente!")
            else:
                alvos_criticos.sort(key=lambda x: x['Média'])
                df_alvos = pd.DataFrame([{"Subtema Analisado": a["Tema"], "Desempenho Recente": f"{a['Média']*100:.1f}%", "Questões Base": a["Total"]} for a in alvos_criticos])
                rp_tabela(df_alvos)
                
                st.write("---")
                if st.button("Gerar Simulado de Recuperação com IA", use_container_width=True):
                    client_ia = get_ia_client()
                    if client_ia:
                        piores_3 = [a['Tema'] for a in alvos_criticos[:3]]
                        prompt_recup = f"[SISTEMA NÍVEL 5] Você é um tutor médico focado em recuperação. O aluno está com desempenho crítico (abaixo de 60%) nos seguintes temas: {', '.join(piores_3)}. Crie um mini-simulado com 1 questão de caso clínico rigoroso (estilo residência) para cada um desses temas, com alternativas e gabarito comentado focado em explicar o conceito-chave. Não escreva introduções."
                        with st.spinner("Convocando o Tutor IA para montar seu plano de recuperação. Aguarde..."):
                            try:
                                resposta_recup = chamar_ia(client_ia, modelo=MODELO_TEXTO, messages=[{"role": "user", "content": prompt_recup}], temperature=0.3, max_tokens=3000)
                                with st.container(border=True):
                                    st.markdown(resposta_recup.choices[0].message.content)
                            except Exception as e:
                                mostrar_erro("Simulado", e)

    elif menu == "✨ AI Tutor & Flashcards":
        _sec_tutor = rp_secoes(['Tutor', 'Cartões', 'Técnica Feynman'], "sec_tutor")
        if _sec_tutor == "Tutor":
            chat_box = st.container(height=500)
            if 'chat_ia' not in st.session_state: st.session_state.chat_ia = []
            with chat_box:
                for msg in st.session_state.chat_ia:
                    with st.chat_message(msg.get("role", "user")): st.write(msg.get("content", ""))
            
            u_in = st.chat_input("Dúvida médica, prescrições...", key="input_tutor")
            if u_in:
                client_ia = get_ia_client()
                if client_ia:
                    with st.spinner("Analisando..."):
                        msgs_api = [{"role": "system", "content": PROMPT_TUTOR}]
                        st.session_state.setdefault('chat_ia', []).append({"role": "user", "content": u_in})
                        for m in st.session_state.chat_ia[-20:]: msgs_api.append({"role": m["role"], "content": str(m["content"])})
                        try:
                            r = chamar_ia(client_ia, modelo=MODELO_TEXTO, messages=msgs_api, temperature=0.2, max_tokens=2500)
                            st.session_state.setdefault('chat_ia', []).append({"role": "assistant", "content": r.choices[0].message.content})
                        except Exception as e: mostrar_erro("IA", e)
                        st.rerun()

        if _sec_tutor == "Cartões":
            _sec_fc = rp_secoes(['Estudar', 'Adicionar', 'Importar CSV'], "sec_fc")
            if _sec_fc == "Estudar":
                cards_hoje = [d for d in dados_flashcards if parse_data(d.get('data_prox_revisao')) <= hoje]
                if cards_hoje:
                    c_data = cards_hoje[0]
                    c_data_id = str(c_data.get("id", "000"))
                    st.progress(0.0 if not dados_flashcards else 1 - len(cards_hoje) / max(1, len(dados_flashcards)), text=f"{len(cards_hoje)} cartão(ões) para revisar hoje")
                    with st.container(border=True):
                        st.markdown(f"<span style='color:{CORES_AREAS.get(normalizar_area(c_data.get('area', 'Geral'), mapa_aulas), '#64748b')};'>⬤</span> **{normalizar_area(c_data.get('area', 'Geral'), mapa_aulas)}** | Tema: {html.escape(limpar_texto(c_data.get('tema', 'Sem Tema')))}", unsafe_allow_html=True)
                        st.markdown(f"### {c_data.get('frente', '')}")
                        if 'ans' not in st.session_state: st.session_state.ans = False
                        if st.button("Revelar Resposta"): st.session_state.ans = True
                        if st.session_state.ans:
                            st.info(f"**💡 Resposta:** {c_data.get('verso', '')}")
                            b1, b2, b3 = st.columns(3)
                            def avaliar(peso): 
                                facil, interv = safe_float(c_data.get('facilidade'), 2.5) or 2.5, safe_int(c_data.get('intervalo'))
                                if peso == 'err': ni, nf = 1, max(1.3, facil - 0.2)
                                elif peso == 'bom': ni, nf = max(1, int((interv or 1) * facil)), facil
                                else: ni, nf = max(1, int((interv or 1) * facil * 1.3)), facil + 0.15
                                db_update("flashcards", "flashcards", c_data_id, {"intervalo": ni, "facilidade": nf, "data_prox_revisao": str(get_agora().date() + timedelta(days=ni))})
                                st.session_state.ans = False; st.rerun()
                            if b1.button("Errei (1d)", use_container_width=True): avaliar('err')
                            if b2.button("Bom", use_container_width=True): avaliar('bom')
                            if b3.button("Fácil", use_container_width=True): avaliar('facil')
                else: st.success("🎉 Você zerou o deck de hoje. Parabéns!")
            
            if _sec_fc == "Adicionar":
                col_a, col_t = st.columns(2)
                a = col_a.selectbox("Área", AREAS_MED, key="fc_area")
                sub_f = ""
                if a == "Clínica Médica":
                    sub_f = col_t.selectbox("Subespecialidade", SUB_CM, key="fc_sub_cm")
                elif a == "Cirurgia Geral":
                    sub_f = col_t.selectbox("Subespecialidade", SUB_CG, key="fc_sub_cg")
                    
                with st.form("add_fc", clear_on_submit=True):
                    t = st.text_input("Tema")
                    f = st.text_input("Frente da Carta")
                    v = st.text_area("Verso da Carta")
                    if st.form_submit_button("Salvar no Banco", use_container_width=True):
                        if not (f.strip() and v.strip()):
                            st.error("Preencha a frente e o verso do cartão.")
                        else:
                            t_final = f"{sub_f} - {t}" if sub_f and sub_f != "Geral" else t
                            db_add("flashcards", "flashcards", {"usuario_id": u_id, "area": a, "tema": t_final or "Sem Tema", "frente": f, "verso": v, "path_imagem": None, "data_prox_revisao": str(get_agora().date()), "intervalo": 0, "facilidade": 2.5})
                            st.toast("Flashcard salvo!", icon="📚")
                            st.rerun()
            
            if _sec_fc == "Importar CSV":
                st.markdown("### Importação em Massa")
                arq_csv = st.file_uploader("Upload do CSV (Anki)", type=["csv"])
                if arq_csv and st.button("Importar Flashcards", use_container_width=True, type="primary"):
                    try:
                        df_anki = pd.read_csv(arq_csv, sep=None, engine='python') 
                        if all(col in df_anki.columns for col in ['Area', 'Tema', 'Frente', 'Verso']):
                            with st.spinner("Injetando flashcards..."):
                                batch = db.batch()
                                for i_csv, (_, row) in enumerate(df_anki.iterrows()):
                                    if i_csv and i_csv % 400 == 0:
                                        batch.commit(); batch = db.batch()
                                    doc_ref = db.collection("flashcards").document()
                                    n_fc = {"usuario_id": u_id, "area": str(row['Area']).strip(), "tema": str(row['Tema']).strip(), "frente": str(row['Frente']).strip(), "verso": str(row['Verso']).strip(), "path_imagem": None, "data_prox_revisao": str(get_agora().date()), "intervalo": 0, "facilidade": 2.5}
                                    batch.set(doc_ref, n_fc)
                                    n_fc["id"] = doc_ref.id
                                    st.session_state.dados["flashcards"].append(n_fc)
                                batch.commit()
                            st.toast("✅ Flashcards importados com sucesso!")
                            st.rerun()
                        else:
                            st.error("O CSV precisa ter as colunas: Area, Tema, Frente, Verso.")
                    except Exception as e: mostrar_erro("Leitura do arquivo", e)

        if _sec_tutor == "Técnica Feynman":
            client_ia = get_ia_client()
            if client_ia:
                tema_f = st.text_input("Tema para explicar (Voz):")
                aud_f = st.audio_input("Gravar")
                if tema_f and aud_f:
                    _h_fey = hashlib.md5(aud_f.getvalue() + tema_f.encode()).hexdigest()
                    if st.session_state.get("feynman_hash") != _h_fey:
                        with st.spinner("Transcrevendo e avaliando sua explicação..."):
                            try:
                                transcription = client_ia.audio.transcriptions.create(file=("audio.wav", aud_f.getvalue()), model="whisper-large-v3")
                                r = chamar_ia(client_ia, modelo=MODELO_TEXTO, messages=[{"role": "system", "content": "Avalie rigidamente o aluno."}, {"role": "user", "content": f"Avalie: '{tema_f}'. Transcrição: '{transcription.text}'."}], temperature=0.2, max_tokens=2500)
                                st.session_state.feynman_resp = r.choices[0].message.content
                                st.session_state.feynman_hash = _h_fey
                            except Exception as e: mostrar_erro("Erro", e)
                    if st.session_state.get("feynman_hash") == _h_fey and st.session_state.get("feynman_resp"):
                        st.success(st.session_state.feynman_resp)

    elif menu == "📚 Registro de Aulas":
        col_form, col_lista = st.columns([1, 2.5])
        with col_form:
            st.subheader("Adicionar Aula")
            st.caption("Aulas não geram mais revisões automáticas (Apenas questões). O registro aqui serve apenas para seu histórico.")
            c_area, c_sub = st.columns(2)
            a = c_area.selectbox("Especialidade", AREAS_MED, key="aula_area")
            sub_al = ""
            if a == "Clínica Médica":
                sub_al = c_sub.selectbox("Subespecialidade", SUB_CM, key="aula_sub_cm")
            elif a == "Cirurgia Geral":
                sub_al = c_sub.selectbox("Subespecialidade", SUB_CG, key="aula_sub_cg")
                
            with st.form("n_aula", clear_on_submit=True):
                t = st.text_input("Assunto da Aula (Tema)")
                d = st.date_input("Data Assistida", hoje, format="DD/MM/YYYY")
                if st.form_submit_button("Registrar Aula no Histórico", use_container_width=True):
                    doc_a = db.collection("aulas").document()
                    t_final = f"{sub_al} - {t}" if sub_al and sub_al != "Geral" else t
                    n_aula = {"usuario_id": u_id, "area": a, "tema": t_final or "Aula", "data_aula": str(d)}
                    doc_a.set(n_aula)
                    n_aula["id"] = doc_a.id
                    st.session_state.dados["aulas"].append(n_aula)
                    removidas_crono = remover_aula_do_cronograma(a, n_aula["tema"])
                    if removidas_crono:
                        st.toast(f"Aula registrada! {removidas_crono} item(ns) removido(s) do cronograma.", icon="📚")
                    else:
                        st.toast("Aula registrada com sucesso!", icon="📚")
                    st.rerun()
                    
            with st.expander("🗑️ Excluir Aula do Banco"):
                opcoes_del_dict = {f"{formatar_data_br(a.get('data_aula'))} - {limpar_texto(a.get('tema'))}": a.get('id') for a in dados_aulas}
                if opcoes_del_dict:
                    op_del_chave = st.selectbox("Selecione para apagar:", list(opcoes_del_dict.keys()))
                    if st.button("Deletar Aula", use_container_width=True) and op_del_chave:
                        id_del = str(opcoes_del_dict[op_del_chave])
                        db.collection("aulas").document(id_del).delete()
                        st.session_state.dados["aulas"] = [au for au in st.session_state.dados["aulas"] if str(au.get("id")) != id_del]
                        st.toast("Aula apagada.", icon="🗑️")
                        st.rerun()

        with col_lista:
            if 'cal_mes_aulas' not in st.session_state: st.session_state.cal_mes_aulas = hoje.month
            if 'cal_ano_aulas' not in st.session_state: st.session_state.cal_ano_aulas = hoje.year
            nav_mes("cal_mes_aulas", "cal_ano_aulas", "prev_aula", "next_aula")
            
            st.markdown(gerar_calendario_html(list(dados_aulas), st.session_state.cal_ano_aulas, st.session_state.cal_mes_aulas), unsafe_allow_html=True)
            
            col_f1, col_f2 = st.columns([3, 2])
            with col_f1: st.subheader("Linha do Tempo")
            with col_f2: filtrar_data_aula = st.checkbox("Filtrar por Data")
            
            aulas_exibir = list(dados_aulas)
            if filtrar_data_aula:
                data_alvo = st.date_input("Escolha a data exata", hoje, format="DD/MM/YYYY")
                aulas_exibir = [a for a in dados_aulas if parse_data(a.get('data_aula')) == data_alvo]

            aulas_exibir.sort(key=lambda x: parse_data(x.get('data_aula')), reverse=True)
            for al in aulas_exibir:
                with st.container(border=True):
                    st.markdown(f"#### <span style='color:{cor_area(al.get('area'), mapa_aulas)};'>⬤</span> {html.escape(limpar_texto(al.get('tema', 'Aula sem título')))}", unsafe_allow_html=True)
                    st.caption(f"{normalizar_area(al.get('area', ''), mapa_aulas)} | Data: {formatar_data_br(al.get('data_aula'))}")

    elif menu == "⏱️ Modo Foco":
        sessoes_hoje = [s for s in dados_focus if parse_data(s.get('data_sessao')) == hoje]
        c1, c2, c3 = st.columns(3)
        c1.metric("Ciclos Hoje", len(sessoes_hoje)); c2.metric("Minutos Focados", sum(safe_int(s.get('minutos_foco')) for s in sessoes_hoje)); c3.metric("Questões no Foco", sum(safe_int(s.get('questoes_feitas')) for s in sessoes_hoje))
        st.divider()
        tf = st.selectbox("Duração do Foco (Minutos)", [25, 30, 45, 50, 60, 90], index=3)
        if 'foco_iniciado' not in st.session_state: st.session_state.foco_iniciado = False
        
        if not st.session_state.foco_iniciado:
            if st.button("Ativar Módulo de Isolamento", use_container_width=True):
                st.session_state.foco_iniciado, st.session_state.foco_min, st.session_state.foco_fim = True, tf, get_agora() + timedelta(minutes=tf); st.rerun()
        else:
            t_seg = int((st.session_state.foco_fim - get_agora()).total_seconds())
            if t_seg > 0:
                if hasattr(st, "fragment"):
                    @st.fragment(run_every=15)
                    def _vigia_foco():
                        if int((st.session_state.foco_fim - get_agora()).total_seconds()) <= 0: st.rerun()
                    _vigia_foco()
                components.html(f"""<div style="text-align:center;"><h1 id="tmr" style="font:600 88px/1 'IBM Plex Sans Condensed',sans-serif;color:{tokens()["text"]};font-variant-numeric:tabular-nums;letter-spacing:-.02em;margin:10px 0">--:--</h1></div><script>var d={t_seg}*1000,el=document.getElementById("tmr");function upd(){{if(d<=0){{el.innerHTML="00:00";return;}}var m=Math.floor(d/60000),s=Math.floor((d%60000)/1000);el.innerHTML=(m<10?"0"+m:m)+":"+(s<10?"0"+s:s);d-=1000;}}upd();setInterval(upd,1000);</script>""", height=120)
                if st.button("Cancelar"): st.session_state.foco_iniciado = False; st.rerun()
            else:
                st.success("✅ Concluído!")
                if st.button("Gravar Sessão"): 
                    db_add("focus_sessoes", "focus", {"usuario_id": u_id, "data_sessao": str(hoje), "minutos_foco": st.session_state.foco_min})
                    st.session_state.foco_iniciado = False; st.rerun()

    elif menu == "📁 Materiais e Simulados":
        arq = st.file_uploader("Enviar PDF de estudo", type=['pdf'])
        if arq and st.button("Salvar na nuvem", use_container_width=True, type="primary"):
            dados_pdf = arq.getvalue()
            if len(dados_pdf) > 25 * 1024 * 1024:
                st.error("PDF maior que 25 MB. Divida o arquivo antes de enviar.")
            else:
                with st.spinner("Enviando para a nuvem..."):
                    try:
                        nome_seguro = re.sub(r"[^A-Za-z0-9._-]+", "_", arq.name)[-80:]
                        caminho = os.path.join("materiais_estudo", f"{u_id}_{uuid.uuid4().hex[:8]}_{nome_seguro}")
                        with open(caminho, "wb") as f: f.write(dados_pdf)
                        ref_mat = db_add("materiais", "materiais", {"usuario_id": u_id, "titulo": arq.name, "path": caminho, "data_upload": str(hoje), "tamanho": len(dados_pdf)})
                        partes = salvar_material_nuvem(ref_mat.id, dados_pdf)
                        db_update("materiais", "materiais", ref_mat.id, {"partes": partes})
                        st.toast("PDF salvo na nuvem!", icon="📄")
                        st.rerun()
                    except Exception as e:
                        mostrar_erro("Não foi possível salvar o PDF", e)

        if dados_materiais:
            st.markdown("#### Meus arquivos")
            busca_mat = st.text_input("Buscar arquivo", placeholder="Nome do PDF...", key="busca_mat", label_visibility="collapsed")
            for mat in sorted(dados_materiais, key=lambda m: parse_data(m.get('data_upload')), reverse=True):
                if busca_mat and busca_mat.casefold() not in str(mat.get('titulo', '')).casefold():
                    continue
                mat_id = str(mat.get('id', '0000'))
                local_ok = os.path.exists(str(mat.get('path', '') or ''))
                nuvem_ok = safe_int(mat.get('partes')) > 0
                with st.container(border=True):
                    col_t, col_v, col_del = st.columns([5, 1.3, 1])
                    tam = safe_int(mat.get('tamanho'))
                    col_t.markdown(f"**📄 {html.escape(str(mat.get('titulo', 'PDF')))}**")
                    col_t.caption(f"Enviado em {formatar_data_br(mat.get('data_upload'))}" + (f" · {tam/1024/1024:.1f} MB" if tam else "") + (" · ☁️ na nuvem" if nuvem_ok else (" · ⚠️ só no servidor (envie de novo para proteger)" if local_ok else "")))
                    chave_dl = f"mat_bytes_{mat_id}"
                    if st.session_state.get(chave_dl) is not None:
                        col_v.download_button("Baixar", data=st.session_state[chave_dl], file_name=str(mat.get('titulo', 'material.pdf')), key=f"dl_{mat_id}", use_container_width=True)
                    elif local_ok or nuvem_ok:
                        if col_v.button("Preparar", key=f"prep_{mat_id}", use_container_width=True):
                            with st.spinner("Buscando arquivo..."):
                                st.session_state[chave_dl] = carregar_material_bytes(mat)
                            if st.session_state[chave_dl] is None:
                                st.session_state.pop(chave_dl, None); st.error("Arquivo indisponível.")
                            else:
                                st.rerun()
                    else:
                        col_v.caption("Arquivo perdido")
                    if confirmar_acao(f"del_{mat_id}", "Excluir", "Apagar este PDF da nuvem?", alvo=col_del, ajuda="Excluir material"):
                        excluir_material_nuvem(mat)
                        db_delete("materiais", "materiais", mat_id)
                        if local_ok:
                            try: os.remove(mat['path'])
                            except OSError: pass
                        st.session_state.pop(chave_dl, None)
                        st.rerun()
        else:
            st.info("Nenhum PDF salvo ainda.")

    elif menu == "🩻 Simulados":
        # =============================================================
        # SIMULADOS 2.0 — gerar, importar e resolver dentro do app
        # (alternativas ABCDE clicáveis, imagens com zoom, correção comentada)
        # =============================================================
        ss = st.session_state
        run_sim = ss.get("sim_run")
        if run_sim and not ss.get("sim_pausado"):
            with _rp_box("rprow_simtopo"):
                t1, t2 = st.columns([3, 1])
                t1.caption("Seu progresso fica salvo enquanto você estiver logado. Pode pausar e voltar depois.")
                if not run_sim.get("finalizado") and _rp_btn(t2, "Pausar", ":material/arrow_back:", key="sim_pausar", use_container_width=True):
                    ss["sim_pausado"] = True
                    st.rerun()
            if hasattr(st, "fragment"):
                st.fragment(sim_tela_execucao)()
            else:
                sim_tela_execucao()
        else:
            if run_sim and not run_sim.get("finalizado"):
                with st.container(border=True):
                    st.markdown(f"<div class='rp7-cardhead'><b>Simulado em andamento</b><span>{html.escape(run_sim['titulo'])} · "
                                f"{len(run_sim['respostas'])} de {len(run_sim['questoes'])} respondidas</span></div>", unsafe_allow_html=True)
                    with _rp_box("rprow_simcont"):
                        k1, k2 = st.columns(2)
                        if k1.button("Continuar", key="sim_continuar", type="primary", use_container_width=True):
                            ss["sim_pausado"] = False
                            st.rerun()
                        if k2.button("Descartar", key="sim_descartar", use_container_width=True):
                            ss.pop("sim_run", None)
                            ss["sim_pausado"] = False
                            st.rerun()

            provas_sim = sorted(list(dados_simulados_provas or []), key=lambda p: str(p.get("criado_em", "")), reverse=True)
            _sec_sim = rp_secoes(["Meus simulados", "Gerar com IA", "Com minhas imagens", "Importar prova", "Desempenho"], "sec_sim2")

            def _opcoes_resolucao(prefixo):
                """Modo, cronômetro e minutos por questão (mesmas opções em todas as telas)."""
                with _rp_box(f"rprow_simopt_{prefixo}"):
                    o1, o2, o3 = st.columns([1.4, 1, 1])
                    modo_ = o1.radio("Como resolver", ["Prova", "Estudo"], horizontal=True, key=f"{prefixo}_modo",
                                     help="Prova: gabarito só no final. Estudo: gabarito e comentário logo após cada resposta.")
                    crono_ = o2.toggle("Cronometrar", value=False, key=f"{prefixo}_crono")
                    minq_ = o3.number_input("Min. por questão", min_value=1, max_value=10, value=3, key=f"{prefixo}_minq", disabled=not crono_)
                return modo_, crono_, minq_

            def _comecar(prova_, modo_, crono_, minq_):
                if sim_iniciar(prova_, modo_, dur_min=(len(sim_questoes(prova_)) * int(minq_)) if crono_ else 0):
                    st.rerun()

            # ---------------------------- MEUS SIMULADOS ----------------------------
            if _sec_sim == "Meus simulados":
                if not provas_sim:
                    st.markdown("<div class='rp7-box'><b>Nenhum simulado ainda.</b><br><span style='color:var(--rp-muted)'>Gere um com IA, crie a partir das suas imagens "
                                "(raio X, TC, ECG) ou importe uma prova em PDF ou print.</span></div>", unsafe_allow_html=True)
                    if st.button("Gerar meu primeiro simulado", type="primary", key="sim_vazio_ir", use_container_width=True):
                        ss["sec_sim2"] = "Gerar com IA"
                        st.rerun()
                else:
                    with st.container(border=True):
                        modo_l, crono_l, minq_l = _opcoes_resolucao("simlist")
                    busca_s = st.text_input("Buscar simulado", key="sim_busca", placeholder="Nome do simulado…", label_visibility="collapsed")
                    for p_s in provas_sim:
                        if busca_s and busca_s.casefold() not in str(p_s.get("titulo", "")).casefold():
                            continue
                        pid = str(p_s.get("id", ""))
                        n_s = safe_int(p_s.get("n")) or len(sim_questoes(p_s))
                        nota_s = p_s.get("ultima_nota")
                        nota_html = (f"<span class='rp9-pill' style='--c:{_cor_valida(cor_percentual_acerto(nota_s))}'>{safe_float(nota_s):.0f}%</span>"
                                     if nota_s is not None else "<span class='rp9-pill'>novo</span>")
                        origem_s = {"ia": "Gerado com IA", "pdf": "Do seu PDF", "imagens": "Das suas imagens", "prova": "Prova importada",
                                    "manual": "Montado por você", "misto": "Misto"}.get(str(p_s.get("origem")), "Simulado")
                        with st.container(border=True):
                            st.markdown(f"<div class='sim-card'><div><b>{html.escape(str(p_s.get('titulo', 'Simulado')))}</b>"
                                        f"<small>{n_s} questões · {safe_int(p_s.get('com_imagem'))} com imagem · {origem_s} · "
                                        f"{formatar_data_br(str(p_s.get('criado_em', ''))[:10])}"
                                        f"{' · feito ' + str(safe_int(p_s.get('tentativas'))) + 'x' if safe_int(p_s.get('tentativas')) else ''}</small></div>{nota_html}</div>",
                                        unsafe_allow_html=True)
                            if p_s.get("origem") == "prova":
                                if "gab_oficial" in p_s:
                                    rs_p = {"of": safe_int(p_s.get("gab_oficial")), "an": safe_int(p_s.get("gab_anuladas")), "ia": safe_int(p_s.get("gab_ia")), "pe": safe_int(p_s.get("gab_pendentes"))}
                                else:
                                    r_ = sim_resumo_gabarito(p_s)
                                    rs_p = {"of": r_["oficial"] + r_["manual"], "an": r_["anuladas"], "ia": r_["ia"], "pe": r_["pendentes"]}
                                pend_txt = f" · {rs_p['pe']} sem gabarito" if rs_p["pe"] else ""
                                st.caption(f"Gabarito: {rs_p['of']} oficial/informado · {rs_p['an']} anulada(s) · {rs_p['ia']} pela IA{pend_txt}")
                                if st.toggle("Ver e corrigir gabarito", key=f"simgab_{pid}"):
                                    sim_painel_gabarito(p_s, f"simgab_{pid}")
                            with _rp_box(f"rprow_simbtn_{pid}"):
                                b1, b2, b3 = st.columns([1.3, 1.5, 1])
                                if b1.button("Fazer", key=f"sim_go_{pid}", type="primary", use_container_width=True):
                                    _comecar(p_s, modo_l, crono_l, minq_l)
                                errs = [i for i in (p_s.get("ultimas_erradas") or []) if 0 <= safe_int(i) < n_s]
                                if b2.button(f"Refazer erradas ({len(errs)})", key=f"sim_err_{pid}", use_container_width=True, disabled=not errs):
                                    if sim_iniciar(p_s, "Estudo", apenas_idx=errs):
                                        st.rerun()
                                if confirmar_acao(f"sim_del_{pid}", "Excluir", "Excluir este simulado e as imagens dele?", alvo=b3):
                                    sim_excluir_prova(p_s)
                                    st.toast("Simulado excluído.", icon="🗑️")
                                    st.rerun()

            # ---------------------------- GERAR COM IA ----------------------------
            if _sec_sim == "Gerar com IA":
                with st.container(border=True):
                    fonte_g = st.radio("Base das questões", ["Temas que eu escolher", "Um PDF da minha Biblioteca"], horizontal=True, key="simg_fonte")
                    g1, g2 = st.columns(2)
                    areas_opc = [a for a in AREAS_MED if a != "Geral"]
                    areas_g = g1.multiselect("Áreas", areas_opc, default=areas_opc, key="simg_areas")
                    temas_g = g2.text_input("Temas (opcional)", key="simg_temas", placeholder="Ex.: sepse, DPP, bronquiolite")
                    mat_g = None
                    if fonte_g == "Um PDF da minha Biblioteca":
                        if not dados_materiais:
                            st.warning("Você ainda não tem PDFs na Biblioteca.")
                        else:
                            nomes_mat = {f"{m.get('titulo', 'PDF')} ({formatar_data_br(m.get('data_upload'))})": m for m in dados_materiais}
                            mat_g = nomes_mat[st.selectbox("PDF", list(nomes_mat.keys()), key="simg_pdf")]
                    g3, g4, g5 = st.columns([1, 1, 1.6])
                    n_g = int(g3.number_input("Questões", min_value=5, max_value=60, value=10, step=5, key="simg_n"))
                    dif_g = g4.selectbox("Dificuldade", ["Média", "Difícil", "Fácil"], key="simg_dif")
                    titulo_g = g5.text_input("Nome do simulado", key="simg_titulo", placeholder=f"Simulado {hoje.strftime('%d/%m')}")
                    img_g = st.toggle("Incluir questões com imagem (raio X, tomografia, ECG)", value=True, key="simg_img")
                    pimg_g = st.slider("Questões com imagem", 10, 50, 30, step=10, key="simg_pimg", format="%d%%") if img_g else 0
                    st.caption(f"O banco tem {len(BANCO_IMAGENS_SIM)} imagens reais de licença livre. Para usar as suas, vá em **Com minhas imagens**.")
                st.markdown("<div class='rp-dash-section'>Ao terminar de gerar</div>", unsafe_allow_html=True)
                modo_g, crono_g, minq_g = _opcoes_resolucao("simgen")
                if st.button("Gerar simulado e começar", type="primary", use_container_width=True, key="simg_go"):
                    client_g = get_ia_client()
                    if not client_g:
                        st.error("IA não conectada. Configure a GROQ_KEY nos Secrets.")
                    elif not areas_g:
                        st.error("Escolha pelo menos uma área.")
                    elif fonte_g == "Um PDF da minha Biblioteca" and not mat_g:
                        st.error("Escolha um PDF.")
                    else:
                        texto_ctx = ""
                        if mat_g:
                            with st.spinner("Lendo o PDF…"):
                                pdf_b = carregar_material_bytes(mat_g)
                                if pdf_b and fitz is not None:
                                    try:
                                        doc_p = fitz.open(stream=pdf_b, filetype="pdf")
                                        texto_ctx = "\n".join((pg.get_text("text") or "") for pg in doc_p)
                                        doc_p.close()
                                    except Exception:
                                        texto_ctx = ""
                                if pdf_b and not texto_ctx.strip() and PyPDF2 is not None:
                                    try:
                                        texto_ctx = "\n".join((pg.extract_text() or "") for pg in PyPDF2.PdfReader(io.BytesIO(pdf_b)).pages)
                                    except Exception:
                                        texto_ctx = ""
                                texto_ctx = re.sub(r"\s+", " ", texto_ctx).strip()
                        if mat_g and not texto_ctx:
                            st.error("Não consegui ler texto deste PDF (pode ser escaneado). Use **Importar prova** para PDFs em imagem.")
                        else:
                            n_img = round(n_g * pimg_g / 100) if img_g else 0
                            banco_ok = [k for k, v in BANCO_IMAGENS_SIM.items() if set(v["areas"]) & set(areas_g)] or list(BANCO_IMAGENS_SIM)
                            random.shuffle(banco_ok)
                            escolhidas = banco_ok[:min(n_img, len(banco_ok))]
                            n_txt = n_g - len(escolhidas)
                            lote = _sim_lote_maximo()
                            passos = max(1, math.ceil(n_txt / lote) + len(escolhidas))
                            prog = st.progress(0.0, text="Escrevendo as questões…")
                            questoes_g, feitos, falhas, parar, i_area, janela = [], 0, 0, False, 0, 0
                            while n_txt > 0 and falhas < 3 and not parar:
                                k = min(lote, n_txt)
                                areas_lote = [areas_g[(i_area + j) % len(areas_g)] for j in range(k)]
                                ctx = texto_ctx[(janela * 6000) % max(1, len(texto_ctx)):][:7000] if texto_ctx else None
                                try:
                                    novas = sim_gerar_lote_texto(client_g, areas_lote, temas_g.strip(), dif_g, ctx)[:k]
                                except Exception as e_g:
                                    novas = []
                                    if "429" in str(e_g) or "rate" in str(e_g).lower():
                                        parar = True
                                    mostrar_erro("IA", e_g)
                                falhas = falhas + 1 if not novas else 0
                                questoes_g += novas
                                n_txt -= len(novas)
                                i_area += k
                                janela += 1
                                feitos += 1
                                prog.progress(min(1.0, feitos / passos), text=f"{len(questoes_g)} de {n_g} questões prontas…")
                            for chave_b in escolhidas:
                                if parar:
                                    break
                                try:
                                    q_b = sim_gerar_questao_banco(client_g, chave_b, dif_g)
                                    if q_b:
                                        questoes_g.append(q_b)
                                except Exception as e_b:
                                    if "429" in str(e_b):
                                        parar = True
                                    mostrar_erro("IA", e_b)
                                feitos += 1
                                prog.progress(min(1.0, feitos / passos), text=f"{len(questoes_g)} de {n_g} questões prontas…")
                            prog.empty()
                            if not questoes_g:
                                st.warning("A IA não devolveu questões válidas. Tente de novo em instantes ou reduza a quantidade.")
                            else:
                                random.shuffle(questoes_g)
                                if len(questoes_g) < n_g:
                                    st.info(f"Saíram {len(questoes_g)} de {n_g} questões (limite da IA). O simulado foi salvo assim mesmo.")
                                prova_g = sim_salvar_prova(titulo_g.strip() or f"Simulado {hoje.strftime('%d/%m')} · {', '.join(a.split()[0] for a in areas_g[:3])}",
                                                           "pdf" if mat_g else "ia", questoes_g)
                                _comecar(prova_g, modo_g, crono_g, minq_g)

            # ---------------------------- COM MINHAS IMAGENS ----------------------------
            if _sec_sim == "Com minhas imagens":
                st.caption("Envie radiografias, tomografias, ECGs, fotos clínicas ou prints. A IA escreve questões ABCDE que pedem a interpretação da imagem, "
                           "e a imagem aparece dentro da questão, com zoom. A leitura de imagem pela IA pode errar: confira o comentário de cada questão.")
                fila_i = ss.setdefault("simi_fila", [])
                with st.container(border=True):
                    ups_i = st.file_uploader("Imagens", type=["png", "jpg", "jpeg", "webp"], accept_multiple_files=True, key="simi_up")
                    if paste_image_button is not None:
                        pr_i = paste_image_button(label="Colar imagem (Ctrl+V)", background_color=tokens()["ink"], hover_background_color=tokens()["muted"], key="paste_simi")
                        if paste_e_novo(pr_i, "paste_simi"):
                            buf_i = io.BytesIO(); pr_i.image_data.save(buf_i, format="PNG")
                            h_i = hashlib.md5(buf_i.getvalue()).hexdigest()
                            if not any(x.get("hash") == h_i for x in fila_i):
                                fila_i.append({"hash": h_i, "bytes": buf_i.getvalue()})
                    if fila_i:
                        st.caption(f"{len(fila_i)} imagem(ns) colada(s).")
                        if st.button("Limpar imagens coladas", key="simi_limpar"):
                            ss["simi_fila"] = []
                            st.rerun()
                    i1, i2, i3 = st.columns(3)
                    area_i = i1.selectbox("Área", AREAS_MED, key="simi_area")
                    nq_i = int(i2.number_input("Questões por imagem", 1, 3, 1, key="simi_nq"))
                    dif_i = i3.selectbox("Dificuldade", ["Média", "Difícil", "Fácil"], key="simi_dif")
                    ctx_i = st.text_input("Contexto clínico (opcional)", key="simi_ctx", placeholder="Ex.: homem, 62 anos, dor torácica há 2 horas")
                    titulo_i = st.text_input("Nome do simulado", key="simi_titulo", placeholder="Ex.: Raio X de tórax · treino")
                modo_i, crono_i, minq_i = _opcoes_resolucao("simimg")
                total_imgs = len(ups_i or []) + len(fila_i)
                if st.button(f"Criar questões das {total_imgs} imagem(ns)" if total_imgs else "Envie ou cole ao menos uma imagem",
                             type="primary", use_container_width=True, key="simi_go", disabled=not total_imgs):
                    client_i = get_ia_client()
                    if not client_i:
                        st.error("IA não conectada. Configure a GROQ_KEY nos Secrets.")
                    else:
                        brutos = [u.getvalue() for u in (ups_i or [])] + [x["bytes"] for x in fila_i]
                        imagens_hq, questoes_i = [], []
                        prog_i = st.progress(0.0, text="Analisando as imagens…")
                        for idx_i, raw_i in enumerate(brutos):
                            hq = armazenar_imagem_nota_alta_qualidade(raw_i)
                            api = otimizar_imagem_para_api(raw_i, max_size=1100)
                            if not hq or not api:
                                st.warning(f"Imagem {idx_i + 1}: formato não reconhecido.")
                                continue
                            try:
                                novas_i = sim_gerar_de_imagem(client_i, api, nq_i, area_i, dif_i, ctx_i.strip())
                            except Exception as e_i:
                                mostrar_erro(f"Imagem {idx_i + 1}", e_i)
                                novas_i = []
                            if novas_i:
                                imagens_hq.append(hq)
                                for q_i in novas_i:
                                    q_i["_img_tmp"] = len(imagens_hq) - 1
                                    questoes_i.append(q_i)
                            else:
                                st.warning(f"Imagem {idx_i + 1}: a IA não conseguiu criar questões (imagem pouco legível ou não médica).")
                            prog_i.progress((idx_i + 1) / len(brutos), text=f"{len(questoes_i)} questão(ões) criadas…")
                        prog_i.empty()
                        if questoes_i:
                            prova_i = sim_salvar_prova(titulo_i.strip() or f"Minhas imagens · {hoje.strftime('%d/%m')}", "imagens", questoes_i, imagens_hq)
                            ss["simi_fila"] = []
                            _comecar(prova_i, modo_i, crono_i, minq_i)

                with st.expander("Montar uma questão eu mesmo, com imagem"):
                    st.caption("Útil para casos da sua residência: você escreve o enunciado e o gabarito, e anexa o exame.")
                    lista_m = ss.setdefault("simm_lista", [])
                    with st.form("simm_form", clear_on_submit=True):
                        img_m = st.file_uploader("Imagem (opcional)", type=["png", "jpg", "jpeg", "webp"], key="simm_img")
                        enun_m = st.text_area("Enunciado", height=120)
                        alts_m = {L: st.text_input(f"Alternativa {L}") for L in _LETRAS_SIM}
                        mm1, mm2, mm3 = st.columns(3)
                        corr_m = mm1.selectbox("Correta", _LETRAS_SIM)
                        area_m = mm2.selectbox("Área", AREAS_MED)
                        tema_m = mm3.text_input("Tema")
                        com_m = st.text_area("Comentário (opcional)", height=80)
                        if st.form_submit_button("Adicionar à lista", use_container_width=True):
                            preenchidas = {L: t.strip() for L, t in alts_m.items() if t.strip()}
                            if not enun_m.strip() or len(preenchidas) < 4 or corr_m not in preenchidas:
                                st.error("Escreva o enunciado, pelo menos 4 alternativas e marque uma correta que esteja preenchida.")
                            else:
                                lista_m.append({"q": {"enunciado": enun_m.strip(), "alternativas": preenchidas, "correta": corr_m, "comentario": com_m.strip(),
                                                      "area": area_m, "tema": tema_m.strip()},
                                                "img": armazenar_imagem_nota_alta_qualidade(img_m.getvalue()) if img_m else ""})
                                st.toast("Questão adicionada.", icon="➕")
                    if lista_m:
                        st.caption(f"{len(lista_m)} questão(ões) na lista.")
                        for j_m, item_m in enumerate(lista_m):
                            st.markdown(f"**{j_m + 1}.** {_md_esc(item_m['q']['enunciado'][:110])}{'…' if len(item_m['q']['enunciado']) > 110 else ''}"
                                        f"{'  ·  com imagem' if item_m['img'] else ''}")
                        titulo_m = st.text_input("Nome do simulado", key="simm_titulo", placeholder="Ex.: Casos do plantão")
                        mb1, mb2 = st.columns(2)
                        if mb1.button("Salvar simulado", type="primary", key="simm_salvar", use_container_width=True):
                            imgs_m, qs_m = [], []
                            for item_m in lista_m:
                                q_m = sim_normalizar_questao(item_m["q"])
                                if not q_m:
                                    continue
                                if item_m["img"]:
                                    imgs_m.append(item_m["img"])
                                    q_m["_img_tmp"] = len(imgs_m) - 1
                                qs_m.append(q_m)
                            if qs_m:
                                sim_salvar_prova(titulo_m.strip() or f"Minhas questões · {hoje.strftime('%d/%m')}", "manual", qs_m, imgs_m)
                                ss["simm_lista"] = []
                                ss["sec_sim2"] = "Meus simulados"
                                st.toast("Simulado salvo em Meus simulados.", icon="✅")
                                st.rerun()
                        if mb2.button("Limpar lista", key="simm_limpar", use_container_width=True):
                            ss["simm_lista"] = []
                            st.rerun()

            # ---------------------------- IMPORTAR PROVA ----------------------------
            if _sec_sim == "Importar prova":
                st.caption("Envie a prova em PDF (ou prints das páginas). O texto é copiado do próprio PDF, cada questão guarda um recorte da prova original "
                           "com figuras, tabelas e exames, e o gabarito oficial é lido do PDF ou do arquivo que você enviar. É ele que corrige o simulado.")
                fila_p = ss.setdefault("simp_fila", [])
                with st.container(border=True):
                    p1, p2 = st.columns(2)
                    pdf_p = p1.file_uploader("PDF da prova", type=["pdf"], key="simp_pdf")
                    imgs_p = p2.file_uploader("Ou imagens das páginas", type=["png", "jpg", "jpeg", "webp"], accept_multiple_files=True, key="simp_imgs")
                    if paste_image_button is not None:
                        pr_p = paste_image_button(label="Colar print de página (Ctrl+V)", background_color=tokens()["ink"], hover_background_color=tokens()["muted"], key="paste_simp")
                        if paste_e_novo(pr_p, "paste_simp"):
                            buf_p = io.BytesIO(); pr_p.image_data.save(buf_p, format="PNG")
                            h_p = hashlib.md5(buf_p.getvalue()).hexdigest()
                            if not any(x.get("hash") == h_p for x in fila_p):
                                fila_p.append({"hash": h_p, "bytes": buf_p.getvalue()})
                    if fila_p:
                        st.caption(f"{len(fila_p)} print(s) colado(s).")
                    st.markdown("**Gabarito** <span style='color:var(--rp-muted);font-size:.85rem'>· opcional se ele já estiver no fim do PDF</span>", unsafe_allow_html=True)
                    gq1, gq2 = st.columns(2)
                    gab_arq = gq1.file_uploader("Arquivo do gabarito (PDF ou imagem)", type=["pdf", "png", "jpg", "jpeg", "webp"], key="simp_gab_arq")
                    gab_txt = gq2.text_area("Ou cole o gabarito", key="simp_gab_txt", height=96, placeholder="1-B 2-C 3-A 4-anulada …")
                    pg1, pg2 = st.columns(2)
                    titulo_p = pg1.text_input("Nome da prova", key="simp_titulo", placeholder="Ex.: USP-SP 2024 · R1")
                    max_pg = int(pg2.number_input("Ler até quantas páginas do PDF", 1, 200, 80, key="simp_maxpg"))
                modo_p, crono_p, minq_p = _opcoes_resolucao("simimp")

                usar_ia_rev = st.toggle("Usar IA para revisar todas as questões e indicar área/tema (mais lento)", value=False, key="simp_ia_todas",
                                        help="Desligado: o texto vem direto do PDF e a IA só entra nas questões que o PDF não deixou ler bem ou que ficaram sem gabarito.")

                if (pdf_p or imgs_p or fila_p) and st.button("Importar prova", type="primary", use_container_width=True, key="simp_go"):
                    client_p = get_ia_client()
                    t0_imp = time.time()
                    prog_p = st.progress(0.0, text="Lendo o gabarito…")
                    avisos_imp = []
                    # 1) Gabarito enviado à parte (tem prioridade sobre o do PDF)
                    gab_sep = gabarito_de_texto(gab_txt, exigir_titulo=False) if gab_txt.strip() else {}
                    if gab_arq is not None:
                        try:
                            achado = {}
                            if gab_arq.name.lower().endswith(".pdf") and fitz is not None:
                                dgab = fitz.open(stream=gab_arq.getvalue(), filetype="pdf")
                                achado = gabarito_de_texto("\n".join((pg.get_text("text") or "") for pg in dgab), exigir_titulo=False)
                                if len(achado) < 3 and client_p:
                                    for pg in list(dgab)[:4]:
                                        achado.update(gabarito_por_imagem(client_p, otimizar_imagem_para_api(pg.get_pixmap(matrix=fitz.Matrix(2, 2), alpha=False).tobytes("png"), max_size=1600)))
                                dgab.close()
                            elif client_p:
                                achado = gabarito_por_imagem(client_p, otimizar_imagem_para_api(gab_arq.getvalue(), max_size=1600))
                            gab_sep = {**achado, **gab_sep}
                        except Exception as e_g:
                            mostrar_erro("Leitura do gabarito", e_g)
                    # 2) PDF: mapa das questões (texto nativo + recorte de cada questão)
                    mapa = {"questoes": [], "texto": "", "paginas_imagem": [], "paginas_sem_questao": [], "total": 0, "pagina_de": {}}
                    if pdf_p:
                        prog_p.progress(0.05, text="Lendo o PDF e recortando as questões…")
                        if fitz is None:
                            st.error("O leitor de PDF (PyMuPDF) não está instalado no servidor. Adicione 'pymupdf' ao requirements.txt.")
                        else:
                            try:
                                mapa = pdf_mapear_prova(pdf_p.getvalue(), max_pg)
                                if mapa["total"] > max_pg:
                                    avisos_imp.append(f"O PDF tem {mapa['total']} páginas e foram lidas {max_pg}. Aumente o limite para ler tudo.")
                            except Exception as e_pdf:
                                mostrar_erro("Leitura do PDF", e_pdf)
                    brutas = mapa["questoes"]
                    gab = {**(gabarito_de_texto(mapa["texto"]) if mapa["texto"] else {}), **gab_sep}
                    prog_p.progress(0.25, text=f"{len(brutas)} questões encontradas no texto do PDF.")

                    # 3) A IA só entra onde precisa: questão que o PDF não deixou separar, sem gabarito, ou se o aluno pediu
                    estruturadas = {}
                    precisa = []
                    for qb in brutas:
                        enun_l, alts_l = _parse_questao_local(qb["texto"])
                        if usar_ia_rev or len(alts_l) < 4 or not enun_l or qb["num"] not in gab:
                            precisa.append(qb)
                    if precisa and client_p:
                        lote = 4 if _sim_lote_maximo() > 1 else 1
                        lotes = [precisa[i:i + lote] for i in range(0, len(precisa), lote)]
                        prog_p.progress(0.3, text=f"IA conferindo {len(precisa)} questão(ões) em paralelo…")
                        for lt, res in rodar_em_paralelo(lambda lt: sim_estruturar_textos(client_p, lt), lotes, workers=3):
                            if isinstance(res, dict):
                                estruturadas.update(res)
                            else:
                                print(f"[importar] lote {[x['num'] for x in lt]}: {res}")
                    elif precisa and not client_p:
                        avisos_imp.append("IA não conectada: as questões sem gabarito ficaram aguardando o gabarito (cole abaixo).")
                    imagens_p, questoes_p = [], []
                    prog_p.progress(0.6, text="Montando as questões…")
                    for qb in brutas:
                        q_i = sim_montar_questao_importada(qb["num"], estruturadas.get(qb["num"]), qb["texto"], gab)
                        if not q_i:
                            continue
                        imagens_p.append(_jpeg_b64(qb["img"]))
                        q_i["_img_tmp"] = len(imagens_p) - 1
                        q_i["img_inline"] = bool(qb["tem_figura"] or q_i.get("so_original"))
                        q_i["tem_original"] = True
                        q_i["pagina"] = safe_int(qb.get("pagina")) + 1
                        questoes_p.append(q_i)

                    # 4) Leitura por imagem: páginas escaneadas, páginas com texto mas sem questão reconhecida,
                    #    vizinhança de números que faltaram e prints enviados
                    nums_loc = sorted({q["num"] for q in questoes_p})
                    faltam_loc = sorted(set(range(nums_loc[0], nums_loc[-1] + 1)) - set(nums_loc)) if nums_loc else []
                    pags_visao = set(mapa["paginas_imagem"]) | set(mapa["paginas_sem_questao"])
                    for n_f in faltam_loc:
                        ant = max((n for n in nums_loc if n < n_f), default=None)
                        if ant is not None and ant in mapa["pagina_de"]:
                            pags_visao |= {mapa["pagina_de"][ant], mapa["pagina_de"][ant] + 1}
                    pags_visao = sorted(p for p in pags_visao if 0 <= p < min(mapa["total"], max_pg))[:30]
                    paginas_img = []
                    if pdf_p and pags_visao and fitz is not None:
                        paginas_img = list(pdf_paginas_jpeg(pdf_p.getvalue(), pags_visao).values())
                    paginas_img += [u.getvalue() for u in (imgs_p or [])] + [x["bytes"] for x in fila_p]
                    sem_questao = []
                    if paginas_img and client_p:
                        prog_p.progress(0.7, text=f"Lendo {len(paginas_img)} página(s) por imagem…")
                        apis = [otimizar_imagem_para_api(raw, max_size=1400) for raw in paginas_img]
                        for (raw_pg, api_pg), res in rodar_em_paralelo(lambda par: sim_extrair_de_pagina(client_p, par[1]) if par[1] else [],
                                                                      list(zip(paginas_img, apis)), workers=3):
                            if isinstance(res, list) and res:
                                novas_p = [q for q in res if not (safe_int(q.get("num")) and safe_int(q.get("num")) in nums_loc)]
                                if novas_p:
                                    imagens_p.append(_jpeg_b64(raw_pg))
                                    for q_p in novas_p:
                                        q_p["_img_tmp"] = len(imagens_p) - 1
                                        q_p["tem_original"] = True
                                        questoes_p.append(q_p)
                            else:
                                sem_questao.append(api_pg)
                    elif paginas_img and not client_p:
                        avisos_imp.append(f"{len(paginas_img)} página(s) só podem ser lidas por imagem e a IA não está conectada.")
                    if not gab and sem_questao and client_p:  # páginas sem questão podem ser o gabarito
                        for api_pg in sem_questao[-3:]:
                            try:
                                gab.update(gabarito_por_imagem(client_p, api_pg))
                            except Exception:
                                pass
                        if gab:  # gabarito achado só agora: corrige as questões do texto também
                            for q_t in questoes_p:
                                ofi = gab.get(safe_int(q_t.get("num")))
                                if q_t.get("fonte_gabarito") in ("ia", "pendente") and ofi:
                                    q_t["fonte_gabarito"] = None
                    # Gabarito oficial nas questões lidas por imagem (ou achado no fim)
                    for q_p in questoes_p:
                        if q_p.get("fonte_gabarito"):
                            continue
                        q_p.setdefault("correta_ia", q_p.get("correta"))
                        ofi = gab.get(safe_int(q_p.get("num")))
                        if ofi == "ANULADA":
                            q_p["anulada"], q_p["fonte_gabarito"] = True, "anulada"
                        elif ofi in _LETRAS_SIM:
                            q_p["correta"], q_p["fonte_gabarito"], q_p["anulada"] = ofi, "oficial", False
                            q_p["alternativas"] = dict(q_p.get("alternativas") or {})
                            q_p["alternativas"].setdefault(ofi, f"Alternativa {ofi} (veja na questão original)")
                        else:
                            q_p["fonte_gabarito"] = "ia"
                    # Uma questão por número, em ordem
                    vistos_n, finais = set(), []
                    for q_f in sorted(questoes_p, key=lambda q: (safe_int(q.get("num")) or 9999)):
                        n_f = safe_int(q_f.get("num"))
                        if n_f and n_f in vistos_n:
                            continue
                        vistos_n.add(n_f)
                        finais.append(q_f)
                    if not finais:
                        prog_p.empty()
                        st.warning("Nenhuma questão encontrada. Confira se o PDF ou as páginas estão legíveis (PDF escaneado precisa da IA conectada).")
                    else:
                        prog_p.progress(0.9, text=f"Salvando {len(finais)} questões…")
                        nums = sorted(n for n in vistos_n if n)
                        faltando = sorted(set(range(nums[0], nums[-1] + 1)) - set(nums)) if nums else []
                        if faltando:
                            avisos_imp.append(f"Não localizei as questões nº {', '.join(map(str, faltando[:20]))}{'…' if len(faltando) > 20 else ''}. "
                                              "Confira se essas páginas estão no arquivo.")
                        sem_gab = [safe_int(q.get("num")) for q in finais if q.get("fonte_gabarito") == "ia" and safe_int(q.get("num"))]
                        if gab and sem_gab:
                            avisos_imp.append(f"O gabarito não trouxe as questões nº {', '.join(map(str, sem_gab[:20]))}: a IA indicou a resposta delas.")
                        prova_p = sim_salvar_prova(titulo_p.strip() or f"Prova importada · {hoje.strftime('%d/%m')}", "prova", finais, imagens_p)
                        prova_p["avisos_importacao"] = avisos_imp
                        prova_p["tempo_importacao"] = round(time.time() - t0_imp, 1)
                        db_update("simulados_provas", "simulados_provas", str(prova_p["id"]),
                                  {"avisos_importacao": avisos_imp, "tempo_importacao": prova_p["tempo_importacao"]})
                        prog_p.empty()
                        ss["simp_fila"] = []
                        ss["simp_resumo"] = prova_p["id"]
                        st.rerun()

                prova_res = next((p for p in (dados_simulados_provas or []) if str(p.get("id")) == str(ss.get("simp_resumo"))), None)
                if prova_res:
                    with st.container(border=True):
                        qs_r = sim_questoes(prova_res)
                        n_fig = sum(1 for q in qs_r if q.get("img_inline"))
                        t_imp = prova_res.get("tempo_importacao")
                        st.markdown(f"<div class='rp7-cardhead'><b>Prova importada: {html.escape(str(prova_res.get('titulo', '')))}</b>"
                                    f"<span>{len(qs_r)} questões · {n_fig} com figura, tabela ou exame · todas com a questão original anexada"
                                    f"{f' · lida em {t_imp:.0f}s' if t_imp else ''}</span></div>", unsafe_allow_html=True)
                        for av in prova_res.get("avisos_importacao") or []:
                            st.warning(av)
                        sim_painel_gabarito(prova_res, "simpres")
                        ri1, ri2 = st.columns(2)
                        if ri1.button("Começar simulado", type="primary", use_container_width=True, key="simp_comecar"):
                            ss.pop("simp_resumo", None)
                            _comecar(prova_res, modo_p, crono_p, minq_p)
                        if ri2.button("Fechar", use_container_width=True, key="simp_fechar_res"):
                            ss.pop("simp_resumo", None)
                            st.rerun()

            # ---------------------------- DESEMPENHO ----------------------------
            if _sec_sim == "Desempenho":
                notas_d = sorted([s for s in dados_simulados if s.get("minha_nota") is not None], key=lambda s: parse_data(s.get("data_realizacao")))
                if notas_d:
                    ult = [safe_float(s.get("minha_nota")) for s in notas_d]
                    d1, d2, d3 = st.columns(3)
                    d1.metric("Simulados feitos", len(notas_d))
                    d2.metric("Média", f"{sum(ult) / len(ult):.1f}%")
                    d3.metric("Último", f"{ult[-1]:.1f}%", f"{ult[-1] - ult[-2]:+.1f} pts" if len(ult) > 1 else None)
                    df_d = pd.DataFrame([{"Data": parse_data(s.get("data_realizacao")), "Nota": safe_float(s.get("minha_nota")),
                                          "Prova": str(s.get("instituicao") or "Simulado")} for s in notas_d])
                    with st.container(border=True):
                        st.markdown("<div class='rp7-cardhead'><b>Evolução</b><span>nota em cada simulado, com média móvel</span></div>", unsafe_allow_html=True)
                        fig_d = go.Figure()
                        fig_d.add_scatter(x=df_d["Data"], y=df_d["Nota"], mode="markers", name="Nota", customdata=df_d["Prova"],
                                          marker=dict(size=10, color=[cor_percentual_acerto(v) for v in df_d["Nota"]], line=dict(color=tokens()["surface"], width=2)),
                                          hovertemplate="%{customdata}<br>%{y:.1f}%<extra></extra>")
                        fig_d.add_scatter(x=df_d["Data"], y=df_d["Nota"].rolling(3, min_periods=1).mean(), mode="lines", name="Média de 3",
                                          line=dict(color=tokens()["brand"], width=2.4, shape="spline", smoothing=0.5), hoverinfo="skip")
                        cortes = [safe_float(s.get("nota_corte")) for s in notas_d if safe_float(s.get("nota_corte")) > 0]
                        if cortes:
                            fig_d.add_hline(y=sum(cortes) / len(cortes), line=dict(color=tokens()["b_verde"], dash="dash", width=1.5),
                                            annotation_text="nota de corte média", annotation_position="top left")
                        fig_d.update_layout(height=300, margin=dict(l=0, r=0, t=10, b=0), yaxis=dict(range=[0, 105], ticksuffix="%", title=None), xaxis=dict(title=None))
                        rp_plot(fig_d)
                    rp_tabela_cor(pd.DataFrame([{"Data": formatar_data_br(s.get("data_realizacao")), "Prova": str(s.get("instituicao") or "Simulado"),
                                                 "% Acertos": f"{safe_float(s.get('minha_nota')):.1f}%",
                                                 "Nota de corte": f"{safe_float(s.get('nota_corte')):.1f}" if safe_float(s.get("nota_corte")) else "—"}
                                                for s in reversed(notas_d)]))
                else:
                    st.markdown("<div class='rp7-empty rp7-box'>Faça um simulado ou registre a nota de uma prova para ver sua evolução.</div>", unsafe_allow_html=True)
                with st.expander("Registrar nota de uma prova feita fora do app"):
                    with st.form("sim_nota_ext", clear_on_submit=True):
                        n1, n2, n3 = st.columns(3)
                        ins_n = n1.selectbox("Instituição", INSTITUICOES)
                        ano_n = n2.text_input("Ano da prova")
                        dt_n = n3.date_input("Data", hoje, format="DD/MM/YYYY")
                        n4, n5 = st.columns(2)
                        corte_n = n4.number_input("Nota de corte (%)", min_value=0.0, max_value=100.0)
                        nota_n = n5.number_input("Sua nota (%)", min_value=0.0, max_value=100.0)
                        if st.form_submit_button("Salvar nota", use_container_width=True, type="primary"):
                            db_add("simulados", "simulados", {"usuario_id": u_id, "instituicao": ins_n, "ano": ano_n, "data_realizacao": str(dt_n),
                                                              "nota_corte": corte_n, "minha_nota": nota_n})
                            st.toast("Nota registrada.", icon="✅")
                            st.rerun()

    elif menu == "📝 Anotações Rápidas":
        preservar_posicao_caderno("rp_caderno_scroll_normal")
        total_notas = len(dados_anotacoes)
        st.markdown(f"""<div class="notes-hero"><div><div class="notes-hero-kicker">CADERNO DE ALTO RENDIMENTO</div><div class="notes-hero-title">📝 Anotações & Resumos</div><div class="notes-hero-sub">Organize seus apontamentos por área e mantenha um caderno de revisão rápido para consultar quando precisar.</div></div><div class="notes-hero-stat"><strong>{total_notas}</strong><span>anotações salvas</span></div></div>""", unsafe_allow_html=True)
        
        # INICIALIZAÇÃO DE ESTADOS
        if 'nota_imgs_temp' not in st.session_state: st.session_state.nota_imgs_temp = []
            
        # GATILHO PARA LIMPAR O CACHE DO NAVEGADOR
        if st.session_state.get('limpar_nova_nota', False):
            st.session_state.nota_imgs_temp = []
            st.session_state.limpar_nova_nota = False
            components.html("<script>Object.keys(window.parent.localStorage).forEach(k => { if(k.startsWith('autosave_nota_')) window.parent.localStorage.removeItem(k); });</script>", height=0)
            st.toast("✅ Anotação salva com sucesso!", icon="📝")
            
        notas_com_imagem = sum(1 for n in dados_anotacoes if n.get('imagens_b64') or n.get('imagem_b64') or safe_int(n.get('imagens_qtd')))
        areas_notas = len(set(normalizar_area(n.get('area', 'Geral'), mapa_aulas) for n in dados_anotacoes)) if dados_anotacoes else 0
        st.caption(f"{total_notas} resumos em {areas_notas} áreas, {notas_com_imagem} com imagens")
        _sec_notas = rp_secoes(['Novo resumo', 'Meus resumos'], "sec_notas")
        
        if _sec_notas == "Novo resumo":
            st.markdown("<div class='note-section-label'><span>01</span> · Criar novo resumo</div>", unsafe_allow_html=True)
            st.markdown("<div class='note-tip'>💡 <strong>Fluxo rápido:</strong> cole uma imagem, escolha a área, escreva os pontos essenciais e salve. Depois, use a IA para transformar o conteúdo em revisão ativa.</div>", unsafe_allow_html=True)
            
            with st.container(border=True):
                col_btn, col_img = st.columns([1, 2])
                with col_btn:
                    st.markdown("#### 1. Anexos Visuais")
                    st.caption("Tabelas, fluxogramas ou o print do seu erro.")
                    marcador_scroll_caderno("rp_caderno_scroll_normal")
                    if paste_image_button is not None:
                        res_paste_nota = paste_image_button(
                            label="CLIQUE AQUI E APERTE Ctrl+V",
                            background_color=tokens()["ink"], hover_background_color=tokens()["muted"],
                            key="paste_nota_nova"
                        )
                        if paste_e_novo(res_paste_nota, "paste_nota_nova"):
                            img_b64 = armazenar_imagem_nota_alta_qualidade(res_paste_nota.image_data)
                            if img_b64 and img_b64 not in st.session_state.nota_imgs_temp:
                                st.session_state.setdefault('nota_imgs_temp', []).append(img_b64)
                                # Não chamar st.rerun(): o evento do componente já recarrega a página.
                    else:
                        st.warning("Biblioteca de colar imagem não detectada.")
                        
                with col_img:
                    if st.session_state.nota_imgs_temp:
                        st.markdown(f"<div class='note-image-strip'><strong>{len(st.session_state.nota_imgs_temp)} imagem(ns) anexada(s)</strong></div>", unsafe_allow_html=True)
                        cols = st.columns(3)
                        for idx, img_b64 in enumerate(st.session_state.nota_imgs_temp):
                            with cols[idx % 3]:
                                if isinstance(img_b64, str) and len(img_b64) > 50:
                                    try:
                                        st.image(base64.b64decode(img_b64), use_container_width=True)
                                    except: pass
                                if st.button("Remover", key=f"rmv_img_nota_{idx}", use_container_width=True):
                                    if remover_imagem_temp("nota_imgs_temp", idx):
                                        st.toast("Imagem removida.", icon="🗑️")
                                        st.rerun()

            st.markdown("<div class='note-form-head'><div class='note-form-title'>✍️ Estruturar o resumo</div><div class='note-form-sub'>Identifique o tema e registre somente o que vale a pena revisar depois.</div></div>", unsafe_allow_html=True)
            
            col_a, col_s = st.columns(2)
            a = col_a.selectbox("Grande Área", AREAS_MED, key="n_area_nova")
            sub_a = ""
            if a == "Clínica Médica":
                sub_a = col_s.selectbox("Subespecialidade", SUB_CM, key="n_sub_cm")
            elif a == "Cirurgia Geral":
                sub_a = col_s.selectbox("Subespecialidade", SUB_CG, key="n_sub_cg")
                
            with st.form("form_nova_nota", clear_on_submit=True):
                s = st.text_input("Subtema (Ex: Insuficiência Cardíaca)")
                
                with st.container(border=True):
                    render_toolbar()
                    # O state temporário mantém o texto mesmo se cair a internet
                    if "draft_nota_txt" not in st.session_state: st.session_state.draft_nota_txt = ""
                    p = st.text_area("Pontos Chave / Resumo", height=200, value=st.session_state.draft_nota_txt, help="Anote aqui os tópicos mais relevantes. Use os comandos de formatação acima.")
                    st.session_state.draft_nota_txt = p # Salva no state on the fly
                
                if st.form_submit_button("Salvar Anotação", use_container_width=True, type="primary"):
                    if s and p:
                        s_final = f"{sub_a} - {s}" if sub_a and sub_a != "Geral" else s
                        salvar_anotacao_com_imagens("anotacoes", "anotacoes", {
                            "usuario_id": u_id,
                            "area": a,
                            "subtema": s_final,
                            "pontos_chave": p,
                            "imagens_b64": list(st.session_state.nota_imgs_temp),
                            "data_criacao": str(hoje)
                        })
                        st.session_state.limpar_nova_nota = True
                        st.session_state.draft_nota_txt = "" # Limpa o rascunho apenas após o save final
                        st.rerun()
                    else:
                        st.error("Preencha o subtema e a anotação para salvar.")

        if _sec_notas == "Meus resumos":
            st.markdown("<div class='note-section-label'><span>03</span> · Biblioteca de resumos</div>", unsafe_allow_html=True)
            minhas_anotacoes = dados_anotacoes
            if minhas_anotacoes:
                st.markdown(f"<div class='notes-toolbar'><div><div class='notes-toolbar-title'>Seu caderno</div><div class='notes-toolbar-sub'>Pesquise e filtre para encontrar um resumo rapidamente.</div></div><div class='notes-count'>{len(minhas_anotacoes)} registros</div></div>", unsafe_allow_html=True)
            if not minhas_anotacoes:
                st.info("Você ainda não tem anotações. Use **Novo resumo** para começar.")
            else:
                fcol1, fcol2 = st.columns([2.2, 1])
                with fcol1:
                    pesquisa_nota = st.text_input("Buscar no caderno", placeholder="Subtema, palavra-chave ou conteúdo...", key="pesquisa_nota_premium")
                with fcol2:
                    filtro_area_nota = st.selectbox("Área", ["Todas"] + sorted(list(set(normalizar_area(n.get('area', 'Geral'), mapa_aulas) for n in minhas_anotacoes))), key="filtro_area_nota_premium")
                
                notas_exibir = list(minhas_anotacoes)
                if pesquisa_nota:
                    termo = pesquisa_nota.casefold().strip()
                    notas_exibir = [n for n in notas_exibir if termo in str(n.get('subtema', '')).casefold() or termo in str(n.get('area', '')).casefold() or termo in str(n.get('pontos_chave', '')).casefold()]
                if filtro_area_nota != "Todas":
                    notas_exibir = [n for n in notas_exibir if normalizar_area(n.get('area', 'Geral'), mapa_aulas) == filtro_area_nota]
                st.markdown(f"<div class='notes-result-bar'><span>📚 {len(notas_exibir)} resumo(s) encontrado(s)</span><span>•</span><span>Ordenados do mais recente para o mais antigo</span></div>", unsafe_allow_html=True)
                
                notas_exibir.sort(key=lambda x: parse_data(x.get('data_criacao')), reverse=True)
                
                # --- SEPARAR POR ÁREA EM ABAS (NOVO LAYOUT) ---
                areas_presentes = sorted(list(set([normalizar_area(n.get('area', 'Geral'), mapa_aulas) for n in notas_exibir])))
                
                if not notas_exibir:
                    st.warning("Nenhuma anotação encontrada para esta pesquisa.")
                else:
                    abas_areas = [st.container() for _ in areas_presentes]
                    for i, area_tab in enumerate(areas_presentes):
                        with abas_areas[i]:
                            st.markdown(f"<div class='rp8-group'>{html.escape(area_tab)}</div>", unsafe_allow_html=True)
                            notas_area = [n for n in notas_exibir if normalizar_area(n.get('area', 'Geral'), mapa_aulas) == area_tab]
                            # Em páginas: com centenas de resumos a tela inteira era redesenhada a cada clique.
                            _k_lim_n = f"lim_notas_{area_tab}"
                            _lim_n = st.session_state.get(_k_lim_n, 15)
                            if len(notas_area) > _lim_n:
                                st.caption(f"Mostrando os {_lim_n} mais recentes de {len(notas_area)}. Use a busca para achar um resumo específico.")
                            if len(notas_area) > _lim_n and st.button(f"Mostrar mais {area_tab} ({len(notas_area) - _lim_n})", key=f"mais_{_k_lim_n}"):
                                st.session_state[_k_lim_n] = _lim_n + 15
                                st.rerun()
                            
                            for nota in notas_area[:_lim_n]:
                                nota_id = str(nota.get('id', '0000'))
                                subtema_str = limpar_texto(nota.get('subtema'))
                                data_str = formatar_data_br(nota.get('data_criacao'))
                                
                                # --- NOTA COMPACTA (EXPANDER) ---
                                with st.expander(f"📝 {subtema_str} - {data_str}"):
                                    c_del1, c_del2 = st.columns([0.85, 0.15])
                                    with c_del2:
                                        if confirmar_acao(f"del_nota_{nota_id}", "Excluir", "Apagar este resumo e as imagens dele?"):
                                            db_delete("anotacoes", "anotacoes", nota_id)
                                            st.toast("Anotação excluída!", icon="🗑️")
                                            st.rerun()
                                    
                                    # Renderização permitindo HTML e Markdown Nativo (Títulos e Tópicos)
                                    conteudo_nota = sanitizar_html_nota(nota.get('pontos_chave', ''))
                                    st.markdown(f"<div style='border-left: 3px solid {cor_area(nota.get('area'), mapa_aulas)}; padding-left: 15px; margin-top: 10px; margin-bottom: 20px;'>\n\n{conteudo_nota}\n\n</div>", unsafe_allow_html=True)
                                    
                                    qtd_img_n = safe_int(nota.get("imagens_qtd", 0))
                                    if st.button(
                                            "🖼️ Ver imagens" + (f" ({qtd_img_n})" if qtd_img_n else ""),
                                            key=f"ver_img_n_{nota_id}", use_container_width=True
                                        ):
                                            st.session_state["nota_visualizando"] = nota_id
                                            st.rerun()

                                    if st.session_state.get("nota_visualizando") == nota_id:
                                        imgs_exibir = obter_imagens_nota("anotacoes", nota, u_id)
                                        if imgs_exibir:
                                            st.write("")
                                            cols_view = st.columns(max(1, min(len(imgs_exibir), 3)))
                                            for idx_v, img_b64_v in enumerate(imgs_exibir):
                                                with cols_view[idx_v % 3]:
                                                    if isinstance(img_b64_v, str) and len(img_b64_v) > 50:
                                                        try:
                                                            render_imagem_zoom_seguro(img_b64_v, chave=f"nota_view_{nota_id}_{idx_v}", altura=360)
                                                        except Exception:
                                                            pass
                                        else:
                                            st.info("Nenhuma imagem encontrada nesta anotação.")
                                    
                                    st.divider()
                                    
                                    # --- BOTÃO DE EDITAR INDIVIDUAL E SEGURO ---
                                    if st.session_state.get('nota_em_edicao') != nota_id:
                                        if st.button("Editar esta Anotação", key=f"btn_abrir_edit_{nota_id}"):
                                            st.session_state.nota_em_edicao = nota_id
                                            st.rerun()
                                    else:
                                        if st.button("Cancelar Edição", key=f"btn_cancel_edit_{nota_id}"):
                                            st.session_state.nota_em_edicao = None
                                            st.rerun()
                                            
                                        st.markdown("#### Imagens da Anotação")
                                        # Carrega as imagens da anotação normal antes do bloco de edição.
                                        imgs_edicao_n = obter_imagens_nota("anotacoes", nota, u_id)
                                        imgs_exibir_edit_n = imgs_edicao_n or []
                                        col_ebtn, col_eimg = st.columns([1, 2])
                                        with col_ebtn:
                                            st.markdown("➕ **Adicionar Mais Imagens:**")
                                            marcador_scroll_caderno("rp_caderno_scroll_normal")
                                            if paste_image_button is not None:
                                                res_paste_edit = paste_image_button(
                                                    label="Colar Imagem (Ctrl+V)",
                                                    background_color=tokens()["ink"], hover_background_color=tokens()["muted"],
                                                    key=f"paste_edit_{nota_id}" 
                                                )
                                                if paste_e_novo(res_paste_edit, f"paste_edit_{nota_id}"):
                                                    img_eb64 = armazenar_imagem_nota_alta_qualidade(res_paste_edit.image_data)
                                                    if img_eb64 and img_eb64 not in imgs_exibir_edit_n:
                                                        if adicionar_imagem_anotacao("anotacoes", nota_id, img_eb64, "anotacoes"):
                                                            # O componente já dispara o rerun; não forçar outro.
                                                            pass
                                        with col_eimg:
                                            if imgs_edicao_n:
                                                cols_e = st.columns(max(1, min(len(imgs_edicao_n), 3)))
                                                for idx_e, img_b64_e in enumerate(imgs_edicao_n):
                                                    with cols_e[idx_e % 3]:
                                                        if isinstance(img_b64_e, str) and len(img_b64_e) > 50:
                                                            try: render_imagem_zoom_seguro(img_b64_e, chave=f"nota_edit_{nota_id}_{idx_e}", altura=360)
                                                            except: pass
                                                        if st.button("Remover", key=f"rmv_medit_{nota_id}_{idx_e}", use_container_width=True):
                                                            if remover_imagem_firestore("anotacoes", "anotacoes", nota_id, imgs_edicao_n, idx_e, img_b64_e):
                                                                st.toast("Imagem removida da anotação.", icon="🗑️"); st.rerun()

                                        st.markdown("#### Editar Texto")
                                        
                                        col_ea, col_es = st.columns(2)
                                        edit_a = col_ea.selectbox("Grande Área", AREAS_MED, index=AREAS_MED.index(normalizar_area(nota.get('area'), mapa_aulas)) if normalizar_area(nota.get('area'), mapa_aulas) in AREAS_MED else 0, key=f"ea_{nota_id}")
                                        sub_ea = ""
                                        if edit_a == "Clínica Médica":
                                            sub_ea = col_es.selectbox("Subespecialidade", SUB_CM, key=f"sub_ea_cm_{nota_id}")
                                        elif edit_a == "Cirurgia Geral":
                                            sub_ea = col_es.selectbox("Subespecialidade", SUB_CG, key=f"sub_ea_cg_{nota_id}")
                                        
                                        # Limpar a subespecialidade se já vier no texto
                                        s_puro = nota.get('subtema', '')
                                        if " - " in s_puro and s_puro.split(" - ")[0] in SUB_CM:
                                            s_puro = " - ".join(s_puro.split(" - ")[1:])
                                        elif " - " in s_puro and s_puro.split(" - ")[0] in SUB_CG:
                                            s_puro = " - ".join(s_puro.split(" - ")[1:])
                                            
                                        with st.form(f"form_edicao_{nota_id}", clear_on_submit=False):
                                            edit_s = st.text_input("Subtema", value=s_puro)
                                            
                                            with st.container(border=True):
                                                render_toolbar()
                                                edit_p = st.text_area("Pontos Chave / Resumo", value=nota.get('pontos_chave', ''), height=200)
                                            
                                            if st.form_submit_button("Salvar Alterações", use_container_width=True):
                                                if edit_s and edit_p:
                                                    edit_s_final = f"{sub_ea} - {edit_s}" if sub_ea and sub_ea != "Geral" else edit_s
                                                    db_update("anotacoes", "anotacoes", nota_id, {"area": edit_a, "subtema": edit_s_final, "pontos_chave": edit_p})
                                                    st.session_state.nota_em_edicao = None
                                                    st.toast("✅ Anotação atualizada!", icon="📝")
                                                    st.rerun()
                                                else:
                                                    st.error("Preencha o subtema e a anotação para salvar.")

    elif menu == "📍 GPS da Aprovação":
        def _f(v):
            try: return float(str(v).replace('%', '').replace(',', '.'))
            except Exception: return None
        alvo = st.selectbox("Especialidade foco", ["Medicina Intensiva", "Clínica Médica", "Anestesiologia", "Cardiologia", "Cirurgia Geral", "Pediatria", "Ginecologia e Obstetrícia", "Outra"], key="gps_alvo")
        meta = st.slider("Meta de acerto (%)", 60, 95, 80, key="gps_meta")
        # --- agregados por área ---
        por_area = {}
        for q in dados_questoes:
            a = normalizar_area(q.get('area'), mapa_aulas); ac, er = safe_int(q.get('acertos')), safe_int(q.get('erros'))
            d = por_area.setdefault(a, [0, 0, None]); d[0] += ac; d[1] += er
            dq = parse_data(q.get('data')); d[2] = dq if d[2] is None or dq > d[2] else d[2]
        tot_ac = sum(v[0] for v in por_area.values()); tot_q = sum(v[0] + v[1] for v in por_area.values())
        pct_geral = tot_ac / tot_q * 100 if tot_q else 0
        notas = [n for n in (_f(s.get('minha_nota')) for s in sorted(dados_simulados, key=lambda x: parse_data(x.get('data_realizacao')))) if n is not None]
        sete = hoje - timedelta(days=7)
        q_semana = sum(safe_int(q.get('acertos')) + safe_int(q.get('erros')) for q in dados_questoes if parse_data(q.get('data')) >= sete)
        min_semana = sum(safe_int(s.get('minutos_foco')) for s in dados_focus if parse_data(s.get('data_sessao')) >= sete)
        pend = [r for r in dados_revisoes if str(r.get('status', '')).lower() in ['pendente', 'pendentes', '']]
        atrasadas = [r for r in pend if parse_data(r.get('data_agendada')) < hoje]
        # Índice de prontidão (0-100): desempenho 50% + simulados 20% + volume 15% + disciplina de revisão 15%
        f_desemp = min(pct_geral / max(meta, 1), 1) * 50
        f_sim = (min((sum(notas[-3:]) / len(notas[-3:])) / max(meta, 1), 1) * 20) if notas else 0
        f_vol = min(q_semana / 300, 1) * 15
        f_rev = (1 - len(atrasadas) / len(pend)) * 15 if pend else 15
        prontidao = round(f_desemp + f_sim + f_vol + f_rev)
        c1, c2, c3, c4, c5 = st.columns(5)
        c1.metric("Prontidão", f"{prontidao}/100")
        c2.metric("Acerto global", f"{pct_geral:.1f}%", f"{pct_geral - meta:+.1f} vs meta")
        c3.metric("Média simulados", f"{sum(notas)/len(notas):.1f}%" if notas else "—", f"{notas[-1] - notas[-2]:+.1f} último" if len(notas) > 1 else None)
        c4.metric("Questões (7 dias)", q_semana)
        c5.metric("Revisões atrasadas", len(atrasadas), delta_color="inverse")
        fig_g = go.Figure(go.Indicator(mode="gauge+number", value=prontidao, number={'suffix': "/100"},
            gauge={'axis': {'range': [0, 100]}, 'bar': {'color': tokens()['brand']}, 'steps': [{'range': [0, 50], 'color': "rgba(239,68,68,.18)"}, {'range': [50, 75], 'color': "rgba(234,179,8,.18)"}, {'range': [75, 100], 'color': "rgba(34,197,94,.18)"}],
                   'threshold': {'line': {'color': tokens()['b_verde'], 'width': 3}, 'value': 80}}))
        fig_g.update_layout(height=230, margin=dict(l=20, r=20, t=20, b=10), paper_bgcolor="rgba(0,0,0,0)", font_color="#9aa3aa")
        g1, g2 = st.columns([1, 2])
        with g1:
            rp_plot(fig_g, use_container_width=True, config={'displayModeBar': False})
            st.caption(f"Foco: **{alvo}** · {min_semana} min de foco na semana")
        with g2:
            if por_area:
                df_a = pd.DataFrame([{"Área": a, "Acerto": v[0] / (v[0] + v[1]) * 100 if (v[0] + v[1]) else 0, "Questões": v[0] + v[1]} for a, v in por_area.items()]).sort_values("Acerto")
                fig_a = px.bar(df_a, x="Acerto", y="Área", orientation="h", text=df_a["Acerto"].map(lambda x: f"{x:.0f}%"), hover_data=["Questões"])
                fig_a.update_traces(marker_color=[cor_percentual_acerto(x) for x in df_a["Acerto"]])
                fig_a.add_vline(x=meta, line_dash="dash", line_color="#9aa3aa", annotation_text="meta")
                fig_a.update_layout(height=max(230, 34 * len(df_a)), margin=dict(l=0, r=10, t=10, b=0), paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)", coloraxis_showscale=False, font_color="#9aa3aa", xaxis_range=[0, 105])
                rp_plot(fig_a, use_container_width=True, config={'displayModeBar': False})
            else:
                st.info("Registre questões para ver seu mapa por área.")
        if len(notas) > 1:
            df_s = pd.DataFrame([{"Data": parse_data(s.get('data_realizacao')), "Nota": _f(s.get('minha_nota'))} for s in dados_simulados if _f(s.get('minha_nota')) is not None]).sort_values("Data")
            df_s["Tendência"] = df_s["Nota"].rolling(3, min_periods=1).mean()
            fig_s = px.line(df_s, x="Data", y=["Nota", "Tendência"], markers=True)
            fig_s.add_hline(y=meta, line_dash="dot", line_color=tokens()["b_verde"])
            fig_s.update_layout(height=260, margin=dict(l=0, r=0, t=10, b=0), paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)", font_color="#9aa3aa", legend_title_text="")
            st.markdown("##### Evolução nos simulados")
            rp_plot(fig_s, use_container_width=True, config={'displayModeBar': False})
        # --- Plano de ação automático ---
        st.markdown("##### Rota recomendada para hoje")
        acoes = []
        if atrasadas: acoes.append(("🔴", f"Zerar {len(atrasadas)} revisão(ões) atrasada(s) antes de conteúdo novo.", "📅 Agenda de Revisões"))
        fracas = sorted([(a, v[0] / (v[0] + v[1]) * 100) for a, v in por_area.items() if v[0] + v[1] >= 10], key=lambda x: x[1])[:3]
        for a, pc in fracas:
            if pc < meta: acoes.append(("🟠", f"{a}: {pc:.0f}% de acerto — faça 30 questões e revise o caderno de erros.", "🎯 Questões"))
        esquecidas = [a for a, v in por_area.items() if v[2] and (hoje - v[2]).days > 14]
        if esquecidas: acoes.append(("🟡", f"Sem questões há +14 dias: {', '.join(esquecidas[:4])}.", "🎯 Questões"))
        if q_semana < 300: acoes.append(("🔵", f"Volume semanal em {q_semana}/300 questões — faltam {300 - q_semana}.", "🎯 Questões"))
        if not acoes: acoes.append(("🟢", "Tudo em dia. Faça um simulado cronometrado para testar resistência.", "🩻 Simulados"))
        for i_ac, (ic, txt, dest) in enumerate(acoes):
            ca, cb = st.columns([6, 1])
            ca.markdown(f"<div class='rp-acao'>{ic} {html.escape(txt)}</div>", unsafe_allow_html=True)
            cb.button("Abrir", key=f"gps_ir_{i_ac}", use_container_width=True, on_click=_selecionar_menu, args=(dest,))

    elif menu == "📅 Agenda de Revisões":
        
        todas_pendentes_cru = [r for r in dados_revisoes if str(r.get('status', '')).lower() in ['pendente', 'pendentes']]
        hoje_revs = [r for r in todas_pendentes_cru if parse_data(r.get('data_agendada')) == hoje]
        qtd_hoje = len(hoje_revs)
        futuras = sorted([r for r in todas_pendentes_cru if parse_data(r.get('data_agendada')) > hoje], key=lambda x: parse_data(x.get('data_agendada')))
        prox_data_str = formatar_data_br(futuras[0].get('data_agendada')) if futuras else "Nenhuma agendada"

        atrasadas_ag = [r for r in todas_pendentes_cru if parse_data(r.get('data_agendada')) < hoje]
        m_a, m_b, m_c = st.columns(3)
        m_a.metric("Para hoje", qtd_hoje)
        m_b.metric("Atrasadas", len(atrasadas_ag))
        m_c.metric("Próxima", prox_data_str)
        painel_redistribuir("revisoes", "revisoes", todas_pendentes_cru, hoje, "redist_ag")

        # --- Reorganização: a agenda passa a seguir só a % de acertos ---
        antigas_pend = [r for r in todas_pendentes_cru if r.get("origem") != "acertos"]
        substituidas = [r for r in dados_revisoes if str(r.get("status", "")) == "Substituída"]
        if antigas_pend:
            with st.container(border=True):
                st.markdown(f"**{len(antigas_pend)} revisões pendentes seguem o sistema antigo** (criadas por aulas assistidas ou por intervalos anteriores).")
                st.caption("Reorganizar arquiva essas revisões (nada é apagado) e cria, para cada tema com questões registradas, uma única revisão pela sua última % de acertos: abaixo de 60% em 1 dia, 60–69% em 3, 70–79% em 7 e 80% ou mais em 15. Datas que já passaram são espalhadas a partir de hoje, respeitando o limite diário (nada fica acumulado num dia só). Você pode desfazer depois.")
                if st.button("Reorganizar agenda pela % de acertos", type="primary", key="reorg_agenda"):
                    with st.spinner("Reorganizando sua agenda..."):
                        agora_txt = get_agora().strftime("%Y-%m-%d %H:%M:%S")
                        ops = [lambda b, rid=str(r["id"]): b.update(db.collection("revisoes").document(rid), {"status": "Substituída", "substituida_em": agora_txt}) for r in antigas_pend if r.get("id")]
                        ultima = {}
                        for qs in sorted(dados_questoes, key=lambda x: parse_data(x.get("data"))):
                            if safe_int(qs.get("acertos")) + safe_int(qs.get("erros")) > 0 and limpar_texto(qs.get("subtema")) != "Sem título":
                                ultima[limpar_texto(qs.get("subtema")).casefold()] = qs
                        ja_tem = {limpar_texto(r.get("tema")).casefold() for r in todas_pendentes_cru if r.get("origem") == "acertos"}
                        novas = []
                        for chave_t, qs in ultima.items():
                            if chave_t in ja_tem: continue
                            ac_, er_ = safe_int(qs.get("acertos")), safe_int(qs.get("erros"))
                            pct_ = ac_ / (ac_ + er_) * 100
                            dias_, ciclo_, deg_ = faixa_revisao(pct_)
                            data_ = parse_data(qs.get("data")) + timedelta(days=dias_)  # atrasadas são espalhadas logo abaixo
                            nova_ = {"usuario_id": u_id, "area": qs.get("area", "Geral"), "tema": qs.get("subtema"), "ciclo": ciclo_,
                                     "data_agendada": str(data_), "status": "Pendente", "percentual": round(pct_, 1),
                                     "cor_percentual": cor_percentual_acerto(pct_), "origem": "acertos", "degrau": deg_, "intervalo": dias_, "criada_na_reorganizacao": True}
                            ref_ = db.collection("revisoes").document(); nova_["id"] = ref_.id; nova_["_ref"] = ref_; novas.append(nova_)
                        # Antes todas as atrasadas iam para HOJE (um dia com dezenas de revisões).
                        # Agora respeitam o limite diário, junto com as pendentes que já existem.
                        mantidas_ = [r for r in todas_pendentes_cru if r.get("origem") == "acertos"]
                        plano_ = plano_redistribuicao(mantidas_ + novas, hoje, safe_int(user_settings.get("limite_revisoes_dia")) or LIMITE_PADRAO_DIA)
                        for nova_ in novas:
                            if nova_["id"] in plano_: nova_["data_agendada"] = str(plano_[nova_["id"]])
                            ops.append(lambda b, rf=nova_.pop("_ref"), d=dict(nova_): b.set(rf, {k: v for k, v in d.items() if k != "id"}))
                        ops += [lambda b, rid=rid, d=d: b.update(db.collection("revisoes").document(rid), {"data_agendada": str(d)})
                                for rid, d in plano_.items() if rid not in {n_["id"] for n_ in novas}]
                        for r in st.session_state.dados["revisoes"]:
                            if str(r.get("id")) in plano_ and str(r.get("id")) not in {n_["id"] for n_ in novas}: r["data_agendada"] = str(plano_[str(r["id"])])
                        _commit_em_lotes(ops)
                        ids_ant = {str(r["id"]) for r in antigas_pend}
                        for r in st.session_state.dados["revisoes"]:
                            if str(r.get("id")) in ids_ant: r.update({"status": "Substituída", "substituida_em": agora_txt})
                        st.session_state.dados["revisoes"].extend(novas)
                    st.toast(f"Agenda reorganizada: {len(novas)} revisões planejadas pela % de acertos.", icon="✅")
                    st.rerun()
        elif substituidas:
            with st.expander(f"Desfazer reorganização ({len(substituidas)} revisões antigas arquivadas)"):
                st.caption("Restaura as revisões antigas como pendentes e remove as revisões criadas pela reorganização.")
                if st.button("Restaurar agenda antiga", key="desfazer_reorg"):
                    criadas = [r for r in dados_revisoes if r.get("criada_na_reorganizacao") and str(r.get("status", "")).lower() in ("pendente", "pendentes")]
                    ops = [lambda b, rid=str(r["id"]): b.update(db.collection("revisoes").document(rid), {"status": "Pendente", "substituida_em": firestore.DELETE_FIELD}) for r in substituidas]
                    ops += [lambda b, rid=str(r["id"]): b.delete(db.collection("revisoes").document(rid)) for r in criadas]
                    _commit_em_lotes(ops)
                    ids_c = {str(r["id"]) for r in criadas}
                    st.session_state.dados["revisoes"] = [r for r in st.session_state.dados["revisoes"] if str(r.get("id")) not in ids_c]
                    for r in st.session_state.dados["revisoes"]:
                        if str(r.get("status", "")) == "Substituída": r["status"] = "Pendente"; r.pop("substituida_em", None)
                    st.toast("Agenda antiga restaurada.", icon="↩️"); st.rerun()
        
        _sec_agenda = rp_secoes(['Pendentes', 'Histórico'], "sec_agenda")
        
        if _sec_agenda == "Pendentes":
            c_v, c_o = st.columns(2)
            visao = c_v.radio("Filtro Rápido:", ["📆 Hoje e atrasadas", "⚠️ Só atrasadas", "🗓️ Próximos 7 Dias", "♾️ Todas Futuras", "🔎 Data Específica"], horizontal=True, key="ag_visao")
            ordem = c_o.radio("Ordem:", ["🚨 Urgência", "🆕 Mais Atuais", "🕰️ Mais Antigas"], horizontal=True)
            
            data_filtro_exata = None
            if visao == "🔎 Data Específica": data_filtro_exata = st.date_input("Filtrar para o dia:", hoje, format="DD/MM/YYYY")
            
            desempenho_por_tema = {}
            for q in dados_questoes:
                t_str = limpar_texto(q.get('subtema', ''))
                if t_str not in desempenho_por_tema: desempenho_por_tema[t_str] = {"ac": 0, "er": 0}
                desempenho_por_tema[t_str]["ac"] += safe_int(q.get('acertos', 0))
                desempenho_por_tema[t_str]["er"] += safe_int(q.get('erros', 0))
            
            todas_pendentes = []
            for r_orig in dados_revisoes:
                if str(r_orig.get('status', '')).lower() not in ['pendente', 'pendentes']: continue
                r = dict(r_orig)
                r['data_agendada_obj'] = parse_data(r.get('data_agendada'))
                r['tema'] = r.get('tema') or mapa_aulas.get(str(r.get('aula_id', '')).strip(), {}).get('tema', 'Sem título')
                r['area'] = normalizar_area(r.get('area'), mapa_aulas) or mapa_aulas.get(str(r.get('aula_id', '')).strip(), {}).get('area', 'Geral')
                r['data_aula_obj'] = parse_data(mapa_aulas.get(str(r.get('aula_id', '')).strip(), {}).get('data_aula')) if r.get('aula_id') else r['data_agendada_obj']
                todas_pendentes.append(r)
            
            if 'cal_mes_revs' not in st.session_state: st.session_state.cal_mes_revs = hoje.month
            if 'cal_ano_revs' not in st.session_state: st.session_state.cal_ano_revs = hoje.year
            nav_mes("cal_mes_revs", "cal_ano_revs", "prev_rev", "next_rev")

            st.markdown(gerar_calendario_revisoes_html(todas_pendentes, st.session_state.cal_ano_revs, st.session_state.cal_mes_revs), unsafe_allow_html=True)
            st.divider()

            if visao == "🔎 Data Específica" and data_filtro_exata:
                lista_pendentes = [r for r in todas_pendentes if r['data_agendada_obj'] == data_filtro_exata]
            elif visao == "📆 Hoje e atrasadas":  # antes as atrasadas não apareciam em nenhum filtro
                lista_pendentes = [r for r in todas_pendentes if r['data_agendada_obj'] <= hoje]
            elif visao == "⚠️ Só atrasadas":
                lista_pendentes = [r for r in todas_pendentes if r['data_agendada_obj'] < hoje]
            elif visao == "🗓️ Próximos 7 Dias":
                lista_pendentes = [r for r in todas_pendentes if hoje <= r['data_agendada_obj'] <= (hoje + timedelta(days=7))]
            else:
                lista_pendentes = [r for r in todas_pendentes if r['data_agendada_obj'] >= hoje]
            
            if "Atuais" in ordem: lista_pendentes.sort(key=lambda x: x['data_agendada_obj'], reverse=True)
            elif "Antigas" in ordem: lista_pendentes.sort(key=lambda x: x['data_agendada_obj'])
            else: lista_pendentes.sort(key=lambda x: (x['data_agendada_obj'], safe_float(x.get('percentual'), 100.0)))

            if not lista_pendentes: st.success("🎉 Tudo em dia para os filtros selecionados!")
            # Mostra em páginas: dezenas de cartões com formulário deixavam a tela lenta.
            _lim_ag = st.session_state.get("ag_lim", 20)
            if len(lista_pendentes) > _lim_ag:
                st.caption(f"Mostrando {_lim_ag} de {len(lista_pendentes)} revisões.")
            
            for r in lista_pendentes[:_lim_ag]:
                tema_card = limpar_texto(r['tema'])
                pct_str = "--"
                cor_pct = "#94a3b8"
                if r.get('percentual') is not None:
                    pct_str = f"{safe_float(r.get('percentual')):.0f}%"
                    cor_pct = cor_percentual_acerto(safe_float(r.get('percentual')))
                elif tema_card in desempenho_por_tema:
                    ac = desempenho_por_tema[tema_card]['ac']
                    er = desempenho_por_tema[tema_card]['er']
                    tot = ac + er
                    if tot > 0:
                        pct = ac / tot
                        pct_str = f"{pct*100:.0f}%"
                        cor_pct = cor_percentual_acerto(pct * 100)

                with st.container(border=True):
                    c1_card, c2_card = st.columns([0.8, 0.2])
                    with c1_card:
                        st.markdown(f"<h5 style='margin-bottom:0;'><span style='color:{cor_area(r['area'], mapa_aulas)};'>⬤</span> {html.escape(tema_card)}</h5>", unsafe_allow_html=True)
                        st.caption(f"Ciclo: **{r.get('ciclo','')}** | Data: **{formatar_data_br(r['data_agendada_obj'])}**")
                    with c2_card:
                        st.markdown(f"<div style='text-align:right;'><span style='font-size:11px; color:#94a3b8;'>Sua Taxa de Acertos</span><br><strong style='font-size:18px; color:{cor_pct};'>{pct_str}</strong></div>", unsafe_allow_html=True)
                        
                    with st.expander("✅ Concluir Revisão"):
                        with st.form(f"f_{r['id']}", clear_on_submit=True):
                            col1, col2, col3 = st.columns(3)
                            q = col1.number_input("Questões Feitas", 0)
                            e = col2.number_input("Erros", 0)
                            f = col3.number_input("Flashcards Lidos", 0)
                            if st.form_submit_button("Marcar Concluída", use_container_width=True):
                                if e > q:
                                    st.error("O número de erros não pode ser maior que o de questões feitas.")
                                else:
                                    db_update("revisoes", "revisoes", r['id'], {"status": "Concluída", "questoes_feitas": q, "erros": e, "acertos": q-e, "flashcards_feitas": f, "data_conclusao": get_agora().strftime("%Y-%m-%d %H:%M:%S")})
                                    # A próxima revisão nasce da % desta revisão; sem questões, usa a última % conhecida do tema.
                                    pct_base = ((q - e) / q * 100) if q > 0 else (safe_float(r.get('percentual')) if r.get('percentual') is not None else None)
                                    if pct_base is None and desempenho_por_tema.get(limpar_texto(r['tema'])):
                                        _d = desempenho_por_tema[limpar_texto(r['tema'])]
                                        pct_base = _d['ac'] / (_d['ac'] + _d['er']) * 100 if (_d['ac'] + _d['er']) else None
                                    if pct_base is not None:
                                        prox = agendar_revisao_por_acerto(r.get('area'), r['tema'], pct_base, hoje, degrau_atual=r.get('degrau'), manter_degrau=(q == 0))
                                        st.toast(f"Concluída. {prox['ciclo']}: próxima em {formatar_data_br(prox['data_agendada'])}", icon="✅")
                                    else:
                                        st.toast("Revisão concluída. Informe as questões feitas para planejar a próxima.", icon="✅")
                                    st.rerun()

            if len(lista_pendentes) > _lim_ag:
                if st.button(f"Mostrar mais ({len(lista_pendentes) - _lim_ag} restantes)", key="ag_mais", use_container_width=True):
                    st.session_state["ag_lim"] = _lim_ag + 20
                    st.rerun()

        if _sec_agenda == "Histórico":
            conc_docs = [d for d in dados_revisoes if str(d.get('status', '')).lower() in ["concluída", "concluida"]]
            if conc_docs:
                dados_h = []
                for d in conc_docs:
                    tema = d.get('tema') or mapa_aulas.get(str(d.get('aula_id', '')).strip(), {}).get('tema', 'Sem título')
                    tema = limpar_texto(tema)
                    acertos, erros, questoes = safe_int(d.get('acertos')), safe_int(d.get('erros')), safe_int(d.get('questoes_feitas'))
                    if questoes == 0 and (acertos > 0 or erros > 0): questoes = acertos + erros
                    dados_h.append({"ID": d['id'], "Conclusão": d.get('data_conclusao'), "Tema": tema, "Ciclo": d.get('ciclo'), "Questões": questoes, "Acertos": acertos, "Erros": erros, "Cards": safe_int(d.get('flashcards_feitas'))})
                
                df_h = pd.DataFrame(dados_h)
                df_h['Conclusão_dt'] = pd.to_datetime(df_h['Conclusão'], errors='coerce')
                df_h = df_h.dropna(subset=['Conclusão_dt']) 
                
                if not df_h.empty:
                    df_ag = df_h.groupby("Conclusão_dt")[['Acertos', 'Erros', 'Cards']].sum().reset_index()
                    df_ag["Data"] = df_ag["Conclusão_dt"].dt.strftime('%d/%m/%Y')
                    c1g, c2g = st.columns(2)
                    
                    modo_grafico_font = "#f8fafc" if st.session_state.get('user_settings', {}).get('tema_modo', 'Escuro') == 'Escuro' else "#0f172a"
                    
                    with c1g: 
                        fig1 = px.bar(df_ag, x="Data", y=["Acertos", "Erros"], barmode="group", color_discrete_map={"Acertos":tokens()["b_verde"], "Erros":tokens()["b_vermelho"]})
                        fig1.update_layout(paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)", font_color=modo_grafico_font, margin=dict(t=0, b=0, l=0, r=0))
                        rp_plot(fig1, use_container_width=True, config={'displayModeBar': False, 'displaylogo': False, 'responsive': True}, theme=None)
                    with c2g: 
                        fig2 = px.bar(df_ag, x="Data", y="Cards", color_discrete_sequence=[tokens()["brand"]])
                        fig2.update_layout(paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)", font_color=modo_grafico_font, margin=dict(t=0, b=0, l=0, r=0))
                        rp_plot(fig2, use_container_width=True, config={'displayModeBar': False, 'displaylogo': False, 'responsive': True}, theme=None)
                    
                    df_h["Data"] = df_h["Conclusão_dt"].dt.strftime('%d/%m/%Y')
                    df_h = df_h.sort_values(by="Conclusão_dt", ascending=False)
                    st.markdown("### Detalhamento Diário por Matéria")
                    rp_tabela(df_h[["Data", "Tema", "Ciclo", "Questões", "Acertos", "Erros", "Cards"]])
                    
                    st.divider()
                    with st.expander("⏪ Desfazer Revisão (Voltar para Pendente)"):
                        opcoes_desfazer = {}
                        for _, row in df_h.iterrows():
                            opcoes_desfazer[f"{row['Tema']} - {row['Ciclo']} (Feita em: {row['Data']})"] = row['ID']
                        if opcoes_desfazer:
                            rev_selecionada = st.selectbox("Selecione a revisão para desfazer:", list(opcoes_desfazer.keys()))
                            if st.button("Desfazer Conclusão e Voltar para Pendente", use_container_width=True):
                                id_desf = opcoes_desfazer[rev_selecionada]
                                alvo_desf = next((x for x in dados_revisoes if str(x.get("id")) == str(id_desf)), {})
                                # A conclusão tinha criado a PRÓXIMA revisão do tema; sem apagar, o tema ficava duplicado na agenda.
                                tema_desf = limpar_texto(alvo_desf.get("tema")).casefold()
                                proximas_desf = [x for x in dados_revisoes if str(x.get("id")) != str(id_desf) and x.get("id")
                                                 and str(x.get("status", "")).lower() in ("pendente", "pendentes")
                                                 and limpar_texto(x.get("tema")).casefold() == tema_desf]
                                for x in proximas_desf:
                                    db_delete("revisoes", "revisoes", str(x["id"]))
                                db_update("revisoes", "revisoes", id_desf, {"status": "Pendente", "questoes_feitas": 0, "erros": 0, "acertos": 0, "flashcards_feitas": 0, "data_conclusao": None})
                                st.toast("Revisão desfeita!", icon="⏪")
                                st.rerun()

    elif menu == "⚙️ Configurações":
        with st.form("form_plano_revisoes"):
            st.markdown("**Planejamento das revisões**")
            st.caption("Com a data da prova, os intervalos ficam no máximo em 30 dias nos últimos 2 meses e nenhuma revisão cai depois da prova. O limite diário empurra o excedente para o próximo dia livre.")
            _prova_atual = user_settings.get("data_prova")
            c_pv1, c_pv2 = st.columns(2)
            tem_prova = c_pv1.checkbox("Definir data da prova", value=bool(_prova_atual))
            data_prova_in = c_pv1.date_input("Data da prova", value=parse_data(_prova_atual) if _prova_atual else hoje + timedelta(days=180), format="DD/MM/YYYY")
            limite_in = c_pv2.number_input("Limite de revisões por dia (0 = sem limite)", min_value=0, max_value=200, value=safe_int(user_settings.get("limite_revisoes_dia")))
            if st.form_submit_button("Salvar planejamento"):
                upd_plano = {"data_prova": str(data_prova_in) if tem_prova else None, "limite_revisoes_dia": int(limite_in)}
                db.collection("usuarios").document(u_id).update(upd_plano)
                st.session_state.user_settings.update(upd_plano)
                st.toast("Planejamento salvo.", icon="✅")
        st.button("Instalar como aplicativo no celular ou computador", key="cfg_instalar", on_click=_selecionar_menu, args=("📱 Instalar App",))
        uf = st.file_uploader("Foto de Perfil", type=['jpg', 'png'])
        if uf and st.button("Confirmar Foto", use_container_width=True):
            b64_img = otimizar_imagem_para_api(uf, max_size=320)  # foto grande estourava o limite de 1 MiB do documento
            db.collection("usuarios").document(u_id).update({"foto_perfil_b64": b64_img})
            st.session_state.user_settings["foto_perfil_b64"] = b64_img
            st.rerun()

        st.divider()
        st.subheader("Integração gratuita com Telegram")
        st.caption("Vincule sua conta para consultar revisões pelo Telegram. O bot não precisa da sua senha do Residência PRO.")
        chat_telegram_atual = user_settings.get("telegram_chat_id")
        if chat_telegram_atual:
            st.success("Telegram vinculado a esta conta.")
            if st.button("Desvincular Telegram", key="telegram_desvincular", use_container_width=True):
                # Remove também os registros de unicidade usados pelo Worker multiusuário.
                try:
                    db.collection("telegram_links").document(str(chat_telegram_atual)).delete()
                    db.collection("telegram_user_links").document(str(u_id)).delete()
                except Exception as erro_desvincular_telegram:
                    mostrar_erro("Telegram", erro_desvincular_telegram)
                    st.stop()
                db.collection("usuarios").document(u_id).update({
                    "telegram_chat_id": firestore.DELETE_FIELD,
                    "telegram_link_code": firestore.DELETE_FIELD,
                    "telegram_link_expira_em": firestore.DELETE_FIELD,
                })
                st.session_state.user_settings.pop("telegram_chat_id", None)
                st.session_state.user_settings.pop("telegram_link_code", None)
                st.session_state.user_settings.pop("telegram_link_expira_em", None)
                st.success("Telegram desvinculado.")
                st.rerun()
        else:
            codigo_existente = str(user_settings.get("telegram_link_code", "") or "")
            expira_existente = str(user_settings.get("telegram_link_expira_em", "") or "")
            codigo_valido = False
            if codigo_existente and expira_existente:
                try:
                    codigo_valido = datetime.fromisoformat(expira_existente) > datetime.now(timezone.utc)
                except Exception:
                    codigo_valido = False
            if codigo_valido:
                st.info(f"Seu código de vinculação: **{codigo_existente}**\n\nNo Telegram, abra seu bot e envie: `/link {codigo_existente}`. O código expira em 15 minutos.")
            if st.button("Gerar código de vinculação" if not codigo_valido else "♻️ Gerar novo código", key="telegram_gerar_codigo", use_container_width=True):
                codigo_telegram_novo = uuid.uuid4().hex[:8].upper()
                expira_telegram = (datetime.now(timezone.utc) + timedelta(minutes=15)).isoformat()
                db.collection("usuarios").document(u_id).update({
                    "telegram_link_code": codigo_telegram_novo,
                    "telegram_link_expira_em": expira_telegram,
                })
                st.session_state.user_settings["telegram_link_code"] = codigo_telegram_novo
                st.session_state.user_settings["telegram_link_expira_em"] = expira_telegram
                st.rerun()
        st.caption("Comandos do bot: /hoje, /amanha, /semana (ou /proximas), /atrasadas e /desvincular. Revisões concluídas pelo Telegram aparecem aqui após tocar em “🔄 Sincronizar dados” na barra lateral.")

        with st.form("tema_form"):
            st.markdown("**Aparência**")
            ap1, ap2 = st.columns(2)
            mo = ap1.radio("Tema", ["Escuro", "Claro"], index=0 if user_settings.get("tema_modo", "Escuro") == "Escuro" else 1, horizontal=True)
            acentos_opc = list(ACENTOS)
            cor_d = ap2.radio("Cor de destaque", acentos_opc, horizontal=True,
                              index=acentos_opc.index(user_settings.get("cor_destaque", "Azul")) if user_settings.get("cor_destaque", "Azul") in acentos_opc else 0)
            st.markdown("".join(f"<span class='rp12-tag' style='background:{_hex_rgba(ACENTOS[a][0], .16)};color:{ACENTOS[a][0]};margin-right:6px'>● {a}</span>" for a in acentos_opc),
                        unsafe_allow_html=True)
            if st.form_submit_button("Aplicar aparência", use_container_width=True, type="primary"):
                db.collection("usuarios").document(u_id).update({"tema_modo": mo, "cor_destaque": cor_d})
                st.session_state.user_settings["tema_modo"] = mo
                st.session_state.user_settings["cor_destaque"] = cor_d
                st.rerun()

    elif is_super_admin(st.session_state.user_nome) and menu == "👑 Admin":
        try:
            usuarios_todos = db.collection("usuarios").get()
            try:
                _tem_admin_ids = bool(st.secrets.get("ADMIN_IDS"))
            except Exception:
                _tem_admin_ids = False
            if not _tem_admin_ids:
                st.warning("Segurança: o acesso de administrador está sendo concedido pelo NOME da conta. "
                           "Para fixar pelo ID (ninguém consegue se passar por você criando outro nome parecido), "
                           f"adicione nos Secrets do Streamlit:  ADMIN_IDS = \"{u_id}\"")
            st.write(f"**Contas Ativas:** {len(usuarios_todos)}")
            df_u = pd.DataFrame([{"ID Nuvem": u.id, "Nome": u.to_dict().get('nome')} for u in usuarios_todos], columns=["ID Nuvem", "Nome"])
            rp_tabela(df_u[["Nome"]])
            
            c1, c2, c3 = st.columns(3)
            with c1:
                edit_u = st.selectbox("Alterar Nome:", [f"{u.id} | {u.to_dict().get('nome')}" for u in usuarios_todos])
                nn = st.text_input("Novo Nome")
                if st.button("Mudar Nome", use_container_width=True) and nn.strip():
                    if any(_nome_chave(u.to_dict().get("nome")) == _nome_chave(nn) and u.id != edit_u.split(" | ")[0] for u in usuarios_todos):
                        st.error("Já existe uma conta com esse nome.")
                    else:
                        db.collection("usuarios").document(edit_u.split(" | ")[0]).update({"nome": nn.strip()}); invalidar_cache(); st.rerun()
            with c2:
                res_u = st.selectbox("Reset de Senha:", [f"{u.id} | {u.to_dict().get('nome')}" for u in usuarios_todos])
                ns = st.text_input("Nova Senha")
                if st.button("Forçar Nova Senha", use_container_width=True):
                    if problema_senha(ns.strip()): st.error(problema_senha(ns.strip()))
                    else:
                        db.collection("usuarios").document(res_u.split(" | ")[0]).update({
                            "senha": hash_senha(ns.strip()), "falhas_login": 0, "bloqueado_ate": None,
                            "token_sessao": None, "token_sessao_hash": None, "token_expira": None})
                        invalidar_cache(); st.success("Senha redefinida. As sessões salvas dessa conta foram encerradas.")
            with c3:
                del_u = st.selectbox("Banir:", [f"{u.id} | {u.to_dict().get('nome')}" for u in usuarios_todos])
                conf_del = st.checkbox("Confirmo: apagar a conta e todos os dados dela (não dá para desfazer)", key="adm_conf_del")
                if st.button("Apagar Conta", use_container_width=True, disabled=not conf_del):
                    uid = del_u.split(" | ")[0]
                    if uid != u_id:
                        for col in ["aulas", "revisoes", "flashcards", "questoes_sessoes", "simulados", "focus_sessoes", "materiais", "cronogramas", "anotacoes", "questoes_hiit", "revisoes_hiit", "anotacoes_hiit", "flashcards_hiit", "anotacoes_imagens", "anotacoes_imagens_hiit", "materiais_arquivos", "questoes_extensivo", "revisoes_extensivo", "simulados_provas", "simulados_imagens", "simulados_partes"]:
                            for doc in db.collection(col).where(filter=FieldFilter("usuario_id", "==", uid)).get(): db.collection(col).document(doc.id).delete()
                        for doc in db.collection("revisoes_finais").where(filter=FieldFilter("usuario_id", "==", uid)).get(): db.collection("revisoes_finais").document(doc.id).delete()
                        try:
                            _doc_banido = db.collection("usuarios").document(uid).get().to_dict() or {}
                            if _doc_banido.get("telegram_chat_id"): db.collection("telegram_links").document(str(_doc_banido["telegram_chat_id"])).delete()
                            db.collection("telegram_user_links").document(uid).delete()
                        except Exception:
                            pass
                        db.collection("usuarios").document(uid).delete(); invalidar_cache(); st.rerun()
                    else: st.warning("Você não pode banir a si mesmo.")
            
            st.divider()
            st.subheader("Exportação de Backup em Nuvem")
            if st.button("Baixar Dados (JSON)"):
                with st.spinner("Coletando tudo..."):
                    backup_data = {colecao: {d.id: d.to_dict() for d in db.collection(colecao).get()} for colecao in ["usuarios", "aulas", "revisoes", "flashcards", "questoes_sessoes", "simulados", "cronogramas", "anotacoes", "questoes_hiit", "revisoes_hiit", "anotacoes_hiit", "flashcards_hiit", "revisoes_finais", "focus_sessoes", "materiais", "questoes_extensivo", "revisoes_extensivo", "simulados_provas", "simulados_partes"]}
                    st.download_button(label="📥 Baixar snapshot_nuvem.json", data=json.dumps(backup_data, default=str, indent=4), file_name="snapshot_nuvem.json", mime="application/json")
        except Exception as e:
            mostrar_erro("Admin", e)
