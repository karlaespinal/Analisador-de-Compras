"""Alerta de rotura: icono de advertencia junto a las pestañas.

Muestra cuántos artículos están en rotura (stock <= 0) con los datos cargados y, al
pulsarlo, abre una ventana con código, stock actual, mínimo, máximo y sugerido de compra.
La regla es la misma que usa el indicador «En rotura» del Dashboard.
"""
from __future__ import annotations

import inspect

import pandas as pd
import streamlit as st

from core import metricas as mt
from core.estado import obtener_mapeo
from ui.estilos import mostrar_df


def _tabla_rotura_cacheada(df, mapeo):
    """Reutiliza la alerta mientras la fuente y las reglas de stock no cambien."""
    clave = (
        tuple(sorted((str(rol), columna) for rol, columna in mapeo.items())),
        bool(st.session_state.get("cfg_transito_stock", False)),
    )
    cache = st.session_state.get("_alerta_rotura_cache")
    if isinstance(cache, dict) and cache.get("df") is df and cache.get("clave") == clave:
        return cache["tabla"]

    tabla = mt.articulos_rotura(df, mapeo)
    st.session_state["_alerta_rotura_cache"] = {"df": df, "clave": clave, "tabla": tabla}
    return tabla


def _datos_alerta() -> tuple[str, int, object]:
    """('vacio' | 'sin_stock' | 'rojo' | 'ok', cantidad, tabla)."""
    df = st.session_state.get("df")
    if df is None:
        return "vacio", 0, None
    tabla = _tabla_rotura_cacheada(df, obtener_mapeo())
    if tabla is None:
        return "sin_stock", 0, None
    return ("rojo" if len(tabla) else "ok"), len(tabla), tabla


def _ventana(tabla, cantidad: int) -> None:
    @st.dialog(f"⚠️ Artículos en rotura o sin stock ({cantidad:,})", width="large")
    def _dlg() -> None:
        st.caption("Stock actual en cero (o vacío). Ordenados por mayor sugerido de compra.")
        q = st.text_input("Buscar", key="alerta_busqueda", placeholder="🔎 Buscar por código o descripción…",
                          label_visibility="collapsed")
        vista = tabla
        if q:
            mascara = tabla.astype(str).apply(
                lambda s: s.str.contains(q, case=False, na=False, regex=False)).any(axis=1)
            vista = tabla[mascara]
        if "Sugerido de compra" in vista.columns:
            total = float(pd.to_numeric(vista["Sugerido de compra"], errors="coerce").fillna(0).sum())
            st.caption(f"**{len(vista):,}** de {cantidad:,} artículos · sugerido total: **{total:,.0f}** unidades")
        else:
            st.caption(f"**{len(vista):,}** de {cantidad:,} artículos")
        column_config = {}
        if "alignment" in inspect.signature(st.column_config.Column).parameters:
            column_config = {
                columna: st.column_config.Column(alignment="center")
                for columna in ("Stock actual", "Mínimo", "Máximo")
                if columna in vista.columns
            }
        mostrar_df(vista, hide_index=True, column_config=column_config,
                   height=min(36 * (len(vista) + 1) + 3, 460))
        st.download_button("Descargar CSV", vista.to_csv(index=False).encode("utf-8-sig"),
                           file_name="articulos_en_rotura.csv", mime="text/csv", key="dl_rotura")

    _dlg()


def render() -> None:
    """Dibuja el botón (se posiciona con CSS sobre la línea de pestañas) y abre la ventana al pulsarlo."""
    nivel, cantidad, tabla = _datos_alerta()
    textos = {
        "rojo": (":material/warning:", f"{cantidad:,} en rotura",
                 f"{cantidad:,} artículos en rotura o sin stock. Clic para ver el detalle."),
        "ok": (":material/check_circle:", "Sin roturas", "Ningún artículo está en rotura."),
        "sin_stock": (":material/warning:", "Stock sin asignar",
                      "Asigna la columna de stock en Configuraciones para detectar roturas."),
        "vacio": (":material/warning:", "Sin datos", "Carga datos para ver las alertas de rotura."),
    }
    icono, etiqueta, ayuda = textos[nivel]
    with st.container(key=f"alerta_stock_{nivel}"):
        pulsado = st.button(etiqueta, icon=icono, key="btn_alerta_stock", help=ayuda)
    if pulsado:
        if nivel == "rojo":
            _ventana(tabla, cantidad)
        else:
            st.toast(ayuda, icon="ℹ️")
