"""Regresiones de lectura Excel con Calamine y fallback openpyxl."""
from __future__ import annotations

import importlib.util
import io
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

import pandas as pd
from pandas.api.types import is_datetime64_any_dtype, is_numeric_dtype, is_string_dtype

from core import carga
from core.medicion_lectura import formatear_metricas, recomendar_csv

_READ_EXCEL_ORIGINAL = pd.read_excel


def _excel_sintetico(fila_encabezado: int = 1) -> bytes:
    df = pd.DataFrame({
        "Código": ["00123", "00007", None],
        "Stock": [1, None, 3],
        "Fecha": pd.to_datetime(["2026-01-02", None, "2026-03-04"]),
        "Texto numérico": ["00123", "123", None],
    })
    buffer = io.BytesIO()
    with pd.ExcelWriter(buffer, engine="openpyxl") as escritor:
        df.to_excel(
            escritor, index=False, sheet_name="Inventario", startrow=fila_encabezado - 1,
        )
    return buffer.getvalue()


def _leer_openpyxl_normalizado(contenido: bytes, hoja: str | None = None) -> pd.DataFrame:
    df = pd.read_excel(
        io.BytesIO(contenido), sheet_name=hoja or 0, dtype=object, engine="openpyxl",
    )
    return carga.limpiar(carga._normalizar_tipos_excel(df))


class PruebasLecturaCalamine(unittest.TestCase):
    def test_lista_hojas_y_lectura_usando_fallback_si_calamine_falla(self):
        contenido = _excel_sintetico()
        excel_file_original = pd.ExcelFile
        read_excel_original = pd.read_excel
        motores_hojas = []
        motores_datos = []

        def excel_file_falso(*args, engine=None, **kwargs):
            motores_hojas.append(engine)
            if engine == "calamine":
                raise ImportError("Calamine no disponible")
            return excel_file_original(*args, engine=engine, **kwargs)

        def read_excel_falso(*args, engine=None, **kwargs):
            motores_datos.append(engine)
            if engine == "calamine":
                raise RuntimeError("fallo simulado de Calamine")
            return read_excel_original(*args, engine=engine, **kwargs)

        with (
            patch.object(carga.pd, "ExcelFile", side_effect=excel_file_falso),
            patch.object(carga.pd, "read_excel", side_effect=read_excel_falso),
        ):
            hojas = carga.listar_hojas(contenido, "inventario.xlsx")
            metricas = {}
            df = carga.leer_archivo(contenido, "inventario.xlsx", hojas[0], metricas=metricas)

        self.assertEqual(hojas, ["Inventario"])
        self.assertEqual(motores_hojas, ["calamine", "openpyxl"])
        self.assertEqual(motores_datos, ["calamine", "openpyxl"])
        self.assertEqual(metricas["motor_lectura"], "openpyxl")
        self.assertIn("motor de lectura openpyxl", formatear_metricas(metricas))
        self.assertEqual(df["Código"].iloc[0], "00123")

    def test_encabezado_distinto_y_tipos_con_vacios_fechas_y_codigos_texto(self):
        contenido = _excel_sintetico(fila_encabezado=2)
        with patch.object(carga.pd, "read_excel", side_effect=lambda *a, **k: self._read_openpyxl(*a, **k)):
            df = carga.leer_archivo(contenido, "sintetico.xlsx", "Inventario", fila_encabezado=2)

        self.assertEqual(list(df.columns), ["Código", "Stock", "Fecha", "Texto numérico"])
        self.assertEqual(len(df), 3)
        self.assertEqual(df["Código"].iloc[0], "00123")
        self.assertEqual(df["Texto numérico"].iloc[0], "00123")
        self.assertTrue(is_string_dtype(df["Código"]))
        self.assertTrue(is_numeric_dtype(df["Stock"]))
        self.assertTrue(is_datetime64_any_dtype(df["Fecha"]))
        self.assertTrue(pd.isna(df["Stock"].iloc[1]))

    @staticmethod
    def _read_openpyxl(*args, **kwargs):
        kwargs["engine"] = "openpyxl"
        return _READ_EXCEL_ORIGINAL(*args, **kwargs)

    @classmethod
    def _fallback_read_excel(cls, *args, **kwargs):
        if kwargs.get("engine") == "calamine":
            raise ImportError("Calamine no disponible")
        return cls._read_openpyxl(*args, **kwargs)

    def test_excel_vacio_invalido_y_csv_sin_motor_excel(self):
        buffer = io.BytesIO()
        pd.DataFrame().to_excel(buffer, index=False, engine="openpyxl")
        df_vacio = carga.leer_archivo(buffer.getvalue(), "vacio.xlsx")
        self.assertTrue(df_vacio.empty)
        with self.assertRaises((ValueError, ImportError, OSError)):
            carga.leer_archivo(b"", "vacio.xlsx")
        with self.assertRaises((ValueError, OSError, zipfile.BadZipFile)):
            carga.leer_archivo(b"no es un libro", "invalido.xlsx")

        metricas = {}
        df_csv = carga.leer_archivo(b"SKU,Stock\nA,2\n", "inventario.csv", metricas=metricas)
        self.assertEqual(df_csv["Stock"].tolist(), [2])
        self.assertEqual(metricas["motor_lectura"], "pandas-c")

    def test_fallback_openpyxl_preserva_muestra_del_proyecto(self):
        ruta = Path(__file__).resolve().parents[1] / "datos_ejemplo.xlsx"
        contenido = ruta.read_bytes()
        hoja = carga.listar_hojas(contenido, ruta.name)[0]
        metricas = {}
        with patch.object(carga.pd, "read_excel", side_effect=self._fallback_read_excel):
            resultado = carga.leer_archivo(contenido, ruta.name, hoja, metricas=metricas)
        referencia = _leer_openpyxl_normalizado(contenido, hoja)

        pd.testing.assert_frame_equal(resultado, referencia)
        self.assertEqual(metricas["motor_lectura"], "openpyxl")

    @unittest.skipUnless(
        importlib.util.find_spec("python_calamine"),
        "python-calamine no está instalado; comparación del motor pendiente",
    )
    def test_calamine_equivale_a_openpyxl_en_muestra_y_libro_sintetico(self):
        muestra = Path(__file__).resolve().parents[1] / "datos_ejemplo.xlsx"
        for ruta, contenido in (
            (muestra.name, muestra.read_bytes()),
            ("sintetico.xlsx", _excel_sintetico()),
        ):
            hoja = carga.listar_hojas(contenido, ruta)[0]
            resultado = carga.leer_archivo(contenido, ruta, hoja)
            referencia = _leer_openpyxl_normalizado(contenido, hoja)
            pd.testing.assert_frame_equal(resultado, referencia)

    def test_aviso_csv_solo_supera_los_limites_para_excel(self):
        veinte_mib = 20 * 1024 * 1024
        self.assertTrue(recomendar_csv("grande.xlsx", 10, veinte_mib + 1))
        self.assertTrue(recomendar_csv("grande.xlsm", 50_001, 10))
        self.assertFalse(recomendar_csv("normal.xlsx", 50_000, veinte_mib))
        self.assertFalse(recomendar_csv("datos.csv", 500_000, veinte_mib + 1))


if __name__ == "__main__":
    unittest.main()