from __future__ import annotations

import unittest

import pandas as pd

from core.proyectado import calcular_proyectado


def _config(**cambios):
    config = {
        "agrupar": True,
        "consolidar_equivalentes": True,
        "usar_abc": True,
        "abc_base": "Unidades vendidas",
        "abc_origen": "Sistema",
        "hist": 12,
        "ventas_ultimo": None,
        "ventas_actual": None,
        "leadtime": 7,
        "seguridad": 20,
        "servicio": 95,
        "usar_efectividad": True,
        "efectividad_min": 50,
        "usar_pendiente": True,
        "transito_en_stock": False,
    }
    config.update(cambios)
    return config


def _mapeo():
    return {
        "codigo": "SKU",
        "similar": "Código similar",
        "descripcion": "Descripción fuente",
        "marca": "Marca fuente",
        "abc_sistema": "ABC fuente",
        "stock": "Stock fuente",
        "compra": "Compras fuente",
        "pendiente_despacho": "Pendiente fuente",
        "transito": "Tránsito fuente",
        "minimo": "Mínimo fuente",
        "maximo": "Máximo fuente",
        "leadtime": "Lead time fuente",
    }


def _datos_equivalentes():
    return pd.DataFrame({
        "SKU": ["SKU-B", "SKU-A", "SKU-C", "SKU-D", "SKU-E"],
        "Código similar": ["EQ-1", "EQ-1", "EQ-1", "EQ-2", "EQ-2"],
        "Descripción fuente": ["Ref. B", "Ref. A", "Ref. C", "Ref. D", "Ref. E"],
        "Marca fuente": ["Marca B", "Marca A", "Marca C", "Marca D", "Marca E"],
        "País": ["País B", "País A", "País C", "País D", "País E"],
        "Familia": ["Fam B", "Fam A", "Fam C", "Fam D", "Fam E"],
        "ABC fuente": ["A", "B", "C", "B", "B"],
        "Stock fuente": [8, 5, 3, 2, 4],
        "Compras fuente": [15, 10, 5, 1, 2],
        "Pendiente fuente": [4, 2, 1, 0, 0],
        "Tránsito fuente": [3, 6, 2, 0, 0],
        "Mínimo fuente": [6, 2, 1, 1, 3],
        "Máximo fuente": [40, 20, 10, 10, 20],
        "Lead time fuente": [21, 14, 7, 7, 7],
        **{
            f"M.{12 - mes}": [mes + 1, 100 + mes, 500 + mes, 2 + mes, 10 + mes]
            for mes in range(12)
        },
    })


class PruebasConsolidacionEquivalencias(unittest.TestCase):
    def test_consolida_metricas_y_elige_categoria_prioritaria_sobre_ventas(self):
        fuente = _datos_equivalentes()
        copia_original = fuente.copy(deep=True)
        resultado = calcular_proyectado(fuente, _mapeo(), _config())

        grupo = resultado[resultado["Código similar"].eq("EQ-1")].iloc[0]
        self.assertEqual(len(resultado), 2)
        self.assertEqual(grupo["Código"], "SKU-B")
        self.assertEqual(grupo["Código representativo"], "SKU-B")
        self.assertEqual(grupo["Categoría ABC representativa"], "A")
        self.assertEqual(grupo["Descripción"], "Ref. B")
        self.assertEqual(grupo["Marca"], "Marca B")
        self.assertEqual(grupo["País"], "País B")
        self.assertEqual(grupo["Familia"], "Fam B")
        self.assertEqual(grupo["Lead time (días)"], 21)
        self.assertEqual(grupo["Stock mínimo"], 6)
        self.assertEqual(grupo["Stock máximo"], 40)
        self.assertEqual(grupo["Stock actual"], 16)
        self.assertEqual(grupo["Stock fuente"], 16)
        self.assertEqual(grupo["Compras abiertas"], 30)
        self.assertEqual(grupo["Compras fuente"], 30)
        self.assertEqual(grupo["Pendiente de despacho"], 7)
        self.assertEqual(grupo["Pendiente fuente"], 7)
        self.assertEqual(grupo["Stock en tránsito"], 11)
        self.assertEqual(grupo["Tránsito fuente"], 11)
        self.assertEqual(grupo["M.12"], 601)
        self.assertEqual(grupo["M.11"], 604)
        datos_mes = _datos_equivalentes()
        for mes in range(12, 0, -1):
            self.assertEqual(grupo[f"M.{mes}"], int(datos_mes.loc[:2, f"M.{mes}"].sum()))
        self.assertEqual(grupo["Códigos equivalentes"], "SKU-A, SKU-B, SKU-C")
        self.assertEqual(grupo["Cantidad de códigos equivalentes"], 3)
        pd.testing.assert_frame_equal(fuente, copia_original)

    def test_desempata_categoria_igual_con_mayor_volumen_de_ventas(self):
        resultado = calcular_proyectado(_datos_equivalentes(), _mapeo(), _config())

        grupo = resultado[resultado["Código similar"].eq("EQ-2")].iloc[0]
        self.assertEqual(grupo["Código representativo"], "SKU-E")
        self.assertEqual(grupo["Categoría ABC representativa"], "B")

    def test_sin_activar_conserva_analisis_individual_actual(self):
        resultado = calcular_proyectado(
            _datos_equivalentes(), _mapeo(), _config(consolidar_equivalentes=False),
        )

        self.assertEqual(len(resultado), 5)
        self.assertNotIn("Códigos equivalentes", resultado.columns)
        self.assertEqual(resultado["Código"].tolist(), ["SKU-A", "SKU-B", "SKU-C", "SKU-D", "SKU-E"])

    def test_no_consolida_filas_sin_identificador_de_equivalencia(self):
        df = _datos_equivalentes().iloc[:2].copy()
        df["Código similar"] = [None, "   "]

        resultado = calcular_proyectado(df, _mapeo(), _config())

        self.assertEqual(len(resultado), 2)
        self.assertNotIn("Códigos equivalentes", resultado.columns)

    def test_mapeo_sin_codigo_similar_no_cambia_el_analisis(self):
        resultado = calcular_proyectado(
            _datos_equivalentes(), {k: v for k, v in _mapeo().items() if k != "similar"}, _config(),
        )

        self.assertEqual(len(resultado), 5)
        self.assertNotIn("Códigos equivalentes", resultado.columns)

    def test_un_mismo_codigo_con_dos_identificadores_no_mezcla_los_grupos(self):
        df = _datos_equivalentes().iloc[:2].copy()
        df["SKU"] = ["SKU-DUP", "SKU-DUP"]
        df["Código similar"] = ["EQ-1", "EQ-2"]

        resultado = calcular_proyectado(df, _mapeo(), _config())

        self.assertEqual(len(resultado), 2)
        self.assertEqual(set(resultado["Código similar"]), {"EQ-1", "EQ-2"})
        self.assertEqual(sorted(resultado["Stock actual"].tolist()), [5, 8])

    def test_prioriza_b_sobre_c_y_si_solo_hay_c_desempata_por_ventas(self):
        df = pd.DataFrame({
            "SKU": ["B-BAJO", "C-ALTO", "C-BAJO", "C-ALTO2"],
            "Código similar": ["EQ-B", "EQ-B", "EQ-C", "EQ-C"],
            "ABC fuente": ["B", "C", "C", "C"],
            "M.1": [1, 100, 2, 10],
        })

        resultado = calcular_proyectado(df, _mapeo(), _config())

        grupo_b = resultado[resultado["Código similar"].eq("EQ-B")].iloc[0]
        grupo_c = resultado[resultado["Código similar"].eq("EQ-C")].iloc[0]
        self.assertEqual(grupo_b["Código representativo"], "B-BAJO")
        self.assertEqual(grupo_c["Código representativo"], "C-ALTO2")


if __name__ == "__main__":
    unittest.main()