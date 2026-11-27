"""Métricas ligeras de lectura y memoria para fuentes tabulares."""
from __future__ import annotations

import pandas as pd

FILAS_EXCEL_RECOMENDAR_CSV = 50_000
BYTES_EXCEL_RECOMENDAR_CSV = 20 * 1024 * 1024


def medir_dataframe(df: pd.DataFrame) -> dict:
    """Resume filas, columnas y memoria del DataFrame y del proceso, si está disponible."""
    memoria_df = int(df.memory_usage(index=True, deep=True).sum())
    try:
        import psutil

        memoria_proceso = psutil.Process().memory_info().rss
    except (ImportError, OSError):
        memoria_proceso = None
    return {
        "filas": int(len(df)),
        "columnas": int(len(df.columns)),
        "memoria_df_mb": memoria_df / (1024 ** 2),
        "memoria_proceso_mb": memoria_proceso / (1024 ** 2) if memoria_proceso is not None else None,
    }


def recomendar_csv(nombre: str, filas: int | None, tamaño_bytes: int | None) -> bool:
    """Indica si un Excel grande amerita sugerir CSV sin afectar su lectura."""
    if not nombre.lower().endswith((".xlsx", ".xlsm")):
        return False
    try:
        supera_filas = filas is not None and int(filas) > FILAS_EXCEL_RECOMENDAR_CSV
        supera_tamaño = tamaño_bytes is not None and int(tamaño_bytes) > BYTES_EXCEL_RECOMENDAR_CSV
        return supera_filas or supera_tamaño
    except (TypeError, ValueError, OverflowError):
        return False


def formatear_metricas(metricas: dict) -> str:
    """Genera una descripción compacta para mostrar la medición en la interfaz."""
    partes = [
        f"{metricas.get('filas', 0):,} filas × {metricas.get('columnas', 0)} columnas",
        f"DataFrame ≈ {metricas.get('memoria_df_mb', 0):,.1f} MiB",
    ]
    if metricas.get("motor_lectura"):
        partes.append(f"motor de lectura {metricas['motor_lectura']}")
    for clave, etiqueta in (("lectura_s", "lectura"), ("transformacion_s", "transformación"),
                            ("consulta_s", "consulta SQL"), ("total_s", "total"),
                            ("respuesta_s", "respuesta")):
        if metricas.get(clave) is not None:
            partes.append(f"{etiqueta} {metricas[clave]:.3f} s")
    if metricas.get("memoria_proceso_mb") is not None:
        partes.append(f"RAM del proceso ≈ {metricas['memoria_proceso_mb']:,.1f} MiB")
    return " · ".join(partes)