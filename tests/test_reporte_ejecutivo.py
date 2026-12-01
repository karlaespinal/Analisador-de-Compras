from __future__ import annotations

import json
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

import altair as alt
import pandas as pd
from streamlit.testing.v1 import AppTest

from auth import session as auth_session
from core import arex, reporte_ejecutivo, reporte_pdf
from ui import alertas, arex as arex_ui


def _colector_prueba() -> dict:
    datos = pd.DataFrame({"Mes": ["M.12", "M.1"], "Unidades": [10, 15]})
    grafico = alt.Chart(datos).mark_line().encode(x="Mes:N", y="Unidades:Q")
    tabla = pd.DataFrame({"Código": [f"SKU-{i}" for i in range(30)], "Stock": range(30)})
    return {
        "secciones": {
            "Ventas": {
                "graficos": [
                    {"titulo": "Ventas mensuales", "subtitulo": "Histórico real", "chart": grafico,
                     "datos": datos, "orientacion": "landscape"},
                    {"titulo": "Ventas secundarias", "subtitulo": "Otro análisis", "chart": grafico,
                     "datos": datos, "orientacion": "portrait"},
                ],
                "tablas": [{"titulo": "Detalle de artículos", "datos": tabla, "filas_total": len(tabla)}],
            },
            "Inventario": {
                "graficos": [{"titulo": "Sin datos", "subtitulo": "", "chart": grafico,
                              "datos": pd.DataFrame(columns=["Grupo", "Valor"])}],
                "tablas": [],
            },
        }
    }


class PruebasPreparacionInforme(unittest.TestCase):
    def test_niveles_filtran_detalles_y_excluyen_analisis_vacios(self):
        colector = _colector_prueba()
        descripciones = {"Ventas": "Historial comercial", "Inventario": "Existencias"}
        kpis = {"skus": 30, "valor_inventario": None}

        ejecutiva = reporte_ejecutivo.preparar_reporte(colector, kpis, descripciones, "Ejecutiva")
        analitica = reporte_ejecutivo.preparar_reporte(colector, kpis, descripciones, "Analítica")
        detallada = reporte_ejecutivo.preparar_reporte(colector, kpis, descripciones, "Detallada")

        self.assertEqual(ejecutiva["dashboards_incluidos"], 1)
        self.assertEqual(ejecutiva["dashboards_excluidos"], 1)
        self.assertEqual(len(ejecutiva["secciones"][0]["graficos"]), 1)
        self.assertFalse(ejecutiva["secciones"][0]["tablas"])
        self.assertEqual(len(analitica["secciones"][0]["graficos"]), 2)
        self.assertEqual(len(analitica["secciones"][0]["tablas"][0]["filas_incluidas"]), 10)
        self.assertEqual(len(detallada["secciones"][0]["tablas"][0]["filas_incluidas"]), 25)
        self.assertEqual(analitica["kpis"], [{"nombre": "Artículos analizados", "valor": 30}])

    def test_sin_analisis_valido_no_incluye_secciones_vacias(self):
        datos_vacios = pd.DataFrame({"Valor": [None, None]})
        grafico_vacio = alt.Chart(datos_vacios).mark_bar().encode(x="Valor:Q")
        colector = {"secciones": {"Ventas": {
            "graficos": [{"titulo": "Gráfico sin valores", "chart": grafico_vacio,
                          "datos": datos_vacios, "orientacion": "portrait"}],
            "tablas": [{"titulo": "Tabla sin valores", "datos": datos_vacios}],
        }}}
        reporte = reporte_ejecutivo.preparar_reporte(
            colector, {"skus": float("nan")},
            {"Ventas": "Ventas"}, "Analítica",
        )
        self.assertEqual(reporte["secciones"], [])
        self.assertEqual(reporte["dashboards_excluidos"], 1)
        self.assertEqual(reporte["kpis"], [])

    def test_cache_key_depende_del_tenant_objetivo_y_datos_exportables(self):
        colector = _colector_prueba()
        reporte = reporte_ejecutivo.preparar_reporte(
            colector, {"skus": 30}, {"Ventas": "Historial"}, "Analítica",
        )
        clave = reporte_ejecutivo.clave_reporte(reporte, "Empresa", "Proyecto", "Objetivo", "E1", "U1", "")
        self.assertEqual(
            clave,
            reporte_ejecutivo.clave_reporte(reporte, "Empresa", "Proyecto", "Objetivo", "E1", "U1", ""),
        )
        self.assertNotEqual(
            clave,
            reporte_ejecutivo.clave_reporte(reporte, "Empresa", "Proyecto", "Otro", "E1", "U1", ""),
        )
        self.assertNotEqual(
            clave,
            reporte_ejecutivo.clave_reporte(reporte, "Empresa", "Proyecto", "Objetivo", "E2", "U1", ""),
        )
        self.assertNotEqual(
            clave,
            reporte_ejecutivo.clave_reporte(reporte, "Empresa", "Proyecto", "Objetivo", "E1", "U1", "Grupo: otro"),
        )


class PruebasIntegracionArex(unittest.TestCase):
    def test_arex_agrupa_todos_los_analisis_en_una_sola_llamada_sin_herramientas(self):
        reporte = reporte_ejecutivo.preparar_reporte(
            _colector_prueba(), {}, {"Ventas": "Ventas"}, "Ejecutiva",
        )
        respuesta = {
            "resumen": "Los períodos comparados presentan las cantidades indicadas.",
            "secciones": [{"categoria": "Ventas", "explicacion": "Comparación mensual.",
                           "hallazgos": [], "interpretacion": "Demanda observada.", "recomendaciones": []}],
            "conclusiones": ["Revisar el histórico."], "recomendaciones_generales": [],
        }
        cliente = Mock()
        cliente.models.generate_content.return_value = SimpleNamespace(text=json.dumps(respuesta))

        with patch.object(arex, "obtener_api_key", return_value="clave-simulada"), patch(
            "google.genai.Client", return_value=cliente,
        ) as cliente_genai:
            interpretaciones, error = reporte_ejecutivo.generar_interpretaciones(
                reporte, "Revisar ventas", "Empresa", "Proyecto",
            )

        self.assertIsNone(error)
        self.assertEqual(interpretaciones["secciones"][0]["categoria"], "Ventas")
        self.assertEqual(cliente_genai.call_count, 1)
        self.assertEqual(cliente.models.generate_content.call_count, 1)
        self.assertFalse(cliente.models.generate_content.call_args.kwargs["config"].get("tools"))
        cliente.close.assert_called_once()

    def test_ausencia_de_gemini_activa_contingencia_sin_red(self):
        reporte = reporte_ejecutivo.preparar_reporte(
            _colector_prueba(), {}, {"Ventas": "Ventas"}, "Ejecutiva",
        )
        with patch.object(arex, "obtener_api_key", return_value=""):
            interpretaciones, error = reporte_ejecutivo.generar_interpretaciones(
                reporte, "Objetivo", "Empresa", "Proyecto",
            )
        self.assertIsNone(interpretaciones)
        fallback = reporte_ejecutivo.interpretacion_contingencia(reporte, error)
        self.assertFalse(fallback["ia_disponible"])
        self.assertFalse(fallback["recomendaciones_generales"])


class PruebasDocumentoPdf(unittest.TestCase):
    def test_render_de_figura_y_pdf_valido_en_memoria(self):
        reporte = reporte_ejecutivo.preparar_reporte(
            _colector_prueba(), {"skus": 30}, {"Ventas": "Historial comercial"}, "Ejecutiva",
        )
        imagenes, errores = reporte_pdf.renderizar_graficos(reporte)
        self.assertEqual(errores, 0)
        self.assertIn("0:0", imagenes)
        interpretaciones = reporte_ejecutivo.interpretacion_contingencia(reporte, "Gemini no configurado")
        archivo = reporte_pdf.crear_pdf(
            reporte,
            {"compania": "Empresa de prueba", "proyecto": "Revisión", "objetivo": "Analizar ventas",
             "fecha_generacion": "28/11/2026 07:00", "usuario": "analista", "filtros": "Sin filtros"},
            interpretaciones, imagenes, errores,
        )
        self.assertTrue(archivo.startswith(b"%PDF-"))
        self.assertGreater(len(archivo), 1000)
        self.assertEqual(reporte["dashboards_incluidos"], 1)

    def test_informe_con_varias_categorias_y_graficos_se_construye_completo(self):
        datos = pd.DataFrame({"Grupo": [f"G{i}" for i in range(12)], "Valor": range(12)})
        chart = alt.Chart(datos).mark_bar().encode(x="Grupo:N", y="Valor:Q")
        colector = {"secciones": {}}
        for indice in range(4):
            colector["secciones"][f"Categoría {indice}"] = {
                "graficos": [
                    {"titulo": f"Indicador {j}", "subtitulo": "Resumen medido", "chart": chart,
                     "datos": datos, "orientacion": "landscape" if j % 2 else "portrait"}
                    for j in range(2)
                ],
                "tablas": [],
            }
        categorias = {f"Categoría {indice}": "Análisis con datos" for indice in range(4)}
        reporte = reporte_ejecutivo.preparar_reporte(colector, {"skus": 12}, categorias, "Analítica")
        imagenes, errores = reporte_pdf.renderizar_graficos(reporte)
        interpretaciones = reporte_ejecutivo.interpretacion_contingencia(reporte, "IA no configurada")
        archivo = reporte_pdf.crear_pdf(
            reporte,
            {"compania": "Empresa", "proyecto": "Revisión extensa", "objetivo": "Revisar datos",
             "fecha_generacion": "28/11/2026 07:00"},
            interpretaciones, imagenes, errores,
        )
        self.assertTrue(archivo.startswith(b"%PDF-"))
        self.assertEqual(len(reporte["secciones"]), 4)
        self.assertGreater(len(archivo), 10_000)


class PruebasInterfazExportacion(unittest.TestCase):
    def test_boton_abre_configuracion_obligatoria_sin_perder_filtros(self):
        df = pd.DataFrame({
            "SKU": ["A", "B"], "Stock": [0, 8], "Mínimo": [4, 2], "Máximo": [20, 10],
            "Costo": [12.5, 8.0], "Proveedor": ["Proveedor 1", "Proveedor 2"],
            "Lead time": [7, 14], "Procedencia": ["Local", "Importado"],
            "Grupo": ["Grupo A", "Grupo A"], "M.12": [4, 2], "M.1": [7, 3],
        })
        app_path = Path(__file__).resolve().parents[1] / "app.py"
        app = AppTest.from_file(str(app_path))
        app.session_state["df"] = df
        app.session_state["map_codigo"] = "SKU"
        app.session_state["map_stock"] = "Stock"
        app.session_state["map_minimo"] = "Mínimo"
        app.session_state["map_maximo"] = "Máximo"
        app.session_state["map_costo"] = "Costo"
        app.session_state["map_proveedor"] = "Proveedor"
        app.session_state["map_leadtime"] = "Lead time"
        app.session_state["map_procedencia"] = "Procedencia"
        app.session_state["map_grupo"] = "Grupo"
        app.session_state["map_ventas_ultimo"] = "M.12"
        app.session_state["map_ventas_actual"] = "M.1"
        app.session_state["categorias_dashboard"] = "Presentación"
        app.session_state["f_proc"] = ["Local"]

        with (
            patch.object(auth_session, "render_gate", return_value=True),
            patch.object(alertas, "render"),
            patch.object(arex_ui, "render"),
            patch.object(reporte_ejecutivo, "generar_interpretaciones", return_value=(None, "IA no configurada")),
            patch.object(reporte_pdf, "renderizar_graficos", return_value=({}, 0)) as renderizar,
            patch.object(reporte_pdf, "crear_pdf", return_value=b"%PDF-TEST") as crear_pdf,
        ):
            app.run(timeout=30)
            self.assertFalse(app.exception)
            colector = app.session_state["_arex_reporte_pdf_colector"]
            self.assertTrue(any(datos["graficos"] for datos in colector["secciones"].values()))
            app.button(key="arex_exportar_presentacion_pdf").click()
            app.run(timeout=30)
            self.assertFalse(app.exception)
            next(boton for boton in app.button if boton.label == "Cancelar").click()
            app.run(timeout=30)
            self.assertFalse(app.exception)
            self.assertFalse(app.session_state.get("_arex_reporte_pdf_dialogo", False))
            self.assertEqual(list(app.session_state["f_proc"]), ["Local"])
            app.button(key="arex_exportar_presentacion_pdf").click()
            app.run(timeout=30)
            app.text_input(key="arex_pdf_compania").set_value("Empresa de prueba")
            app.text_input(key="arex_pdf_proyecto").set_value("Proyecto de prueba")
            app.text_area(key="arex_pdf_objetivo").set_value("Revisar ventas e inventario")
            next(boton for boton in app.button if boton.label == "Generar PDF").click()
            app.run(timeout=30)
            self.assertFalse(app.exception)
            self.assertEqual(app.session_state["_arex_reporte_pdf_cache"]["pdf"], b"%PDF-TEST")
            next(boton for boton in app.button if boton.label == "Generar PDF").click()
            app.run(timeout=30)
            self.assertFalse(app.exception)
            self.assertEqual(renderizar.call_count, 1)
            self.assertEqual(crear_pdf.call_count, 1)

        self.assertFalse(app.exception)
        self.assertIn("Nombre de la compañía *", [item.label for item in app.text_input])
        self.assertIn("Nombre del proyecto *", [item.label for item in app.text_input])
        self.assertIn("Objetivo de la presentación *", [item.label for item in app.text_area])
        self.assertEqual(list(app.session_state["f_proc"]), ["Local"])


if __name__ == "__main__":
    unittest.main()