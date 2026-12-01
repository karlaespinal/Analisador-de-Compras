"""Benchmark local y sin red del renderizado de un informe ejecutivo sintético."""
from __future__ import annotations

import time
import tracemalloc

import altair as alt
import pandas as pd
import psutil

from core import reporte_ejecutivo, reporte_pdf


def main() -> None:
    datos = pd.DataFrame({"Periodo": [f"M.{i}" for i in range(12, 0, -1)], "Unidades": range(12, 24)})
    chart = alt.Chart(datos).mark_line(point=True).encode(x="Periodo:N", y="Unidades:Q")
    colector = {"secciones": {}}
    descripciones = {}
    for categoria in ("Resumen", "Ventas", "Inventario", "Compras", "Proveedores", "Finanzas"):
        descripciones[categoria] = "Datos sintéticos solo para benchmark"
        colector["secciones"][categoria] = {
            "graficos": [
                {"titulo": f"{categoria} · análisis {indice}", "subtitulo": "Muestra de rendimiento",
                 "chart": chart, "datos": datos, "orientacion": "landscape" if indice % 2 else "portrait"}
                for indice in range(2)
            ],
            "tablas": [],
        }

    proceso = psutil.Process()
    memoria_inicio = proceso.memory_info().rss
    tracemalloc.start()
    inicio = time.perf_counter()
    reporte = reporte_ejecutivo.preparar_reporte(
        colector, {"skus": 12}, descripciones, "Analítica",
    )
    t_preparacion = time.perf_counter() - inicio

    inicio = time.perf_counter()
    imagenes, errores = reporte_pdf.renderizar_graficos(reporte)
    t_graficos = time.perf_counter() - inicio

    interpretaciones = reporte_ejecutivo.interpretacion_contingencia(
        reporte, "Benchmark ejecutado sin llamada a Gemini",
    )
    inicio = time.perf_counter()
    pdf = reporte_pdf.crear_pdf(
        reporte,
        {"compania": "Benchmark", "proyecto": "Rendimiento", "objetivo": "Medir exportación",
         "fecha_generacion": "28/11/2026"},
        interpretaciones, imagenes, errores,
    )
    t_pdf = time.perf_counter() - inicio
    memoria_final = proceso.memory_info().rss
    _, memoria_python_peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    print(f"Dashboards incluidos: {reporte['dashboards_incluidos']}")
    print(f"Gráficos: {len(imagenes)} convertidos; {errores} fallidos")
    print(f"Preparación: {t_preparacion:.3f} s")
    print(f"Conversión de gráficos: {t_graficos:.3f} s")
    print(f"Construcción PDF: {t_pdf:.3f} s")
    print(f"Total (sin IA/red): {t_preparacion + t_graficos + t_pdf:.3f} s")
    print(f"PDF: {len(pdf) / (1024 * 1024):.2f} MiB")
    print(f"Cambio RSS del proceso: {(memoria_final - memoria_inicio) / (1024 * 1024):.2f} MiB")
    print(f"Pico de asignaciones Python: {memoria_python_peak / (1024 * 1024):.2f} MiB")


if __name__ == "__main__":
    main()