from __future__ import annotations

import sys
import unittest
import base64
from unittest.mock import patch

import pandas as pd


class PruebasModeloEspacio(unittest.TestCase):
    def setUp(self):
        from core import espacio
        self.espacio = espacio

    def test_validacion_limita_coordenadas_y_rechaza_tipo_desconocido(self):
        datos = self.espacio.espacio_vacio()
        datos["paginas"][0]["widgets"] = [{"id": "a", "tipo": "texto", "x": -12, "y": 8000, "w": 10, "h": 9999}]
        seguro = self.espacio.validar(datos)
        widget = seguro["paginas"][0]["widgets"][0]
        self.assertEqual((widget["x"], widget["y"], widget["w"], widget["h"]), (0, 5000, 40, 5000))
        datos["paginas"][0]["widgets"][0]["tipo"] = "script"
        with self.assertRaisesRegex(ValueError, "Tipo de widget"):
            self.espacio.validar(datos)

    def test_rechaza_payloads_maliciosos_colores_imagenes_y_textos(self):
        datos = self.espacio.espacio_vacio()
        datos["paginas"][0]["widgets"] = [{"tipo": "texto", "color": "red; background:url(x)", "x": 0, "y": 0, "w": 100, "h": 80}]
        with self.assertRaisesRegex(ValueError, "Color inválido"):
            self.espacio.validar(datos)
        datos["paginas"][0]["widgets"] = [{"tipo": "imagen", "imagen": "data:text/html;base64,PHNjcmlwdD4=", "x": 0, "y": 0, "w": 100, "h": 80}]
        with self.assertRaisesRegex(ValueError, "imagen"):
            self.espacio.validar(datos)
        datos["paginas"][0]["widgets"] = [{"tipo": "texto", "texto": "x" * 2001, "x": 0, "y": 0, "w": 100, "h": 80}]
        with self.assertRaisesRegex(ValueError, "Texto inválido"):
            self.espacio.validar(datos)

    def test_migra_espacio_v1_y_rechaza_version_desconocida(self):
        datos = {"version": 1, "paginas": [{"nombre": "Inicial", "widgets": []}]}
        actual = self.espacio.migrar(datos)
        self.assertEqual(actual["aspecto"], "16:9")
        self.assertEqual(actual["nombre"], "Mi espacio")
        with self.assertRaisesRegex(ValueError, "versión"):
            self.espacio.migrar({"version": 99})

    def test_contraste_automatico_cumple_aa_en_presets_solid_color(self):
        self.assertEqual(self.espacio.color_contraste("#111827"), "#FFFFFF")
        self.assertEqual(self.espacio.color_contraste("#FFFDF7"), "#0F172A")
        self.assertEqual(self.espacio.color_contraste("#4F46E5"), "#FFFFFF")

    def test_limite_de_serializacion_es_512_kb(self):
        datos = self.espacio.espacio_vacio()
        imagen = "data:image/png;base64," + base64.b64encode(b"\x00" * (150 * 1024)).decode("ascii")
        datos["paginas"][0]["widgets"] = [{"id": str(i), "tipo": "imagen", "imagen": imagen, "x": 0, "y": 0, "w": 100, "h": 80} for i in range(3)]
        with self.assertRaisesRegex(ValueError, "512 KB"):
            self.espacio.serializar(datos)

    def test_serializa_los_siete_graficos_del_catalogo(self):
        from core import metricas
        from ui import catalogo_graficos
        df = pd.DataFrame({"SKU": ["A", "B"], "Descripción": ["Uno", "Dos"], "Stock": [0, 8], "Mínimo": [2, 3], "Máximo": [20, 20], "Costo": [3, 5], "Proveedor": ["P1", "P2"], "Lead": [5, 8], "Origen": ["Local", "Importado"], "Grupo": ["G1", "G2"], "Tendencia": ["Alza", "Baja"], "M.12": [2, 3], "M.1": [3, 4]})
        m = {"codigo": "SKU", "descripcion": "Descripción", "stock": "Stock", "minimo": "Mínimo", "maximo": "Máximo", "costo": "Costo", "proveedor": "Proveedor", "leadtime": "Lead", "procedencia": "Origen", "grupo": "Grupo", "tendencia": "Tendencia", "_ventas_ultimo": "M.12", "_ventas_actual": "M.1"}
        estado = metricas.estado_stock(df, m)
        for gid in catalogo_graficos.ids():
            with self.subTest(grafico=gid):
                grafico = catalogo_graficos.construir(gid, df, m, estado)
                self.assertIsNotNone(grafico.chart, grafico.aviso)
                self.assertIsInstance(grafico.chart.to_dict(), dict)


class PruebasAislamientoYPersistenciaEspacio(unittest.TestCase):
    def test_dashboard_no_importa_espacio_hasta_solicitarlo(self):
        sys.modules.pop("ui.tu_espacio", None)
        sys.modules.pop("core.espacio", None)
        __import__("ui.dashboard")
        self.assertNotIn("ui.tu_espacio", sys.modules)
        self.assertNotIn("core.espacio", sys.modules)

    def test_prefijos_espacio_se_recuperan_y_sin_espacio_no_hay_claves_nuevas(self):
        from core import estado
        sesion = {"dash_fuente_Resumen": "Excel", "espacio_layout": {"version": 1}, "otro": 3}
        with patch.object(estado.st, "session_state", sesion):
            preferencias = estado._construir_preferencias()
        self.assertEqual(preferencias["dash_fuente_Resumen"], "Excel")
        self.assertEqual(preferencias["espacio_layout"], {"version": 1})
        self.assertNotIn("otro", preferencias)
        sesion.pop("espacio_layout")
        with patch.object(estado.st, "session_state", sesion):
            sin_espacio = estado._construir_preferencias()
        self.assertFalse(any(k.startswith("espacio_") for k in sin_espacio))
        self.assertEqual({k:v for k,v in preferencias.items() if not k.startswith("espacio_")}, sin_espacio)


if __name__ == "__main__":
    unittest.main()
