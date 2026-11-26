import unittest

import pandas as pd

from core.actualizacion_sql import actualizar_fuentes_sql, fuente_tabla_sql


class PruebasActualizacionSql(unittest.TestCase):
    def setUp(self):
        self.especificacion = fuente_tabla_sql("PostgreSQL", "articulos", "public", tamano=50_000)
        self.inicial = pd.DataFrame({"SKU": ["A"], "Stock": [4]})

    def test_refresca_fuente_activa_cuando_cambian_las_filas(self):
        actualizado = pd.DataFrame({"SKU": ["A", "B"], "Stock": [3, 0]})
        fuente = {"nombre": "articulos", "df": self.inicial.copy(), "sql_refresh": self.especificacion}
        estado = {
            "df_fuentes": {"PostgreSQL": fuente},
            "origen": "sql:PostgreSQL",
            "archivo_nombre": "articulos",
            "df": self.inicial.copy(),
        }

        cambio = actualizar_fuentes_sql(estado, {"PostgreSQL": object()}, lector=lambda engine, spec: actualizado)

        self.assertTrue(cambio)
        pd.testing.assert_frame_equal(estado["df_fuentes"]["PostgreSQL"]["df"], actualizado)
        pd.testing.assert_frame_equal(estado["df"], actualizado)

    def test_no_actualiza_ni_recalcula_si_la_consulta_devuelve_los_mismos_datos(self):
        fuente = {"nombre": "articulos", "df": self.inicial.copy(), "sql_refresh": self.especificacion}
        estado = {"df_fuentes": {"PostgreSQL": fuente}}
        llamada = []

        cambio = actualizar_fuentes_sql(
            estado, {"PostgreSQL": object()},
            lector=lambda engine, spec: llamada.append(spec) or self.inicial.copy(),
        )

        self.assertFalse(cambio)
        self.assertEqual(len(llamada), 1)

    def test_deduplica_lecturas_identicas_en_fuentes_y_proyectado(self):
        fuente = {"nombre": "articulos", "df": self.inicial.copy(), "sql_refresh": self.especificacion}
        estado = {
            "df_fuentes": {"una": dict(fuente), "dos": dict(fuente)},
            "proy_sql_refresh": self.especificacion,
            "proy_datos_fuente": self.inicial.copy(),
        }
        llamada = []

        actualizar_fuentes_sql(
            estado, {"PostgreSQL": object()},
            lector=lambda engine, spec: llamada.append(spec) or self.inicial.copy(),
        )

        self.assertEqual(len(llamada), 1)

    def test_refresco_preserva_orden_de_columnas_y_anexa_las_nuevas(self):
        fuente = {"nombre": "articulos", "df": self.inicial.copy(), "sql_refresh": self.especificacion}
        estado = {
            "df_fuentes": {"PostgreSQL": fuente},
            "proy_sql_refresh": self.especificacion,
            "proy_datos_fuente": self.inicial.copy(),
        }
        actualizado = pd.DataFrame({"Stock": [3, 0], "Marca": ["X", "Y"], "SKU": ["A", "B"]})

        cambio = actualizar_fuentes_sql(
            estado, {"PostgreSQL": object()}, lector=lambda engine, spec: actualizado,
        )

        self.assertTrue(cambio)
        resultado = estado["df_fuentes"]["PostgreSQL"]["df"]
        self.assertEqual(list(resultado.columns), ["SKU", "Stock", "Marca"])
        self.assertEqual(resultado.loc[0, "SKU"], "A")
        self.assertEqual(resultado.loc[0, "Stock"], 3)
        self.assertEqual(resultado.loc[0, "Marca"], "X")
        pd.testing.assert_frame_equal(resultado, estado["proy_datos_fuente"])

    def test_cambio_solo_en_orden_de_columnas_no_dispara_actualizacion(self):
        inicial = pd.DataFrame({"SKU": ["A"], "Stock": [4]})
        fuente = {"nombre": "articulos", "df": inicial.copy(), "sql_refresh": self.especificacion}
        estado = {"df_fuentes": {"PostgreSQL": fuente}}
        columnas_reordenadas = pd.DataFrame({"Stock": [4], "SKU": ["A"]})

        cambio = actualizar_fuentes_sql(
            estado, {"PostgreSQL": object()}, lector=lambda engine, spec: columnas_reordenadas,
        )

        self.assertFalse(cambio)
        self.assertEqual(list(estado["df_fuentes"]["PostgreSQL"]["df"].columns), ["SKU", "Stock"])


if __name__ == "__main__":
    unittest.main()