"""Estilos globales y pequeños componentes visuales reutilizables."""
from __future__ import annotations

import html
import inspect

import streamlit as st

PALETA = {
    "indigo": "#4F46E5",
    "cielo": "#0EA5E9",
    "verde": "#10B981",
    "ambar": "#F59E0B",
    "rojo": "#EF4444",
    "violeta": "#8B5CF6",
}
TEMA_CLARO = "Claro (actual)"
TEMA_MIDNIGHT = "Midnight Pro"
TEMAS = (TEMA_CLARO, TEMA_MIDNIGHT)
PALETA_MIDNIGHT = {
    "indigo": "#3B82F6",
    "cielo": "#3B82F6",
    "verde": "#34D399",
    "ambar": "#FBBF24",
    "rojo": "#F87171",
    "violeta": "#8B5CF6",
    "blue": "#3B82F6",
    "green": "#34D399",
    "orange": "#FBBF24",
    "red": "#F87171",
}


def pestañas_con_carga_diferida(etiquetas: list[str], key: str):
    """Activa el renderizado de la pestaña seleccionada cuando Streamlit lo admite."""
    try:
        admite_estado = "on_change" in inspect.signature(st.tabs).parameters
    except (TypeError, ValueError):
        admite_estado = False
    if admite_estado:
        return st.tabs(etiquetas, key=key, on_change="rerun"), True
    return st.tabs(etiquetas), False

CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&display=swap');

.stApp, .stApp p, .stApp label, .stApp li, .stApp input, .stApp textarea, .stApp button,
.stApp h1, .stApp h2, .stApp h3 { font-family: 'Inter', 'Segoe UI', system-ui, sans-serif; }

.block-container { padding-top: 1.4rem; padding-bottom: 3rem; max-width: 1500px; }
footer { visibility: hidden; }
header[data-testid="stHeader"] { background: transparent; }

/* ---------- Encabezado ---------- */
.hero {
    background: linear-gradient(120deg, #312E81 0%, #4F46E5 55%, #0EA5E9 130%);
    border-radius: 20px; padding: 26px 32px; margin-bottom: 18px;
    display: flex; justify-content: space-between; align-items: center; gap: 16px; flex-wrap: wrap;
    box-shadow: 0 14px 30px -14px rgba(79, 70, 229, .6);
}
.hero-t { font-size: 1.9rem; font-weight: 800; letter-spacing: -.02em; color: #fff !important; line-height: 1.15; }
.hero-s { margin-top: 6px; font-size: .95rem; color: rgba(255,255,255,.85) !important; }
.chips { display: flex; gap: 8px; flex-wrap: wrap; }
.chip {
    background: rgba(255,255,255,.16); border: 1px solid rgba(255,255,255,.30);
    color: #fff !important; border-radius: 999px; padding: 6px 14px;
    font-size: .8rem; font-weight: 600; white-space: nowrap;
}

/* ---------- Pestañas ---------- */
.stTabs [data-baseweb="tab-list"] {
    gap: 6px; background: #fff; padding: 6px; border-radius: 14px;
    border: 1px solid #E8EAF0; width: fit-content; box-shadow: 0 1px 2px rgba(16,24,40,.04);
}
.stTabs [data-baseweb="tab"] {
    height: 42px; padding: 0 22px; border-radius: 10px; background: transparent;
}
.stTabs [data-baseweb="tab"] p { font-size: .95rem; font-weight: 600; color: #475569; margin: 0; }
.stTabs [aria-selected="true"] { background: #4F46E5 !important; }
.stTabs [aria-selected="true"] p { color: #fff !important; }
.stTabs [data-baseweb="tab-highlight"], .stTabs [data-baseweb="tab-border"] { display: none; }
.stTabs [data-baseweb="tab-panel"] { padding-top: 1.1rem; }

/* ---------- Alerta de rotura (misma línea que las pestañas) ---------- */
.st-key-tabs_wrap { position: relative; }
div[class*="st-key-alerta_stock_"] { position: absolute; top: -3px; right: 0; z-index: 20; width: auto !important; }
div[class*="st-key-alerta_stock_"] [data-testid="stElementContainer"],
div[class*="st-key-alerta_stock_"] [data-testid="element-container"] { width: auto !important; }
div[class*="st-key-alerta_stock_"] button {
    height: 56px; padding: 0 20px 0 16px; border-radius: 14px; gap: 6px;
    background: #fff; border: 1px solid #E8EAF0; box-shadow: 0 1px 2px rgba(16,24,40,.04);
    transition: transform .2s ease, box-shadow .2s ease;
}
div[class*="st-key-alerta_stock_"] button p { font-size: .95rem; font-weight: 700; margin: 0; }
div[class*="st-key-alerta_stock_"] button:hover { transform: translateY(-1px); }
div[class*="st-key-alerta_stock_"] button, div[class*="st-key-alerta_stock_"] button * { color: #64748B !important; }
.st-key-alerta_stock_rojo button {
    background: #FEF2F2 !important; border-color: #FCA5A5 !important;
    animation: alertaAnillo 2.2s ease-out infinite;
}
.st-key-alerta_stock_rojo button, .st-key-alerta_stock_rojo button * { color: #B91C1C !important; }
.st-key-alerta_stock_rojo button [data-testid="stIconMaterial"] { animation: alertaLatido 1.4s ease-in-out infinite; }
.st-key-alerta_stock_ok button { background: #ECFDF5 !important; border-color: #A7F3D0 !important; }
.st-key-alerta_stock_ok button, .st-key-alerta_stock_ok button * { color: #047857 !important; }
@keyframes alertaAnillo {
    0% { box-shadow: 0 0 0 0 rgba(239, 68, 68, .35); }
    70%, 100% { box-shadow: 0 0 0 10px rgba(239, 68, 68, 0); }
}
@keyframes alertaLatido { 0%, 100% { transform: scale(1); } 50% { transform: scale(1.22); } }
@media (max-width: 900px) {
    .st-key-tabs_wrap [data-baseweb="tab-list"] { max-width: calc(100% - 64px); overflow-x: auto; }
    div[class*="st-key-alerta_stock_"] button { padding: 0 14px; }
}
@media (prefers-reduced-motion: reduce) {
    .st-key-alerta_stock_rojo button, .st-key-alerta_stock_rojo button [data-testid="stIconMaterial"] { animation: none !important; }
}


/* ---------- Pestaña En vivo: identidad roja independiente ---------- */
.stTabs [data-baseweb="tab"]:nth-child(5) { border: 1px solid #FECACA; }
.stTabs [data-baseweb="tab"]:nth-child(5) p { color: #B91C1C; }
.stTabs [data-baseweb="tab"]:nth-child(5)[aria-selected="true"],
.stTabs [data-baseweb="tab"]:nth-child(5):has(+ [aria-selected="true"]) {
    background: #DC2626 !important;
}
.stTabs [data-baseweb="tab"]:nth-child(5)[aria-selected="true"] p { color: #fff !important; }
.live-header {
    display:flex; align-items:center; justify-content:space-between; gap:12px;
    padding:13px 17px; margin:2px 0 12px; border:1px solid #FCA5A5;
    border-radius:14px; background:linear-gradient(100deg,#FFF1F2,#FFF7F7);
    color:#991B1B; font-weight:800; letter-spacing:.04em;
}
.live-dot {
    display:inline-block; width:9px; height:9px; border-radius:50%;
    background:#DC2626; margin-right:9px; box-shadow:0 0 0 0 rgba(220,38,38,.45);
    animation:livePulse 1.8s infinite;
}
.live-badge {
    border-radius:999px; padding:4px 10px; background:#FEE2E2;
    color:#B91C1C; font-size:.72rem; font-weight:800;
}
@keyframes livePulse {
    0% { box-shadow:0 0 0 0 rgba(220,38,38,.42); }
    70% { box-shadow:0 0 0 9px rgba(220,38,38,0); }
    100% { box-shadow:0 0 0 0 rgba(220,38,38,0); }
}
@media (prefers-reduced-motion: reduce) { .live-dot { animation:none; } }

/* ---------- Tarjetas (st.container con key "card_*") ---------- */
div[class*="st-key-card_"] {
    background: #fff; border: 1px solid #E8EAF0; border-radius: 16px;
    padding: 18px 20px; box-shadow: 0 1px 2px rgba(16,24,40,.04); gap: .7rem;
}
div[class*="st-key-card_compras_valor_proveedor"] { min-height: 500px; }
.sec-t { font-size: 1.02rem; font-weight: 700; color: #0F172A; letter-spacing: -.01em; }
.sec-s { font-size: .82rem; color: #64748B; margin-top: 2px; }

/* Más aire entre el subtítulo y el gráfico en las tarjetas de dona (Estado del stock y Procedencia) */
.st-key-card_estado [data-testid="stElementContainer"]:has([data-testid="stVegaLiteChart"]),
.st-key-card_proc [data-testid="stElementContainer"]:has([data-testid="stVegaLiteChart"]),
.st-key-card_estado [data-testid="element-container"]:has([data-testid="stVegaLiteChart"]),
.st-key-card_proc [data-testid="element-container"]:has([data-testid="stVegaLiteChart"]) { padding-top: 22px; }

/* ---------- KPIs ---------- */
.kpi {
    background: #fff; border: 1px solid #E8EAF0; border-radius: 16px; padding: 16px 18px 15px;
    box-shadow: 0 1px 2px rgba(16,24,40,.04); position: relative; overflow: hidden; height: 100%;
}
.kpi::before { content: ""; position: absolute; left: 0; top: 0; bottom: 0; width: 4px; background: var(--tono); }
.kpi .i {
    position: absolute; right: 14px; top: 13px; width: 36px; height: 36px; border-radius: 10px;
    display: flex; align-items: center; justify-content: center; font-size: 1.05rem;
    background: color-mix(in srgb, var(--tono) 14%, white);
}
.kpi .t { font-size: .74rem; font-weight: 700; color: #64748B; text-transform: uppercase; letter-spacing: .05em; padding-right: 44px; }
.kpi .v { font-size: 1.7rem; font-weight: 800; color: #0F172A; letter-spacing: -.02em; margin-top: 8px; line-height: 1.1; }
.kpi .d { font-size: .8rem; color: #64748B; margin-top: 6px; }

/* ---------- Estados vacíos y avisos ---------- */
.vacio {
    text-align: center; padding: 38px 20px; border: 2px dashed #C7D2FE; border-radius: 18px;
    background: linear-gradient(180deg, #F8F9FF 0%, #EEF2FF 100%);
}
.vacio .vi { font-size: 2.4rem; }
.vacio .vt { font-size: 1.15rem; font-weight: 700; color: #1E1B4B; margin-top: 6px; }
.vacio .vp { color: #475569; margin: 6px auto 0; max-width: 560px; font-size: .92rem; }
.aviso {
    background: #F8FAFC; border: 1px dashed #CBD5E1; color: #64748B; border-radius: 12px;
    padding: 14px 16px; font-size: .85rem; text-align: center;
}

/* ---------- Controles ---------- */
.stButton > button, .stDownloadButton > button { border-radius: 10px; font-weight: 600; }
[data-testid="stFileUploaderDropzone"] { border-radius: 14px; border: 2px dashed #C7D2FE; background: #F5F7FF; }
[data-baseweb="input"], [data-baseweb="select"] > div, [data-baseweb="textarea"] { border-radius: 10px; }
</style>
"""

CSS_MIDNIGHT = """
<style>
:root { color-scheme: dark; }
body, .stApp, [data-testid="stAppViewContainer"], [data-testid="stMain"],
[data-testid="stMainBlockContainer"] {
    background-color: #0B1120 !important; color: #F8FAFC;
}
header[data-testid="stHeader"] { background: rgba(11,17,32,.94) !important; }
[data-testid="stSidebar"], [data-testid="stSidebar"] > div:first-child {
    background-color: #111827 !important; color: #F8FAFC;
}
.stApp :is(p, label, li, h1, h2, h3, h4, h5, h6) { color: #F8FAFC; }
.block-container { color: #F8FAFC; }
[data-testid="stCaptionContainer"], [data-testid="stCaptionContainer"] p,
.stApp .sec-s { color: #94A3B8 !important; }

.hero {
    background: linear-gradient(120deg, #151F32 0%, #1E3A8A 72%, #3B82F6 145%);
    box-shadow: 0 14px 30px -14px rgba(59,130,246,.45);
}
.hero-t { color: #F8FAFC !important; }
.hero-s { color: #CBD5E1 !important; }

.stTabs [data-baseweb="tab-list"] {
    background: #111827; border-color: #263449; box-shadow: none;
}
.stTabs [data-baseweb="tab"] p { color: #94A3B8; }
.stTabs [data-baseweb="tab"]:nth-child(5) { border-color: #263449; }
.stTabs [data-baseweb="tab"]:nth-child(5) p { color: #94A3B8; }
.stTabs [data-baseweb="tab"]:nth-child(5)[aria-selected="true"] { background: #3B82F6 !important; }
.stTabs [data-baseweb="tab"]:nth-child(5):has(+ [aria-selected="true"]) { background: transparent !important; }
.stTabs [data-baseweb="tab"][aria-selected="true"],
.stTabs [data-baseweb="tab"][aria-selected="true"] p { color: #F8FAFC !important; }
.stTabs [data-baseweb="tab"][aria-selected="true"] { background: #3B82F6 !important; }

div[class*="st-key-card_"] {
    background: #151F32; border-color: #263449; box-shadow: 0 1px 3px rgba(0,0,0,.2);
}
.sec-t, .kpi .v { color: #F8FAFC; }
.sec-s, .kpi .t, .kpi .d { color: #94A3B8; }
.kpi { background: #151F32; border-color: #263449; box-shadow: 0 1px 3px rgba(0,0,0,.2); }
.kpi .i { background: color-mix(in srgb, var(--tono) 18%, #151F32); }
.vacio { background: linear-gradient(180deg, #151F32 0%, #111827 100%); border-color: #263449; }
.vacio .vt { color: #F8FAFC; }
.vacio .vp, .aviso { color: #94A3B8; }
.aviso { background: #151F32; border-color: #263449; }

.stButton > button, .stDownloadButton > button {
    background: #151F32; color: #F8FAFC; border-color: #263449;
}
.stButton > button:hover, .stDownloadButton > button:hover {
    color: #F8FAFC; border-color: #3B82F6;
}
.stButton > button[kind="primary"], .stFormSubmitButton > button[kind="primary"] {
    background: #3B82F6; color: #F8FAFC; border-color: #3B82F6;
}
[data-baseweb="select"] > div, [data-baseweb="input"] > div,
[data-baseweb="textarea"], input, textarea {
    background-color: #151F32 !important; border-color: #263449 !important; color: #F8FAFC !important;
}
[data-baseweb="select"] *, [data-baseweb="input"] input, [data-baseweb="textarea"] *,
input, textarea { color: #F8FAFC !important; }
input::placeholder, textarea::placeholder { color: #94A3B8 !important; opacity: 1; }
[data-baseweb="popover"], [role="listbox"], [role="option"] {
    background-color: #151F32 !important; color: #F8FAFC !important;
}
[role="option"]:hover { background-color: #263449 !important; }
[data-testid="stFileUploaderDropzone"] {
    background: #151F32; border-color: #263449; color: #94A3B8;
}
[data-testid="stAlert"] { background: #151F32; border-color: #263449; color: #F8FAFC; }
[data-testid="stAlertContentSuccess"] { color: #34D399; }
[data-testid="stAlertContentWarning"] { color: #FBBF24; }
[data-testid="stAlertContentError"] { color: #F87171; }
[data-testid="stToast"] { background: #151F32; border-color: #263449; color: #F8FAFC; }
[data-testid="stExpander"] details, [data-testid="stForm"] {
    background: #151F32; border-color: #263449;
}
[data-testid="stDataFrame"] { border-color: #263449; }

div[class*="st-key-alerta_stock_"] button {
    background: #151F32; border-color: #263449; color: #94A3B8 !important;
}
div[class*="st-key-alerta_stock_"] button * { color: #94A3B8 !important; }
.st-key-alerta_stock_rojo button { background: #3A1B24 !important; border-color: #F87171 !important; }
.st-key-alerta_stock_rojo button, .st-key-alerta_stock_rojo button * { color: #F87171 !important; }
.st-key-alerta_stock_ok button { background: #102C2A !important; border-color: #34D399 !important; }
.st-key-alerta_stock_ok button, .st-key-alerta_stock_ok button * { color: #34D399 !important; }

.live-header { background: linear-gradient(100deg, #3A1B24, #241822); border-color: #F87171; color: #F87171; }
.live-badge { background: #451A1A; color: #F87171; }
.live-header[style] { background: linear-gradient(100deg, #102C2A, #151F32) !important; border-color: #34D399 !important; color: #34D399 !important; }
.live-badge[style] { background: #102C2A !important; color: #34D399 !important; }
</style>
"""


def aplicar_estilos() -> None:
    st.markdown(CSS, unsafe_allow_html=True)
    if st.session_state.get("ui_tema") == TEMA_MIDNIGHT:
        st.markdown(CSS_MIDNIGHT, unsafe_allow_html=True)


# ------------------------------------------------------------------ componentes
def encabezado(titulo: str, subtitulo: str, chips: list[str] | None = None) -> None:
    chips_html = "".join(f'<span class="chip">{html.escape(c)}</span>' for c in (chips or []))
    chips_html = f'<div class="chips">{chips_html}</div>' if chips_html else ""
    st.markdown(
        f'<div class="hero"><div><div class="hero-t">🛒 {html.escape(titulo)}</div>'
        f'<div class="hero-s">{html.escape(subtitulo)}</div></div>'
        f'{chips_html}</div>',
        unsafe_allow_html=True,
    )


def kpi(titulo: str, valor: str, detalle: str = "", icono: str = "📦", tono: str = "indigo") -> str:
    paleta = PALETA_MIDNIGHT if st.session_state.get("ui_tema") == TEMA_MIDNIGHT else PALETA
    color = paleta.get(tono, tono)
    return (
        f'<div class="kpi" style="--tono:{color}"><div class="i">{icono}</div>'
        f'<div class="t">{html.escape(titulo)}</div><div class="v">{html.escape(str(valor))}</div>'
        f'<div class="d">{html.escape(detalle)}</div></div>'
    )


def fila_kpis(items: list[dict]) -> None:
    for col, item in zip(st.columns(len(items), gap="small"), items):
        col.markdown(kpi(**item), unsafe_allow_html=True)


def titulo_seccion(titulo: str, subtitulo: str = "") -> None:
    sub = f'<div class="sec-s">{html.escape(subtitulo)}</div>' if subtitulo else ""
    st.markdown(f'<div class="sec-t">{html.escape(titulo)}</div>{sub}', unsafe_allow_html=True)


def tarjeta(clave: str):
    """Contenedor con aspecto de tarjeta (la clave debe ser única en la página)."""
    return st.container(key=f"card_{clave}")


def estado_vacio(icono: str, titulo: str, texto: str) -> None:
    st.markdown(
        f'<div class="vacio"><div class="vi">{icono}</div><div class="vt">{html.escape(titulo)}</div>'
        f'<div class="vp">{html.escape(texto)}</div></div>',
        unsafe_allow_html=True,
    )


def aviso(texto: str) -> None:
    st.markdown(f'<div class="aviso">{html.escape(texto)}</div>', unsafe_allow_html=True)


def espacio(px: int = 8) -> None:
    st.markdown(f'<div style="height:{px}px"></div>', unsafe_allow_html=True)


def mostrar_df(df, **kwargs) -> None:
    """Tabla a todo el ancho del contenedor."""
    # Algunas versiones de Streamlit no aceptan `theme` en st.dataframe.
    kwargs.pop("theme", None)
    st.dataframe(df, width="stretch", **kwargs)
