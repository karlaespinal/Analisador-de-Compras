"""Cliente Supabase aislado por sesión de Streamlit."""
from __future__ import annotations

from typing import TYPE_CHECKING

import streamlit as st

from config.settings import obtener_configuracion_supabase

if TYPE_CHECKING:
    from supabase import Client


class ClientePerezoso:
    """Inicializa Supabase únicamente cuando la vista necesita usarlo."""

    def __init__(self, url: str, anon_key: str, firma: tuple[str, str]) -> None:
        self._url = url
        self._anon_key = anon_key
        self._firma = firma

    def __getattr__(self, nombre: str):
        if nombre.startswith("__"):
            raise AttributeError(nombre)

        cliente = st.session_state.get("_supabase_cliente")
        if cliente is None or st.session_state.get("_supabase_firma") != self._firma:
            try:
                from supabase import create_client

                cliente = create_client(self._url, self._anon_key)
            except Exception as exc:
                st.session_state["_supabase_error"] = str(exc)[:300]
                raise RuntimeError("No se pudo inicializar Supabase.") from exc
            st.session_state["_supabase_cliente"] = cliente
            st.session_state["_supabase_firma"] = self._firma
            st.session_state.pop("_supabase_error", None)

        return getattr(cliente, nombre)


def obtener_cliente_supabase() -> Client | ClientePerezoso | None:
    """Devuelve el cliente de la sesión o un proxy que lo crea al primer uso."""
    configuracion = obtener_configuracion_supabase()
    if configuracion is None:
        return None
    firma = (configuracion.url, configuracion.anon_key)
    cliente = st.session_state.get("_supabase_cliente")
    if cliente is not None and st.session_state.get("_supabase_firma") == firma:
        return cliente
    return ClientePerezoso(configuracion.url, configuracion.anon_key, firma)