"""Estilos globales y pequeños componentes visuales reutilizables."""
from __future__ import annotations

import base64
import html
import inspect
import mimetypes
from pathlib import Path

import streamlit as st
from streamlit.errors import StreamlitAPIException

PALETA = {
    "indigo": "#4F46E5",
    "cielo": "#0EA5E9",
    "verde": "#10B981",
    "ambar": "#F59E0B",
    "rojo": "#EF4444",
    "violeta": "#8B5CF6",
}
FONDOS_DIR = Path(__file__).resolve().parents[1] / "assets" / "fondos"
EXTENSIONES_FONDO = {".jpg", ".jpeg", ".png", ".webp"}
TEMA_CLARO = "Claro (actual)"
TEMAS = (TEMA_CLARO,)
TOKENS_TEMA = {
    TEMA_CLARO: {
        "fondo": "#FFFFFF",
        "superficie": "#FFFFFF",
        "superficie_elevada": "#FFFFFF",
        "borde": "#E8EAF0",
        "texto": "#0F172A",
        "texto_suave": "#64748B",
        "acento": "#4F46E5",
        "texto_acento": "#FFFFFF",
        "exito": "#047857",
        "aviso": "#92400E",
        "error": "#B91C1C",
        "info": "#1D4ED8",
        "fondo_error": "#FEF2F2",
        "fondo_exito": "#ECFDF5",
        "foco": "#2563EB",
        "vacio_inicio": "#F8F9FF",
        "vacio_fin": "#EEF2FF",
        "vacio_borde": "#C7D2FE",
        "uploader_fondo": "#F5F7FF",
        "uploader_borde": "#C7D2FE",
        "aviso_fondo": "#F8FAFC",
        "aviso_borde": "#CBD5E1",
        "hero_inicio": "#312E81",
        "hero_medio": "#4F46E5",
        "hero_fin": "#0EA5E9",
    },
}


def obtener_tokens_tema(tema: str | None = None) -> dict[str, str]:
    nombre = tema if tema in TOKENS_TEMA else TEMA_CLARO
    return dict(TOKENS_TEMA[nombre])


def listar_fondos() -> list[str]:
    """Devuelve los nombres de imagen disponibles en la carpeta de fondos."""
    if not FONDOS_DIR.is_dir():
        return []
    return sorted(
        (ruta.name for ruta in FONDOS_DIR.iterdir()
         if ruta.is_file() and ruta.suffix.lower() in EXTENSIONES_FONDO),
        key=str.casefold,
    )


def _ruta_fondo(nombre: str | None) -> Path | None:
    if not nombre:
        return None
    carpeta = FONDOS_DIR.resolve()
    ruta = (carpeta / nombre).resolve()
    if ruta.parent != carpeta or not ruta.is_file() or ruta.suffix.lower() not in EXTENSIONES_FONDO:
        return None
    return ruta


@st.cache_data(show_spinner=False)
def _fondo_data_uri(ruta: str, modificado_ns: int, tamano: int, mime: str) -> str:
    contenido = base64.b64encode(Path(ruta).read_bytes()).decode("ascii")
    return f"data:{mime};base64,{contenido}"


def generar_css_fondo(nombre: str | None = None, brillo: int = 100) -> str:
    """Construye el CSS del fondo elegido, con brillo independiente del contenido."""
    ruta = _ruta_fondo(nombre)
    sin_fondo = not nombre or nombre == "Sin fondo"
    if ruta is None and not sin_fondo:
        return ""
    brillo = max(40, min(160, int(brillo)))
    if ruta is None:
        if brillo == 100:
            return ""
        canal = round(255 * min(brillo, 100) / 100)
        color_fondo = f"rgb({canal}, {canal}, {canal})"
        return f'''<style>
:root:has(.ui-tema-claro) body,
:root:has(.ui-tema-claro) .stApp,
:root:has(.ui-tema-claro) [data-testid="stAppViewContainer"],
:root:has(.ui-tema-claro) header[data-testid="stHeader"] {{
    background-color: {color_fondo} !important;
}}
:root:has(.ui-tema-claro) .stApp {{ background-image: none !important; }}
:root:has(.ui-tema-claro) [data-testid="stMain"],
:root:has(.ui-tema-claro) [data-testid="stMainBlockContainer"] {{
    background-color: transparent !important;
}}
</style>'''

    stat = ruta.stat()
    mime = mimetypes.guess_type(ruta.name)[0] or "application/octet-stream"
    imagen = _fondo_data_uri(str(ruta), stat.st_mtime_ns, stat.st_size, mime)
    if brillo < 100:
        capa = f"rgba(0, 0, 0, {(100 - brillo) / 100:.3f})"
    else:
        capa = f"rgba(255, 255, 255, {(brillo - 100) / 100:.3f})"
    return f'''<style>
:root:has(.ui-tema-claro) body,
:root:has(.ui-tema-claro) .stApp,
:root:has(.ui-tema-claro) [data-testid="stAppViewContainer"] {{
    background-color: transparent !important;
}}
:root:has(.ui-tema-claro) .stApp {{
    background-image: linear-gradient({capa}, {capa}), url("{imagen}") !important;
    background-position: center center !important;
    background-repeat: no-repeat !important;
    background-size: cover, cover !important;
    background-attachment: fixed !important;
    min-height: 100vh;
    min-height: 100dvh;
}}
:root:has(.ui-tema-claro) [data-testid="stMain"],
:root:has(.ui-tema-claro) [data-testid="stMainBlockContainer"] {{
    background-color: transparent !important;
}}
</style>'''


def pestañas_con_carga_diferida(etiquetas: list[str], key: str):
    """Renderiza las pestañas una vez y deja que el navegador cambie la selección."""
    try:
        parametros = inspect.signature(st.tabs).parameters
    except (TypeError, ValueError):
        parametros = {}
    argumentos = {"key": key}
    if "default" in parametros:
        predeterminada = st.session_state.get(key)
        if predeterminada in etiquetas:
            argumentos["default"] = predeterminada
    return st.tabs(etiquetas, **argumentos), False


def rerun_fragmento() -> None:
    """Reejecuta solo el fragment actual y usa el alcance global fuera de uno."""
    try:
        st.rerun(scope="fragment")
    except StreamlitAPIException:
        st.rerun()


CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&display=swap');

.stApp, .stApp p, .stApp label, .stApp li, .stApp input, .stApp textarea, .stApp button,
.stApp h1, .stApp h2, .stApp h3 { font-family: 'Inter', 'Segoe UI', system-ui, sans-serif; }

.block-container { padding-top: 1.4rem; padding-bottom: 3rem; max-width: 1500px; }
footer { visibility: hidden; }
header[data-testid="stHeader"] { background: transparent; }
header[data-testid="stHeader"] [data-testid="stToolbar"] { visibility: hidden !important; pointer-events: none !important; }
[data-testid="stToolbarActions"], [data-testid="stAppDeployButton"],
[data-testid="stMainMenu"], [data-testid="stMainMenuButton"], [data-testid="stStatusWidget"] {
    display: none !important;
}

/* ---------- Encabezado ---------- */
.hero {
    background: linear-gradient(120deg, var(--ui-hero-inicio) 0%, var(--ui-hero-medio) 55%, var(--ui-hero-fin) 130%);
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
.stTabs [role="tablist"] {
    gap: 6px; background: var(--ui-superficie); padding: 6px; border-radius: 14px;
    border: 1px solid var(--ui-borde); width: fit-content; box-shadow: 0 1px 2px rgba(16,24,40,.04);
}
.stTabs [role="tab"] {
    height: 42px; padding: 0 22px; border-radius: 10px; background: transparent;
}
.stTabs [role="tab"] { font-size: .95rem; font-weight: 600; color: var(--ui-texto-suave); margin: 0; }
.stTabs [role="tab"][aria-selected="true"] { background: var(--ui-acento); color: var(--ui-texto-acento); }
.stTabs [role="tabpanel"] { padding-top: 1.1rem; }

/* ---------- Alerta de rotura (misma línea que las pestañas) ---------- */
.st-key-tabs_wrap { position: relative; }
div[class*="st-key-alerta_stock_"] { position: absolute; top: 13px; right: 0; z-index: 20; width: auto !important; }
div[class*="st-key-alerta_stock_"] [data-testid="stElementContainer"],
div[class*="st-key-alerta_stock_"] [data-testid="element-container"] { width: auto !important; }
div[class*="st-key-alerta_stock_"] button {
    height: 56px; padding: 0 20px 0 16px; border-radius: 14px; gap: 6px;
    background: var(--ui-superficie); border: 1px solid var(--ui-borde); box-shadow: 0 1px 2px rgba(16,24,40,.04);
    transition: transform .2s ease, box-shadow .2s ease;
}
div[class*="st-key-alerta_stock_"] button p { font-size: .95rem; font-weight: 700; margin: 0; }
div[class*="st-key-alerta_stock_"] button:hover { transform: translateY(-1px); }
div[class*="st-key-alerta_stock_"] button, div[class*="st-key-alerta_stock_"] button * { color: var(--ui-texto-suave) !important; }
.st-key-alerta_stock_rojo button {
    background: var(--ui-fondo-error) !important; border-color: var(--ui-error) !important;
    animation: alertaAnillo 2.2s ease-out infinite;
}
.st-key-alerta_stock_rojo button, .st-key-alerta_stock_rojo button * { color: var(--ui-error) !important; }
.st-key-alerta_stock_rojo button [data-testid="stIconMaterial"] { animation: alertaLatido 1.4s ease-in-out infinite; }
.st-key-alerta_stock_ok button { background: var(--ui-fondo-exito) !important; border-color: var(--ui-exito) !important; }
.st-key-alerta_stock_ok button, .st-key-alerta_stock_ok button * { color: var(--ui-exito) !important; }
@keyframes alertaAnillo {
    0% { box-shadow: 0 0 0 0 color-mix(in srgb, var(--ui-error) 35%, transparent); }
    70%, 100% { box-shadow: 0 0 0 10px color-mix(in srgb, var(--ui-error) 0%, transparent); }
}
@keyframes alertaLatido { 0%, 100% { transform: scale(1); } 50% { transform: scale(1.22); } }
@media (max-width: 900px) {
    .st-key-tabs_wrap [role="tablist"] { max-width: calc(100% - 64px); overflow-x: auto; }
    div[class*="st-key-alerta_stock_"] button { padding: 0 14px; }
}
@media (prefers-reduced-motion: reduce) {
    .st-key-alerta_stock_rojo button, .st-key-alerta_stock_rojo button [data-testid="stIconMaterial"] { animation: none !important; }
}


/* ---------- Pestaña En vivo: identidad roja independiente ---------- */
.st-key-tabs_wrap [data-testid="stTabs"] [role="tab"]:nth-of-type(4) { border: 1px solid var(--ui-error); }
.st-key-tabs_wrap [data-testid="stTabs"] [role="tab"]:nth-of-type(4) { color: var(--ui-error); }
.st-key-tabs_wrap [data-testid="stTabs"] [role="tab"]:nth-of-type(4)[aria-selected="true"] {
    background: var(--ui-error) !important; color: var(--ui-texto-acento) !important;
}
.live-header {
    display:flex; align-items:center; justify-content:space-between; gap:12px;
    padding:13px 17px; margin:2px 0 12px; border:1px solid var(--ui-error);
    border-radius:14px; background:color-mix(in srgb, var(--ui-error) 10%, var(--ui-superficie));
    color:var(--ui-error); font-weight:800; letter-spacing:.04em;
}
.live-dot {
    display:inline-block; width:9px; height:9px; border-radius:50%;
    background:var(--ui-error); margin-right:9px; box-shadow:0 0 0 0 color-mix(in srgb, var(--ui-error) 45%, transparent);
    animation:livePulse 1.8s infinite;
}
.live-badge {
    border-radius:999px; padding:4px 10px; background:color-mix(in srgb, var(--ui-error) 12%, var(--ui-superficie));
    color:var(--ui-error); font-size:.72rem; font-weight:800;
}
@keyframes livePulse {
    0% { box-shadow:0 0 0 0 color-mix(in srgb, var(--ui-error) 42%, transparent); }
    70% { box-shadow:0 0 0 9px color-mix(in srgb, var(--ui-error) 0%, transparent); }
    100% { box-shadow:0 0 0 0 color-mix(in srgb, var(--ui-error) 0%, transparent); }
}
@media (prefers-reduced-motion: reduce) { .live-dot { animation:none; } }

/* ---------- Tarjetas (st.container con key "card_*") ---------- */
div[class*="st-key-card_"] {
    background: var(--ui-superficie); border: 1px solid var(--ui-borde); border-radius: 16px;
    padding: 18px 20px; box-shadow: 0 1px 2px rgba(16,24,40,.04); gap: .7rem;
}
div[class*="st-key-card_compras_valor_proveedor"] { min-height: 500px; }
.sec-t { font-size: 1.02rem; font-weight: 700; color: var(--ui-texto); letter-spacing: -.01em; }
.sec-s { font-size: .82rem; color: var(--ui-texto-suave); margin-top: 2px; }

/* Más aire entre el subtítulo y el gráfico en las tarjetas de dona (Estado del stock y Procedencia) */
.st-key-card_estado [data-testid="stElementContainer"]:has([data-testid="stVegaLiteChart"]),
.st-key-card_proc [data-testid="stElementContainer"]:has([data-testid="stVegaLiteChart"]),
.st-key-card_estado [data-testid="element-container"]:has([data-testid="stVegaLiteChart"]),
.st-key-card_proc [data-testid="element-container"]:has([data-testid="stVegaLiteChart"]) { padding-top: 22px; }

/* ---------- KPIs ---------- */
.kpi {
    background: var(--ui-superficie); border: 1px solid var(--ui-borde); border-radius: 16px; padding: 16px 18px 15px;
    box-shadow: 0 1px 2px rgba(16,24,40,.04); position: relative; overflow: hidden; height: 100%;
}
.kpi::before { content: ""; position: absolute; left: 0; top: 0; bottom: 0; width: 4px; background: var(--tono); }
.kpi .i {
    position: absolute; right: 14px; top: 13px; width: 36px; height: 36px; border-radius: 10px;
    display: flex; align-items: center; justify-content: center; font-size: 1.05rem;
    background: color-mix(in srgb, var(--tono) 14%, var(--ui-superficie));
}
.kpi .t { font-size: .74rem; font-weight: 700; color: var(--ui-texto-suave); text-transform: uppercase; letter-spacing: .05em; padding-right: 44px; }
.kpi .v { font-size: 1.7rem; font-weight: 800; color: var(--ui-texto); letter-spacing: -.02em; margin-top: 8px; line-height: 1.1; }
.kpi .d { font-size: .8rem; color: var(--ui-texto-suave); margin-top: 6px; }

/* ---------- Estados vacíos y avisos ---------- */
.vacio {
    text-align: center; padding: 38px 20px; border: 2px dashed var(--ui-vacio-borde); border-radius: 18px;
    background: linear-gradient(180deg, var(--ui-vacio-inicio) 0%, var(--ui-vacio-fin) 100%);
}
.vacio .vi { font-size: 2.4rem; }
.vacio .vt { font-size: 1.15rem; font-weight: 700; color: var(--ui-texto); margin-top: 6px; }
.vacio .vp { color: var(--ui-texto-suave); margin: 6px auto 0; max-width: 560px; font-size: .92rem; }
.aviso {
    background: var(--ui-aviso-fondo); border: 1px dashed var(--ui-aviso-borde); color: var(--ui-texto-suave); border-radius: 12px;
    padding: 14px 16px; font-size: .85rem; text-align: center;
}

/* ---------- Controles ---------- */
[data-testid^="stBaseButton-"] { border-radius: 10px; font-weight: 600; }
[data-testid="stFileUploaderDropzone"] { border-radius: 14px; border: 2px dashed var(--ui-uploader-borde); background: var(--ui-uploader-fondo); }
[data-testid="stTextInputRootElement"], [data-testid="stTextAreaRootElement"],
[data-testid="stNumberInputContainer"], [data-testid="stDateInputField"],
[data-testid="stTimeInputTimeDisplay"] { border-radius: 10px; }
</style>
"""

def generar_css_tema(tema: str | None = None) -> str:
    """Genera una hoja de tema completa y aislada por el marcador activo."""
    nombre = tema if tema in TOKENS_TEMA else TEMA_CLARO
    clase = "ui-tema-claro"
    scope = f":root:has(.{clase})"
    tokens = obtener_tokens_tema(nombre)
    variables = {
        "--ui-fondo": "fondo",
        "--ui-superficie": "superficie",
        "--ui-superficie-elevada": "superficie_elevada",
        "--ui-borde": "borde",
        "--ui-texto": "texto",
        "--ui-texto-suave": "texto_suave",
        "--ui-acento": "acento",
        "--ui-texto-acento": "texto_acento",
        "--ui-exito": "exito",
        "--ui-aviso": "aviso",
        "--ui-error": "error",
        "--ui-info": "info",
        "--ui-fondo-error": "fondo_error",
        "--ui-fondo-exito": "fondo_exito",
        "--ui-foco": "foco",
        "--ui-vacio-inicio": "vacio_inicio",
        "--ui-vacio-fin": "vacio_fin",
        "--ui-vacio-borde": "vacio_borde",
        "--ui-uploader-fondo": "uploader_fondo",
        "--ui-uploader-borde": "uploader_borde",
        "--ui-aviso-fondo": "aviso_fondo",
        "--ui-aviso-borde": "aviso_borde",
        "--ui-hero-inicio": "hero_inicio",
        "--ui-hero-medio": "hero_medio",
        "--ui-hero-fin": "hero_fin",
    }
    propiedades = "\n".join(f"    {propiedad}: {tokens[clave]};" for propiedad, clave in variables.items())
    caption_rules = ""
    code_json_rules = ""
    return f"""<style>
{scope} {{
{propiedades}
    --ui-hover: color-mix(in srgb, var(--ui-texto) 6%, var(--ui-superficie));
    --ui-seleccion: color-mix(in srgb, var(--ui-acento) 18%, var(--ui-superficie));
    color-scheme: light;
}}
{scope} .{clase} {{ display: none !important; }}
{scope} body, {scope} .stApp, {scope} [data-testid="stAppViewContainer"],
{scope} [data-testid="stMain"], {scope} [data-testid="stMainBlockContainer"] {{
    background-color: var(--ui-fondo) !important;
    color: var(--ui-texto);
    color-scheme: light;
}}
{scope} header[data-testid="stHeader"], {scope} [data-testid="stToolbar"] {{
    background-color: var(--ui-fondo) !important;
    color: var(--ui-texto);
}}
{scope} [data-testid="stMainMenu"], {scope} [data-testid="stMainMenuButton"],
{scope} [data-testid="stAppDeployButton"], {scope} [data-testid="stToolbarActions"] {{
    background: var(--ui-superficie) !important; border-color: var(--ui-borde) !important;
    color: var(--ui-texto) !important;
}}
{scope} [data-testid="stMainMenu"] *, {scope} [data-testid="stMainMenuButton"] *,
{scope} [data-testid="stAppDeployButton"] *, {scope} [data-testid="stToolbarActions"] * {{
    color: var(--ui-texto) !important; fill: currentColor;
}}
{scope} [data-testid="stSidebar"], {scope} [data-testid="stSidebar"] > div:first-child,
{scope} [data-testid="stSidebarContent"] {{
    background-color: var(--ui-superficie-elevada) !important;
    color: var(--ui-texto);
}}
{scope} .stApp :is(p, li, h1, h2, h3, h4, h5, h6, label, small, strong, em),
{scope} [data-testid="stWidgetLabel"], {scope} [data-testid="stCaptionContainer"],
{scope} [data-testid="stCaptionContainer"] p {{ color: var(--ui-texto); }}
{caption_rules}
{scope} .stApp a, {scope} .stApp a:visited {{ color: var(--ui-info) !important; }}
{scope} .stApp .sec-s, {scope} .stApp .kpi .t, {scope} .stApp .kpi .d,
{scope} .stApp .vacio .vp, {scope} .stApp .aviso {{ color: var(--ui-texto-suave) !important; }}

/* Tarjetas y componentes propios. */
{scope} .hero {{ background: linear-gradient(120deg, var(--ui-hero-inicio), var(--ui-hero-medio) 55%, var(--ui-hero-fin)); }}
{scope} .hero-t, {scope} .hero-s, {scope} .chip {{ color: #FFFFFF !important; }}
{scope} div[class*="st-key-card_"], {scope} .kpi {{
    background-color: var(--ui-superficie) !important;
    border-color: var(--ui-borde) !important;
    color: var(--ui-texto);
}}
{scope} .vacio {{ background: linear-gradient(180deg, var(--ui-vacio-inicio), var(--ui-vacio-fin)) !important; border-color: var(--ui-vacio-borde) !important; color: var(--ui-texto); }}
{scope} .aviso {{ background: var(--ui-aviso-fondo) !important; border-color: var(--ui-aviso-borde) !important; color: var(--ui-texto-suave) !important; }}
{scope} .sec-t, {scope} .kpi .v, {scope} .vacio .vt {{ color: var(--ui-texto) !important; }}
{scope} .kpi .i {{ background: color-mix(in srgb, var(--tono) 16%, var(--ui-superficie-elevada)); }}

/* Encabezados y contenido de expanders: summary también, no solo details. */
{scope} [data-testid="stExpander"] details,
{scope} [data-testid="stExpander"] details > div,
{scope} [data-testid="stExpander"] summary,
{scope} [data-testid="stExpander"] summary * {{
    background-color: var(--ui-superficie) !important;
    border-color: var(--ui-borde) !important;
    color: var(--ui-texto) !important;
}}
{scope} [data-testid="stExpander"] summary:hover {{ background-color: var(--ui-hover) !important; }}
{scope} [data-testid="stExpander"] summary:focus-visible {{ outline: 3px solid var(--ui-foco) !important; outline-offset: 2px; }}
{scope} [data-testid="stExpander"] :is([data-testid="stExpanderIconCheck"], [data-testid="stIconMaterial"]),
{scope} [data-testid="stExpander"] svg {{ color: var(--ui-texto-suave) !important; fill: currentColor; }}

/* Pestañas principales y anidadas, con hover, selección y foco. */
{scope} [data-testid="stTabs"] [role="tablist"] {{
    background: var(--ui-superficie) !important; border-color: var(--ui-borde) !important;
}}
{scope} [data-testid="stTabs"] [role="tab"] {{
    color: var(--ui-texto-suave) !important; background: transparent;
    border-color: var(--ui-borde);
}}
{scope} [data-testid="stTabs"] [role="tab"]:hover {{ background: var(--ui-hover) !important; color: var(--ui-texto) !important; }}
{scope} [data-testid="stTabs"] [role="tab"]:focus-visible {{ outline: 3px solid var(--ui-foco) !important; outline-offset: 2px; }}
{scope} [data-testid="stTabs"] [role="tab"][aria-selected="true"] {{
    background: var(--ui-acento) !important; color: var(--ui-texto-acento) !important;
}}
{scope} [data-testid="stTabs"] [role="tab"][aria-selected="true"] * {{ color: var(--ui-texto-acento) !important; }}
{scope} .st-key-tabs_wrap [data-testid="stTabs"] [role="tab"]:nth-of-type(4) {{
    color: var(--ui-error) !important; border-color: var(--ui-error) !important;
}}
{scope} .st-key-tabs_wrap [data-testid="stTabs"] [role="tab"]:nth-of-type(4)[aria-selected="true"] {{
    background: var(--ui-error) !important;
    color: var(--ui-texto-acento) !important;
}}
{scope} [data-testid="stTabs"] [role="tabpanel"] {{ color: var(--ui-texto); }}

/* Selectbox, multiselect, controles de texto, fecha y hora. */
{scope} [data-testid="stSelectbox"], {scope} [data-testid="stMultiSelect"],
{scope} [data-testid="stTextInput"], {scope} [data-testid="stTextArea"],
{scope} [data-testid="stNumberInput"], {scope} [data-testid="stDateInput"],
{scope} [data-testid="stTimeInput"] {{ color: var(--ui-texto); }}
{scope} [data-testid="stSelectbox"] [role="combobox"],
{scope} [data-testid="stMultiSelect"] [role="combobox"],
{scope} [data-testid="stSelectbox"] [role="group"],
{scope} [data-testid="stMultiSelect"] [role="group"],
{scope} [data-testid="stTextInputRootElement"], {scope} [data-testid="stTextAreaRootElement"],
{scope} [data-testid="stNumberInputContainer"], {scope} [data-testid="stDateInputField"],
{scope} [data-testid="stTimeInputTimeDisplay"],
{scope} [data-testid="stDateInputCalendarButton"] {{
    background-color: var(--ui-superficie) !important;
    border-color: var(--ui-borde) !important;
    color: var(--ui-texto) !important;
}}
{scope} [data-testid="stSelectbox"] [role="combobox"] *,
{scope} [data-testid="stMultiSelect"] [role="combobox"] *,
{scope} [data-testid="stSelectbox"] svg, {scope} [data-testid="stMultiSelect"] svg {{
    color: var(--ui-texto-suave) !important; fill: currentColor;
}}
{scope} [data-testid="stSelectbox"] [role="group"] button[aria-label="Open"],
{scope} [data-testid="stMultiSelect"] [role="group"] button[aria-label="Open"] {{
    background: var(--ui-superficie-elevada) !important;
    border-color: var(--ui-borde) !important;
    color: var(--ui-texto-suave) !important;
}}
{scope} [data-testid="stSelectbox"] [role="group"] button[aria-label="Open"]:hover,
{scope} [data-testid="stMultiSelect"] [role="group"] button[aria-label="Open"]:hover {{
    background: var(--ui-hover) !important; color: var(--ui-texto) !important;
}}
{scope} [data-testid="stMultiSelect"] [role="group"] button[aria-label="Clear all"],
{scope} [data-testid="stMultiSelect"] [role="group"] button[aria-label^="Remove "] {{
    background: transparent !important; border-color: transparent !important;
    color: var(--ui-texto-suave) !important;
}}
{scope} [data-testid="stMultiSelect"] [role="group"] button[aria-label="Clear all"]:hover,
{scope} [data-testid="stMultiSelect"] [role="group"] button[aria-label^="Remove "]:hover {{
    background: var(--ui-hover) !important; color: var(--ui-texto) !important;
}}
{scope} [data-testid="stMultiSelectTagsContainer"] *,
{scope} [data-testid="stMultiSelect"] [role="option"][aria-selected="true"] {{
    color: var(--ui-texto) !important;
}}
{scope} [data-testid="stMultiSelect"] [role="group"],
{scope} [data-testid="stMultiSelectTagsContainer"] {{
    background: var(--ui-superficie) !important; border-color: var(--ui-borde) !important;
    color: var(--ui-texto) !important;
}}
{scope} [data-testid="stMultiSelectTagsContainer"] button[aria-label^="Remove "] {{
    background: var(--ui-acento) !important; border-color: var(--ui-acento) !important;
    color: var(--ui-texto-acento) !important;
}}
{scope} [data-testid="stMultiSelectTagsContainer"] button[aria-label^="Remove "] * {{
    color: var(--ui-texto-acento) !important; fill: currentColor;
}}
{scope} input, {scope} textarea, {scope} [data-testid="stChatInputTextArea"] {{
    background-color: var(--ui-superficie) !important;
    border-color: var(--ui-borde) !important;
    color: var(--ui-texto) !important;
    caret-color: var(--ui-acento);
}}
{scope} input::placeholder, {scope} textarea::placeholder {{ color: var(--ui-texto-suave) !important; opacity: 1; }}
{scope} [data-testid="stNumberInput"] button {{
    background: var(--ui-superficie-elevada) !important; border-color: var(--ui-borde) !important;
    color: var(--ui-texto) !important;
}}
{scope} [data-testid="stNumberInput"] button:hover,
{scope} [data-testid="stDateInputCalendarButton"]:hover {{ background: var(--ui-hover) !important; }}
{scope} [data-testid="stSelectbox"] :focus-visible,
{scope} [data-testid="stMultiSelect"] :focus-visible,
{scope} [data-testid="stTextInput"] :focus-visible,
{scope} [data-testid="stTextArea"] :focus-visible,
{scope} [data-testid="stNumberInput"] :focus-visible,
{scope} [data-testid="stDateInput"] :focus-visible,
{scope} [data-testid="stTimeInput"] :focus-visible {{ outline: 3px solid var(--ui-foco) !important; outline-offset: 1px; }}

/* Checkbox, radio, toggle y slider, incluidos los estados disabled. */
{scope} [data-testid="stCheckbox"], {scope} [data-testid="stRadio"],
{scope} [data-testid="stSlider"], {scope} [role="switch"] {{ color: var(--ui-texto); }}
{scope} [data-testid="stCheckbox"] [role="checkbox"],
{scope} [data-testid="stRadio"] [role="radio"],
{scope} [data-testid="stSlider"] [role="slider"], {scope} [role="switch"] {{
    accent-color: var(--ui-acento);
}}
{scope} [data-testid="stCheckbox"] svg, {scope} [data-testid="stRadio"] svg {{ color: var(--ui-acento); fill: currentColor; }}
{scope} [data-testid="stSlider"] [role="slider"] {{ border-color: var(--ui-acento) !important; }}
{scope} [data-testid="stCheckbox"] :disabled, {scope} [data-testid="stRadio"] :disabled,
{scope} [data-testid="stSlider"] :disabled, {scope} [role="switch"][aria-disabled="true"],
{scope} input:disabled, {scope} textarea:disabled {{
    color: var(--ui-texto-suave) !important; opacity: 1 !important;
}}

/* Uploader, botones, formularios, métricas y elementos textuales. */
{scope} [data-testid="stFileUploaderDropzone"] {{
    background: var(--ui-uploader-fondo) !important; border-color: var(--ui-uploader-borde) !important;
    color: var(--ui-texto) !important;
}}
{scope} [data-testid^="stFileUploader"] :is(button, p, span, li, svg) {{ color: var(--ui-texto) !important; }}
{scope} [data-testid^="stBaseButton-"], {scope} [data-testid="stPopoverButton"] {{
    background: var(--ui-superficie) !important; border-color: var(--ui-borde) !important;
    color: var(--ui-texto) !important;
}}
{scope} [data-testid^="stBaseButton-"]:hover, {scope} [data-testid="stPopoverButton"]:hover {{
    background: var(--ui-hover) !important; border-color: var(--ui-foco) !important;
}}
{scope} [data-testid="stBaseButton-primary"], {scope} [data-testid="stBaseButton-primaryFormSubmit"] {{
    background: var(--ui-acento) !important; border-color: var(--ui-acento) !important;
    color: var(--ui-texto-acento) !important;
}}
{scope} [data-testid="stBaseButton-primary"] *,
{scope} [data-testid="stBaseButton-primaryFormSubmit"] * {{ color: var(--ui-texto-acento) !important; }}
{scope} [data-testid="stBaseButton-primary"]:hover,
{scope} [data-testid="stBaseButton-primaryFormSubmit"]:hover {{ filter: brightness(1.08); }}
{scope} [data-testid^="stBaseButton-"]:disabled {{
    background: var(--ui-superficie-elevada) !important; border-color: var(--ui-borde) !important;
    color: var(--ui-texto-suave) !important; opacity: 1 !important;
}}
{scope} [data-testid^="stBaseLinkButton-"] {{
    background: var(--ui-superficie) !important; border-color: var(--ui-borde) !important;
    color: var(--ui-texto) !important;
}}
{scope} [data-testid^="stBaseLinkButton-"] * {{ color: var(--ui-texto) !important; }}
{scope} [data-testid="stBaseLinkButton-primary"] {{
    background: var(--ui-acento) !important; border-color: var(--ui-acento) !important;
    color: var(--ui-texto-acento) !important;
}}
{scope} [data-testid="stBaseLinkButton-primary"] * {{ color: var(--ui-texto-acento) !important; }}
{scope} [data-testid^="stBaseLinkButton-"]:hover {{ border-color: var(--ui-foco) !important; background: var(--ui-hover) !important; }}
{scope} [data-testid="stForm"], {scope} [data-testid="stVerticalBlock"]:has(> [data-testid="stElementContainer"] > [data-testid="stForm"]) {{
    background: var(--ui-superficie) !important; color: var(--ui-texto);
    border-color: var(--ui-borde) !important;
}}
{scope} [data-testid="stVerticalBlock"] {{ border-color: var(--ui-borde) !important; }}
{scope} [data-testid="stMetric"] {{ background: var(--ui-superficie); color: var(--ui-texto); }}
{scope} [data-testid="stMetricLabel"], {scope} [data-testid="stMetricDelta"] {{ color: var(--ui-texto-suave) !important; }}
{scope} [data-testid="stMetricValue"] {{ color: var(--ui-texto) !important; }}
{scope} [data-testid="stMetricDelta"] {{
    background: var(--ui-superficie-elevada) !important;
    color: var(--ui-texto-suave) !important;
}}
{scope} [data-testid="stMetricDelta"]:has([data-testid="stMetricDeltaIcon-Up"]) {{
    background: var(--ui-fondo-exito) !important; color: var(--ui-exito) !important;
}}
{scope} [data-testid="stMetricDelta"]:has([data-testid="stMetricDeltaIcon-Down"]) {{
    background: var(--ui-fondo-error) !important; color: var(--ui-error) !important;
}}
{scope} [data-testid="stMetricDelta"] * {{ color: inherit !important; fill: currentColor; }}
{scope} .stApp hr, {scope} [data-testid="stDivider"] {{ border-color: var(--ui-borde) !important; }}
{scope} [data-testid="stHeading"] *, {scope} [data-testid="stMarkdownContainer"] {{ color: inherit; }}

/* Tablas HTML y canvas de Glide Data Grid. */
{scope} [data-testid="stTable"], {scope} [data-testid="stTableStyledTable"],
{scope} [data-testid="stTableStyledTable"] table {{
    background: var(--ui-superficie) !important; color: var(--ui-texto) !important;
    border-color: var(--ui-borde) !important; color-scheme: light;
}}
{scope} [data-testid="stTableStyledTable"] th {{ background: var(--ui-superficie-elevada) !important; color: var(--ui-texto) !important; }}
{scope} [data-testid="stTableStyledTable"] td {{ color: var(--ui-texto) !important; border-color: var(--ui-borde) !important; }}
{scope} [data-testid="stDataFrame"] {{
    color-scheme: light;
    border-color: var(--ui-borde) !important;
}}
{scope} [data-testid="data-grid-canvas"] {{
    filter: none;
}}
{scope} pre, {scope} [data-testid="stCode"], {scope} [data-testid="stJson"] {{
    background: var(--ui-superficie-elevada) !important; border-color: var(--ui-borde) !important;
    color: var(--ui-texto) !important; color-scheme: light;
}}
{code_json_rules}

/* Alertas, toast, spinner, progreso y estado. */
{scope} [data-testid="stAlert"], {scope} [data-testid="stAlertContainer"],
{scope} [data-testid="stToast"], {scope} [data-testid="stToastContainer"],
{scope} [role="status"] {{
    background-color: var(--ui-superficie) !important; border-color: var(--ui-borde) !important;
    color: var(--ui-texto) !important;
}}
{scope} [data-testid="stAlertContentInfo"] {{ color: var(--ui-info) !important; }}
{scope} [data-testid="stAlertContentSuccess"] {{ color: var(--ui-exito) !important; }}
{scope} [data-testid="stAlertContentWarning"] {{ color: var(--ui-aviso) !important; }}
{scope} [data-testid="stAlertContentError"] {{ color: var(--ui-error) !important; }}
{scope} [data-testid="stProgressBarTrack"] {{ background: var(--ui-superficie-elevada) !important; }}
{scope} [data-testid="stProgressBarTrack"] > div {{ background: var(--ui-acento) !important; }}
{scope} [data-testid="stAlert"] svg, {scope} [data-testid="stToast"] svg {{ color: currentColor !important; fill: currentColor; }}

/* Portales externos a .stApp: menús, popovers, diálogo, calendario y tooltips. */
{scope} [data-testid="portal"], {scope} [data-testid="stPopover"],
{scope} [role="dialog"],
{scope} [role="listbox"], {scope} [role="menu"],
{scope} [role="grid"], {scope} [role="tooltip"],
{scope} [data-testid="stTooltipIcon"] + div, {scope} #vg-tooltip-element {{
    background: var(--ui-superficie-elevada) !important;
    border-color: var(--ui-borde) !important;
    color: var(--ui-texto) !important;
    color-scheme: light;
}}
{scope} [role="option"], {scope} [role="menuitem"], {scope} [role="gridcell"],
{scope} [role="dialog"] :is(p, label, h1, h2, h3, span, button),
{scope} [data-testid="stPopover"] :is(p, label, span, button) {{ color: var(--ui-texto) !important; }}
{scope} [role="option"]:hover, {scope} [role="menuitem"]:hover {{ background: var(--ui-hover) !important; }}
{scope} [role="option"][aria-selected="true"] {{
    background: var(--ui-acento) !important; color: var(--ui-texto-acento) !important;
}}
{scope} [role="option"][aria-selected="true"] * {{ color: var(--ui-texto-acento) !important; }}
{scope} [data-testid="stTooltipIcon"], {scope} [data-testid="stTooltipIcon"] * {{
    color: var(--ui-texto-suave) !important; fill: currentColor;
}}
{scope} button[aria-label^="Help for "] {{
    color: var(--ui-texto-suave) !important; background: transparent !important;
}}
{scope} button[aria-label^="Help for "] svg {{ color: var(--ui-texto-suave) !important; fill: currentColor; }}
{scope} [role="tooltip"] * {{ color: var(--ui-texto) !important; }}
{scope} [data-testid="stDialog"] {{ box-shadow: 0 24px 70px rgba(0,0,0,.35); }}

/* Chat de AREX, herramientas de gráficos y modo de alto contraste para foco. */
{scope} [data-testid="stChatMessage"] {{
    background: var(--ui-superficie) !important; border-color: var(--ui-borde) !important;
    color: var(--ui-texto) !important;
}}
{scope} [data-testid="stChatMessage"] :is(p, li, h1, h2, h3, span) {{ color: var(--ui-texto) !important; }}
{scope} [data-testid="stChatMessage"]:has([data-testid="stChatMessageAvatarUser"]) {{
    background: var(--ui-acento) !important; border-color: var(--ui-acento) !important;
    color: var(--ui-texto-acento) !important;
}}
{scope} [data-testid="stChatMessage"]:has([data-testid="stChatMessageAvatarUser"]) :is(p, li, h1, h2, h3, span) {{
    color: var(--ui-texto-acento) !important;
}}
{scope} [data-testid="stChatInput"], {scope} [data-testid="stChatInput"] textarea {{
    background: var(--ui-superficie) !important; border-color: var(--ui-borde) !important;
    color: var(--ui-texto) !important;
}}
{scope} [data-testid="stChatInputSubmitButton"] {{
    color: var(--ui-texto-acento) !important; background: var(--ui-acento) !important;
    border-color: var(--ui-acento) !important;
}}
{scope} [data-testid="stChatInputSubmitButton"] * {{ color: var(--ui-texto-acento) !important; fill: currentColor; }}
{scope} .st-key-arex_fab button {{ background: var(--ui-acento) !important; color: var(--ui-texto-acento) !important; }}
{scope} .st-key-arex_fab button *, {scope} .st-key-arex_fab button p {{ color: var(--ui-texto-acento) !important; }}
{scope} [data-testid="stTooltipHoverTarget"], {scope} .modebar, {scope} .modebar-btn {{ color: var(--ui-texto-suave) !important; }}
{scope} .modebar-btn:hover {{ color: var(--ui-acento) !important; }}
{scope} .hoverlayer .hovertext rect {{ fill: var(--ui-superficie-elevada) !important; stroke: var(--ui-borde) !important; }}
{scope} .hoverlayer .hovertext text, {scope} #vg-tooltip-element * {{ fill: var(--ui-texto) !important; color: var(--ui-texto) !important; }}
{scope} ::selection {{ color: var(--ui-texto-acento); background: var(--ui-acento); }}
{scope} :is(button, input, textarea, select, [role="tab"], [role="checkbox"], [role="radio"], [role="switch"], [role="slider"]):focus-visible {{
    outline: 3px solid var(--ui-foco) !important; outline-offset: 2px;
}}
{scope} * {{ scrollbar-color: var(--ui-borde) var(--ui-fondo); }}
{scope} ::-webkit-scrollbar {{ width: 10px; height: 10px; }}
{scope} ::-webkit-scrollbar-track {{ background: var(--ui-fondo); }}
{scope} ::-webkit-scrollbar-thumb {{ background: var(--ui-borde); border: 2px solid var(--ui-fondo); border-radius: 999px; }}
@media (prefers-reduced-motion: reduce) {{
    {scope} *, {scope} *::before, {scope} *::after {{ scroll-behavior: auto !important; }}
}}
</style>"""


def aplicar_estilos() -> None:
    clase = "ui-tema-claro"
    marcador = f'<span class="{clase}" aria-hidden="true"></span>'
    st.markdown(
        marcador + CSS + generar_css_tema(TEMA_CLARO)
        + generar_css_fondo(
            st.session_state.get("cfg_fondo"),
            st.session_state.get("cfg_fondo_brillo", 100),
        ),
        unsafe_allow_html=True,
    )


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
    color = PALETA.get(tono, tono)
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
