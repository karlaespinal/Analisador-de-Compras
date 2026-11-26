"""Cierre de sesión que elimina los datos del usuario de la sesión de Streamlit."""
from __future__ import annotations

import streamlit as st


def cerrar_sesion(cliente) -> None:
    try:
        cliente.auth.sign_out()
    except Exception:
        pass
    for engine in st.session_state.get("bd_engines", {}).values():
        try:
            engine.dispose()
        except Exception:
            pass
    st.session_state.clear()
    st.rerun()