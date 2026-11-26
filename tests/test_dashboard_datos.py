"""Regresión de fuentes relacionadas y análisis del histórico de ventas."""
import unittest

import pandas as pd

from core.carga import columnas_venta, detectar_mapeo, resolver_columnas_venta
from core.dashboard_datos import (combinar_fuentes, indicadores_stock_proyectado,
                                  preparar_sugerencias_dashboard)
from core.metricas import calcular_kpis, estado_stock, ventas_por_fecha
from core.proyectado import calcular_proyectado


class PruebasDashboardDatos(unittest.TestCase):
    @staticmethod
    def _config_sugerido(**cambios):
        config = {
            "agrupar": False, "usar_efectividad": False, "usar_pendiente": True,
            "usar_abc": False, "hist": 12, "seguridad": 0, "servicio": 95,
            "leadtime": 30, "usar_maximo": True, "transito_en_stock": False,
        }
        config.update(cambios)
        return config

    @staticmethod
    def _historico(meses):
        return {f"M.{12 - i}": meses[i] for i in range(12)}

    def test_stock_cero_repone_demanda_del_lead_time_mas_un_mes_de_seguridad(self):
        df = pd.DataFrame({
            "SKU": ["A"], "Stock": [0], "Mínimo": [4], "Máximo": [100],
            **self._historico([4] * 12),
        })

        resultado = calcular_proyectado(
            df, {"codigo": "SKU", "stock": "Stock", "minimo": "Mínimo", "maximo": "Máximo"},
            self._config_sugerido(),
        )

        self.assertEqual(resultado.loc[0, "Sugerido de compra"], 8)

    def test_historial_none_usa_doce_meses_en_motor_sin_ventas_mensuales(self):
        df = pd.DataFrame({"SKU": ["A"], "Stock": [0], "Promedio": [2]})

        resultado = calcular_proyectado(
            df, {"codigo": "SKU", "stock": "Stock", "venta_prom": "Promedio"},
            self._config_sugerido(hist=None),
        )

        self.assertEqual(resultado.loc[0, "Unidades vendidas histórico"], 24)

    def test_parametros_numericos_none_usan_valores_predeterminados(self):
        df = pd.DataFrame({"SKU": ["A"], "Stock": [0], "Promedio": [2]})
        mapeo = {"codigo": "SKU", "stock": "Stock", "venta_prom": "Promedio"}

        for parametro in ("servicio", "seguridad", "leadtime", "min_pedido", "multiplo",
                          "efectividad_min"):
            with self.subTest(parametro=parametro):
                config = self._config_sugerido(usar_efectividad=True, **{parametro: None})
                resultado = calcular_proyectado(df, mapeo, config)
                self.assertGreaterEqual(resultado.loc[0, "Sugerido de compra"], 0)

    def test_transito_y_pendiente_suficientes_evitan_compra_y_marcan_espera(self):
        df = pd.DataFrame({
            "SKU": ["A"], "Stock": [2], "Tránsito": [3], "Pendiente": [3],
            "Mínimo": [5], "Máximo": [20], **self._historico([4] * 12),
        })

        resultado = calcular_proyectado(
            df, {"codigo": "SKU", "stock": "Stock", "transito": "Tránsito",
                 "pendiente_despacho": "Pendiente", "minimo": "Mínimo", "maximo": "Máximo"},
            self._config_sugerido(transito_en_stock=True),
        )

        self.assertEqual(resultado.loc[0, "Sugerido de compra"], 0)
        self.assertEqual(resultado.loc[0, "Estado de compra"], "Esperar recepción")

    def test_compras_abiertas_solo_informativas_y_no_sustituyen_pendiente(self):
        df = pd.DataFrame({
            "SKU": ["A"], "Stock": [0], "Compras abiertas": [100],
            "Tránsito": [1], "Pendiente": [2], "Máximo": [100],
            **self._historico([3] * 12),
        })
        mapeo = {
            "codigo": "SKU", "stock": "Stock", "compra": "Compras abiertas",
            "transito": "Tránsito", "pendiente_despacho": "Pendiente", "maximo": "Máximo",
        }

        resultado = calcular_proyectado(df, mapeo, self._config_sugerido())

        self.assertEqual(resultado.loc[0, "Compras abiertas"], 100)
        self.assertEqual(resultado.loc[0, "Inventario comprometido"], 3)
        self.assertEqual(resultado.loc[0, "Sugerido de compra"], 3)

        sin_pendiente = calcular_proyectado(
            df, mapeo, self._config_sugerido(usar_pendiente=False),
        )
        self.assertEqual(sin_pendiente.loc[0, "Inventario comprometido"], 1)
        self.assertEqual(sin_pendiente.loc[0, "Sugerido de compra"], 5)

    def test_stock_igual_o_superior_al_maximo_no_sugiere_compra(self):
        df = pd.DataFrame({
            "SKU": ["A"], "Stock": [10], "Mínimo": [2], "Máximo": [10],
            **self._historico([5] * 12),
        })

        resultado = calcular_proyectado(
            df, {"codigo": "SKU", "stock": "Stock", "minimo": "Mínimo", "maximo": "Máximo"},
            self._config_sugerido(),
        )

        self.assertEqual(resultado.loc[0, "Sugerido de compra"], 0)
        self.assertEqual(resultado.loc[0, "Estado de compra"], "No comprar")

    def test_ventas_en_disminucion_y_stock_elevado_evitan_nuevas_compras(self):
        df = pd.DataFrame({
            "SKU": ["A"], "Stock": [8], "Mínimo": [2],
            **self._historico([4] * 6 + [0] * 6),
        })

        resultado = calcular_proyectado(
            df, {"codigo": "SKU", "stock": "Stock", "minimo": "Mínimo"},
            self._config_sugerido(usar_maximo=False),
        )

        self.assertEqual(resultado.loc[0, "Tendencia"], "Ventas Bajas")
        self.assertEqual(resultado.loc[0, "Sugerido de compra"], 0)
        self.assertEqual(resultado.loc[0, "Estado de compra"], "Evitar nuevas compras")

    def test_lead_time_largo_y_demanda_constante_adelanta_la_compra(self):
        df = pd.DataFrame({
            "SKU": ["A"], "Stock": [5], **self._historico([5] * 12),
        })

        resultado = calcular_proyectado(
            df, {"codigo": "SKU", "stock": "Stock"},
            self._config_sugerido(leadtime=60, usar_maximo=False),
        )

        self.assertGreater(resultado.loc[0, "Sugerido de compra"], 0)
        self.assertEqual(resultado.loc[0, "Estado de compra"], "Adelantar compra")

    def test_tendencia_mensual_clasifica_alza_moderada_y_ventas_bajas(self):
        df = pd.DataFrame({
            "SKU": ["A", "B", "C"],
            **{col: [alza, moderada, baja] for col, alza, moderada, baja in zip(
                [f"M.{12 - i}" for i in range(12)],
                [1] * 6 + [3] * 6, [2] * 12, [3] * 6 + [1] * 6,
            )},
        })

        resultado = calcular_proyectado(
            df, {"codigo": "SKU"}, self._config_sugerido(usar_maximo=False),
        )

        self.assertEqual(resultado["Tendencia"].tolist(), ["A Alza", "Moderada", "Ventas Bajas"])
        self.assertTrue(resultado["Comentario de tendencia"].str.len().gt(0).all())

    def test_minimo_de_pedido_y_multiplo_mapeados_se_aplican_por_articulo(self):
        df = pd.DataFrame({
            "SKU": ["A"], "Stock": [0], "Mínimo de compra": [8], "Caja": [5],
            **self._historico([1] * 12),
        })

        resultado = calcular_proyectado(
            df, {"codigo": "SKU", "stock": "Stock", "min_pedido_proveedor": "Mínimo de compra",
                 "multiplo_proveedor": "Caja"},
            self._config_sugerido(usar_maximo=False),
        )

        self.assertEqual(resultado.loc[0, "Sugerido de compra"], 10)

    def test_proyectado_asigna_sugerido_con_minimo_y_multiplo_configurados(self):
        df = pd.DataFrame({
            "SKU": ["A", "B"],
            "Stock": [0, 10],
            "Mínimo": [0, 0],
            "Costo unitario": [2, 1],
            "M.1": [3, 0],
        })
        config = {
            "agrupar": False, "multiplo": 5, "min_pedido": 10,
            "usar_efectividad": False, "usar_pendiente": False,
            "usar_abc": False, "hist": 12, "seguridad": 0,
            "servicio": 95, "leadtime": 30, "usar_maximo": False,
        }

        resultado = calcular_proyectado(
            df, {"codigo": "SKU", "stock": "Stock", "minimo": "Mínimo", "costo": "Costo unitario"}, config,
        )

        self.assertEqual(resultado["Sugerido de compra"].tolist(), [10, 0])

    def test_sugerencias_proyectadas_se_publican_en_dashboard_con_cantidades(self):
        df = pd.DataFrame({
            "Código": ["A", "B", "C"],
            "Sugerido de compra": [10, 0, None],
            "Costo unitario": [2, 4, 8],
        })

        detalle, kpis = preparar_sugerencias_dashboard(df)

        self.assertEqual(detalle["Código"].tolist(), ["A"])
        self.assertEqual(detalle["Sugerido de compra"].tolist(), [10])
        self.assertEqual(kpis["sugerido_unidades"], 10)
        self.assertEqual(kpis["sugerido_valor"], 20)

    def test_bajo_minimo_cuenta_todos_los_articulos_bajo_el_minimo_en_proyectado(self):
        df = pd.DataFrame({
            "Stock actual": [0, 5, 4, 8],
            "Stock mínimo": [2, 6, 6, 6],
            "Sugerido de compra": [0, 3, 0, 0],
        })

        indicadores = indicadores_stock_proyectado(
            df, {"stock": "Stock", "minimo": "Mínimo"},
        )

        self.assertEqual(indicadores, {"skus": 4, "rotura": 2, "bajo_minimo": 3})

    def test_lead_time_global_actualiza_la_cantidad_sugerida(self):
        df = pd.DataFrame({"SKU": ["A"], "Stock": [0], "M.1": [3]})
        mapeo = {"codigo": "SKU", "stock": "Stock"}
        config = {
            "agrupar": False, "usar_efectividad": False, "usar_pendiente": False,
            "usar_abc": False, "hist": 12, "seguridad": 0, "servicio": 95,
            "usar_maximo": False,
        }

        config["leadtime"] = 30
        sugerido_30_dias = calcular_proyectado(df, mapeo, config)["Sugerido de compra"].iloc[0]
        config["leadtime"] = 60
        sugerido_60_dias = calcular_proyectado(df, mapeo, config)["Sugerido de compra"].iloc[0]

        self.assertEqual(sugerido_30_dias, 6)
        self.assertEqual(sugerido_60_dias, 9)

    def test_indicadores_stock_separan_rotura_y_bajo_minimo(self):
        df = pd.DataFrame({"Stock": [0, 3, 5, 8], "Mínimo": [4, 4, 5, 6]})
        mapeo = {"stock": "Stock", "minimo": "Mínimo"}

        estado = estado_stock(df, mapeo)
        kpis = calcular_kpis(df, mapeo, estado)

        self.assertEqual(estado.tolist(), ["Rotura", "Bajo mínimo", "Óptimo", "Óptimo"])
        self.assertEqual(kpis["rotura"], 1)
        self.assertEqual(kpis["bajo_minimo"], 1)


    def test_columnas_venta_reconoce_variantes_y_no_duplica_el_mes(self):
        columnas = ["M.1", "M.12", "Ventas_M_12", "Venta M-11", "m_2"]

        self.assertEqual(columnas_venta(columnas), ["M.12", "Venta M-11", "m_2", "M.1"])


    def test_columnas_venta_acepta_extremos_asignados_manualmente(self):
        columnas = ["SKU", "Venta reciente", "Venta anterior", "Venta antigua"]

        self.assertEqual(
            resolver_columnas_venta(columnas, "Venta antigua", "Venta reciente"),
            ["Venta antigua", "Venta anterior", "Venta reciente"],
        )


    def test_mapeo_distingue_fecha_de_venta_de_fecha_de_llegada(self):
        mapeo = detectar_mapeo(["Fecha", "Fecha de llegada", "Cantidad"])

        self.assertEqual(mapeo["fecha_venta"], "Fecha")
        self.assertEqual(mapeo["fecha_llegada"], "Fecha de llegada")
        self.assertEqual(mapeo["unidades_venta"], "Cantidad")


    def test_ventas_por_fecha_agrega_por_mes_y_descarta_filas_invalidas(self):
        df = pd.DataFrame({
            "Fecha": ["2025-01-03", "2025-01-18", "2025-02-02", "no es fecha"],
            "Cantidad": [4, 6, 3, 20],
        })

        resultado = ventas_por_fecha(df, "Fecha", "Cantidad", "Mensual")

        self.assertEqual(resultado["Unidades"].tolist(), [10, 3])
        self.assertEqual(resultado["Fecha"].dt.strftime("%Y-%m").tolist(), ["2025-01", "2025-02"])
        diario = ventas_por_fecha(df, "Fecha", "Cantidad", "Diaria")
        anual = ventas_por_fecha(df, "Fecha", "Cantidad", "Anual")
        self.assertEqual(diario["Unidades"].tolist(), [4, 6, 3])
        self.assertEqual(anual["Unidades"].tolist(), [13])


    def test_integracion_muchos_a_uno_conserva_filas_y_resuelve_colisiones(self):
        base = pd.DataFrame({"SKU": ["A", "B", "A"], "Stock": [3, 1, 2]})
        adicional = pd.DataFrame({"SKU": ["A", "B"], "Stock": [8, 9], "Grupo": ["X", "Y"]})

        integrado, columnas = combinar_fuentes(base, adicional, "SKU", "SKU")

        self.assertEqual(len(integrado), len(base))
        self.assertEqual(integrado["Stock_manual"].tolist(), [8, 9, 8])
        self.assertEqual(integrado["Grupo"].tolist(), ["X", "Y", "X"])
        self.assertEqual(columnas["Stock"], "Stock_manual")


    def test_integracion_rechaza_llaves_duplicadas_en_fuente_adicional(self):
        base = pd.DataFrame({"SKU": ["A", "B"]})
        adicional = pd.DataFrame({"SKU": ["A", "A"], "Grupo": ["X", "Y"]})

        with self.assertRaisesRegex(ValueError, "duplicados"):
            combinar_fuentes(base, adicional, "SKU", "SKU")

    def test_integracion_acepta_nombres_de_llave_distintos(self):
        base = pd.DataFrame({"Código": ["A", "B"]})
        adicional = pd.DataFrame({"SKU": ["A", "B"], "Grupo": ["X", "Y"]})

        integrado, _ = combinar_fuentes(base, adicional, "Código", "SKU")

        self.assertEqual(integrado.columns.tolist(), ["Código", "Grupo"])
        self.assertEqual(integrado["Grupo"].tolist(), ["X", "Y"])


if __name__ == "__main__":
    unittest.main()