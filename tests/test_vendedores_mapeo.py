"""Pruebas del catálogo, detección y validación de mapeos de Vendedores."""
from __future__ import annotations

import unittest

import pandas as pd

from core.vendedores.mapeo import (
    CAMPOS,
    detectar_mapeo,
    diferencias_estructura,
    firma_estructura,
    indicadores_disponibles,
    validar_mapeo,
)


class PruebasMapeoVendedores(unittest.TestCase):
    def test_detecta_dos_nombres_distintos_para_campos_comerciales(self):
        primero = detectar_mapeo(
            "comercial",
            ["vendedor_nombre", "fecha_factura", "total_venta", "codigo_articulo"],
        )
        segundo = detectar_mapeo("comercial", ["asesor", "fecha", "importe", "sku"])

        self.assertEqual(primero["vendedor"], "vendedor_nombre")
        self.assertEqual(primero["fecha_venta"], "fecha_factura")
        self.assertEqual(primero["importe_venta"], "total_venta")
        self.assertEqual(primero["codigo_producto"], "codigo_articulo")
        self.assertEqual(segundo["vendedor"], "asesor")
        self.assertEqual(segundo["fecha_venta"], "fecha")
        self.assertEqual(segundo["importe_venta"], "importe")
        self.assertEqual(segundo["codigo_producto"], "sku")

    def test_detecta_fuente_de_proveedores_y_no_usa_total_generico_en_parcial(self):
        mapeo = detectar_mapeo(
            "proveedores",
            ["supplier_name", "purchase_date", "purchase_amount", "sku", "total_mensual"],
        )

        self.assertEqual(mapeo["proveedor"], "supplier_name")
        self.assertEqual(mapeo["fecha_compra"], "purchase_date")
        self.assertEqual(mapeo["importe_compra"], "purchase_amount")
        self.assertEqual(mapeo["codigo_producto"], "sku")
        self.assertIsNone(mapeo["cantidad"])

    def test_validacion_reporta_requisitos_conflictos_tipos_y_nulos(self):
        datos = pd.DataFrame({
            "Vendedor": ["A", None],
            "Fecha": ["2025-01-01", "no-es-fecha"],
            "Total": ["1.234,50", "sin-importe"],
            "Cantidad": [1, 2],
        })
        mapeo = {campo: None for campo in CAMPOS["comercial"]}
        mapeo.update({
            "vendedor": "Vendedor",
            "fecha_venta": "Fecha",
            "importe_venta": "Total",
            "cantidad": "Total",
        })

        resultado = validar_mapeo("comercial", mapeo, list(datos.columns), datos=datos)

        self.assertEqual(resultado["faltantes_obligatorios"], [])
        self.assertEqual(len(resultado["conflictos_columnas"]), 1)
        self.assertEqual(resultado["porcentaje_nulos"]["vendedor"], 50.0)
        self.assertEqual(
            {problema["campo"] for problema in resultado["tipos_invalidos"]},
            {"Fecha de venta", "Importe de venta", "Cantidad"},
        )

    def test_validacion_exige_fecha_y_importe_o_cantidad_por_precio(self):
        resultado = validar_mapeo("comercial", {"vendedor": "V"}, ["V"])

        self.assertEqual(
            resultado["faltantes_obligatorios"],
            ["Falta mapear: Fecha de venta", "Falta mapear: Importe de venta o Cantidad y Precio unitario"],
        )

    def test_firma_detecta_alta_baja_y_cambio_de_tipo(self):
        anterior = firma_estructura(["sku", "fecha", "importe"], {"sku": "object", "fecha": "object", "importe": "int64"})
        actual = firma_estructura(["sku", "fecha", "monto"], {"sku": "object", "fecha": "datetime64[ns]", "monto": "float64"})

        self.assertEqual(diferencias_estructura(anterior, actual), {
            "agregadas": ["monto"],
            "eliminadas": ["importe"],
            "cambiadas": [("fecha", "object", "datetime64[ns]")],
        })

    def test_indicadores_muestran_motivo_si_faltan_campos(self):
        disponibles = indicadores_disponibles("comercial", {"importe_venta": "Venta"}, ["Venta"])

        self.assertTrue(disponibles[0]["habilitado"])
        self.assertEqual(disponibles[0]["motivo"], "Disponible")
        self.assertFalse(disponibles[1]["habilitado"])
        self.assertEqual(disponibles[1]["motivo"], "Falta mapear: Costo histórico")


if __name__ == "__main__":
    unittest.main()