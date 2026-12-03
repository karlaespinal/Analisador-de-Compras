"""Cálculos mensuales de ventas y compras independientes de Streamlit."""
from __future__ import annotations

import re
from collections.abc import Mapping, Sequence

import pandas as pd

from core.carga import normalizar
from core.vendedores.mapeo import _convertir_numeros


MESES_HISTORICOS = tuple(f"M.{mes}" for mes in range(12, 0, -1))
_PATRON_MES_HISTORICO = re.compile(r"(?<![a-z0-9])m_?(1[0-2]|[1-9])(?=$|[^0-9])")


def resolver_columnas_historicas(
    columnas: Sequence[str],
    columna_m12: str | None,
    columna_m1: str | None,
) -> list[str | None]:
    """Infiere las columnas M.12–M.1 usando los dos extremos de una serie."""
    resultado: list[str | None] = [None] * 12
    if columna_m12 not in columnas or columna_m1 not in columnas:
        return resultado

    def identificar(columna: str) -> tuple[int, str] | None:
        nombre = normalizar(columna)
        coincidencias = list(_PATRON_MES_HISTORICO.finditer(nombre))
        if len(coincidencias) != 1:
            return None
        coincidencia = coincidencias[0]
        plantilla = nombre[:coincidencia.start()] + "m_mes" + nombre[coincidencia.end():]
        return int(coincidencia.group(1)), plantilla

    primero = identificar(columna_m12)
    ultimo = identificar(columna_m1)
    if not primero or not ultimo or primero[0] != 12 or ultimo[0] != 1 or primero[1] != ultimo[1]:
        return resultado

    coincidencias_por_mes: dict[int, list[str]] = {}
    for columna in columnas:
        identificada = identificar(columna)
        if identificada and identificada[1] == primero[1]:
            coincidencias_por_mes.setdefault(identificada[0], []).append(columna)

    for indice, mes in enumerate(range(12, 0, -1)):
        candidatas = coincidencias_por_mes.get(mes, [])
        if mes == 12 and columna_m12 in candidatas:
            resultado[indice] = columna_m12
        elif mes == 1 and columna_m1 in candidatas:
            resultado[indice] = columna_m1
        elif len(candidatas) == 1:
            resultado[indice] = candidatas[0]
    return resultado


def _columnas_historial(columnas: Sequence[str | None] | Mapping[str, str | None] | None) -> list[str | None]:
    if isinstance(columnas, Mapping):
        return [columnas.get(mes) for mes in MESES_HISTORICOS]
    columnas = list(columnas or ())
    return (columnas + [None] * len(MESES_HISTORICOS))[:len(MESES_HISTORICOS)]


def _serie_historial(
    datos: pd.DataFrame,
    columnas: Sequence[str | None] | Mapping[str, str | None] | None,
) -> pd.Series | None:
    mapeo = _columnas_historial(columnas)
    if not any(columna in datos.columns for columna in mapeo if columna):
        return None
    valores = []
    for columna in mapeo:
        if not columna or columna not in datos.columns:
            valores.append(float("nan"))
            continue
        valores.append(_convertir_numeros(datos[columna]).sum(min_count=1))
    return pd.Series(valores, dtype="float64")


def _medidas_transaccionales(
    datos: pd.DataFrame,
    mapeo: Mapping[str, str | None],
    bloque: str,
) -> tuple[pd.Series, pd.Series]:
    cantidad_col = mapeo.get("cantidad")
    cantidad = (
        _convertir_numeros(datos[cantidad_col])
        if cantidad_col and cantidad_col in datos.columns
        else pd.Series(float("nan"), index=datos.index, dtype="float64")
    )
    if bloque == "proveedores":
        importe_col = mapeo.get("importe_compra")
        costo_col = mapeo.get("costo_unitario")
    else:
        importe_col = mapeo.get("importe_neto") or mapeo.get("importe_venta")
        costo_col = mapeo.get("precio_unitario")

    if importe_col and importe_col in datos.columns:
        importe = _convertir_numeros(datos[importe_col])
        if bloque == "comercial" and importe_col != mapeo.get("importe_neto"):
            for campo in ("descuento", "devolucion"):
                columna = mapeo.get(campo)
                if columna and columna in datos.columns:
                    importe = importe - _convertir_numeros(datos[columna]).fillna(0)
    elif costo_col and costo_col in datos.columns and cantidad_col and cantidad_col in datos.columns:
        importe = cantidad * _convertir_numeros(datos[costo_col])
    else:
        importe = pd.Series(float("nan"), index=datos.index, dtype="float64")
    return cantidad, importe


def construir_series_mensuales(
    datos: pd.DataFrame,
    mapeo: Mapping[str, str | None],
    historico_unidades: Sequence[str | None] | Mapping[str, str | None] | None = None,
    historico_ventas_netas: Sequence[str | None] | Mapping[str, str | None] | None = None,
) -> pd.DataFrame:
    """Construye M.12–M.1 desde columnas históricas o transacciones fechadas.

    En datos transaccionales, los meses anteriores al inicio real de la fuente quedan
    vacíos; solo los meses sin movimientos dentro de ese intervalo se consideran cero.
    """
    meses = list(MESES_HISTORICOS)
    vacio = pd.DataFrame({"Mes": meses, "Unidades": [float("nan")] * 12,
                          "Ventas netas": [float("nan")] * 12})
    if datos is None or datos.empty:
        return vacio

    unidades = _serie_historial(datos, historico_unidades)
    ventas = _serie_historial(datos, historico_ventas_netas)
    fecha_col = mapeo.get("fecha_venta")
    if not fecha_col or fecha_col not in datos.columns:
        if unidades is not None:
            vacio["Unidades"] = unidades
        if ventas is not None:
            vacio["Ventas netas"] = ventas
        return vacio
    fechas = pd.to_datetime(datos[fecha_col], errors="coerce")
    validas = fechas.notna()
    if not validas.any():
        if unidades is not None:
            vacio["Unidades"] = unidades
        if ventas is not None:
            vacio["Ventas netas"] = ventas
        return vacio

    cantidades, importes = _medidas_transaccionales(datos, mapeo, "comercial")
    base = pd.DataFrame({
        "periodo": fechas[validas].dt.to_period("M"),
        "unidades": cantidades.loc[validas],
        "ventas": importes.loc[validas],
    })
    agrupado = base.groupby("periodo", sort=True).agg(
        Unidades=("unidades", lambda valores: valores.sum(min_count=1)),
        Ventas=("ventas", lambda valores: valores.sum(min_count=1)),
    )
    ultimo = fechas[validas].dt.to_period("M").max()
    primero = fechas[validas].dt.to_period("M").min()
    periodos = pd.period_range(ultimo - 11, ultimo, freq="M")
    valores_unidades, valores_ventas = [], []
    for periodo in periodos:
        if periodo < primero:
            valores_unidades.append(float("nan"))
            valores_ventas.append(float("nan"))
        elif periodo in agrupado.index:
            valores_unidades.append(agrupado.at[periodo, "Unidades"])
            valores_ventas.append(agrupado.at[periodo, "Ventas"])
        else:
            valores_unidades.append(0.0)
            valores_ventas.append(0.0)
    if unidades is None:
        vacio["Unidades"] = valores_unidades
    else:
        vacio["Unidades"] = unidades
    if ventas is None:
        vacio["Ventas netas"] = valores_ventas
    else:
        vacio["Ventas netas"] = ventas
    return vacio


def resumir_por_entidad(
    datos: pd.DataFrame,
    mapeo: Mapping[str, str | None],
    entidad: str,
    bloque: str,
) -> pd.DataFrame:
    """Resume importe y unidades por vendedor o proveedor, si están mapeados."""
    entidad_col = mapeo.get(entidad)
    if datos is None or datos.empty or not entidad_col or entidad_col not in datos.columns:
        return pd.DataFrame(columns=[entidad.title(), "Ventas netas", "Unidades"])
    cantidades, importes = _medidas_transaccionales(datos, mapeo, bloque)
    base = pd.DataFrame({
        "entidad": datos[entidad_col].astype("string").fillna("Sin asignar"),
        "importe": importes,
        "unidades": cantidades,
    })
    resumen = base.groupby("entidad", as_index=False, sort=False).agg(
        importe=("importe", lambda valores: valores.sum(min_count=1)),
        unidades=("unidades", lambda valores: valores.sum(min_count=1)),
    )
    return resumen.rename(columns={"entidad": entidad.title(), "importe": "Ventas netas",
                                   "unidades": "Unidades"}).sort_values(
        "Ventas netas", ascending=False, na_position="last", kind="stable",
    ).reset_index(drop=True)