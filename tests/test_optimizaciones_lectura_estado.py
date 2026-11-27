import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import pandas as pd

from core import estado
from ui.catalogo_graficos import construir
from ui.dashboard import _serie_monetaria


class PruebasOptimizacionesLecturaEstado(unittest.TestCase):
    def test_serie_monetaria_conserva_numeros_y_formatos_locales(self):
        numerica = _serie_monetaria(pd.Series([12, 3.5, None]))
        textual = _serie_monetaria(pd.Series(["US$ 1.234,50", "1,234.56", "-2", "n/a"]))

        self.assertEqual(numerica.iloc[:2].tolist(), [12.0, 3.5])
        self.assertTrue(pd.isna(numerica.iloc[2]))
        self.assertEqual(textual.iloc[:3].tolist(), [1234.5, 1234.56, -2.0])
        self.assertTrue(pd.isna(textual.iloc[3]))

    def test_rotacion_vectorizada_admite_indices_repetidos(self):
        ventas = {f"M.{12 - mes}": [mes, mes + 1] for mes in range(12)}
        df = pd.DataFrame(
            {"SKU": ["A", "B"], "Descripción": ["Alfa", "Beta"], **ventas},
            index=[7, 7],
        )

        grafico = construir("rotacion", df, {"codigo": "SKU", "descripcion": "Descripción"}, None)

        self.assertEqual(grafico.datos["Artículo"].tolist(), ["A · Alfa", "B · Beta"])
        self.assertEqual(grafico.datos["Unidades vendidas"].tolist(), [66, 78])

    def test_persistencia_guarda_configuracion_json_sin_datos_tabulares(self):
        with tempfile.TemporaryDirectory() as carpeta:
            archivo = Path(carpeta) / "estado.json"
            sesion = {
                "df": pd.DataFrame({"SKU": ["A"]}),
                "df_fuentes": {"inventario": {"df": pd.DataFrame({"SKU": ["B"]})}},
                "proy_df": pd.DataFrame({"Sugerido": [3]}),
                "cfg_empresa": "Compras Norte",
                "cfg_hist": 12,
                "dash_fuente_ventas": "Datos automáticos",
            }
            with patch.object(estado, "ARCHIVO_PERSISTENCIA", archivo):
                with patch.object(estado.st, "session_state", sesion):
                    estado.guardar_estado_persistente()

                datos = json.loads(archivo.read_text(encoding="utf-8"))
                restaurado = estado._restaurar_estado()

        self.assertEqual(datos["cfg_empresa"], "Compras Norte")
        self.assertEqual(datos["cfg_hist"], 12)
        self.assertNotIn("df", datos)
        self.assertNotIn("df_fuentes", datos)
        self.assertNotIn("proy_df", datos)
        self.assertEqual(restaurado, datos)

    def test_inicio_no_relee_configuracion_en_cada_rerun_de_sesion(self):
        sesion = {"_estado_inicializado": True, "df": pd.DataFrame({"SKU": ["A"]})}
        with patch.object(estado.st, "session_state", sesion):
            with patch.object(estado, "_restaurar_estado", side_effect=AssertionError("lectura repetida")):
                estado.iniciar_estado()

        self.assertEqual(sesion["df"]["SKU"].tolist(), ["A"])

    def test_inicio_normaliza_historial_none_y_conserva_opcion_valida(self):
        sesion = {"_estado_inicializado": True, "cfg_hist": None}
        with patch.object(estado.st, "session_state", sesion):
            estado.iniciar_estado()

        self.assertEqual(sesion["cfg_hist"], 12)

        sesion = {"_estado_inicializado": True, "cfg_hist": 6}
        with patch.object(estado.st, "session_state", sesion):
            estado.iniciar_estado()

        self.assertEqual(sesion["cfg_hist"], 6)

        sesion = {"_estado_inicializado": True, "cfg_hist": 5}
        with patch.object(estado.st, "session_state", sesion):
            estado.iniciar_estado()

        self.assertEqual(sesion["cfg_hist"], 12)

    def test_inicio_normaliza_efectividad_none_y_limita_porcentaje(self):
        for valor, esperado in ((None, 50), (-5, 0), (130, 100), (65, 65)):
            with self.subTest(valor=valor):
                sesion = {"_estado_inicializado": True, "cfg_efectividad_min": valor}
                with patch.object(estado.st, "session_state", sesion):
                    estado.iniciar_estado()

                self.assertEqual(sesion["cfg_efectividad_min"], esperado)

    def test_inicio_normaliza_factor_seguridad_none_y_limita_porcentaje(self):
        for valor, esperado in ((None, 20), (-5, 0), (130, 100), (65, 65)):
            with self.subTest(valor=valor):
                sesion = {"_estado_inicializado": True, "cfg_seg": valor}
                with patch.object(estado.st, "session_state", sesion):
                    estado.iniciar_estado()

                self.assertEqual(sesion["cfg_seg"], esperado)

    def test_inicio_normaliza_nivel_servicio_none_y_limita_al_rango_del_slider(self):
        for valor, esperado in ((None, 95), (50, 80), (100, 99), (90, 90)):
            with self.subTest(valor=valor):
                sesion = {"_estado_inicializado": True, "cfg_servicio": valor}
                with patch.object(estado.st, "session_state", sesion):
                    estado.iniciar_estado()

                self.assertEqual(sesion["cfg_servicio"], esperado)

    def test_inicio_normaliza_agrupar_codigos_none_y_conserva_false(self):
        for valor, esperado in ((None, True), (False, False), (True, True), (0, False), (1, True)):
            with self.subTest(valor=valor):
                sesion = {"_estado_inicializado": True, "cfg_agrupar_codigos": valor}
                with patch.object(estado.st, "session_state", sesion):
                    estado.iniciar_estado()

                self.assertIs(sesion["cfg_agrupar_codigos"], esperado)

    def test_inicio_normaliza_evaluar_efectividad_none_y_conserva_false(self):
        for valor, esperado in ((None, True), (False, False), (True, True)):
            with self.subTest(valor=valor):
                sesion = {"_estado_inicializado": True, "cfg_efectividad": valor}
                with patch.object(estado.st, "session_state", sesion):
                    estado.iniciar_estado()

                self.assertIs(sesion["cfg_efectividad"], esperado)

    def test_inicio_normaliza_pendiente_none_y_conserva_false(self):
        for valor, esperado in ((None, True), (False, False), (True, True)):
            with self.subTest(valor=valor):
                sesion = {"_estado_inicializado": True, "cfg_pendiente": valor}
                with patch.object(estado.st, "session_state", sesion):
                    estado.iniciar_estado()

                self.assertIs(sesion["cfg_pendiente"], esperado)

    def test_inicio_normaliza_transito_stock_none_y_conserva_booleanos(self):
        for valor, esperado in ((None, False), (False, False), (True, True)):
            with self.subTest(valor=valor):
                sesion = {"_estado_inicializado": True, "cfg_transito_stock": valor}
                with patch.object(estado.st, "session_state", sesion):
                    estado.iniciar_estado()

                self.assertIs(sesion["cfg_transito_stock"], esperado)

    def test_inicio_normaliza_calcular_abc_none_y_conserva_false(self):
        for valor, esperado in ((None, True), (False, False), (True, True)):
            with self.subTest(valor=valor):
                sesion = {"_estado_inicializado": True, "cfg_abc": valor}
                with patch.object(estado.st, "session_state", sesion):
                    estado.iniciar_estado()

                self.assertIs(sesion["cfg_abc"], esperado)

if __name__ == "__main__":
    unittest.main()