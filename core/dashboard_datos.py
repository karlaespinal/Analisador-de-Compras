"""Utilidades para seleccionar y relacionar fuentes del Dashboard."""
from __future__ import annotations

import pandas as pd

from core.carga import normalizar


def columnas_coincidentes(base: pd.DataFrame, adicional: pd.DataFrame) -> list[tuple[str, str]]:
    """Columnas con encabezados equivalentes, conservando el nombre de cada DataFrame."""
    derecha = {}
    for columna in adicional.columns:
        derecha.setdefault(normalizar(columna), columna)
    return [(columna, derecha[normalizar(columna)]) for columna in base.columns
            if normalizar(columna) in derecha]


def combinar_fuentes(base: pd.DataFrame, adicional: pd.DataFrame,
                     llave_base: str, llave_adicional: str) -> tuple[pd.DataFrame, dict[str, str]]:
    """Enriquece la fuente base con otra tabla, exigiendo que la llave adicional sea única.

    Devuelve el DataFrame integrado y el mapa columna original -> columna resultante de la
    fuente adicional. La cardinalidad muchos-a-uno evita aumentar filas del conjunto base.
    """
    if llave_base not in base.columns or llave_adicional not in adicional.columns:
        raise ValueError("Las columnas de unión deben existir en ambas fuentes.")
    if adicional[llave_adicional].dropna().duplicated().any():
        raise ValueError("La llave de la tabla seleccionada tiene duplicados; la unión se canceló para no duplicar filas.")

    nombres = {}
    usados = set(base.columns)
    for columna in adicional.columns:
        if columna == llave_adicional:
            continue
        nuevo = columna
        if nuevo in usados:
            nuevo = f"{columna}_manual"
            contador = 2
            while nuevo in usados:
                nuevo = f"{columna}_manual_{contador}"
                contador += 1
        nombres[columna] = nuevo
        usados.add(nuevo)

    derecha = adicional.rename(columns=nombres).dropna(subset=[llave_adicional])
    if llave_base == llave_adicional:
        unido = base.merge(derecha, on=llave_base, how="left", validate="many_to_one", sort=False)
    else:
        unido = base.merge(derecha, left_on=llave_base, right_on=llave_adicional,
                           how="left", validate="many_to_one", sort=False)
        unido = unido.drop(columns=[llave_adicional])
    return unido, nombres


def preparar_sugerencias_dashboard(df: pd.DataFrame | None) -> tuple[pd.DataFrame, dict[str, float]]:
    """Prepara para el Dashboard los artículos que tienen cantidad proyectada de compra."""
    if df is None or df.empty or "Sugerido de compra" not in df.columns:
        return pd.DataFrame() if df is None else df.iloc[0:0].copy(), {}

    cantidades = pd.to_numeric(df["Sugerido de compra"], errors="coerce").fillna(0).clip(lower=0)
    detalle = df.loc[cantidades > 0].copy()
    detalle["Sugerido de compra"] = cantidades.loc[detalle.index]
    resumen = {"sugerido_unidades": float(cantidades.sum())}
    if "Costo unitario" in df.columns:
        costo = pd.to_numeric(df["Costo unitario"], errors="coerce").fillna(0)
        resumen["sugerido_valor"] = float((cantidades * costo).sum())
    return detalle, resumen


def indicadores_stock_proyectado(df: pd.DataFrame, mapeo: dict) -> dict[str, int | None]:
    """Calcula los indicadores de inventario usando el Resultado de planificación."""
    if df is None or df.empty or not mapeo.get("stock"):
        return {}
    stock_col = "Stock considerado" if "Stock considerado" in df.columns else "Stock actual"
    if stock_col not in df.columns:
        return {}

    stock = pd.to_numeric(df[stock_col], errors="coerce").fillna(0)
    sugerido = pd.to_numeric(df.get("Sugerido de compra", 0), errors="coerce")
    if not isinstance(sugerido, pd.Series):
        sugerido = pd.Series(sugerido, index=df.index)
    necesita_compra = sugerido.fillna(0).gt(0)
    indicadores = {
        "skus": len(df),
        "rotura": int((stock.le(0) | necesita_compra).sum()),
        "bajo_minimo": None,
    }

    if mapeo.get("minimo") and "Stock mínimo" in df.columns:
        minimo = pd.to_numeric(df["Stock mínimo"], errors="coerce").fillna(0)
        bajo_minimo = stock.lt(minimo)
        indicadores["bajo_minimo"] = int(bajo_minimo.sum())
    return indicadores