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
    if st.session_state.pop("_ir_a_proyectado", False):
        st.session_state["pestanas_principales"] = "📈 Proyectado"
    estilos.aplicar_estilos()
    estilos.encabezado(
        "Analizador de Compra",
        "Compras locales e internacionales · stock, lead time, mínimos y máximos, sugeridos y tendencias",
    )

    # La alerta de rotura se posiciona (CSS) sobre la misma línea que las pestañas.
    with st.container(key="tabs_wrap"):
        alertas.render()
        pestañas, carga_diferida = estilos.pestañas_con_carga_diferida(
            ["Dashboard", "Datos lineal", "Tablas relacionadas", "🔴 En vivo", "📈 Proyectado",
             "Configuraciones"],
            key="pestanas_principales",
        )
    tab_dashboard, tab_datos, tab_rel, tab_live, tab_proy, tab_config = pestañas
    st.session_state["_app_tab_en_vivo_abierta"] = (
        not carga_diferida or bool(getattr(tab_live, "open", True))
    )
    for tab, renderizador in (
        (tab_dashboard, dashboard.render),
        (tab_datos, datos_lineal.render),
        (tab_rel, tablas_relacionadas.render),
        (tab_live, en_vivo.render),
        (tab_proy, proyectado.render),
    ):
        if not carga_diferida or bool(getattr(tab, "open", True)):
            with tab:
                renderizador()
    if not carga_diferida or bool(getattr(tab_config, "open", True)):
        with tab_config:
            configuraciones.render()
            auth_companies.render_gestion_equipo()
    # Chatbot flotante (abajo a la derecha): permanece disponible en todas las pestañas.
    arex.render()


main()
