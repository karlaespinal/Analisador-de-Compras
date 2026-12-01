"""Validación de sesión, correo confirmado y empresa activa."""
from __future__ import annotations

import base64
import binascii
import json
import math
import time

import streamlit as st

from auth import companies, login, logout, password_reset
from auth import metricas
from database.supabase_client import obtener_cliente_supabase

CLAVES_AUTENTICACION = {
    "_supabase_cliente", "_supabase_firma", "_auth_usuario_id", "_auth_usuario",
    "_auth_empresa_id", "_auth_membresias", "_auth_rol_actual", "_auth_mensaje_confirmacion",
    "_auth_recuperacion_pendiente", "_auth_empresa_selector", "_auth_validado_en",
    "_auth_login_en_progreso", "_auth_metricas", "_auth_inicio_login_en",
}
TTL_VALIDACION_SEGUNDOS = 300
UMBRAL_REFRESH_SEGUNDOS = 60


class ErrorSesionAutenticacion(RuntimeError):
    """El token no representa a un usuario confirmado en la sesión actual."""


class ErrorMembresiaAutenticacion(RuntimeError):
    """No se pudo consultar el contexto de empresa sujeto a RLS."""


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


def _expiracion_token(token: str) -> float | None:
    try:
        segmentos = token.split(".")
        if len(segmentos) != 3:
            return None
        payload = segmentos[1]
        payload += "=" * (-len(payload) % 4)
        datos = json.loads(base64.urlsafe_b64decode(payload.encode("ascii")))
        if not isinstance(datos, dict):
            return None
        expiracion = datos.get("exp")
        if isinstance(expiracion, bool) or not isinstance(expiracion, (int, float)):
            return None
        return float(expiracion) if math.isfinite(expiracion) else None
    except (ValueError, TypeError, UnicodeError, binascii.Error, json.JSONDecodeError):
        return None


def _sesion_auth(cliente):
    try:
        respuesta = metricas.medir_operacion(
            "supabase.get_session", cliente.auth.get_session, llamada_supabase=True,
        )
    except Exception:
        return None
    return _valor(respuesta, "session") or respuesta


def _asegurar_token_vigente(cliente) -> bool:
    sesion = _sesion_auth(cliente)
    token = _valor(sesion, "access_token")
    if not isinstance(token, str):
        return False
    expiracion = _expiracion_token(token)
    if expiracion is None:
        return False
    if expiracion - time.time() >= UMBRAL_REFRESH_SEGUNDOS:
        return True

    respuesta = metricas.medir_operacion(
        "supabase.refresh_session", cliente.auth.refresh_session,
        llamada_supabase=True, remota=True,
    )
    sesion_nueva = _valor(respuesta, "session") or _sesion_auth(cliente)
    token_nuevo = _valor(sesion_nueva, "access_token")
    expiracion_nueva = _expiracion_token(token_nuevo) if isinstance(token_nuevo, str) else None
    if expiracion_nueva is None or expiracion_nueva <= time.time():
        raise RuntimeError("No se pudo renovar la sesión de autenticación.")
    return True


def invalidar_cache_autenticacion() -> None:
    for clave in ("_auth_validado_en", "_auth_membresias"):
        st.session_state.pop(clave, None)


def _cache_autenticacion_valida(usuario_id: str) -> bool:
    validado_en = st.session_state.get("_auth_validado_en")
    usuario = st.session_state.get("_auth_usuario")
    membresias = st.session_state.get("_auth_membresias")
    if not isinstance(validado_en, (int, float)):
        return False
    edad = time.monotonic() - validado_en
    return (
        0 <= edad < TTL_VALIDACION_SEGUNDOS
        and isinstance(usuario, dict) and usuario.get("id") == usuario_id
        and usuario.get("email_confirmado") is True
        and isinstance(membresias, list)
    )


def _guardar_contexto_verificado(usuario, membresias: list[dict]) -> dict:
    inicio = time.perf_counter()
    try:
        datos_usuario = _usuario_dict(usuario)
        guardar_usuario_autenticado(usuario)
        st.session_state["_auth_membresias"] = membresias
        st.session_state["_auth_validado_en"] = time.monotonic()
        return datos_usuario
    finally:
        metricas.registrar_duracion("construccion_contexto_sesion", time.perf_counter() - inicio)


def _usuario_actual_bloqueado(cliente) -> bool:
    respuesta = metricas.medir_operacion(
        "supabase.rpc_usuario_actual_bloqueado",
        lambda: cliente.rpc("arex_usuario_actual_bloqueado").execute(),
        llamada_supabase=True, remota=True,
    )
    return respuesta.data is True


def _obtener_contexto_verificado(cliente, usuario_id_esperado: str | None = None):
    inicio = time.perf_counter()
    try:
        try:
            respuesta = metricas.medir_operacion(
                "supabase.get_user", cliente.auth.get_user,
                llamada_supabase=True, remota=True,
            )
        except Exception as exc:
            raise ErrorSesionAutenticacion("No se pudo validar la sesión actual.") from exc
        usuario = getattr(respuesta, "user", None)
        datos_usuario = _usuario_dict(usuario) if usuario else {}
        if not usuario or not datos_usuario["email_confirmado"]:
            metricas.registrar_error("usuario_no_confirmado")
            raise ErrorSesionAutenticacion("La cuenta no tiene correo confirmado.")
        if usuario_id_esperado and datos_usuario["id"] != usuario_id_esperado:
            metricas.registrar_error("usuario_sesion_incorrecto")
            raise ErrorSesionAutenticacion("La sesión pertenece a otro usuario.")
        try:
            if _usuario_actual_bloqueado(cliente):
                raise ErrorSesionAutenticacion("La cuenta está bloqueada.")
        except ErrorSesionAutenticacion:
            raise
        except Exception as exc:
            raise ErrorMembresiaAutenticacion("No se pudo validar el estado de la cuenta.") from exc
        try:
            membresias = companies.obtener_membresias(cliente, datos_usuario["id"])
        except Exception as exc:
            raise ErrorMembresiaAutenticacion("No se pudo consultar las membresías.") from exc
        return usuario, datos_usuario, membresias
    finally:
        metricas.registrar_duracion("validacion_usuario_y_membresias", time.perf_counter() - inicio)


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
    invalidar_cache_autenticacion()


def guardar_usuario_autenticado(usuario) -> None:
    datos = _usuario_dict(usuario)
    anterior = st.session_state.get("_auth_usuario_id")
    if anterior and anterior != datos["id"]:
        limpiar_datos_aplicacion()
        for clave in ("_auth_empresa_id", "_auth_rol_actual", "_auth_empresa_selector"):
            st.session_state.pop(clave, None)
    st.session_state["_auth_usuario_id"] = datos["id"]
    st.session_state["_auth_usuario"] = datos


def _mostrar_empresa_activa(cliente, usuario_id: str, membresias: list[dict] | None = None) -> bool:
    if membresias is None:
        try:
            membresias = companies.obtener_membresias(cliente, usuario_id)
        except Exception:
            invalidar_cache_autenticacion()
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
            try:
                _asegurar_token_vigente(cliente)
                usuario, datos_usuario, membresias = _obtener_contexto_verificado(
                    cliente, usuario_id,
                )
            except Exception:
                invalidar_cache_autenticacion()
                st.error("No se pudo revalidar el acceso a la empresa seleccionada.")
                return False
            membresia_seleccionada = next(
                (item for item in membresias if item["empresa"].get("id") == seleccionada), None,
            )
            if membresia_seleccionada is None:
                invalidar_cache_autenticacion()
                st.error("La empresa seleccionada ya no está autorizada.")
                return False
            limpiar_datos_aplicacion()
            _guardar_contexto_verificado(usuario, membresias)
            st.session_state["_auth_usuario"] = datos_usuario
        else:
            membresia_seleccionada = next(
                item for item in membresias if item["empresa"].get("id") == seleccionada
            )
        st.session_state["_auth_empresa_id"] = seleccionada
        st.session_state["_auth_rol_actual"] = membresia_seleccionada["rol"]["codigo"]
        if anterior is not None:
            st.rerun()
    else:
        membresia = next(item for item in membresias if item["empresa"]["id"] == seleccionada)
        st.session_state["_auth_rol_actual"] = membresia["rol"]["codigo"]

    if st.sidebar.button("Cerrar sesión", key="auth_cerrar_sesion", use_container_width=True):
        logout.cerrar_sesion(cliente)
    return True


def revalidar_contexto_actual(
    cliente, empresa_id: str, roles_permitidos: set[str] | None = None,
) -> bool:
    """Reconsulta usuario y membresía antes de ejecutar una acción sensible."""
    usuario_id = st.session_state.get("_auth_usuario_id")
    if not usuario_id or st.session_state.get("_auth_empresa_id") != empresa_id:
        invalidar_cache_autenticacion()
        return False
    try:
        _asegurar_token_vigente(cliente)
        usuario, _, membresias = _obtener_contexto_verificado(cliente, usuario_id)
    except ErrorSesionAutenticacion:
        return _cerrar_sesion_invalida(cliente)
    except Exception:
        invalidar_cache_autenticacion()
        return False

    datos_usuario = _guardar_contexto_verificado(usuario, membresias)
    st.session_state["_auth_usuario"] = datos_usuario
    membresia = next(
        (item for item in membresias if item["empresa"].get("id") == empresa_id), None,
    )
    if membresia is None:
        st.session_state.pop("_auth_rol_actual", None)
        return False
    rol = membresia["rol"].get("codigo")
    st.session_state["_auth_rol_actual"] = rol
    return roles_permitidos is None or rol in roles_permitidos


def _cerrar_sesion_invalida(cliente) -> bool:
    try:
        metricas.medir_operacion(
            "supabase.sign_out", cliente.auth.sign_out,
            llamada_supabase=True, remota=True,
        )
    except Exception:
        pass
    metricas.cancelar_inicio_login()
    limpiar_datos_aplicacion()
    for clave in CLAVES_AUTENTICACION - {"_supabase_cliente", "_supabase_firma"}:
        st.session_state.pop(clave, None)
    login.render(cliente)
    return False


def render_gate() -> bool:
    """Muestra acceso y devuelve True solo con sesión verificada y empresa autorizada."""
    cliente = metricas.medir_operacion("inicializacion_cliente_supabase", obtener_cliente_supabase)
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
            login.render_actualizar_contrasena(cliente)
            return False
        if not st.session_state.get("_auth_usuario_id"):
            login.render(cliente)
            return False

    if st.session_state.get("_auth_recuperacion_pendiente"):
        login.render_actualizar_contrasena(cliente)
        return False

    if not st.session_state.get("_auth_usuario_id"):
        st.session_state.pop("_auth_login_en_progreso", None)
        login.render(cliente)
        return False
    usuario_id = st.session_state.get("_auth_usuario_id")
    animacion_login = bool(st.session_state.get("_auth_login_en_progreso"))
    contenedor_animacion = None
    if animacion_login:
        contenedor_animacion = st.empty()
        login.mostrar_animacion_acceso("Validando permisos de acceso...", contenedor_animacion)

    def finalizar_animacion_login(exito: bool = False) -> None:
        if contenedor_animacion is not None:
            if exito:
                login.mostrar_animacion_acceso(
                    "Bienvenido a AREX", contenedor_animacion, salida=True,
                )
            else:
                contenedor_animacion.empty()
        st.session_state.pop("_auth_login_en_progreso", None)

    try:
        token_vigente = _asegurar_token_vigente(cliente)
    except Exception:
        finalizar_animacion_login()
        invalidar_cache_autenticacion()
        return _cerrar_sesion_invalida(cliente)

    if token_vigente and _cache_autenticacion_valida(usuario_id):
        datos_usuario = st.session_state["_auth_usuario"]
        membresias = st.session_state["_auth_membresias"]
    else:
        try:
            usuario, datos_usuario, membresias = _obtener_contexto_verificado(
                cliente, usuario_id,
            )
        except ErrorSesionAutenticacion:
            finalizar_animacion_login()
            return _cerrar_sesion_invalida(cliente)
        except ErrorMembresiaAutenticacion:
            finalizar_animacion_login()
            invalidar_cache_autenticacion()
            st.error("No se pudo validar la empresa asociada. Verifica que las migraciones y las políticas RLS estén aplicadas.")
            return False
        except Exception:
            finalizar_animacion_login()
            try:
                metricas.medir_operacion(
                    "supabase.sign_out", cliente.auth.sign_out,
                    llamada_supabase=True, remota=True,
                )
            except Exception:
                pass
            metricas.cancelar_inicio_login()
            limpiar_datos_aplicacion()
            for clave in CLAVES_AUTENTICACION - {"_supabase_cliente", "_supabase_firma"}:
                st.session_state.pop(clave, None)
            login.render(cliente)
            return False
        _guardar_contexto_verificado(usuario, membresias)
    if contenedor_animacion is not None:
        login.mostrar_animacion_acceso("Identificando empresa...", contenedor_animacion)
    if st.session_state.pop("_auth_mensaje_confirmacion", False):
        st.success("Correo confirmado correctamente. Tu sesión está activa.")
    inicio_empresa = time.perf_counter()
    acceso = _mostrar_empresa_activa(cliente, datos_usuario["id"], membresias)
    metricas.registrar_duracion("seleccion_empresa_activa", time.perf_counter() - inicio_empresa)
    if contenedor_animacion is not None:
        if acceso:
            login.mostrar_animacion_acceso(
                "Preparando tu espacio de trabajo...", contenedor_animacion,
            )
            finalizar_animacion_login(exito=True)
        else:
            finalizar_animacion_login()
    return acceso