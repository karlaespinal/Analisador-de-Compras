"""Benchmark reproducible de lectura CSV/Excel con datos anchos sintéticos.

Ejecutar desde ``analizador_compra`` con ``py tests/benchmark_rendimiento.py``.
Cada tamaño se mide una vez para limitar memoria y duración del benchmark.
"""
from __future__ import annotations

import gc
import io
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core.carga import leer_archivo, limpiar
from core.medicion_lectura import medir_dataframe


def crear_dataframe(filas: int) -> pd.DataFrame:
    indice = np.arange(filas, dtype=np.int64)
    datos = {
        "Código": pd.Series([f"SKU-{valor:07d}" for valor in range(filas)], dtype="string"),
        "Stock": indice % 500,
        "Descripción": pd.Series([f"Artículo {valor % 250}" for valor in indice], dtype="string"),
        "Código texto": pd.Series([f"{valor % 100000:05d}" for valor in indice], dtype="string"),
    }
    for columna in range(22):
        datos[f"Dato_{columna + 1:02d}"] = (indice + columna) % (columna + 11)
    return pd.DataFrame(datos)


def _medir_csv_previo(contenido: bytes) -> float:
    inicio = time.perf_counter()
    df = pd.read_csv(io.BytesIO(contenido), sep=",", engine="python", encoding="utf-8-sig")
    limpiar(df)
    return time.perf_counter() - inicio


def _medir_excel_previo(contenido: bytes) -> float:
    inicio = time.perf_counter()
    df = pd.read_excel(io.BytesIO(contenido), engine="openpyxl")
    limpiar(df)
    return time.perf_counter() - inicio


def medir_dashboard() -> None:
    """Cuenta el trabajo de estado de stock con 500.000 filas en AppTest."""
    from streamlit.testing.v1 import AppTest
    from unittest.mock import patch

    from auth import session as auth_session
    from core import metricas
    from ui import alertas, arex, dashboard

    filas = 500_000
    indice = np.arange(filas, dtype=np.int64)
    meses = {f"M.{12 - mes}": (indice + mes) % 40 for mes in range(12)}
    df = pd.DataFrame({
        "Código": pd.Series([f"SKU-{valor % 100}" for valor in indice], dtype="string"),
        "Descripción": pd.Series([f"Artículo {valor % 100}" for valor in indice], dtype="string"),
        "Stock": indice % 100,
        "Stock mínimo": indice % 20,
        "Stock máximo": (indice % 80) + 20,
        "Costo unitario": (indice % 100) / 10 + 1,
        "Proveedor": pd.Series([f"Proveedor {valor % 5}" for valor in indice], dtype="string"),
        "Lead time (días)": indice % 30,
        "Procedencia": pd.Series(["Local", "Importado"] * (filas // 2), dtype="string"),
        "Grupo / Familia": pd.Series([f"Familia {valor % 10}" for valor in indice], dtype="string"),
        "Marca": pd.Series([f"Marca {valor % 8}" for valor in indice], dtype="string"),
        "Número interno": pd.Series([f"INT-{valor % 1000}" for valor in indice], dtype="string"),
        "Unidades vendidas": indice % 15,
        "Fecha de venta": pd.to_datetime("2026-01-01") + pd.to_timedelta(indice % 365, unit="D"),
        **meses,
    })
    mapeo = {
        "codigo": "Código", "descripcion": "Descripción", "stock": "Stock",
        "minimo": "Stock mínimo", "maximo": "Stock máximo", "costo": "Costo unitario",
        "proveedor": "Proveedor", "leadtime": "Lead time (días)",
        "procedencia": "Procedencia", "grupo": "Grupo / Familia", "marca": "Marca",
        "unidades_venta": "Unidades vendidas", "fecha_venta": "Fecha de venta",
    }
    archivo = Path(__file__).resolve().parents[1] / "app.py"

    for categoria in ("Resumen", "Presentación"):
        app = AppTest.from_file(str(archivo))
        app.session_state["_estado_inicializado"] = True
        app.session_state["df"] = df
        app.session_state["categorias_dashboard"] = categoria
        app.session_state["f_proc"] = ["Local"]
        for rol, columna in mapeo.items():
            app.session_state[f"map_{rol}"] = columna

        inicio = time.perf_counter()
        with (
            patch.object(auth_session, "render_gate", return_value=True),
            patch.object(alertas, "render"),
            patch.object(arex, "render"),
            patch.object(
                dashboard, "_seleccion_manual",
                side_effect=lambda _categoria, _base, activo, m_activo: (activo, m_activo),
            ),
            patch.object(dashboard, "_encabezado_categoria"),
            patch.object(dashboard, "_kpis"),
            patch.object(dashboard, "_contenido_resumen"),
            patch.object(dashboard, "_contenido_ventas"),
            patch.object(dashboard, "_contenido_inventario"),
            patch.object(dashboard, "_contenido_compras"),
            patch.object(dashboard, "_contenido_proveedores"),
            patch.object(dashboard, "_contenido_finanzas"),
            patch.object(metricas, "estado_stock", wraps=metricas.estado_stock) as calculo_stock,
        ):
            app.run(timeout=180)
        duracion = time.perf_counter() - inicio
        print(f"Dashboard,500000,26,{categoria},{calculo_stock.call_count},{duracion:.3f}s")
        if app.exception:
            raise RuntimeError(f"El benchmark del Dashboard tuvo una excepción: {app.exception[0].message}")


def main() -> None:
    if "--dashboard-only" in sys.argv:
        medir_dashboard()
        return
    print("tipo,filas,columnas,lector_previo_s,lector_actual_s,motor_actual,memoria_dataframe_mib")
    for filas in (100_000, 500_000):
        origen = crear_dataframe(filas)
        buffer = io.BytesIO()
        origen.to_csv(buffer, index=False)
        contenido = buffer.getvalue()
        tiempo_previo = _medir_csv_previo(contenido)
        metricas: dict = {}
        inicio = time.perf_counter()
        resultado = leer_archivo(contenido, "benchmark.csv", metricas=metricas)
        tiempo_actual = time.perf_counter() - inicio
        print(
            f"CSV,{len(resultado)},{len(resultado.columns)},{tiempo_previo:.3f},"
            f"{tiempo_actual:.3f},{metricas.get('motor_lectura', 'C/Python')},"
            f"{medir_dataframe(resultado)['memoria_df_mb']:.2f}"
        )
        del resultado, contenido, buffer
        gc.collect()
        del origen
        gc.collect()

    for filas in (20_000, 100_000):
        origen = crear_dataframe(filas)
        buffer = io.BytesIO()
        origen.to_excel(buffer, index=False, engine="openpyxl")
        contenido = buffer.getvalue()
        tiempo_previo = _medir_excel_previo(contenido)
        metricas = {}
        inicio = time.perf_counter()
        resultado = leer_archivo(contenido, "benchmark.xlsx", metricas=metricas)
        tiempo_actual = time.perf_counter() - inicio
        print(
            f"Excel,{len(resultado)},{len(resultado.columns)},{tiempo_previo:.3f},"
            f"{tiempo_actual:.3f},{metricas.get('motor_lectura', 'openpyxl')},"
            f"{medir_dataframe(resultado)['memoria_df_mb']:.2f}"
        )
        del resultado, contenido, buffer, origen
        gc.collect()

    medir_dashboard()


if __name__ == "__main__":
    main()