"""Métodos de pronóstico para series mensuales reales por producto."""
from __future__ import annotations

import numpy as np
import pandas as pd

MEDIA_MOVIL_SIMPLE = "Media móvil simple"
MEDIA_MOVIL_PONDERADA = "Media móvil ponderada"
SUAVIZAMIENTO_EXPONENCIAL = "Suavizamiento exponencial simple"
METODOS_FORECAST = (MEDIA_MOVIL_SIMPLE, MEDIA_MOVIL_PONDERADA, SUAVIZAMIENTO_EXPONENCIAL)

MINIMO_ENTRENAMIENTO = 3
MINIMO_VALIDACIONES = 3


def construir_serie_producto(df: pd.DataFrame, columna_codigo: str, codigo: str,
                             columnas_mensuales: list[str]) -> pd.Series:
    """Devuelve el histórico del código en el orden recibido, sumando filas repetidas.

    Los periodos vacíos o no numéricos no se sustituyen por cero: se rechazan para evitar
    interpretar datos faltantes como ventas reales inexistentes.
    """
    if columna_codigo not in df.columns:
        raise ValueError("La columna de código de artículo no está disponible.")
    if not columnas_mensuales or any(col not in df.columns for col in columnas_mensuales):
        raise ValueError("No se encontraron columnas mensuales válidas para el pronóstico.")

    codigos = df[columna_codigo].astype("string")
    seleccion = df.loc[codigos.eq(str(codigo)).fillna(False), columnas_mensuales]
    if seleccion.empty:
        raise ValueError("El artículo seleccionado ya no está en la fuente activa.")

    numericos = seleccion.apply(pd.to_numeric, errors="coerce")
    invalidas = numericos.isna().any(axis=0)
    if invalidas.any():
        nombres = ", ".join(str(col) for col in invalidas.index[invalidas].tolist())
        raise ValueError(f"Hay periodos vacíos o no numéricos en: {nombres}.")

    valores = numericos.to_numpy(dtype="float64")
    if not np.isfinite(valores).all():
        raise ValueError("El histórico contiene valores infinitos; corrige esos datos antes de pronosticar.")

    return numericos.sum(axis=0).astype("float64")


def construir_serie_agrupada(df: pd.DataFrame, columna_grupo: str, grupo: str,
                             columnas_mensuales: list[str]) -> pd.Series:
    """Consolida las ventas reales de los registros asociados a una familia o marca."""
    if columna_grupo not in df.columns:
        raise ValueError("La columna de agrupación no está disponible.")
    if not columnas_mensuales or any(col not in df.columns for col in columnas_mensuales):
        raise ValueError("No se encontraron columnas mensuales válidas para el pronóstico.")

    valores_grupo = df[columna_grupo].astype("string").str.strip()
    seleccion = df.loc[valores_grupo.eq(str(grupo).strip()).fillna(False), columnas_mensuales]
    if seleccion.empty:
        raise ValueError("No hay productos asociados a la familia o marca seleccionada.")

    numericos = seleccion.apply(pd.to_numeric, errors="coerce")
    invalidas = numericos.isna().any(axis=0)
    if invalidas.any():
        nombres = ", ".join(str(col) for col in invalidas.index[invalidas].tolist())
        raise ValueError(f"Hay periodos vacíos o no numéricos en: {nombres}.")

    valores = numericos.to_numpy(dtype="float64")
    if not np.isfinite(valores).all():
        raise ValueError("El histórico contiene valores infinitos; corrige esos datos antes de pronosticar.")

    return numericos.sum(axis=0).astype("float64")


def _valores_serie(serie) -> np.ndarray:
    valores = pd.to_numeric(pd.Series(serie), errors="coerce").to_numpy(dtype="float64")
    if valores.size == 0:
        raise ValueError("No hay ventas históricas para pronosticar.")
    if not np.isfinite(valores).all():
        raise ValueError("El histórico contiene periodos vacíos o no numéricos.")
    return valores


def resumir_tendencia(serie) -> dict:
    """Resume el cambio M.1 frente a M.2 y la dirección neta M.12 a M.1."""
    valores = _valores_serie(serie)
    if len(valores) < 2:
        return {
            "variacion_ultimo_periodo": None,
            "variacion_total": None,
            "direccion": "Datos insuficientes",
        }

    anterior, reciente = float(valores[-2]), float(valores[-1])
    primero, ultimo = float(valores[0]), float(valores[-1])
    variacion_periodo = ((reciente - anterior) / abs(anterior) * 100
                         if abs(anterior) > np.finfo("float64").eps else None)
    variacion_total = ((ultimo - primero) / abs(primero) * 100
                       if abs(primero) > np.finfo("float64").eps else None)
    direccion = "Crecimiento" if ultimo > primero else "Disminución" if ultimo < primero else "Estable"
    return {
        "variacion_ultimo_periodo": variacion_periodo,
        "variacion_total": variacion_total,
        "direccion": direccion,
    }


def _pronostico_suavizamiento(valores: np.ndarray, horizonte: int) -> dict:
    if len(valores) < MINIMO_ENTRENAMIENTO:
        raise ValueError("El suavizamiento exponencial requiere al menos 3 periodos históricos.")
    try:
        from statsmodels.tsa.holtwinters import SimpleExpSmoothing
    except ImportError as exc:
        raise ImportError("Instala statsmodels para usar suavizamiento exponencial simple.") from exc

    modelo = SimpleExpSmoothing(valores, initialization_method="estimated")
    ajuste = modelo.fit(optimized=True)
    predicciones = np.asarray(ajuste.forecast(horizonte), dtype="float64")
    if not np.isfinite(predicciones).all():
        raise ValueError("Statsmodels no pudo obtener un pronóstico finito para este histórico.")
    alfa = ajuste.params.get("smoothing_level")
    return {
        "predicciones": predicciones.tolist(),
        "alpha": None if alfa is None else float(alfa),
    }


def calcular_pronostico(serie, metodo: str, horizonte: int = 1, ventana: int = 3) -> dict:
    """Pronostica de 1 a 3 periodos mensuales con uno de los métodos admitidos."""
    valores = _valores_serie(serie)
    try:
        periodos = int(horizonte)
    except (TypeError, ValueError, OverflowError) as exc:
        raise ValueError("El horizonte debe ser de 1, 2 o 3 meses.") from exc
    if periodos not in (1, 2, 3):
        raise ValueError("El horizonte debe ser de 1, 2 o 3 meses.")

    if metodo == MEDIA_MOVIL_SIMPLE:
        try:
            solicitada = int(ventana)
        except (TypeError, ValueError, OverflowError) as exc:
            raise ValueError("La ventana de la media móvil debe ser 3, 6 o 12 meses.") from exc
        if solicitada not in (3, 6, 12):
            raise ValueError("La ventana de la media móvil debe ser 3, 6 o 12 meses.")
        ventana_efectiva = min(solicitada, len(valores))
        estimacion = float(np.mean(valores[-ventana_efectiva:]))
        return {
            "predicciones": [estimacion] * periodos,
            "ventana_efectiva": ventana_efectiva,
        }

    if metodo == MEDIA_MOVIL_PONDERADA:
        usados = min(3, len(valores))
        pesos = np.arange(1, usados + 1, dtype="float64")
        ponderaciones = pesos / pesos.sum()
        estimacion = float(np.dot(valores[-usados:], ponderaciones))
        return {
            "predicciones": [estimacion] * periodos,
            "ponderaciones": ponderaciones.tolist(),
            "periodos_ponderados": usados,
        }

    if metodo == SUAVIZAMIENTO_EXPONENCIAL:
        return _pronostico_suavizamiento(valores, periodos)

    raise ValueError(f"Método de pronóstico no admitido: {metodo}.")


def evaluar_metodo(serie, metodo: str, ventana: int = 3) -> dict:
    """Evalúa predicciones de un paso con origen móvil y solo datos previos al objetivo."""
    valores = _valores_serie(serie)
    origenes = max(0, len(valores) - MINIMO_ENTRENAMIENTO)
    resultado = {
        "metodo": metodo,
        "disponible": False,
        "validaciones": 0,
        "mae": None,
        "wape": None,
        "bias": None,
        "motivo": None,
    }
    if origenes < MINIMO_VALIDACIONES:
        resultado["motivo"] = "Se requieren al menos 6 periodos para obtener 3 validaciones temporales."
        return resultado

    reales = []
    predichos = []
    errores = []
    for objetivo in range(MINIMO_ENTRENAMIENTO, len(valores)):
        try:
            prediccion = calcular_pronostico(
                valores[:objetivo], metodo, horizonte=1, ventana=ventana,
            )["predicciones"][0]
        except Exception as exc:
            errores.append(str(exc))
            continue
        reales.append(float(valores[objetivo]))
        predichos.append(float(prediccion))

    if len(reales) < MINIMO_VALIDACIONES:
        resultado["validaciones"] = len(reales)
        resultado["motivo"] = errores[0] if errores else "No hay suficientes predicciones temporales válidas."
        return resultado

    reales_np = np.asarray(reales, dtype="float64")
    predichos_np = np.asarray(predichos, dtype="float64")
    diferencias = predichos_np - reales_np
    total_absoluto_real = float(np.abs(reales_np).sum())
    total_real = float(reales_np.sum())
    resultado.update(
        disponible=True,
        validaciones=len(reales),
        mae=float(np.abs(diferencias).mean()),
        wape=(float(np.abs(diferencias).sum() / total_absoluto_real * 100)
              if total_absoluto_real > 0 else None),
        bias=(float(diferencias.sum() / total_real * 100)
              if abs(total_real) > np.finfo("float64").eps else None),
    )
    return resultado


def comparar_metodos(serie, ventana: int = 3) -> dict:
    """Compara los métodos; declara menor MAE solo si los tres se evaluaron válidamente."""
    resultados = [evaluar_metodo(serie, metodo, ventana) for metodo in METODOS_FORECAST]
    if all(resultado["disponible"] for resultado in resultados):
        mejor = min(resultados, key=lambda resultado: resultado["mae"])
        mejor_metodo = mejor["metodo"]
    else:
        mejor_metodo = None
    return {"resultados": resultados, "mejor_metodo": mejor_metodo}