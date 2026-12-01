"""Catálogo de los gráficos del Dashboard.

Un único lugar donde se define cómo se construye cada gráfico (datos + Altair), para que el Dashboard
y la vista ampliada que abre Arex dibujen exactamente lo mismo, solo con distinto tamaño.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import pandas as pd
import streamlit as st

from core import metricas as mt
from core.carga import resolver_columnas_venta, normalizar
from ui import graficos as gf

# id -> (título, subtítulo, palabras clave con las que alguien suele pedirlo)
INFO: dict[str, tuple[str, str, tuple[str, ...]]] = {
    "estado": ("Estado del stock", "SKUs por nivel de inventario",
               ("estado", "estado del stock", "dona de estado", "rotura", "optimo", "sobrestock")),
    "procedencia": ("Procedencia", "SKUs locales vs internacionales",
                    ("procedencia", "local", "internacional", "origen")),
    "ventas": ("Ventas mensuales", "Unidades por mes del histórico",
               ("ventas", "ventas mensuales", "historico", "area", "mensual")),
    "grupos": ("Valor de inventario por grupo", "Top 8 grupos",
               ("grupos", "grupo", "valor de inventario", "valor inventario", "familia")),
    "tendencia": ("Tendencia por artículo", "A Alza, Moderada o Ventas Bajas", ("tendencia", "alza", "baja")),
    "lead": ("Lead time por proveedor", "Días promedio · top 8",
             ("lead", "lead time", "proveedor", "proveedores", "entrega")),
    "rotacion": ("Artículos de baja rotación", "Menor venta acumulada en el histórico disponible",
                 ("rotacion", "baja rotacion", "sin movimiento", "articulos lentos")),
}

ALTO_AMPLIADO = 480
MAX_CACHE_VENTAS = 1


def _resumen_ventas_cacheado(df: pd.DataFrame, columnas: list[str]) -> tuple[pd.Series, list[float]]:
    """Convierte ventas una sola vez por fuente estable y reutiliza sus agregados."""
    cache = st.session_state.get("_catalogo_ventas_cache")
    if not isinstance(cache, dict):
        cache = {}
        st.session_state["_catalogo_ventas_cache"] = cache
    clave = (id(df), tuple(columnas))
    entrada = cache.get(clave)
    if isinstance(entrada, tuple) and len(entrada) == 3 and entrada[0] is df:
        return entrada[1], entrada[2]

    matriz = df[columnas].apply(pd.to_numeric, errors="coerce").fillna(0)
    ventas_fila = matriz.clip(lower=0).sum(axis=1)
    totales = [float(matriz[columna].sum()) for columna in columnas]
    cache[clave] = (df, ventas_fila, totales)
    while len(cache) > MAX_CACHE_VENTAS:
        cache.pop(next(iter(cache)))
    return ventas_fila, totales


@dataclass
class Grafico:
    id: str
    titulo: str
    subtitulo: str
    chart: object | None = None
    datos: pd.DataFrame | None = None
    aviso: str | None = None
    extra: dict = field(default_factory=dict)


def ids() -> list[str]:
    return list(INFO)


def resolver_id(texto: str) -> str | None:
    """Convierte lo que dijo el usuario/modelo («ventas mensuales», «Lead time»…) en el id del gráfico."""
    t = normalizar(texto or "")
    if not t:
        return None
    for gid, (titulo, _, claves) in INFO.items():
        if t == gid or t == normalizar(titulo):
            return gid
    for gid, (titulo, _, claves) in INFO.items():  # coincidencia parcial
        if any(normalizar(c) == t for c in claves) or normalizar(titulo) in t or t in normalizar(titulo):
            return gid
    for gid, (_, _, claves) in INFO.items():
        if any(normalizar(c) in t.split("_") or normalizar(c) in t for c in claves if len(c) > 3):
            return gid
    return None


def construir(gid: str, df: pd.DataFrame, m: dict, estado: pd.Series | None, alto: int | None = None,
              granularidad: str | None = None, preferir_fecha: bool = False) -> Grafico:
    """Construye el gráfico ``gid``; si faltan columnas asignadas devuelve ``aviso`` en vez de fallar."""
    titulo, subtitulo, _ = INFO[gid]
    g = Grafico(gid, titulo, subtitulo)
    kw = {"alto": alto} if alto else {}

    if gid == "estado":
        if estado is None:
            g.aviso = "Asigna la columna de stock en Configuraciones"
        else:
            g.datos = mt.conteo(estado, "Estado")
            g.chart = gf.donut(g.datos, "Estado", "SKUs", gf.COLOR_ESTADO, **kw)
    elif gid == "procedencia":
        col = m.get("procedencia")
        if col and col in df.columns:
            g.datos = mt.conteo(df[col], "Procedencia")
            g.chart = gf.donut(g.datos, "Procedencia", "SKUs", gf.asignar_colores(g.datos["Procedencia"]), **kw)
        else:
            g.aviso = "Asigna la columna de procedencia en Configuraciones"
    elif gid == "ventas":
        ultimo = m.get("_ventas_ultimo", st.session_state.get("map_ventas_ultimo"))
        actual = m.get("_ventas_actual", st.session_state.get("map_ventas_actual"))
        cols = resolver_columnas_venta(list(df.columns), ultimo, actual)
        ventas_fecha = mt.ventas_por_fecha(
            df, m.get("fecha_venta"), m.get("unidades_venta"),
            granularidad or st.session_state.get("dash_periodo_ventas", "Mensual"),
        ) if preferir_fecha else None
        if ventas_fecha is not None and not ventas_fecha.empty:
            g.datos = ventas_fecha
            g.chart = gf.area(g.datos, "Fecha", "Unidades", temporal=True, **kw)
        elif cols:
            _, totales = _resumen_ventas_cacheado(df, cols)
            g.datos = pd.DataFrame({"Mes": cols, "Unidades": totales})
            g.chart = gf.area(g.datos, "Mes", "Unidades", **kw)
        else:
            g.datos = ventas_fecha if ventas_fecha is not None else mt.ventas_por_fecha(
                df, m.get("fecha_venta"), m.get("unidades_venta"),
                granularidad or st.session_state.get("dash_periodo_ventas", "Mensual"),
            )
            if g.datos is not None and not g.datos.empty:
                g.chart = gf.area(g.datos, "Fecha", "Unidades", temporal=True, **kw)
            elif g.datos is not None:
                g.aviso = "No hay fechas o cantidades de venta válidas para el período seleccionado"
            else:
                g.aviso = "Mapea «Fecha de venta» y «Unidades vendidas», o usa columnas M.12 … M.1"
    elif gid == "grupos":
        g.datos = mt.valor_por_grupo(df, m)
        if g.datos is None:
            g.aviso = "Asigna grupo, stock y costo en Configuraciones"
        else:
            g.chart = gf.barras_h(g.datos, "Grupo", "Valor", **kw)
    elif gid == "tendencia":
        col = m.get("tendencia")
        if col and col in df.columns:
            g.datos = mt.conteo(df[col], "Tendencia")
            g.chart = gf.barras_v(g.datos, "Tendencia", "SKUs",
                                  gf.asignar_colores(g.datos["Tendencia"], gf.COLOR_TENDENCIA), **kw)
        else:
            g.aviso = "Asigna la columna de tendencia en Configuraciones"
    elif gid == "lead":
        g.datos = mt.lead_por_proveedor(df, m)
        if g.datos is None:
            g.aviso = "Asigna proveedor y lead time en Configuraciones"
        else:
            g.chart = gf.barras_h(g.datos, "Proveedor", "Días", color=gf.CIELO, formato=",.0f", **kw)
    elif gid == "rotacion":
        ultimo = m.get("_ventas_ultimo", st.session_state.get("map_ventas_ultimo"))
        actual = m.get("_ventas_actual", st.session_state.get("map_ventas_actual"))
        columnas = resolver_columnas_venta(list(df.columns), ultimo, actual)
        if not columnas:
            g.aviso = "No se encontraron columnas de ventas históricas para estimar la rotación"
        else:
            ventas, _ = _resumen_ventas_cacheado(df, columnas)
            posiciones = ventas.reset_index(drop=True).sort_values(
                ascending=True, kind="stable",
            ).head(12).index
            seleccion = df.iloc[posiciones]
            codigo = m.get("codigo")
            descripcion = m.get("descripcion")
            indices = pd.Series(seleccion.index.map(str), dtype="string")
            if codigo in seleccion.columns:
                codigos = seleccion[codigo].reset_index(drop=True).astype("string").fillna(indices)
            else:
                codigos = indices
            if descripcion in seleccion.columns:
                descripciones = seleccion[descripcion].reset_index(drop=True).astype("string").fillna("")
            else:
                descripciones = pd.Series([""] * len(seleccion), dtype="string")
            etiquetas = (codigos + " · " + descripciones).str.strip(" ·").str.slice(0, 65)
            g.datos = pd.DataFrame({
                "Artículo": etiquetas.to_numpy(),
                "Unidades vendidas": ventas.iloc[posiciones].to_numpy(),
            })
            g.chart = gf.barras_h(g.datos, "Artículo", "Unidades vendidas", color="#F59E0B", formato=",.0f", **kw)
    else:
        raise KeyError(gid)
    return g


def filtrar_por_sesion(df: pd.DataFrame, m: dict) -> pd.DataFrame:
    """Aplica los filtros que el usuario dejó elegidos en el Dashboard (procedencia, grupo, proveedor)."""
    out = df
    for rol, clave in (("procedencia", "f_proc"), ("grupo", "f_grupo"), ("proveedor", "f_prov")):
        col, sel = m.get(rol), st.session_state.get(clave) or []
        if col and col in out.columns and sel:
            out = out[out[col].astype(str).isin(sel)]
    return out


def datos_actuales() -> tuple[pd.DataFrame | None, dict, pd.Series | None]:
    """(df filtrado como en el Dashboard, mapeo, estado de stock) con el estado actual de la sesión."""
    from core.estado import obtener_mapeo
    df = st.session_state.get("df")
    if df is None:
        return None, {}, None
    m = obtener_mapeo()
    filtrado = filtrar_por_sesion(df, m)
    if filtrado.empty:
        filtrado = df  # filtros sin resultados: se muestra todo en lugar de un gráfico vacío
    return filtrado, m, mt.estado_stock(filtrado, m)


def resumen_texto(g: Grafico, max_filas: int = 20) -> str:
    """Datos del gráfico en texto, para que Arex pueda comentarlo con cifras reales."""
    if g.datos is None:
        return g.aviso or "sin datos"
    return g.datos.head(max_filas).to_csv(index=False)
