"""Actualización periódica de fuentes obtenidas desde bases de datos SQL."""
from __future__ import annotations

import pandas as pd


def fuente_tabla_sql(motor: str, tabla: str, esquema: str | None = None, **opciones) -> dict:
    """Describe una lectura repetible de una tabla o vista SQL."""
    return {
        "tipo": "tabla",
        "motor": motor,
        "tabla": tabla,
        "esquema": esquema,
        "pagina": int(opciones.get("pagina", 1)),
        "tamano": int(opciones.get("tamano", 250_000)),
        "buscar": opciones.get("buscar", ""),
        "ordenar": opciones.get("ordenar"),
        "descendente": bool(opciones.get("descendente", False)),
        "columnas": tuple(opciones["columnas"]) if opciones.get("columnas") else None,
        "filtro_columna": opciones.get("filtro_columna"),
        "filtro_valor": opciones.get("filtro_valor", ""),
    }


def fuente_consulta_sql(motor: str, sql: str, max_filas: int = 5_000) -> dict:
    """Describe una consulta SELECT de solo lectura para volver a ejecutarla."""
    return {"tipo": "consulta", "motor": motor, "sql": sql, "max_filas": int(max_filas)}


def leer_fuente_sql(engine, fuente: dict) -> pd.DataFrame:
    if fuente.get("tipo") == "tabla":
        from database.consultas import consultar_pagina

        df = consultar_pagina(
            engine,
            fuente["tabla"],
            esquema=fuente.get("esquema"),
            pagina=fuente.get("pagina", 1),
            tamano=fuente.get("tamano", 250_000),
            buscar=fuente.get("buscar", ""),
            ordenar=fuente.get("ordenar"),
            descendente=fuente.get("descendente", False),
            columnas=fuente.get("columnas"),
            filtro_columna=fuente.get("filtro_columna"),
            filtro_valor=fuente.get("filtro_valor", ""),
        )
    elif fuente.get("tipo") == "consulta":
        from database.consultas import ejecutar_select

        df, _ = ejecutar_select(engine, fuente["sql"], fuente.get("max_filas", 5_000))
    else:
        raise ValueError("El origen SQL no contiene una configuración de actualización compatible.")

    from core.carga import limpiar

    return limpiar(df)


def _preservar_orden_columnas(nuevo: pd.DataFrame, anterior) -> pd.DataFrame:
    """Mantiene el orden conocido y agrega al final las columnas nuevas del origen."""
    if not isinstance(anterior, pd.DataFrame):
        return nuevo
    columnas_anteriores = [columna for columna in anterior.columns if columna in nuevo.columns]
    columnas_nuevas = [columna for columna in nuevo.columns if columna not in anterior.columns]
    return nuevo.reindex(columns=columnas_anteriores + columnas_nuevas)


def actualizar_fuentes_sql(estado, engines: dict, lector=None) -> bool:
    """Refresca snapshots SQL y devuelve True solo si cambió algún dato."""
    fuentes = estado.get("df_fuentes")
    if not isinstance(fuentes, dict):
        fuentes = {}

    cache_lecturas = {}
    cambio = False

    def leer(fuente: dict):
        motor = fuente.get("motor")
        engine = engines.get(motor)
        if engine is None:
            return None
        firma = repr(sorted(fuente.items(), key=lambda item: item[0]))
        if firma not in cache_lecturas:
            cache_lecturas[firma] = (lector or leer_fuente_sql)(engine, fuente)
        return cache_lecturas[firma]

    for info in fuentes.values():
        if not isinstance(info, dict):
            continue
        fuente = info.get("sql_refresh")
        if not isinstance(fuente, dict):
            continue
        try:
            nuevo = leer(fuente)
        except Exception as exc:
            info["sql_refresh_error"] = str(exc)[:400]
            continue
        if nuevo is None:
            continue
        anterior = info.get("df")
        nuevo = _preservar_orden_columnas(nuevo, anterior)
        if isinstance(anterior, pd.DataFrame) and anterior.equals(nuevo):
            info.pop("sql_refresh_error", None)
            continue
        info["df"] = nuevo.copy()
        info.pop("sql_refresh_error", None)
        cambio = True

        motor = fuente.get("motor")
        if (estado.get("origen") == f"sql:{motor}"
                and estado.get("archivo_nombre") == info.get("nombre")):
            estado["df"] = nuevo.copy()

    fuente_proyectado = estado.get("proy_sql_refresh")
    if isinstance(fuente_proyectado, dict):
        try:
            nuevo = leer(fuente_proyectado)
        except Exception as exc:
            estado["proy_sql_refresh_error"] = str(exc)[:400]
        else:
            estado.pop("proy_sql_refresh_error", None)
            anterior = estado.get("proy_datos_fuente")
            if nuevo is not None:
                nuevo = _preservar_orden_columnas(nuevo, anterior)
            if nuevo is not None and (not isinstance(anterior, pd.DataFrame) or not anterior.equals(nuevo)):
                estado["proy_datos_fuente"] = nuevo.copy()
                cambio = True

    return cambio