from pathlib import Path
import unittest

import pandas as pd
from streamlit.testing.v1 import AppTest
from unittest.mock import patch

from auth import session as auth_session
from ui import (
    alertas, arex, configuraciones, dashboard, datos_lineal, en_vivo, proyectado,
    tablas_relacionadas,
)


class PruebasPresentacionDashboard(unittest.TestCase):
    def test_dashboard_renderiza_presentacion_completa_sin_colisiones(self):
        meses = {f"M.{12 - i}": [4 + i, 2 + i] for i in range(12)}
        df = pd.DataFrame({
            "SKU": ["A", "B"],
            "Descripción": ["Artículo A", "Artículo B"],
            "Stock": [0, 8],
            "Mínimo": [4, 2],
            "Máximo": [20, 10],
            "Costo": [12.5, 8.0],
            "Proveedor": ["Proveedor 1", "Proveedor 2"],
            "Lead time": [7, 14],
            "Procedencia": ["Local", "Importado"],
            "Grupo": ["Grupo A", "Grupo A"],
            "Marca": ["Marca X", "Marca X"],
            **meses,
        })
        archivo_app = Path(__file__).resolve().parents[1] / "app.py"
        app = AppTest.from_file(str(archivo_app))
        app.session_state["df"] = df
        app.session_state["map_codigo"] = "SKU"
        app.session_state["map_descripcion"] = "Descripción"
        app.session_state["map_stock"] = "Stock"
        app.session_state["map_minimo"] = "Mínimo"
        app.session_state["map_maximo"] = "Máximo"
        app.session_state["map_costo"] = "Costo"
        app.session_state["map_proveedor"] = "Proveedor"
        app.session_state["map_leadtime"] = "Lead time"
        app.session_state["map_procedencia"] = "Procedencia"
        app.session_state["map_grupo"] = "Grupo"
        app.session_state["map_marca"] = "Marca"
        app.session_state["map_ventas_ultimo"] = "M.12"
        app.session_state["map_ventas_actual"] = "M.1"
        app.session_state["categorias_dashboard"] = "Ventas"

        with patch.object(auth_session, "render_gate", return_value=True):
            app.run(timeout=30)

            self.assertFalse(app.exception)
            self.assertTrue(any("Forecasting de ventas" in str(element.value) for element in app.markdown))

            for nivel in ("Familia", "Marca"):
                app.session_state["forecast_nivel_ventas"] = nivel
                app.run(timeout=30)
                self.assertFalse(app.exception)

            app.session_state["categorias_dashboard"] = "Presentación"
            app.run(timeout=30)
            self.assertFalse(app.exception)
            self.assertTrue(any("Presentación ejecutiva" in str(element.value) for element in app.markdown))

    def test_solo_renderiza_la_pestana_principal_activa_y_mantiene_los_bloques_globales(self):
        archivo_app = Path(__file__).resolve().parents[1] / "app.py"
        app = AppTest.from_file(str(archivo_app))
        with (
            patch.object(auth_session, "render_gate", return_value=True),
            patch.object(alertas, "render") as render_alertas,
            patch.object(arex, "render") as render_arex,
            patch.object(dashboard, "render") as render_dashboard,
            patch.object(datos_lineal, "render") as render_datos,
            patch.object(tablas_relacionadas, "render") as render_relaciones,
            patch.object(en_vivo, "render") as render_en_vivo,
            patch.object(proyectado, "render") as render_proyectado,
            patch.object(configuraciones, "render") as render_configuraciones,
        ):
            app.run(timeout=30)

        self.assertFalse(app.exception)
        self.assertEqual(render_dashboard.call_count, 1)
        self.assertEqual(render_datos.call_count, 0)
        self.assertEqual(render_relaciones.call_count, 0)
        self.assertEqual(render_en_vivo.call_count, 0)
        self.assertEqual(render_proyectado.call_count, 0)
        self.assertEqual(render_configuraciones.call_count, 0)
        self.assertEqual(render_alertas.call_count, 1)
        self.assertEqual(render_arex.call_count, 1)

    def test_presentacion_reutiliza_estado_stock_con_filtros_activos(self):
        df = pd.DataFrame({
            "SKU": ["A", "B", "C"],
            "Stock": [0, 3, 5],
            "Mínimo": [2, 4, 4],
            "Procedencia": ["Local", "Importado", "Local"],
            "Grupo": ["G1", "G2", "G1"],
        })
        archivo_app = Path(__file__).resolve().parents[1] / "app.py"
        app = AppTest.from_file(str(archivo_app))
        app.session_state["df"] = df
        app.session_state["map_codigo"] = "SKU"
        app.session_state["map_stock"] = "Stock"
        app.session_state["map_minimo"] = "Mínimo"
        app.session_state["map_procedencia"] = "Procedencia"
        app.session_state["map_grupo"] = "Grupo"
        app.session_state["f_proc"] = ["Local"]
        app.session_state["pestanas_principales"] = "Dashboard"
        app.session_state["categorias_dashboard"] = "Presentación"

        with (
            patch.object(auth_session, "render_gate", return_value=True),
            patch.object(alertas, "render"),
            patch.object(arex, "render"),
            patch.object(dashboard, "_contenido_resumen"),
            patch.object(dashboard, "_contenido_ventas"),
            patch.object(dashboard, "_contenido_inventario"),
            patch.object(dashboard, "_contenido_compras"),
            patch.object(dashboard, "_contenido_proveedores"),
            patch.object(dashboard, "_contenido_finanzas"),
            patch.object(dashboard.mt, "estado_stock", wraps=dashboard.mt.estado_stock) as estado_stock,
        ):
            app.run(timeout=30)

        self.assertFalse(app.exception)
        claves_estado = [
            (id(llamada.args[0]), len(llamada.args[0]), llamada.args[1].get("stock"),
             llamada.args[1].get("minimo"), llamada.args[1].get("transito"))
            for llamada in estado_stock.call_args_list
        ]
        self.assertEqual(estado_stock.call_count, 1, claves_estado)


if __name__ == "__main__":
    unittest.main()