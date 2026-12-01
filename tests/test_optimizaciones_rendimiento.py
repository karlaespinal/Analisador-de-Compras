from __future__ import annotations

import unittest
from unittest.mock import patch

import pandas as pd
from sqlalchemy import create_engine, text

from core import arex, arex_herramientas
from database import consultas
from ui import dashboard, proyectado


class PruebasCacheDashboard(unittest.TestCase):
    def test_cache_persistente_se_reutiliza_y_se_invalida_por_fuente_mapeo_y_empresa(self):
        df = pd.DataFrame({"Stock": [0, 3], "Stock alternativo": [1, 4]})
        estado = {"df": df, "_auth_usuario_id": "usuario-a", "_auth_empresa_id": "empresa-a"}
        mapeo = {"stock": "Stock"}

        with patch.object(dashboard.st, "session_state", estado), patch.object(
            dashboard.mt, "estado_stock", side_effect=lambda *_: object(),
        ) as calcular:
            dashboard._iniciar_cache_dashboard()
            primero = dashboard._estado_dashboard(df, mapeo)
            dashboard._iniciar_cache_dashboard()
            repetido = dashboard._estado_dashboard(df, mapeo)
            self.assertIs(primero, repetido)
            self.assertEqual(calcular.call_count, 1)

            dashboard._estado_dashboard(df, {"stock": "Stock alternativo"})
            nueva_fuente = df.copy()
            estado["df"] = nueva_fuente
            dashboard._iniciar_cache_dashboard()
            dashboard._estado_dashboard(nueva_fuente, mapeo)
            estado["_auth_empresa_id"] = "empresa-b"
            dashboard._iniciar_cache_dashboard()
            dashboard._estado_dashboard(nueva_fuente, mapeo)

        self.assertEqual(calcular.call_count, 4)

    def test_cache_de_metricas_reusa_filtros_equivalentes_sin_conservar_la_vista(self):
        fuente = pd.DataFrame({"Stock": [0, 3], "Grupo": ["A", "B"]})
        vista_1 = fuente.loc[fuente["Grupo"].eq("A")]
        vista_2 = fuente.loc[fuente["Grupo"].eq("A")]
        estado = {"df": fuente, "_auth_usuario_id": "u", "_auth_empresa_id": "e"}
        mapeo = {"stock": "Stock"}

        with patch.object(dashboard.st, "session_state", estado), patch.object(
            dashboard.mt, "estado_stock", return_value=pd.Series(["En rotura"]),
        ) as calcular:
            dashboard._iniciar_cache_dashboard()
            estado["_dashboard_filtro_scope"] = {
                "fuente": fuente, "filtrado": vista_1, "seleccion": (("grupo", "Grupo", ("A",)),),
            }
            primero = dashboard._estado_dashboard(vista_1, mapeo)
            estado["_dashboard_filtro_scope"] = {
                "fuente": fuente, "filtrado": vista_2, "seleccion": (("grupo", "Grupo", ("A",)),),
            }
            repetido = dashboard._estado_dashboard(vista_2, mapeo)

        self.assertIs(primero, repetido)
        self.assertEqual(calcular.call_count, 1)

    def test_opciones_unicas_deduplica_luego_de_normalizar_a_texto(self):
        df = pd.DataFrame({"Grupo": [1, "1", None, "B"]})
        estado = {"df": df}
        with patch.object(dashboard.st, "session_state", estado):
            dashboard._iniciar_cache_dashboard()
            opciones = dashboard._opciones_unicas_dashboard(df, "Grupo")
        self.assertEqual(opciones, ["1", "B"])

    def test_filtro_textual_optimizado_conserva_semantica_en_series_object_y_mixtas(self):
        for valores in (["Local", "Importado", None], [1, "1", None]):
            with self.subTest(valores=valores):
                serie = pd.Series(valores, dtype=object)
                esperado = serie.astype(str).isin(["1" if valores[0] == 1 else "Local"])
                actual = dashboard._coincide_seleccion_textual(
                    serie, ["1" if valores[0] == 1 else "Local"],
                )
                pd.testing.assert_series_equal(actual, esperado)


class PruebasCacheContextoArex(unittest.TestCase):
    def test_contexto_reutiliza_calculos_e_invalida_al_cambiar_filtros_datos_o_tenant(self):
        df = pd.DataFrame({
            "Stock": [0, 3], "Mínimo": [1, 2], "Máximo": [5, 5], "Grupo": ["A", "B"],
        })
        mapeo = {"stock": "Stock", "minimo": "Mínimo", "maximo": "Máximo", "grupo": "Grupo"}
        estado = {
            "f_grupo": ["A"], "_auth_usuario_id": "usuario-a", "_auth_empresa_id": "empresa-a",
            "cfg_transito_stock": False,
        }

        with (
            patch.object(arex.st, "session_state", estado),
            patch.object(arex, "_resumen_dashboard", return_value=["Resumen dashboard"]) as resumen,
            patch.object(arex, "_resumen_aplicacion", return_value=[]),
        ):
            primero = arex.construir_contexto(df, mapeo, "Dashboard")
            repetido = arex.construir_contexto(df, mapeo, "Dashboard")
            self.assertEqual(primero, repetido)
            self.assertIn("1 de 2", primero)
            self.assertEqual(resumen.call_count, 1)

            estado["f_grupo"] = ["B"]
            filtrado = arex.construir_contexto(df, mapeo, "Dashboard")
            self.assertIn("1 de 2", filtrado)
            self.assertEqual(resumen.call_count, 2)

            nueva_fuente = df.copy()
            arex.construir_contexto(nueva_fuente, mapeo, "Dashboard")
            estado["_auth_empresa_id"] = "empresa-b"
            arex.construir_contexto(nueva_fuente, mapeo, "Dashboard")
            estado["cfg_transito_stock"] = True
            arex.construir_contexto(nueva_fuente, mapeo, "Dashboard")

        self.assertEqual(resumen.call_count, 5)

    def test_publicar_dataframe_reutiliza_la_misma_fuente_sin_copiarla(self):
        df = pd.DataFrame({"Código": ["A"], "Stock": [1]})
        estado = {"df_fuentes": {"principal": {"df": pd.DataFrame()}}}
        with (
            patch.object(arex_herramientas.st, "session_state", estado),
            patch.object(arex_herramientas, "_clave_fuente_activa", return_value="principal"),
            patch.object(arex_herramientas, "guardar_estado_persistente"),
        ):
            arex_herramientas._publicar_df(df)

        self.assertIs(estado["df"], df)
        self.assertIs(estado["df_fuentes"]["principal"]["df"], df)


class PruebasFirmaProyectado(unittest.TestCase):
    def test_firma_no_recorrre_las_filas_y_cambia_con_la_fuente_o_configuracion(self):
        df = pd.DataFrame({"Código": ["A", "B"], "Stock": [1, 2]})
        mapeo = {"codigo": "Código", "stock": "Stock"}
        configuracion = {"hist": 12}

        with patch.object(pd.util, "hash_pandas_object", side_effect=AssertionError("hash completo")):
            firma = proyectado._firma_calculo(df, mapeo, configuracion)

        self.assertEqual(firma, proyectado._firma_calculo(df, mapeo, configuracion))
        self.assertNotEqual(firma, proyectado._firma_calculo(df.copy(), mapeo, configuracion))
        self.assertNotEqual(firma, proyectado._firma_calculo(df, mapeo, {"hist": 6}))


class PruebasCacheReflexionSQL(unittest.TestCase):
    def test_reflexion_de_tabla_se_reutiliza_y_admite_invalidacion_de_esquema(self):
        engine = create_engine("sqlite+pysqlite:///:memory:")
        try:
            with engine.begin() as conexion:
                conexion.execute(text("CREATE TABLE articulos (id INTEGER, nombre TEXT)"))
                conexion.execute(text("INSERT INTO articulos VALUES (1, 'A'), (2, 'B')"))

            primera = consultas._tabla_reflejada(engine, "articulos", None)
            segunda = consultas._tabla_reflejada(engine, "articulos", None)
            self.assertIs(primera, segunda)
            datos = consultas.consultar_pagina(engine, "articulos", tamano=10)
            self.assertEqual(datos["id"].tolist(), [1, 2])

            with engine.begin() as conexion:
                conexion.execute(text("DROP TABLE articulos"))
                conexion.execute(text("CREATE TABLE articulos (codigo TEXT)"))
            consultas.limpiar_cache_reflexion(engine)
            actualizada = consultas._tabla_reflejada(engine, "articulos", None)
            self.assertEqual([columna.name for columna in actualizada.columns], ["codigo"])
        finally:
            consultas.limpiar_cache_reflexion(engine)
            engine.dispose()

    def test_reflexion_se_renueva_al_expirar_ttl(self):
        engine = create_engine("sqlite+pysqlite:///:memory:")
        reloj = {"ahora": 100.0}
        try:
            with engine.begin() as conexion:
                conexion.execute(text("CREATE TABLE articulos (id INTEGER)"))
            with patch.object(consultas, "monotonic", side_effect=lambda: reloj["ahora"]):
                inicial = consultas._tabla_reflejada(engine, "articulos", None)
                self.assertEqual([col.name for col in inicial.columns], ["id"])
                with engine.begin() as conexion:
                    conexion.execute(text("DROP TABLE articulos"))
                    conexion.execute(text("CREATE TABLE articulos (codigo TEXT)"))
                reloj["ahora"] += consultas.TTL_REFLEXION_SEGUNDOS + 1
                renovada = consultas._tabla_reflejada(engine, "articulos", None)
            self.assertEqual([col.name for col in renovada.columns], ["codigo"])
        finally:
            consultas.limpiar_cache_reflexion(engine)
            engine.dispose()


if __name__ == "__main__":
    unittest.main()