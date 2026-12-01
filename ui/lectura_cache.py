"""Caché breve de consultas de interfaz con invalidación manual."""
from __future__ import annotations

import time
from uuid import uuid4

import streamlit as st

from core.medicion_lectura import medir_dataframe
from database.consultas import (
    contar_registros,
    consultar_pagina,
    listar_bases_disponibles,
    listar_esquemas,
    listar_tablas,
    obtener_columnas,
    limpiar_cache_reflexion,
)

TTL_LECTURA_SEGUNDOS = 30


def clave_engine(engine, motor: str | None = None) -> str:
    """Distingue conexiones y sesiones sin incluir la contraseña en la clave."""
    url = engine.url.render_as_string(hide_password=True)
    try:
        scope = st.session_state.get("_arex_cache_sesion")
        if not scope:
            scope = uuid4().hex
            st.session_state["_arex_cache_sesion"] = scope
    except Exception:
        scope = f"standalone-{id(engine)}"
    return f"{motor or engine.dialect.name}:{url}:{id(engine)}:{scope}"


@st.cache_data(ttl=TTL_LECTURA_SEGUNDOS, max_entries=256, show_spinner=False)
def _listar_bases(_engine, identidad: str) -> list[str]:
    return listar_bases_disponibles(_engine)


@st.cache_data(ttl=TTL_LECTURA_SEGUNDOS, max_entries=256, show_spinner=False)
def _listar_esquemas(_engine, identidad: str) -> list[str]:
    return listar_esquemas(_engine)


@st.cache_data(ttl=TTL_LECTURA_SEGUNDOS, max_entries=512, show_spinner=False)
def _listar_tablas(_engine, identidad: str, esquema: str | None) -> list[str]:
    return listar_tablas(_engine, esquema)


@st.cache_data(ttl=TTL_LECTURA_SEGUNDOS, max_entries=512, show_spinner=False)
def _obtener_columnas(_engine, identidad: str, tabla: str, esquema: str | None):
    return obtener_columnas(_engine, tabla, esquema)


@st.cache_data(ttl=TTL_LECTURA_SEGUNDOS, max_entries=512, show_spinner=False)
def _contar_registros(_engine, identidad: str, tabla: str, esquema: str | None,
                      buscar: str, filtro_columna: str | None, filtro_valor: str) -> int:
    return contar_registros(_engine, tabla, esquema, buscar, filtro_columna, filtro_valor)


@st.cache_data(ttl=TTL_LECTURA_SEGUNDOS, max_entries=16, show_spinner=False)
def _consultar_pagina(_engine, identidad: str, tabla: str, esquema: str | None,
                      pagina: int, tamano: int, buscar: str, ordenar: str | None,
                      descendente: bool, columnas: tuple[str, ...] | None,
                      filtro_columna: str | None, filtro_valor: str):
    inicio = time.perf_counter()
    df = consultar_pagina(
        _engine, tabla, esquema, pagina, tamano, buscar, ordenar, descendente,
        list(columnas) if columnas is not None else None, filtro_columna, filtro_valor,
    )
    metricas = medir_dataframe(df)
    metricas["consulta_s"] = time.perf_counter() - inicio
    metricas["total_s"] = metricas["consulta_s"]
    return df, metricas


def listar_bases_cacheadas(engine, motor: str | None = None) -> list[str]:
    return _listar_bases(engine, clave_engine(engine, motor))


def listar_esquemas_cacheados(engine, motor: str | None = None) -> list[str]:
    return _listar_esquemas(engine, clave_engine(engine, motor))


def listar_tablas_cacheadas(engine, esquema: str | None = None, motor: str | None = None) -> list[str]:
    return _listar_tablas(engine, clave_engine(engine, motor), esquema)


def obtener_columnas_cacheadas(engine, tabla: str, esquema: str | None = None,
                               motor: str | None = None):
    return _obtener_columnas(engine, clave_engine(engine, motor), tabla, esquema)


def contar_registros_cacheados(engine, tabla: str, esquema: str | None = None,
                               buscar: str = "", filtro_columna: str | None = None,
                               filtro_valor: str = "", motor: str | None = None) -> int:
    return _contar_registros(
        engine, clave_engine(engine, motor), tabla, esquema, buscar, filtro_columna, filtro_valor,
    )


def consultar_pagina_cacheada(engine, tabla: str, esquema: str | None = None,
                              pagina: int = 1, tamano: int = 500, buscar: str = "",
                              ordenar: str | None = None, descendente: bool = False,
                              columnas: list[str] | None = None, filtro_columna: str | None = None,
                              filtro_valor: str = "", motor: str | None = None):
    inicio = time.perf_counter()
    df, metricas = _consultar_pagina(
        engine, clave_engine(engine, motor), tabla, esquema, pagina, tamano, buscar, ordenar,
        descendente, tuple(columnas) if columnas is not None else None, filtro_columna, filtro_valor,
    )
    metricas = dict(metricas)
    metricas["respuesta_s"] = time.perf_counter() - inicio
    return df, metricas


def invalidar_cache_lectura() -> None:
    """Fuerza una nueva lectura de metadatos, conteos y páginas desde la base de datos."""
    limpiar_cache_reflexion()
    for funcion in (_listar_bases, _listar_esquemas, _listar_tablas, _obtener_columnas,
                    _contar_registros, _consultar_pagina):
        funcion.clear()