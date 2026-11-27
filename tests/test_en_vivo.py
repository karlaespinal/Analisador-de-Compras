"""Pruebas del análisis de ventas de la pestaña En vivo."""
import unittest

import pandas as pd
from unittest.mock import patch

from core.en_vivo import analizar_ventas, sugerir_campos_venta
from ui import en_vivo


class PruebasEnVivo(unittest.TestCase):
    def test_fragmento_no_consulta_fuente_si_la_pestana_esta_cerrada(self):
        estado_original = en_vivo.st.session_state
        try:
            en_vivo.st.session_state = {"_app_tab_en_vivo_abierta": False}
            with patch.object(en_vivo, "_configurar_fuente") as configurar_fuente:
                en_vivo.render()
            configurar_fuente.assert_not_called()
        finally:
            en_vivo.st.session_state = estado_original

    def test_analiza_fechas_y_cantidades_con_formato_local(self):
        df = pd.DataFrame({
            "Fecha de venta": ["31/01/2025", "01/02/2025"],
            "SKU": ["A", "B"],
            "Unidades vendidas": ["1.234,50", "2,5"],
        })

        resultado = analizar_ventas(df, "Fecha de venta", "SKU", "Unidades vendidas")

        self.assertEqual(resultado["resumen"]["filas_ventas"], 2)
        self.assertEqual(resultado["resumen"]["unidades"], 1237.0)
        self.assertEqual(resultado["resumen"]["ultima_venta"], "2025-02-01")

    def test_interpreta_fechas_serializadas_de_excel(self):
        serial = (pd.Timestamp("2025-01-01") - pd.Timestamp("1899-12-30")).days
        df = pd.DataFrame({"fecha": [serial], "articulo": ["A"], "cantidad": [2]})

        resultado = analizar_ventas(df, "fecha", "articulo", "cantidad")

        self.assertEqual(resultado["resumen"]["ultima_venta"], "2025-01-01")

    def test_interpreta_fecha_compacta_yyyymmdd(self):
        df = pd.DataFrame({"fecha": ["20250101"], "articulo": ["A"], "cantidad": [2]})

        resultado = analizar_ventas(df, "fecha", "articulo", "cantidad")

        self.assertEqual(resultado["resumen"]["ultima_venta"], "2025-01-01")

    def test_interpreta_fecha_iso_sin_invertir_mes_y_dia(self):
        df = pd.DataFrame({
            "fecha": ["2025-01-03", "2025-01-18"],
            "articulo": ["A", "A"],
            "cantidad": [4, 6],
        })

        resultado = analizar_ventas(df, "fecha", "articulo", "cantidad")

        self.assertEqual(resultado["resumen"]["unidades"], 10.0)
        self.assertEqual(resultado["resumen"]["ultima_venta"], "2025-01-18")

    def test_sugiere_campos_por_encabezados(self):
        df = pd.DataFrame({
            "Fecha de venta": ["2025-01-01"],
            "SKU": ["A"],
            "Unidades vendidas": [3],
            "Precio": [10],
        })

        self.assertEqual(
            sugerir_campos_venta(df),
            ("Fecha de venta", "SKU", "Unidades vendidas"),
        )

    def test_error_detalla_por_que_no_hay_ventas_validas(self):
        df = pd.DataFrame({
            "fecha": ["no es fecha", "tampoco"],
            "articulo": ["A", "B"],
            "cantidad": [0, -1],
        })

        with self.assertRaisesRegex(ValueError, "fecha interpretable: 0/2.*cantidad positiva: 0/2"):
            analizar_ventas(df, "fecha", "articulo", "cantidad")

    def test_no_interpreta_identificadores_numericos_como_fechas(self):
        df = pd.DataFrame({
            "fecha": ["123", "456"],
            "articulo": ["A", "B"],
            "cantidad": [1, 2],
        })

        with self.assertRaisesRegex(ValueError, "fecha interpretable: 0/2"):
            analizar_ventas(df, "fecha", "articulo", "cantidad")


if __name__ == "__main__":
    unittest.main()