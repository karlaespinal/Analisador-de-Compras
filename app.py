"""Analizador de Compra · punto de entrada.

Ejecutar desde esta carpeta:  streamlit run app.py
"""
import streamlit as st

st.set_page_config(
    page_title="Analizador de Compra",
    page_icon="🛒",
    layout="wide",
    initial_sidebar_state="collapsed",
)

from core.estado import iniciar_estado  # noqa: E402  (set_page_config debe ir primero)
from auth import companies as auth_companies, session as auth_session  # noqa: E402
from ui import alertas, arex, configuraciones, dashboard, datos_lineal, estilos, tablas_relacionadas, en_vivo, proyectado  # noqa: E402


def main() -> None:
    if not auth_session.render_gate():
        return
    iniciar_estado()
    estilos.aplicar_estilos()
    estilos.encabezado(
        "Analizador de Compra",
        "Compras locales e internacionales · stock, lead time, mínimos y máximos, sugeridos y tendencias",
    )

    # La alerta de rotura se posiciona (CSS) sobre la misma línea que las pestañas.
    with st.container(key="tabs_wrap"):
        alertas.render()
        tab_dashboard, tab_datos, tab_rel, tab_live, tab_proy, tab_config = st.tabs(
            ["Dashboard", "Datos lineal", "Tablas relacionadas", "🔴 En vivo", "📈 Proyectado",
             "Configuraciones"])
    with tab_proy:
        proyectado.render()
    with tab_dashboard:
        dashboard.render()
    with tab_datos:
        datos_lineal.render()
    with tab_rel:
        tablas_relacionadas.render()
    with tab_config:
        configuraciones.render()
        auth_companies.render_gestion_equipo()
    with tab_live:
        en_vivo.render()
    # Chatbot flotante (abajo a la derecha): permanece disponible en todas las pestañas.
    arex.render()


main()
