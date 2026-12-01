"""Interfaz de acceso a AREX."""
from __future__ import annotations

import base64
import html
import time
from functools import lru_cache
from pathlib import Path

import streamlit as st

from auth import password_reset, register
from auth import metricas


_CSS_LOGIN = """
<style>
.stApp:has(.st-key-arex_auth_layout) {
    color-scheme: light;
    color: #172B4D;
    background-color: #EAF1F8 !important;
    background-image: linear-gradient(rgba(12, 35, 62, .18), rgba(12, 35, 62, .32)), __AREX_LOGIN_BACKGROUND__ !important;
    background-position: center;
    background-repeat: no-repeat;
    background-size: cover;
    background-attachment: fixed;
}
.stApp:has(.st-key-arex_auth_layout) [data-testid="stAppViewContainer"],
.stApp:has(.st-key-arex_auth_layout) [data-testid="stMain"] {
    min-height: 100vh;
    background: transparent !important;
}
.stApp:has(.st-key-arex_auth_layout) header[data-testid="stHeader"] {
    background: transparent !important;
}
.stApp:has(.st-key-arex_auth_layout) .block-container {
    max-width: 100%;
    padding: 0;
}
.st-key-arex_auth_layout {
    box-sizing: border-box;
    display: flex;
    min-height: 100vh;
    align-items: center;
    justify-content: center;
    padding: 1.5rem;
}
.st-key-arex_auth_card {
    box-sizing: border-box;
    width: 100%;
    max-width: 460px;
    margin: auto;
    padding: 2rem 2.25rem 1.75rem;
    border: 1px solid rgba(255, 255, 255, .8);
    border-radius: 22px;
    background: rgba(255, 255, 255, .96);
    box-shadow: 0 24px 70px rgba(12, 35, 62, .24);
    backdrop-filter: blur(14px);
    font-family: "Inter", "Segoe UI", system-ui, sans-serif;
}
.st-key-arex_auth_card h1 {
    margin: 0 0 .25rem;
    color: #15345B !important;
    font-size: 2.25rem;
    font-weight: 800;
    letter-spacing: .06em;
    text-align: center;
}
.st-key-arex_auth_card [data-testid="stCaptionContainer"] {
    text-align: center;
}
.st-key-arex_auth_card p,
.st-key-arex_auth_card label {
    color: #52657D !important;
}
.st-key-arex_auth_card [class*="st-key-auth_"]:not(.st-key-auth_modo) input:not([type="radio"]) {
    box-sizing: border-box;
    min-height: 44px;
    border: 1px solid #CCD8E6 !important;
    border-radius: 10px !important;
    background: #FFFFFF !important;
    color: #172B4D !important;
}
.st-key-arex_auth_card [class*="st-key-auth_"]:not(.st-key-auth_modo) input:not([type="radio"]):focus {
    border-color: #60A5FA !important;
    box-shadow: 0 0 0 2px rgba(59, 130, 246, .22) !important;
}
.st-key-arex_auth_card input::placeholder {
    color: #8493A7 !important;
    opacity: 1;
}
.st-key-auth_modo {
    width: 100%;
    margin: .5rem 0 1.25rem;
}
.st-key-auth_modo [role="tablist"] {
    display: grid;
    grid-template-columns: repeat(3, minmax(0, 1fr));
    gap: .4rem;
    width: 100%;
}
.st-key-auth_modo [role="tab"] {
    display: flex;
    min-height: 42px;
    align-items: center;
    justify-content: center;
    padding: .35rem .45rem;
    border: 1px solid #D7E1EC !important;
    border-radius: 10px !important;
    background: #F7F9FC !important;
    color: #52657D !important;
    text-align: center;
}
.st-key-auth_modo [role="tab"][aria-selected="true"] {
    border-color: #3B82F6 !important;
    background: #EAF2FF !important;
    color: #174A8B !important;
}
.st-key-auth_modo [data-baseweb="tab-highlight"],
.st-key-auth_modo [data-baseweb="tab-border"] {
    display: none !important;
}
.st-key-arex_auth_card [class*="st-key-auth_"] button {
    transition: background-color .15s ease, border-color .15s ease, box-shadow .15s ease;
}
.st-key-arex_auth_card .st-key-auth_login_submit button,
.st-key-arex_auth_card .st-key-auth_register_submit button,
.st-key-arex_auth_card .st-key-auth_recovery_submit button,
.st-key-arex_auth_card .st-key-auth_password_submit button {
    min-height: 46px;
    border: 1px solid #3B82F6 !important;
    border-radius: 11px !important;
    background: #3B82F6 !important;
    color: #FFFFFF !important;
    font-weight: 700;
}
.st-key-arex_auth_card .st-key-auth_login_submit button p,
.st-key-arex_auth_card .st-key-auth_register_submit button p,
.st-key-arex_auth_card .st-key-auth_recovery_submit button p,
.st-key-arex_auth_card .st-key-auth_password_submit button p {
    color: #FFFFFF !important;
}
.st-key-arex_auth_card .st-key-auth_login_submit button:hover,
.st-key-arex_auth_card .st-key-auth_register_submit button:hover,
.st-key-arex_auth_card .st-key-auth_recovery_submit button:hover,
.st-key-arex_auth_card .st-key-auth_password_submit button:hover {
    border-color: #60A5FA !important;
    background: #2563EB !important;
    box-shadow: 0 6px 18px rgba(59, 130, 246, .25);
}
.st-key-arex_auth_card .st-key-auth_login_submit button:focus-visible,
.st-key-arex_auth_card .st-key-auth_register_submit button:focus-visible,
.st-key-arex_auth_card .st-key-auth_recovery_submit button:focus-visible,
.st-key-arex_auth_card .st-key-auth_password_submit button:focus-visible {
    outline: 3px solid rgba(59, 130, 246, .35);
    outline-offset: 2px;
}
.st-key-arex_auth_card [role="alert"],
.st-key-arex_auth_card [role="status"] {
    border-radius: 10px;
}
@media (max-width: 540px) {
    .st-key-arex_auth_layout { min-height: 100svh; padding: 1rem; }
    .st-key-arex_auth_card { padding: 1.4rem 1.1rem 1.2rem; border-radius: 18px; }
    .st-key-auth_modo [role="tablist"] { grid-template-columns: 1fr; }
}
</style>
"""

_NOMBRE_IMAGEN_LOGIN = "Business Growth Consultant for Scalable Revenue Systems.jpg"
_RUTA_IMAGEN_LOGIN_ESTATICA = Path(__file__).resolve().parents[1] / "static" / "login_hero.jpg"
_RUTAS_IMAGEN_LOGIN = (
    Path(__file__).resolve().parents[1] / "assets" / "login_hero.jpg",
    Path.home() / "Downloads" / _NOMBRE_IMAGEN_LOGIN,
)

_CSS_LOGIN_SIN_FONDO = _CSS_LOGIN.replace("__AREX_LOGIN_BACKGROUND__", "none")


@lru_cache(maxsize=1)
def _css_login_cacheado(ruta: str, modificado_ns: int, tamano: int) -> str:
    """Lee y codifica el fondo una vez por versión del archivo."""
    try:
        contenido = base64.b64encode(Path(ruta).read_bytes()).decode("ascii")
        imagen_fondo = f'url("data:image/jpeg;base64,{contenido}")'
    except OSError:
        return _CSS_LOGIN_SIN_FONDO
    return _CSS_LOGIN.replace("__AREX_LOGIN_BACKGROUND__", imagen_fondo)

_CSS_ANIMACION_ACCESO = """
<style>
.arex-auth-loading {
    position: fixed;
    inset: 0;
    z-index: 1000000;
    display: grid;
    place-items: center;
    overflow: hidden;
    color: #EAF7FF;
    background:
        radial-gradient(ellipse at 50% 42%, rgba(12, 72, 119, .55), transparent 38%),
        radial-gradient(ellipse at 15% 85%, rgba(9, 54, 91, .42), transparent 38%),
        linear-gradient(145deg, #050B16 0%, #091426 55%, #07101F 100%);
    font-family: "Inter", "Segoe UI", system-ui, sans-serif;
    animation: arex-loading-enter .45s ease both;
}
.arex-auth-loading::before {
    position: absolute;
    inset: 0;
    background-image: radial-gradient(rgba(147, 220, 255, .42) .8px, transparent .8px);
    background-size: 46px 46px;
    opacity: .14;
    content: "";
    mask-image: radial-gradient(ellipse at center, #000 12%, transparent 76%);
}
.arex-auth-loading__particle {
    position: absolute;
    width: 3px;
    height: 3px;
    border-radius: 50%;
    background: #61E5FF;
    box-shadow: 0 0 12px 3px rgba(67, 207, 255, .52);
    animation: arex-particle-drift 4s ease-in-out infinite alternate;
}
.arex-auth-loading__particle:nth-child(1) { top: 24%; left: 23%; }
.arex-auth-loading__particle:nth-child(2) { top: 70%; left: 75%; animation-delay: -1.5s; }
.arex-auth-loading__particle:nth-child(3) { top: 32%; left: 78%; animation-delay: -2.5s; }
.arex-auth-loading__content {
    position: relative;
    display: flex;
    width: min(90vw, 430px);
    flex-direction: column;
    align-items: center;
    padding: 2rem 1.5rem;
    text-align: center;
}
.arex-auth-loading__orbit {
    position: relative;
    display: grid;
    width: 150px;
    height: 150px;
    place-items: center;
    margin-bottom: 1.8rem;
    border: 1px solid rgba(94, 198, 255, .2);
    border-radius: 50%;
    background: radial-gradient(circle, rgba(42, 153, 222, .16), rgba(7, 18, 35, .08) 67%);
    box-shadow: 0 0 48px rgba(0, 153, 255, .13), inset 0 0 28px rgba(39, 183, 255, .08);
}
.arex-auth-loading__orbit::before,
.arex-auth-loading__orbit::after {
    position: absolute;
    inset: -7px;
    border: 2px solid transparent;
    border-top-color: #57DFFF;
    border-right-color: rgba(57, 134, 255, .82);
    border-radius: 50%;
    content: "";
    filter: drop-shadow(0 0 7px rgba(60, 211, 255, .85));
    animation: arex-orbit-spin 2.4s linear infinite;
}
.arex-auth-loading__orbit::after {
    inset: 8px;
    border-top-color: rgba(62, 139, 255, .85);
    border-right-color: transparent;
    border-bottom-color: rgba(73, 220, 255, .68);
    animation-duration: 3.4s;
    animation-direction: reverse;
}
.arex-auth-loading__logo {
    color: #F4FBFF;
    font-size: 2rem;
    font-weight: 800;
    letter-spacing: .16em;
    text-shadow: 0 0 18px rgba(66, 202, 255, .58);
}
.arex-auth-loading__message {
    min-height: 1.6em;
    margin: 0;
    color: #E8F5FF;
    font-size: 1rem;
    font-weight: 550;
    letter-spacing: .015em;
    animation: arex-message-in .35s ease both;
}
.arex-auth-loading__hint {
    margin: .55rem 0 0;
    color: #8CA9C4;
    font-size: .78rem;
    letter-spacing: .12em;
    text-transform: uppercase;
}
.arex-auth-loading--exit {
    pointer-events: none;
    animation: arex-loading-exit .6s ease .12s both;
}
@keyframes arex-orbit-spin { to { transform: rotate(360deg); } }
@keyframes arex-message-in {
    from { opacity: 0; transform: translateY(6px); }
    to { opacity: 1; transform: translateY(0); }
}
@keyframes arex-loading-enter {
    from { opacity: 0; }
    to { opacity: 1; }
}
@keyframes arex-loading-exit {
    to { visibility: hidden; opacity: 0; }
}
@keyframes arex-particle-drift {
    to { opacity: .35; transform: translate3d(8px, -12px, 0); }
}
@media (prefers-reduced-motion: reduce) {
    .arex-auth-loading,
    .arex-auth-loading *,
    .arex-auth-loading::before {
        animation-duration: .01ms !important;
        animation-iteration-count: 1 !important;
        scroll-behavior: auto !important;
    }
}
</style>
"""


def _aplicar_estilos_login() -> None:
    if st.get_option("server.enableStaticServing"):
        try:
            modificado_ns = _RUTA_IMAGEN_LOGIN_ESTATICA.stat().st_mtime_ns
        except OSError:
            pass
        else:
            fondo = f'url("/app/static/login_hero.jpg?v={modificado_ns}")'
            st.markdown(_CSS_LOGIN.replace("__AREX_LOGIN_BACKGROUND__", fondo), unsafe_allow_html=True)
            return

    for ruta in _RUTAS_IMAGEN_LOGIN:
        try:
            stat = ruta.stat()
        except OSError:
            continue
        css = _css_login_cacheado(str(ruta), stat.st_mtime_ns, stat.st_size)
        st.markdown(css, unsafe_allow_html=True)
        return
    st.markdown(_CSS_LOGIN_SIN_FONDO, unsafe_allow_html=True)


def _mostrar_marca() -> None:
    st.title("AREX")
    st.caption("Analítica empresarial segura · Acceso a tu espacio de trabajo")


def mostrar_animacion_acceso(mensaje: str, contenedor=None, salida: bool = False):
    """Dibuja la capa animada de carga; el CSS anima en el navegador sin bloquear Python."""
    if contenedor is None:
        contenedor = st.empty()
    clase_salida = " arex-auth-loading--exit" if salida else ""
    mensaje_seguro = html.escape(mensaje)
    contenido = f"""{_CSS_ANIMACION_ACCESO}
<div class="arex-auth-loading{clase_salida}" role="status" aria-live="polite">
  <span class="arex-auth-loading__particle" aria-hidden="true"></span>
  <span class="arex-auth-loading__particle" aria-hidden="true"></span>
  <span class="arex-auth-loading__particle" aria-hidden="true"></span>
  <div class="arex-auth-loading__content">
    <div class="arex-auth-loading__orbit" aria-hidden="true">
      <span class="arex-auth-loading__logo">AREX</span>
    </div>
    <p class="arex-auth-loading__message">{mensaje_seguro}</p>
    <p class="arex-auth-loading__hint">Analítica empresarial segura</p>
  </div>
</div>"""
    contenedor.markdown(contenido, unsafe_allow_html=True)
    return contenedor


def render(cliente) -> None:
    metricas.medir_operacion("render_vista_autenticacion", lambda: _render(cliente))


def _render(cliente) -> None:
    inicio_pantalla = time.perf_counter()
    _aplicar_estilos_login()
    with st.container(key="arex_auth_layout"):
        with st.container(key="arex_auth_card"):
            _mostrar_marca()
            if st.session_state.pop("_auth_mensaje_confirmacion", False):
                st.success("Correo confirmado correctamente. Tu sesión está activa.")
            if st.session_state.pop("_auth_password_updated_message", False):
                st.success("Contraseña actualizada. Inicia sesión con la nueva contraseña.")
            with st.container(key="auth_modo"):
                tab_inicio, tab_registro, tab_recuperacion = st.tabs(
                    ["Iniciar sesión", "Crear cuenta", "Recuperar contraseña"]
                )
                with tab_registro:
                    register.registrar_usuario(cliente)
                with tab_recuperacion:
                    password_reset.solicitar_recuperacion(cliente)
                with tab_inicio:
                    _formulario_inicio_sesion(cliente, inicio_pantalla)


def _formulario_inicio_sesion(cliente, inicio_pantalla) -> None:
    with st.form("auth_inicio_sesion", clear_on_submit=True, border=False):
        correo = st.text_input("Correo electrónico", max_chars=254, key="auth_login_email")
        contrasena = st.text_input(
            "Contraseña", type="password", max_chars=128, key="auth_login_password"
        )
        enviar = st.form_submit_button(
            "Iniciar sesión", type="primary", width="stretch", key="auth_login_submit",
            disabled=bool(st.session_state.get("_auth_login_en_progreso")),
        )
    metricas.registrar_duracion("pantalla_login", time.perf_counter() - inicio_pantalla)
    if not enviar:
        return
    if not correo.strip() or not contrasena:
        st.error("Escribe tu correo y contraseña.")
        return
    metricas.marcar_inicio_login()
    st.session_state["_auth_login_en_progreso"] = True
    carga = st.empty()
    mostrar_animacion_acceso("Verificando credenciales...", carga)
    try:
        respuesta = metricas.medir_operacion(
            "supabase.sign_in",
            lambda: cliente.auth.sign_in_with_password(
                {"email": correo.strip().lower(), "password": contrasena}
            ),
            llamada_supabase=True,
            remota=True,
        )
        usuario = getattr(respuesta, "user", None)
        if usuario is None or not (
            getattr(usuario, "email_confirmed_at", None) or getattr(usuario, "confirmed_at", None)
        ):
            metricas.medir_operacion(
                "supabase.sign_out", cliente.auth.sign_out,
                llamada_supabase=True, remota=True,
            )
            metricas.registrar_error("correo_no_confirmado")
            metricas.cancelar_inicio_login()
            st.session_state.pop("_auth_login_en_progreso", None)
            carga.empty()
            st.error("Confirma tu correo antes de iniciar sesión.")
            return
        from auth.session import guardar_usuario_autenticado
        guardar_usuario_autenticado(usuario)
        st.session_state["_auth_login_en_progreso"] = True
        st.rerun()
    except Exception:
        metricas.cancelar_inicio_login()
        st.session_state.pop("_auth_login_en_progreso", None)
        carga.empty()
        if st.session_state.get("_supabase_error"):
            st.error("No se pudo inicializar Supabase. Verifica la URL y la clave pública configuradas.")
        else:
            st.error("No se pudo iniciar sesión. Revisa tus credenciales y confirma tu correo.")


def render_actualizar_contrasena(cliente) -> None:
    """Muestra el formulario OTP de nueva contraseña con el mismo diseño de acceso."""
    metricas.medir_operacion(
        "render_vista_actualizar_contrasena", lambda: _render_actualizar_contrasena(cliente),
    )


def _render_actualizar_contrasena(cliente) -> None:
    inicio_pantalla = time.perf_counter()
    _aplicar_estilos_login()
    with st.container(key="arex_auth_layout"):
        with st.container(key="arex_auth_card"):
            _mostrar_marca()
            metricas.registrar_duracion(
                "pantalla_actualizar_contrasena", time.perf_counter() - inicio_pantalla,
            )
            password_reset.actualizar_contrasena(cliente)
