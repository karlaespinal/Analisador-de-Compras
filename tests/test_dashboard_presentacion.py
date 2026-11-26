from pathlib import Path
import unittest

import pandas as pd
from streamlit.testing.v1 import AppTest
from unittest.mock import patch

from auth import session as auth_session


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

        with patch.object(auth_session, "render_gate", return_value=True):
            app.run(timeout=30)

            self.assertFalse(app.exception)
            self.assertTrue(any("Presentación ejecutiva" in str(element.value) for element in app.markdown))
            self.assertTrue(any("Forecasting de ventas" in str(element.value) for element in app.markdown))

            for nivel in ("Familia", "Marca"):
                app.session_state["forecast_nivel_ventas"] = nivel
                app.run(timeout=30)
                self.assertFalse(app.exception)


if __name__ == "__main__":
    unittest.main()