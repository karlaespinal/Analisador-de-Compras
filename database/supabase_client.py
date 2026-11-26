"""Cliente Supabase aislado por sesión de Streamlit."""
from __future__ import annotations

import streamlit as st
from supabase import Client, create_client

from config.settings import obtener_configuracion_supabase


def obtener_cliente_supabase() -> Client | None:
    """Crea un cliente por sesión; no comparte tokens de acceso entre usuarios."""
    configuracion = obtener_configuracion_supabase()
    if configuracion is None:
        return None
    firma = (configuracion.url, configuracion.anon_key)
    cliente = st.session_state.get("_supabase_cliente")
    if cliente is not None and st.session_state.get("_supabase_firma") == firma:
        return cliente
    try:
        cliente = create_client(configuracion.url, configuracion.anon_key)
    except Exception as exc:
        st.session_state["_supabase_error"] = str(exc)[:300]
        return None
    st.session_state["_supabase_cliente"] = cliente
    st.session_state["_supabase_firma"] = firma
    st.session_state.pop("_supabase_error", None)
    return cliente