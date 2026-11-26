"""Interfaz de acceso a AREX."""
from __future__ import annotations

import streamlit as st

from auth import password_reset, register


def render(cliente) -> None:
    st.markdown(
        """<style>
        .stApp { background: #0B1120 !important; color: #F8FAFC; }
        .block-container { max-width: 980px; padding-top: 4vh; }
        .auth-shell { max-width: 760px; margin: 0 auto; padding: 1rem 1.8rem; }
        .auth-brand { text-align: center; margin-bottom: 1.6rem; }
        .auth-brand h1 { margin-bottom: .2rem; letter-spacing: .04em; color: #F8FAFC; }
        .auth-brand p { color: #94A3B8; }
        [data-testid="stForm"] { background: #151F32; border: 1px solid #263449; border-radius: 16px; padding: 1.25rem; }
        [data-testid="stTextInput"] input { background: #111827; color: #F8FAFC; border-color: #263449; }
        [data-testid="stFormSubmitButton"] button[kind="primary"] { background: #3B82F6; border-color: #3B82F6; }
        @media (max-width: 680px) { .block-container { padding: 1rem; } .auth-shell { padding: .5rem; } }
        </style>
        <div class="auth-shell"><div class="auth-brand"><h1>AREX</h1>
        <p>Analítica empresarial segura · Acceso a tu espacio de trabajo</p></div></div>""",
        unsafe_allow_html=True,
    )
    if st.session_state.pop("_auth_mensaje_confirmacion", False):
        st.success("Correo confirmado correctamente. Tu sesión está activa.")
    if st.session_state.pop("_auth_password_updated_message", False):
        st.success("Contraseña actualizada. Inicia sesión con la nueva contraseña.")
    modo = st.radio("Acceso a AREX", ["Iniciar sesión", "Crear cuenta", "Recuperar contraseña"],
                    horizontal=True, key="auth_modo")
    if modo == "Crear cuenta":
        register.registrar_usuario(cliente)
    elif modo == "Recuperar contraseña":
        password_reset.solicitar_recuperacion(cliente)
    else:
        with st.form("auth_inicio_sesion", clear_on_submit=True):
            correo = st.text_input("Correo electrónico", max_chars=254)
            contrasena = st.text_input("Contraseña", type="password", max_chars=128)
            enviar = st.form_submit_button("Iniciar sesión", type="primary", use_container_width=True)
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
