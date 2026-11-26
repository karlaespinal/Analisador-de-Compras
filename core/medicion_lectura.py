"""Métricas ligeras de lectura y memoria para fuentes tabulares."""
from __future__ import annotations

import pandas as pd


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


def formatear_metricas(metricas: dict) -> str:
    """Genera una descripción compacta para mostrar la medición en la interfaz."""
    partes = [
        f"{metricas.get('filas', 0):,} filas × {metricas.get('columnas', 0)} columnas",
        f"DataFrame ≈ {metricas.get('memoria_df_mb', 0):,.1f} MiB",
    ]
    for clave, etiqueta in (("lectura_s", "lectura"), ("transformacion_s", "transformación"),
                            ("consulta_s", "consulta SQL"), ("total_s", "total"),
                            ("respuesta_s", "respuesta")):
        if metricas.get(clave) is not None:
            partes.append(f"{etiqueta} {metricas[clave]:.3f} s")
    if metricas.get("memoria_proceso_mb") is not None:
        partes.append(f"RAM del proceso ≈ {metricas['memoria_proceso_mb']:,.1f} MiB")
    return " · ".join(partes)