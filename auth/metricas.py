"""Métricas ligeras y sin datos personales para el flujo de autenticación."""
from __future__ import annotations

import logging
import os
import time

import streamlit as st


_CLAVE = "_auth_metricas"
_LOGGER = logging.getLogger("arex.auth")


def _metricas() -> dict | None:
    try:
        estado = st.session_state.get(_CLAVE)
        if not isinstance(estado, dict):
            estado = {
                "reruns": 0,
                "llamadas_supabase": 0,
                "solicitudes_remotas": 0,
                "errores": 0,
                "operaciones": {},
            }
            st.session_state[_CLAVE] = estado
        return estado
    except Exception:
        return None


def _registrar(
    nombre: str,
    duracion_ms: float,
    error: str | None = None,
    *,
    llamada_supabase: bool = False,
    remota: bool = False,
) -> None:
    estado = _metricas()
    if estado is not None:
        if llamada_supabase:
            estado["llamadas_supabase"] = estado.get("llamadas_supabase", 0) + 1
        if remota:
            estado["solicitudes_remotas"] = estado.get("solicitudes_remotas", 0) + 1
        if error:
            estado["errores"] = estado.get("errores", 0) + 1
        operacion = estado.setdefault("operaciones", {}).setdefault(nombre, {
            "llamadas": 0, "errores": 0, "duracion_ms_total": 0.0, "duracion_ms_ultima": 0.0,
        })
        operacion["llamadas"] += 1
        operacion["duracion_ms_total"] += max(0.0, duracion_ms)
        operacion["duracion_ms_ultima"] = max(0.0, duracion_ms)
        if error:
            operacion["errores"] += 1

    if os.getenv("AREX_AUTH_METRICS", "").strip().lower() in {"1", "true", "yes", "on"}:
        _LOGGER.info(
            "AREX_AUTH_METRIC operacion=%s duracion_ms=%.2f error=%s",
            nombre, max(0.0, duracion_ms), error or "ninguno",
        )


def medir_operacion(
    nombre: str,
    operacion,
    *,
    llamada_supabase: bool = False,
    remota: bool = False,
):
    """Ejecuta y mide una operación; nunca guarda argumentos ni mensajes de error."""
    inicio = time.perf_counter()
    tipo_error = None
    try:
        return operacion()
    except Exception as exc:
        tipo_error = type(exc).__name__
        raise
    finally:
        _registrar(
            nombre, (time.perf_counter() - inicio) * 1000, tipo_error,
            llamada_supabase=llamada_supabase, remota=remota,
        )


def registrar_duracion(nombre: str, duracion_segundos: float) -> None:
    _registrar(nombre, duracion_segundos * 1000)


def registrar_rerun() -> None:
    estado = _metricas()
    if estado is not None:
        estado["reruns"] = estado.get("reruns", 0) + 1


def registrar_error(nombre: str) -> None:
    _registrar(nombre, 0.0, "validacion")


def marcar_inicio_login() -> None:
    try:
        st.session_state["_auth_inicio_login_en"] = time.perf_counter()
    except Exception:
        pass


def cancelar_inicio_login() -> None:
    try:
        st.session_state.pop("_auth_inicio_login_en", None)
    except Exception:
        pass


def registrar_llegada_dashboard() -> None:
    try:
        inicio = st.session_state.pop("_auth_inicio_login_en", None)
    except Exception:
        return
    if isinstance(inicio, (int, float)):
        registrar_duracion("llegada_dashboard", time.perf_counter() - inicio)