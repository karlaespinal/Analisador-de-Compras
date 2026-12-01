"""Exploración de metadatos y consultas de solo lectura."""
from __future__ import annotations

from threading import RLock
from time import monotonic
from weakref import WeakKeyDictionary

import pandas as pd
from sqlalchemy import MetaData, Table, cast, func, inspect, select, String, text, or_
from sqlalchemy.engine import Engine

MAX_FILAS_SQL = 5000
MAX_FILAS_ANALISIS = 250_000
TTL_REFLEXION_SEGUNDOS = 30

_TABLAS_REFLEJADAS: WeakKeyDictionary = WeakKeyDictionary()
_BLOQUEO_REFLEXION = RLock()



def listar_bases_disponibles(engine: Engine) -> list[str]:
    """Lista bases visibles en el servidor cuando el motor lo permite."""
    motor = engine.dialect.name
    consultas = {
        "postgresql": "SELECT datname FROM pg_database WHERE datistemplate = false ORDER BY datname",
        "mysql": "SHOW DATABASES",
        "mssql": "SELECT name FROM sys.databases ORDER BY name",
        "oracle": "SELECT SYS_CONTEXT('USERENV', 'SERVICE_NAME') AS name FROM dual",
    }
    sql = consultas.get(motor)
    if not sql:
        return []
    try:
        with engine.connect() as conn:
            return [str(row[0]) for row in conn.execute(text(sql)).fetchall()]
    except Exception:
        # La cuenta puede no tener permiso para enumerar todas las bases.
        return []

def listar_esquemas(engine: Engine) -> list[str]:
    inspector = inspect(engine)
    try:
        esquemas = inspector.get_schema_names()
    except Exception:
        esquemas = []
    return [s for s in esquemas if s not in ("information_schema", "pg_catalog", "sys")]


def listar_tablas(engine: Engine, esquema: str | None = None) -> list[str]:
    inspector = inspect(engine)
    tablas = inspector.get_table_names(schema=esquema)
    vistas = inspector.get_view_names(schema=esquema)
    return sorted(set(tablas + vistas), key=str.casefold)


def obtener_columnas(engine: Engine, tabla: str, esquema: str | None = None) -> pd.DataFrame:
    columnas = inspect(engine).get_columns(tabla, schema=esquema)
    return pd.DataFrame([{
        "Columna": c.get("name"),
        "Tipo de dato": str(c.get("type")),
        "Acepta nulos": c.get("nullable"),
        "Clave primaria": bool(c.get("primary_key", False)),
    } for c in columnas])


def _tabla_reflejada(engine: Engine, tabla: str, esquema: str | None):
    clave = (esquema, tabla)
    ahora = monotonic()
    with _BLOQUEO_REFLEXION:
        entradas = _TABLAS_REFLEJADAS.get(engine, {})
        entrada = entradas.get(clave)
        if entrada and ahora - entrada[0] < TTL_REFLEXION_SEGUNDOS:
            return entrada[1]

    metadata = MetaData()
    reflejada = Table(tabla, metadata, schema=esquema, autoload_with=engine)
    with _BLOQUEO_REFLEXION:
        entradas = _TABLAS_REFLEJADAS.setdefault(engine, {})
        vigente = entradas.get(clave)
        if vigente and monotonic() - vigente[0] < TTL_REFLEXION_SEGUNDOS:
            return vigente[1]
        entradas[clave] = (monotonic(), reflejada)
    return reflejada


def limpiar_cache_reflexion(engine: Engine | None = None) -> None:
    """Invalida la caché local de metadatos reflejados, no modifica el esquema SQL."""
    with _BLOQUEO_REFLEXION:
        if engine is None:
            _TABLAS_REFLEJADAS.clear()
        else:
            _TABLAS_REFLEJADAS.pop(engine, None)


def contar_registros(engine: Engine, tabla: str, esquema: str | None = None,
                     buscar: str = "", filtro_columna: str | None = None,
                     filtro_valor: str = "") -> int:
    t = _tabla_reflejada(engine, tabla, esquema)
    stmt = select(func.count()).select_from(t)
    if buscar.strip():
        stmt = stmt.where(or_(*[cast(c, String).ilike(f"%{buscar.strip()}%") for c in t.columns]))
    if filtro_columna and filtro_columna in t.c and filtro_valor.strip():
        stmt = stmt.where(cast(t.c[filtro_columna], String).ilike(f"%{filtro_valor.strip()}%"))
    with engine.connect() as conn:
        return int(conn.execute(stmt).scalar_one())


def consultar_pagina(engine: Engine, tabla: str, esquema: str | None = None,
                     pagina: int = 1, tamano: int = 500, buscar: str = "",
                     ordenar: str | None = None, descendente: bool = False,
                     columnas: list[str] | None = None, filtro_columna: str | None = None,
                     filtro_valor: str = "") -> pd.DataFrame:
    t = _tabla_reflejada(engine, tabla, esquema)
    disponibles = {c.name: c for c in t.columns}
    seleccion = [disponibles[c] for c in columnas if c in disponibles] if columnas else list(t.columns)
    stmt = select(*seleccion).select_from(t)
    if buscar.strip():
        termino = f"%{buscar.strip()}%"
        condiciones = [cast(c, String).ilike(termino) for c in t.columns]
        if condiciones:
            stmt = stmt.where(or_(*condiciones))
    if filtro_columna in disponibles and filtro_valor.strip():
        stmt = stmt.where(cast(disponibles[filtro_columna], String).ilike(f"%{filtro_valor.strip()}%"))
    if ordenar and ordenar in disponibles:
        columna = disponibles[ordenar]
        stmt = stmt.order_by(columna.desc() if descendente else columna.asc())
    stmt = stmt.offset(max(pagina - 1, 0) * tamano).limit(tamano)
    opciones = {"stream_results": True} if tamano > 50_000 else {}
    with engine.connect().execution_options(**opciones) as conn:
        return pd.read_sql(stmt, conn)


def ejecutar_select(engine: Engine, sql: str, max_filas: int = MAX_FILAS_SQL) -> tuple[pd.DataFrame, float]:
    """Solo permite una consulta SELECT/WITH y aplica el límite también en el servidor."""
    import time
    try:
        import sqlglot
        from sqlglot import exp
    except ImportError as exc:
        raise RuntimeError("Falta SQLGlot. Instala las dependencias del proyecto.") from exc

    sentencias = sqlglot.parse(sql, read=engine.dialect.name)
    if len(sentencias) != 1 or sentencias[0] is None:
        raise ValueError("Escribe una sola consulta SQL.")
    arbol = sentencias[0]
    if not isinstance(arbol, (exp.Select, exp.Union)):
        raise ValueError("Por seguridad, Arex solo permite consultas SELECT o WITH ... SELECT.")
    nombres_prohibidos = ("Insert", "Update", "Delete", "Create", "Drop", "Alter",
                          "Merge", "Command", "Transaction", "Grant", "Revoke",
                          "Into", "Lock")
    prohibidas = tuple(getattr(exp, nombre) for nombre in nombres_prohibidos
                       if getattr(exp, nombre, None) is not None)
    if any(arbol.find(tipo) is not None for tipo in prohibidas):
        raise ValueError("La consulta contiene una operación no permitida.")
    max_filas = int(max_filas)
    if max_filas < 1:
        raise ValueError("El límite de filas debe ser mayor que cero.")

    sql_ejecutable = sql
    limite = arbol.args.get("limit")
    limitar_servidor = limite is None
    if limite is not None:
        expresion_limite = limite.expression
        try:
            limitar_servidor = int(expresion_limite.this) > max_filas
        except (AttributeError, TypeError, ValueError):
            limitar_servidor = True
    if limitar_servidor:
        sql_ejecutable = arbol.limit(max_filas).sql(dialect=engine.dialect.name)

    inicio = time.perf_counter()
    with engine.connect().execution_options(stream_results=True) as conn:
        resultado = conn.execute(text(sql_ejecutable))
        filas = resultado.fetchmany(max_filas)
        df = pd.DataFrame(filas, columns=list(resultado.keys()))
    return df, time.perf_counter() - inicio
