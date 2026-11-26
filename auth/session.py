"""Validación de sesión, correo confirmado y empresa activa."""
from __future__ import annotations

import streamlit as st

from auth import companies, login, logout, password_reset
from database.supabase_client import obtener_cliente_supabase

CLAVES_AUTENTICACION = {
    "_supabase_cliente", "_supabase_firma", "_auth_usuario_id", "_auth_usuario",
    "_auth_empresa_id", "_auth_membresias", "_auth_rol_actual", "_auth_mensaje_confirmacion",
    "_auth_recuperacion_pendiente", "_auth_empresa_selector",
}


def _valor(usuario, nombre: str, defecto=None):
    if isinstance(usuario, dict):
        return usuario.get(nombre, defecto)
    return getattr(usuario, nombre, defecto)


def _usuario_dict(usuario) -> dict:
    metadata = _valor(usuario, "user_metadata", {}) or {}
    return {
        "id": str(_valor(usuario, "id", "")),
        "email": str(_valor(usuario, "email", "")),
        "nombre": metadata.get("full_name") or metadata.get("name") or "",
        "email_confirmado": bool(_valor(usuario, "email_confirmed_at") or _valor(usuario, "confirmed_at")),
    }


def limpiar_datos_aplicacion() -> None:
    """Descarta datos y motores del tenant anterior, pero conserva la sesión Auth."""
    for engine in st.session_state.get("bd_engines", {}).values():
        try:
            engine.dispose()
        except Exception:
            pass
    for clave in list(st.session_state):
        if clave not in CLAVES_AUTENTICACION:
            st.session_state.pop(clave, None)


def guardar_usuario_autenticado(usuario) -> None:
    datos = _usuario_dict(usuario)
    anterior = st.session_state.get("_auth_usuario_id")
    if anterior and anterior != datos["id"]:
        limpiar_datos_aplicacion()
    st.session_state["_auth_usuario_id"] = datos["id"]
    st.session_state["_auth_usuario"] = datos


def _mostrar_empresa_activa(cliente, usuario_id: str) -> bool:
    try:
        membresias = companies.obtener_membresias(cliente, usuario_id)
    except Exception:
        st.error("No se pudo validar la empresa asociada. Verifica que las migraciones y las políticas RLS estén aplicadas.")
        return False
    if not membresias:
        if st.session_state.get("_auth_empresa_id") is not None:
            limpiar_datos_aplicacion()
            st.session_state.pop("_auth_empresa_id", None)
            st.session_state.pop("_auth_rol_actual", None)
        st.warning("Tu cuenta no tiene una empresa activa. Solicita una invitación a un administrador o registra una empresa.")
        if st.button("Cerrar sesión", key="auth_sin_empresa_logout"):
            logout.cerrar_sesion(cliente)
        return False

    st.session_state["_auth_membresias"] = membresias
    etiquetas = {
        item["empresa"]["id"]: (
            item["empresa"].get("nombre_comercial") or item["empresa"].get("nombre", "Empresa")
        )
        for item in membresias
    }
    anterior = st.session_state.get("_auth_empresa_id")
    ids = list(etiquetas)
    predeterminado = anterior if anterior in ids else ids[0]
    st.sidebar.markdown("### AREX · Espacio seguro")
    st.sidebar.caption(st.session_state.get("_auth_usuario", {}).get("email", ""))
    if len(ids) > 1:
        if st.session_state.get("_auth_empresa_selector") not in ids:
            st.session_state["_auth_empresa_selector"] = predeterminado
        seleccionada = st.sidebar.selectbox(
            "Empresa activa", ids, index=ids.index(predeterminado),
            format_func=lambda empresa_id: etiquetas[empresa_id], key="_auth_empresa_selector",
        )
    else:
        seleccionada = ids[0]
        st.sidebar.caption(f'Empresa: **{etiquetas[seleccionada]}**')

    if anterior != seleccionada:
        if anterior is not None:
            limpiar_datos_aplicacion()
        st.session_state["_auth_empresa_id"] = seleccionada
        membresia = next(item for item in membresias if item["empresa"]["id"] == seleccionada)
        st.session_state["_auth_rol_actual"] = membresia["rol"]["codigo"]
        if anterior is not None:
            st.rerun()
    else:
        membresia = next(item for item in membresias if item["empresa"]["id"] == seleccionada)
        st.session_state["_auth_rol_actual"] = membresia["rol"]["codigo"]

    if st.sidebar.button("Cerrar sesión", key="auth_cerrar_sesion", use_container_width=True):
        logout.cerrar_sesion(cliente)
    return True


def render_gate() -> bool:
    """Muestra acceso y devuelve True solo con sesión verificada y empresa autorizada."""
    cliente = obtener_cliente_supabase()
    if cliente is None:
        st.markdown("<div style='text-align:center;margin-top:8vh'><h1>AREX</h1></div>", unsafe_allow_html=True)
        error_cliente = st.session_state.pop("_supabase_error", None)
        if error_cliente:
            st.error("No se pudo inicializar Supabase. Verifica la URL y la clave pública configuradas.")
        else:
            st.error("Autenticación no configurada. Define `SUPABASE_URL` y `SUPABASE_ANON_KEY` en el entorno o en Streamlit Secrets.")
            st.info("Aplica primero la migración SQL incluida en `supabase/migrations` y configura la URL de retorno de autenticación.")
        return False

    if password_reset.procesar_enlace_otp(cliente):
        if st.session_state.get("_auth_recuperacion_pendiente"):
            password_reset.actualizar_contrasena(cliente)
            return False
        if not st.session_state.get("_auth_usuario_id"):
            login.render(cliente)
            return False

    if st.session_state.get("_auth_recuperacion_pendiente"):
        password_reset.actualizar_contrasena(cliente)
        return False

    if not st.session_state.get("_auth_usuario_id"):
        login.render(cliente)
        return False
    try:
        respuesta = cliente.auth.get_user()
        usuario = getattr(respuesta, "user", None)
        datos_usuario = _usuario_dict(usuario) if usuario else {}
        if not usuario or not datos_usuario["email_confirmado"]:
            raise RuntimeError("La cuenta no tiene correo confirmado.")
    except Exception:
        try:
            cliente.auth.sign_out()
        except Exception:
            pass
        limpiar_datos_aplicacion()
        for clave in CLAVES_AUTENTICACION - {"_supabase_cliente", "_supabase_firma"}:
            st.session_state.pop(clave, None)
        login.render(cliente)
        return False

    guardar_usuario_autenticado(usuario)
    if st.session_state.pop("_auth_mensaje_confirmacion", False):
        st.success("Correo confirmado correctamente. Tu sesión está activa.")
    return _mostrar_empresa_activa(cliente, datos_usuario["id"])