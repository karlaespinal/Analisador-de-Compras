"""Cierre de sesión que elimina los datos del usuario de la sesión de Streamlit."""
from __future__ import annotations

import streamlit as st

from auth import metricas


def cerrar_sesion(cliente) -> None:
    from auth.session import invalidar_cache_autenticacion

    invalidar_cache_autenticacion()
    try:
        metricas.medir_operacion(
            "supabase.sign_out", cliente.auth.sign_out,
            llamada_supabase=True, remota=True,
        )
    except Exception:
        pass
    for engine in st.session_state.get("bd_engines", {}).values():
        try:
            engine.dispose()
        except Exception:
            pass
    st.session_state.clear()
    st.rerun()