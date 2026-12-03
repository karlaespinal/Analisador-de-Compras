"""Pruebas de los datos mensuales usados por el Dashboard de Vendedores."""
from __future__ import annotations

import unittest

import pandas as pd


class PruebasSeriesMensualesVendedores(unittest.TestCase):
    def test_usa_mapeos_m12_a_m1_y_suma_las_filas(self):
        from core.vendedores.metricas import construir_series_mensuales

        meses = [f"M.{mes}" for mes in range(12, 0, -1)]
        datos = pd.DataFrame({
            f"unidades_{mes}": [mes, mes * 2]
            for mes in range(12, 0, -1)
        } | {
            f"netas_{mes}": [mes * 10, mes * 20]
            for mes in range(12, 0, -1)
        })
        unidades = [f"unidades_{mes}" for mes in range(12, 0, -1)]
        netas = [f"netas_{mes}" for mes in range(12, 0, -1)]

        resultado = construir_series_mensuales(datos, {}, unidades, netas)

        self.assertEqual(resultado["Mes"].tolist(), meses)
        self.assertEqual(resultado.loc[0, "Unidades"], 36)
        self.assertEqual(resultado.loc[0, "Ventas netas"], 360)
        self.assertEqual(resultado.loc[11, "Unidades"], 3)

    def test_infiere_los_meses_intermedios_desde_los_dos_extremos(self):
        from core.vendedores.metricas import resolver_columnas_historicas

        columnas = [
            columna
            for mes in range(12, 0, -1)
            for columna in (f"Unidades M.{mes}", f"Ventas netas M.{mes}")
        ]

        unidades = resolver_columnas_historicas(columnas, "Unidades M.12", "Unidades M.1")
        ventas = resolver_columnas_historicas(columnas, "Ventas netas M.12", "Ventas netas M.1")

        self.assertEqual(unidades, [f"Unidades M.{mes}" for mes in range(12, 0, -1)])
        self.assertEqual(ventas, [f"Ventas netas M.{mes}" for mes in range(12, 0, -1)])

    def test_no_infiere_si_los_extremos_no_comparten_nomenclatura(self):
        from core.vendedores.metricas import resolver_columnas_historicas

        resueltas = resolver_columnas_historicas(
            ["Unidades M.12", "Ventas netas M.1"], "Unidades M.12", "Ventas netas M.1",
        )

        self.assertEqual(resueltas, [None] * 12)


def _render_mapeo_historico():
    from ui.vendedores import _editar_mapeo_historico

    _editar_mapeo_historico([f"Unidades M.{mes}" for mes in range(12, 0, -1)])

    def test_calcula_ventas_mensuales_desde_fecha_cantidad_e_importe(self):
        from core.vendedores.metricas import construir_series_mensuales

        datos = pd.DataFrame({
            "fecha": ["2025-12-03", "2026-01-02", "2026-01-12"],
            "cantidad": [2, 1, 3],
            "neto": [20, 15, 45],
        })

        resultado = construir_series_mensuales(
            datos,
            {"fecha_venta": "fecha", "cantidad": "cantidad", "importe_neto": "neto"},
        )

        self.assertEqual(resultado["Mes"].tolist(), [f"M.{mes}" for mes in range(12, 0, -1)])
        self.assertEqual(resultado["Unidades"].iloc[-1], 4)
        self.assertEqual(resultado["Ventas netas"].iloc[-1], 60)
        self.assertTrue(pd.isna(resultado["Unidades"].iloc[0]))


class PruebasBrilloFondo(unittest.TestCase):
    def test_brillo_ajusta_solo_la_capa_de_fondo(self):
        from ui.estilos import generar_css_fondo

        css = generar_css_fondo("fondo1.jpg", brillo=60)

        self.assertIn("rgba(0, 0, 0, 0.400)", css)
        self.assertIn("background-image: linear-gradient", css)

    def test_brillo_oscurece_el_fondo_base_si_no_hay_imagen(self):
        from ui.estilos import generar_css_fondo

        css = generar_css_fondo("Sin fondo", brillo=60)

        self.assertIn("background-color: rgb(153, 153, 153) !important", css)
        self.assertIn('data-testid="stMainBlockContainer"', css)

    def test_estilos_globales_aplican_el_brillo_guardado_sin_imagen(self):
        from unittest.mock import patch

        from ui import estilos

        with (
            patch.object(estilos.st, "session_state", {
                "cfg_fondo": "Sin fondo", "cfg_fondo_brillo": 60,
            }),
            patch.object(estilos.st, "markdown") as markdown,
        ):
            estilos.aplicar_estilos()

        self.assertIn("background-color: rgb(153, 153, 153) !important", markdown.call_args.args[0])

    def test_pestana_general_muestra_el_control_de_brillo(self):
        from streamlit.testing.v1 import AppTest

        app = AppTest.from_function(_render_general).run()

        self.assertEqual(len(app.exception), 0)
        self.assertTrue(any(slider.label == "Brillo del fondo" for slider in app.slider))
        self.assertFalse(next(slider for slider in app.slider if slider.label == "Brillo del fondo").disabled)

    def test_mapeo_historico_solo_pide_los_extremos_de_cada_serie(self):
        from streamlit.testing.v1 import AppTest

        app = AppTest.from_function(_render_mapeo_historico).run(timeout=15)

        self.assertEqual(len(app.exception), 0)
        self.assertEqual(len(app.selectbox), 4)

    def test_preferencia_de_brillo_se_incluye_en_persistencia(self):
        from unittest.mock import patch

        from core import estado

        with patch.object(estado.st, "session_state", {"cfg_fondo_brillo": 60}):
            preferencias = estado._construir_preferencias()

        self.assertEqual(preferencias["cfg_fondo_brillo"], 60)


def _render_general():
    from ui.configuraciones import _generales

    _generales()


class PruebasDashboardVendedores(unittest.TestCase):
    def test_dashboard_sin_fuentes_se_renderiza_sin_error(self):
        from streamlit.testing.v1 import AppTest

        app = AppTest.from_function(_render_dashboard).run()

        self.assertEqual(len(app.exception), 0)
        self.assertTrue(any(tab.label == "Vendedores" for tab in app.tabs))

    def test_dashboard_muestra_kpis_y_grafico_con_fuente_comercial(self):
        from streamlit.testing.v1 import AppTest

        app = AppTest.from_function(_render_dashboard_con_datos).run(timeout=15)

        self.assertEqual(len(app.exception), 0)
        self.assertTrue(any(metric.label == "Unidades vendidas · 12 meses" for metric in app.metric))


def _render_dashboard():
    from ui.dashboard import render

    render()


def _render_dashboard_con_datos():
    import pandas as pd
    import streamlit as st

    from core.vendedores.mapeo import firma_estructura
    from ui.dashboard import render

    datos = pd.DataFrame({
        "fecha": ["2026-01-03", "2026-02-02"],
        "cantidad": [2, 5],
        "neto": [20, 75],
        "vendedor": ["Ana", "Luis"],
    })
    firma = firma_estructura(list(datos.columns), {col: str(datos[col].dtype) for col in datos})
    st.session_state["vend_fuente_comercial"] = {"tipo": "CSV", "firma_estructura": firma}
    st.session_state["vend_map_comercial"] = {
        "fecha_venta": "fecha", "cantidad": "cantidad", "importe_neto": "neto", "vendedor": "vendedor",
    }
    st.session_state["_vend_datos_comercial"] = datos
    st.session_state["_vend_firma_comercial"] = firma
    render()


if __name__ == "__main__":
    unittest.main()