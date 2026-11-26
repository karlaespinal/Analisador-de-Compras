"""Lectura de configuración segura desde el entorno o Streamlit Secrets."""
from __future__ import annotations

import os
from dataclasses import dataclass

import streamlit as st
from dotenv import load_dotenv

load_dotenv()


@dataclass(frozen=True)
class SupabaseSettings:
    url: str
    anon_key: str
    redirect_url: str | None = None


def _secret(name: str, section: str) -> str | None:
    try:
        value = st.secrets.get(name)
        if value:
            return str(value).strip()
        values = st.secrets.get(section, {})
        if hasattr(values, "get"):
            value = values.get(name.lower().replace("supabase_", ""))
            return str(value).strip() if value else None
    except Exception:
        return None
    return None


def obtener_configuracion_supabase() -> SupabaseSettings | None:
    """Devuelve solo la URL y la clave pública; nunca lee claves de servicio."""
    url = os.getenv("SUPABASE_URL") or _secret("SUPABASE_URL", "supabase")
    anon_key = os.getenv("SUPABASE_ANON_KEY") or _secret("SUPABASE_ANON_KEY", "supabase")
    redirect_url = os.getenv("SUPABASE_REDIRECT_URL") or _secret("SUPABASE_REDIRECT_URL", "supabase")
    if not url or not anon_key:
        return None
    return SupabaseSettings(url=url.rstrip("/"), anon_key=anon_key, redirect_url=redirect_url)