"""Registro de cuentas; la contraseña se entrega únicamente a Supabase Auth."""
from __future__ import annotations

import streamlit as st

from auth import metricas
from config.settings import obtener_configuracion_supabase


def registrar_usuario(cliente) -> None:
    with st.form("auth_registro", clear_on_submit=True, border=False):
        nombre = st.text_input("Nombre completo", max_chars=120, key="auth_register_fullname")
        correo = st.text_input("Correo electrónico", max_chars=254, key="auth_register_email")
        contrasena = st.text_input(
            "Contraseña", type="password", max_chars=128, key="auth_register_password"
        )
        confirmar = st.text_input(
            "Confirmar contraseña", type="password", max_chars=128, key="auth_register_confirm"
        )
        empresa = st.text_input("Nombre de la empresa", max_chars=160, key="auth_register_company")
        pais = st.text_input("País", max_chars=100, key="auth_register_country")
        comercial = st.text_input(
            "Nombre comercial (opcional)", max_chars=160, key="auth_register_trade_name"
        )
        enviar = st.form_submit_button(
            "Crear cuenta", type="primary", width="stretch", key="auth_register_submit"
        )

    if not enviar:
        return
    correo = correo.strip().lower()
    nombre = nombre.strip()
    empresa = empresa.strip()
    pais = pais.strip()
    if not all((nombre, correo, empresa, pais)):
        st.error("Completa nombre, correo, contraseña, empresa y país.")
        return
    if len(contrasena) < 8:
        st.error("La contraseña debe tener al menos 8 caracteres.")
        return
    if contrasena != confirmar:
        st.error("Las contraseñas no coinciden.")
        return
    configuracion = obtener_configuracion_supabase()
    opciones = {
        "data": {
            "full_name": nombre,
            "company_name": empresa,
            "country": pais,
            "company_trade_name": comercial.strip() or None,
        }
    }
    if configuracion and configuracion.redirect_url:
        opciones["email_redirect_to"] = configuracion.redirect_url
    try:
        respuesta = metricas.medir_operacion(
            "supabase.sign_up",
            lambda: cliente.auth.sign_up({"email": correo, "password": contrasena, "options": opciones}),
            llamada_supabase=True, remota=True,
        )
        usuario = getattr(respuesta, "user", None)
        if usuario is None:
            st.success("Si el registro fue aceptado, revisa tu correo para confirmar la cuenta.")
            return
        confirmado = bool(getattr(usuario, "email_confirmed_at", None) or getattr(usuario, "confirmed_at", None))
        if confirmado and getattr(respuesta, "session", None):
            from auth.session import guardar_usuario_autenticado
            guardar_usuario_autenticado(usuario)
            st.rerun()
        st.success("Registro recibido. Confirma tu correo para activar el acceso a AREX.")
    except Exception as exc:
        mensaje = str(exc).lower()
        if "empresa" in mensaje and ("unique" in mensaje or "duplic" in mensaje):
            st.error("Ya existe una empresa registrada con ese nombre y país. Contacta al administrador de esa empresa.")
        elif "already" in mensaje or "registered" in mensaje or "duplicate" in mensaje:
            st.error("No se pudo completar el registro. Verifica si el correo ya está registrado.")
        else:
            st.error("No se pudo completar el registro. Verifica los datos y la configuración de Supabase.")