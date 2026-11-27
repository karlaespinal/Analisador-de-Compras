"""Interfaz de acceso a AREX."""
from __future__ import annotations

import base64
from pathlib import Path

import streamlit as st

from auth import password_reset, register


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
.st-key-auth_modo [role="radiogroup"] {
    display: grid;
    grid-template-columns: repeat(3, minmax(0, 1fr));
    gap: .4rem;
    width: 100%;
}
.st-key-auth_modo [role="radiogroup"] label {
    display: flex;
    min-height: 42px;
    align-items: center;
    justify-content: center;
    padding: .35rem .45rem;
    border: 1px solid #D7E1EC;
    border-radius: 10px;
    background: #F7F9FC;
    color: #52657D !important;
    text-align: center;
}
.st-key-auth_modo [role="radiogroup"] label:has(input:checked) {
    border-color: #3B82F6;
    background: #EAF2FF;
    color: #174A8B !important;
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
    .st-key-auth_modo [role="radiogroup"] { grid-template-columns: 1fr; }
}
</style>
"""

_NOMBRE_IMAGEN_LOGIN = "Business Growth Consultant for Scalable Revenue Systems.jpg"
_RUTAS_IMAGEN_LOGIN = (
    Path(__file__).resolve().parents[1] / "assets" / "login_hero.jpg",
    Path.home() / "Downloads" / _NOMBRE_IMAGEN_LOGIN,
)


def _aplicar_estilos_login() -> None:
    ruta_imagen = next((ruta for ruta in _RUTAS_IMAGEN_LOGIN if ruta.is_file()), None)
    imagen_fondo = "none"
    if ruta_imagen:
        try:
            contenido = base64.b64encode(ruta_imagen.read_bytes()).decode("ascii")
            imagen_fondo = f'url("data:image/jpeg;base64,{contenido}")'
        except OSError:
            pass
    st.markdown(
        _CSS_LOGIN.replace("__AREX_LOGIN_BACKGROUND__", imagen_fondo),
        unsafe_allow_html=True,
    )


def _mostrar_marca() -> None:
    st.title("AREX")
    st.caption("Analítica empresarial segura · Acceso a tu espacio de trabajo")


def render(cliente) -> None:
    _aplicar_estilos_login()
    with st.container(key="arex_auth_layout"):
        with st.container(key="arex_auth_card"):
            _mostrar_marca()
            if st.session_state.pop("_auth_mensaje_confirmacion", False):
                st.success("Correo confirmado correctamente. Tu sesión está activa.")
            if st.session_state.pop("_auth_password_updated_message", False):
                st.success("Contraseña actualizada. Inicia sesión con la nueva contraseña.")
            modo = st.radio(
                "Acceso a AREX",
                ["Iniciar sesión", "Crear cuenta", "Recuperar contraseña"],
                horizontal=True,
                key="auth_modo",
            )
            if modo == "Crear cuenta":
                register.registrar_usuario(cliente)
            elif modo == "Recuperar contraseña":
                password_reset.solicitar_recuperacion(cliente)
            else:
                with st.form("auth_inicio_sesion", clear_on_submit=True, border=False):
                    correo = st.text_input("Correo electrónico", max_chars=254, key="auth_login_email")
                    contrasena = st.text_input(
                        "Contraseña", type="password", max_chars=128, key="auth_login_password"
                    )
                    enviar = st.form_submit_button(
                        "Iniciar sesión", type="primary", width="stretch", key="auth_login_submit"
                    )
                if enviar:
                    if not correo.strip() or not contrasena:
                        st.error("Escribe tu correo y contraseña.")
                        return
                    try:
                        respuesta = cliente.auth.sign_in_with_password(
                            {"email": correo.strip().lower(), "password": contrasena}
                        )
                        usuario = getattr(respuesta, "user", None)
                        if usuario is None or not (
                            getattr(usuario, "email_confirmed_at", None) or getattr(usuario, "confirmed_at", None)
                        ):
                            cliente.auth.sign_out()
                            st.error("Confirma tu correo antes de iniciar sesión.")
                            return
                        from auth.session import guardar_usuario_autenticado
                        guardar_usuario_autenticado(usuario)
                        st.rerun()
                    except Exception:
                        st.error("No se pudo iniciar sesión. Revisa tus credenciales y confirma tu correo.")


def render_actualizar_contrasena(cliente) -> None:
    """Muestra el formulario OTP de nueva contraseña con el mismo diseño de acceso."""
    _aplicar_estilos_login()
    with st.container(key="arex_auth_layout"):
        with st.container(key="arex_auth_card"):
            _mostrar_marca()
            password_reset.actualizar_contrasena(cliente)
