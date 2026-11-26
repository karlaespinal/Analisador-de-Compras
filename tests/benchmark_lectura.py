"""Benchmark reproducible del lector CSV para los tamaños solicitados."""
from __future__ import annotations

import csv
import gc
import io
import sys
import time
from pathlib import Path
from statistics import median

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core.carga import leer_archivo, limpiar
from core.medicion_lectura import medir_dataframe


TAMANOS = (20_000, 50_000, 100_000, 250_000)


def crear_csv(filas: int) -> bytes:
    buffer = io.StringIO(newline="")
    escritor = csv.writer(buffer)
    escritor.writerow(("Código", "Stock", "Descripción"))
    escritor.writerows((f"SKU-{i}", i % 500, f"Artículo {i % 250}") for i in range(filas))
    return buffer.getvalue().encode("utf-8")


def medir_lector_anterior(contenido: bytes) -> float:
    """Referencia al lector previo: autodetección de Pandas con el motor Python."""
    inicio = time.perf_counter()
    df = pd.read_csv(io.BytesIO(contenido), sep=None, engine="python", encoding="utf-8-sig")
    df = limpiar(df)
    medir_dataframe(df)
    return time.perf_counter() - inicio


def main() -> None:
    print("filas,lector_anterior_s,lector_actual_s,mejora_x,dataframe_mib,ram_proceso_mib")
    for cantidad in TAMANOS:
        contenido = crear_csv(cantidad)
        anteriores = [medir_lector_anterior(contenido) for _ in range(3)]
        gc.collect()
        metricas = {}
        actuales = []
        for _ in range(3):
            inicio = time.perf_counter()
            df = leer_archivo(contenido, "benchmark.csv", metricas=metricas)
            actuales.append(time.perf_counter() - inicio)
        gc.collect()
        tiempo_anterior = median(anteriores)
        tiempo_actual = median(actuales)
        print(
            f"{len(df)},{tiempo_anterior:.4f},{tiempo_actual:.4f},"
            f"{tiempo_anterior / tiempo_actual:.2f}x,{metricas['memoria_df_mb']:.2f},"
            f"{metricas['memoria_proceso_mb'] if metricas['memoria_proceso_mb'] is not None else 'n/d'}"
        )
        del df, contenido


if __name__ == "__main__":
    main()
