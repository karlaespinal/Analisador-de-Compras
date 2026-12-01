"""Solicitud de recuperación y actualización de contraseña con enlaces OTP."""
from __future__ import annotations

import streamlit as st

from auth import metricas
from config.settings import obtener_configuracion_supabase


def solicitar_recuperacion(cliente) -> None:
    with st.form("auth_recuperacion", border=False):
        correo = st.text_input("Correo electrónico", max_chars=254, key="auth_recovery_email")
        enviar = st.form_submit_button(
            "Enviar enlace de recuperación", width="stretch", key="auth_recovery_submit"
        )
    if not enviar:
        return
    if "@" not in correo or not correo.strip():
        st.error("Escribe un correo electrónico válido.")
        return
    configuracion = obtener_configuracion_supabase()
    opciones = {"redirect_to": configuracion.redirect_url} if configuracion and configuracion.redirect_url else None
    try:
        metricas.medir_operacion(
            "supabase.solicitar_recuperacion",
            lambda: cliente.auth.reset_password_for_email(correo.strip().lower(), options=opciones),
            llamada_supabase=True, remota=True,
        )
    except Exception:
        pass
    st.success("Si el correo está registrado, recibirás instrucciones para recuperar la contraseña.")


def procesar_enlace_otp(cliente) -> bool:
    """Valida un enlace con token_hash y elimina el token de la URL inmediatamente."""
    try:
        token_hash = st.query_params.get("token_hash")
        tipo = st.query_params.get("type")
    except Exception:
        return False
    if not token_hash or tipo not in ("email", "signup", "recovery", "invite"):
        return False
    try:
        respuesta = metricas.medir_operacion(
            "supabase.verify_otp",
            lambda: cliente.auth.verify_otp({
                "token_hash": token_hash, "type": "email" if tipo == "signup" else tipo,
            }),
            llamada_supabase=True, remota=True,
        )
    except Exception:
        st.query_params.clear()
        st.error("El enlace de verificación venció o ya fue utilizado. Solicita uno nuevo.")
        return True
    st.query_params.clear()
    usuario = getattr(respuesta, "user", None)
    if usuario is None:
        st.error("No se pudo validar el enlace. Solicita uno nuevo.")
        return True
    from auth.session import guardar_usuario_autenticado
    guardar_usuario_autenticado(usuario)
    if tipo == "recovery":
        st.session_state["_auth_recuperacion_pendiente"] = True
    else:
        st.session_state["_auth_mensaje_confirmacion"] = True
    return True


def actualizar_contrasena(cliente) -> None:
    st.info("El enlace fue validado. Define una contraseña nueva.")
    with st.form("auth_nueva_contrasena", clear_on_submit=True, border=False):
        nueva = st.text_input("Nueva contraseña", type="password", max_chars=128, key="auth_password_new")
        confirmar = st.text_input(
            "Confirmar contraseña", type="password", max_chars=128, key="auth_password_confirm"
        )
        guardar = st.form_submit_button(
            "Actualizar contraseña", type="primary", key="auth_password_submit"
        )
    if not guardar:
        return
    if len(nueva) < 8:
        st.error("La contraseña debe tener al menos 8 caracteres.")
        return
    if nueva != confirmar:
        st.error("Las contraseñas no coinciden.")
        return
    try:
        metricas.medir_operacion(
            "supabase.actualizar_contrasena",
            lambda: cliente.auth.update_user({"password": nueva}),
            llamada_supabase=True, remota=True,
        )
        metricas.medir_operacion(
            "supabase.sign_out", cliente.auth.sign_out,
            llamada_supabase=True, remota=True,
        )
        from auth.session import CLAVES_AUTENTICACION, limpiar_datos_aplicacion
        limpiar_datos_aplicacion()
        for clave in CLAVES_AUTENTICACION:
            st.session_state.pop(clave, None)
        st.session_state["_auth_password_updated_message"] = True
        st.rerun()
    except Exception:
        st.error("No se pudo actualizar la contraseña. Solicita un enlace de recuperación nuevo.")