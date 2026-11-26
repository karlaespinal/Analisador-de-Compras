"""Catálogo de relaciones por conexión y relaciones manuales (persistentes).

* El catálogo (esquemas, tablas, columnas, relaciones declaradas) se consulta una vez por conexión y se guarda en
  la sesión; el botón «Actualizar catálogo» lo vuelve a leer. Si la conexión se reemplaza, se descarta solo.
* Las relaciones manuales se guardan en ``data/relaciones_manuales.json`` (junto a la persistencia de la app), así
  no hay que reescribir los DataFrames cada vez que se crea o elimina una relación.
"""
from __future__ import annotations

import json
from pathlib import Path

import pandas as pd
import streamlit as st

from database import relaciones as R
from database.consultas import listar_esquemas, listar_tablas, obtener_columnas

MOTORES = ["PostgreSQL", "SQL Server", "MySQL", "Oracle"]
_RUTA = Path(__file__).resolve().parents[1] / "data" / "relaciones_manuales.json"


def conectadas() -> list[str]:
    engines = st.session_state.get("bd_engines", {})
    return [m for m in MOTORES if engines.get(m) is not None]


# ----------------------------------------------------------------------------- catálogo en sesión
def _catalogo(engine, motor: str) -> dict:
    todos = st.session_state.setdefault("_rel_catalogo", {})
    c = todos.get(motor)
    if c is None or c["engine"] is not engine:  # conexión nueva: se descarta lo anterior
        c = {"engine": engine, "defecto": R.esquema_defecto(engine), "esquemas": None,
             "tablas": {}, "cols": {}, "decl": {}, "sug": {}, "memoria": {}, "errores": {}}
        todos[motor] = c
    return c


def refrescar(motor: str) -> None:
    """Callback: fuerza a volver a leer el catálogo de esta conexión."""
    st.session_state.get("_rel_catalogo", {}).pop(motor, None)


def normalizar(engine, motor: str, esquema: str | None) -> str | None:
    """None para el esquema predeterminado (así se guardan y comparan las relaciones)."""
    defecto = _catalogo(engine, motor)["defecto"]
    return None if esquema in (None, "", "(predeterminado)", defecto) else esquema


def esquemas(engine, motor: str) -> list[str]:
    c = _catalogo(engine, motor)
    if c["esquemas"] is None:
        c["esquemas"] = listar_esquemas(engine)
    return c["esquemas"]


def tablas(engine, motor: str, esquema: str | None) -> list[str]:
    c = _catalogo(engine, motor)
    if esquema not in c["tablas"]:
        c["tablas"][esquema] = listar_tablas(engine, esquema)
    return c["tablas"][esquema]


def columnas(engine, motor: str, tabla: str, esquema: str | None) -> pd.DataFrame:
    c = _catalogo(engine, motor)
    if (esquema, tabla) not in c["cols"]:
        c["cols"][(esquema, tabla)] = obtener_columnas(engine, tabla, esquema)
    return c["cols"][(esquema, tabla)]


def memoria(engine, motor: str) -> dict:
    """Tablas ya reflejadas por SQLAlchemy (evita volver a leer el catálogo en cada consulta)."""
    return _catalogo(engine, motor)["memoria"]


def declaradas(engine, motor: str, esquema: str | None) -> list[dict]:
    c = _catalogo(engine, motor)
    if esquema not in c["decl"]:
        try:
            c["decl"][esquema] = R.detectar_relaciones(engine, esquema)
            c["errores"].pop(esquema, None)
        except Exception as exc:  # permisos del catálogo, motor sin soporte…
            c["decl"][esquema] = []
            c["errores"][esquema] = str(exc)[:300]
    return c["decl"][esquema]


def error_deteccion(engine, motor: str, esquema: str | None) -> str:
    return _catalogo(engine, motor)["errores"].get(esquema, "")


def sugeridas(engine, motor: str, esquema: str | None, forzar: bool = False) -> list[dict] | None:
    """Relaciones propuestas por nombre de columna. None si aún no se han buscado."""
    c = _catalogo(engine, motor)
    if forzar:
        c["sug"][esquema] = R.sugerir_relaciones(engine, esquema, relaciones(engine, motor, esquema))
    return c["sug"].get(esquema)


# ----------------------------------------------------------------------------- relaciones manuales
def _todas_manuales() -> dict:
    todas = st.session_state.get("relaciones_manuales")
    if todas is None:
        try:
            todas = json.loads(_RUTA.read_text(encoding="utf-8"))
        except Exception:
            todas = {}
        st.session_state["relaciones_manuales"] = todas
    return todas


def _guardar() -> None:
    try:
        _RUTA.parent.mkdir(parents=True, exist_ok=True)
        tmp = _RUTA.with_suffix(".tmp")
        tmp.write_text(json.dumps(_todas_manuales(), ensure_ascii=False, indent=2), encoding="utf-8")
        tmp.replace(_RUTA)
    except OSError as exc:
        st.session_state["error_persistencia"] = str(exc)


def manuales(motor: str) -> list[dict]:
    return _todas_manuales().setdefault(motor, [])


def agregar_manual(motor: str, rel: dict) -> bool:
    """Guarda una relación manual. False si ya existía (declarada o manual)."""
    existentes = {R.firma(r) for r in manuales(motor)}
    engine = st.session_state.get("bd_engines", {}).get(motor)
    if engine is not None:
        existentes |= {R.firma(r) for lista in _catalogo(engine, motor)["decl"].values() for r in lista}
    if R.firma(rel) in existentes:
        return False
    manuales(motor).append({**rel, "origen": "manual"})
    _guardar()
    return True


def quitar_manual(motor: str, rel: dict) -> None:
    """Callback: elimina una relación manual."""
    clave = R.firma(rel)
    _todas_manuales()[motor] = [r for r in manuales(motor) if R.firma(r) != clave]
    _guardar()


def relaciones(engine, motor: str, esquema: str | None) -> list[dict]:
    """Relaciones declaradas en el esquema + todas las manuales de la conexión."""
    decl = declaradas(engine, motor, esquema)
    conocidas = {R.firma(r) for r in decl}
    return decl + [r for r in manuales(motor) if R.firma(r) not in conocidas]
