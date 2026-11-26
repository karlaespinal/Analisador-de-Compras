import unittest

import pandas as pd
from sqlalchemy import create_engine, event, text

from core.carga import exportar_excel, leer_archivo, limpiar, listar_hojas
from core.medicion_lectura import formatear_metricas, medir_dataframe
from database.consultas import ejecutar_select
from ui.datos_lineal import _buscar_indices, _exportar_csv, _filas_filtradas


class PruebasLecturaDatosGrandes(unittest.TestCase):
    def test_csv_delimitado_se_lee_completo_y_con_el_separador_correcto(self):
        filas = ["SKU;Cantidad"]
        filas.extend(f"SKU-{i};{i}" for i in range(20_000))
        contenido = "\n".join(filas).encode("utf-8")

        df = leer_archivo(contenido, "inventario.csv")

        self.assertEqual(len(df), 20_000)
        self.assertEqual(list(df.columns), ["SKU", "Cantidad"])
        self.assertEqual(df.iloc[-1].tolist(), ["SKU-19999", 19999])

    def test_lector_valida_archivo_vacio_y_extension(self):
        with self.assertRaisesRegex(ValueError, "vacío"):
            leer_archivo(b"", "inventario.csv")
        with self.assertRaisesRegex(ValueError, "Formato no compatible"):
            leer_archivo(b"datos", "inventario.txt")

    def test_excel_carga_solo_la_hoja_seleccionada_y_registra_metricas(self):
        contenido = exportar_excel(pd.DataFrame({"SKU": ["A", "B"], "Stock": [4, 0]}), "Inventario")
        metricas = {}

        hojas = listar_hojas(contenido, "inventario.xlsx")
        df = leer_archivo(contenido, "inventario.xlsx", hojas[0], metricas=metricas)

        self.assertEqual(hojas, ["Inventario"])
        self.assertEqual(df["Stock"].tolist(), [4, 0])
        self.assertEqual(metricas["filas"], 2)
        self.assertGreaterEqual(metricas["total_s"], 0)

    def test_limpiar_no_modifica_los_encabezados_de_la_fuente_original(self):
        original = pd.DataFrame([["A", 3]], columns=[" SKU ", "Stock"])

        resultado = limpiar(original)

        self.assertEqual(list(original.columns), [" SKU ", "Stock"])
        self.assertEqual(list(resultado.columns), ["SKU", "Stock"])

    def test_busqueda_por_columnas_es_literal_y_trata_nulos(self):
        df = pd.DataFrame({
            "Código": ["A.1", None, "A-1", "B.2"],
            "Descripción": ["otro", "artículo .", "otro", "OTRO"],
        })

        indices = _buscar_indices(df, ".")

        self.assertEqual(indices.tolist(), [0, 1, 3])
        self.assertEqual(_filas_filtradas(df, indices, ["Código"]).shape, (3, 1))

    def test_exportador_csv_exporta_todas_las_filas_filtradas(self):
        df = pd.DataFrame({"SKU": ["A", "B", "C"], "Stock": [1, 2, 3]})
        datos = _exportar_csv(df, _buscar_indices(df, "B"), ["SKU"])

        self.assertEqual(datos.decode("utf-8-sig").splitlines(), ["SKU", "B"])

    def test_consulta_sql_restringe_filas_y_devuelve_dataframe(self):
        engine = create_engine("sqlite://")
        sentencias = []

        @event.listens_for(engine, "before_cursor_execute")
        def capturar_select(conn, cursor, statement, parameters, context, executemany):
            if statement.lstrip().upper().startswith("SELECT"):
                sentencias.append(statement)

        try:
            with engine.begin() as conn:
                conn.execute(text("CREATE TABLE articulos (sku TEXT, stock INTEGER)"))
                conn.execute(
                    text("INSERT INTO articulos VALUES (:sku, :stock)"),
                    [{"sku": f"SKU-{i}", "stock": i} for i in range(25)],
                )

            resultado, _ = ejecutar_select(engine, "SELECT sku, stock FROM articulos", max_filas=7)

            self.assertEqual(len(resultado), 7)
            self.assertEqual(list(resultado.columns), ["sku", "stock"])
            self.assertIn("LIMIT 7", sentencias[-1].upper())

            limitado, _ = ejecutar_select(engine, "SELECT sku, stock FROM articulos LIMIT 3", max_filas=7)
            self.assertEqual(len(limitado), 3)
        finally:
            engine.dispose()

    def test_metricas_incluyen_tamano_y_filas(self):
        df = pd.DataFrame({"SKU": ["A", "B"], "Stock": [1, 2]})

        metricas = medir_dataframe(df)
        texto = formatear_metricas({**metricas, "consulta_s": 0.125, "total_s": 0.2})

        self.assertEqual(metricas["filas"], 2)
        self.assertEqual(metricas["columnas"], 2)
        self.assertGreater(metricas["memoria_df_mb"], 0)
        self.assertIn("consulta SQL 0.125 s", texto)


if __name__ == "__main__":
    unittest.main()