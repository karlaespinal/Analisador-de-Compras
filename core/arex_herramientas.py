"""Herramientas (function calling) que Arex puede usar con Gemini.

* ``resaltar_grafico``   -> abre una vista ampliada de un gráfico del Dashboard.
* ``analizar_datos``     -> cálculos de solo lectura sobre TODOS los datos (estadística, proyecciones, rankings…).
* ``modificar_datos``    -> cambios sobre los datos (p. ej. columnas de proyección), con respaldo y «Deshacer».
* ``cambiar_parametro``  -> parámetros de Proyectado (lead time, factor de seguridad, nivel de servicio…).
* ``asignar_columna``    -> mapeo de columnas (qué columna cumple cada función en el análisis).

El código que escribe el modelo se ejecuta en un entorno restringido (sin imports, sin acceso a archivos,
red ni atributos privados). Es una protección razonable para una app local, no un aislamiento de seguridad
total: por eso ``modificar_datos`` solo se usa cuando el usuario lo pide y siempre deja un respaldo.
"""
import ast
import builtins
import io
from typing import Optional

import numpy as np
import pandas as pd
import streamlit as st

from core.carga import ROLES, normalizar
from core.estado import SIN_ASIGNAR, guardar_estado_persistente, obtener_mapeo

MAX_RESPALDOS = 5
MAX_SALIDA = 6000          # caracteres devueltos al modelo por cada herramienta
MAX_RANGO = 200_000        # tamaño máximo permitido a range()
MAX_CODIGO = 6000          # caracteres máximos de código por llamada

# ----------------------------------------------------------------------------- entorno restringido
_BUILTINS_SEGUROS = {
    n: getattr(builtins, n)
    for n in ("len", "min", "max", "sum", "abs", "round", "sorted", "enumerate", "zip", "list", "dict", "set",
              "tuple", "str", "int", "float", "bool", "any", "all", "map", "filter", "reversed", "isinstance",
              "divmod", "pow", "slice")
}

_ATRIBUTOS_BLOQUEADOS = {
    "eval", "query", "pipe", "format", "format_map", "load", "loads", "save", "savez", "savez_compressed",
    "savetxt", "loadtxt", "genfromtxt", "fromfile", "tofile", "memmap", "open", "lib", "ctypeslib", "testing",
    "io", "compat", "util", "os", "sys", "subprocess", "importlib", "system", "popen", "environ", "ndarray_from",
    "f2py", "distutils", "show", "plot", "style", "to_clipboard", "ExcelWriter", "ExcelFile", "HDFStore",
    "DataSource", "fromregex", "core", "api", "plotting", "tseries", "sql",
}
_TO_PERMITIDOS = {"to_numeric", "to_datetime", "to_timedelta", "to_frame", "to_dict", "to_list", "to_numpy",
                  "to_string", "to_period", "to_timestamp", "to_series", "tolist"}
_NOMBRES_BLOQUEADOS = {"open", "exec", "eval", "compile", "input", "getattr", "setattr", "delattr", "globals",
                       "locals", "vars", "breakpoint", "__import__", "memoryview", "help", "dir", "type", "object"}


class CodigoNoPermitido(ValueError):
    pass


def validar_codigo(codigo: str) -> ast.Module:
    """Rechaza imports, bucles ``while``, atributos privados y llamadas de E/S antes de ejecutar nada."""
    if len(codigo) > MAX_CODIGO:
        raise CodigoNoPermitido(f"El código es demasiado largo (máximo {MAX_CODIGO} caracteres).")
    try:
        arbol = ast.parse(codigo)
    except SyntaxError as exc:
        raise CodigoNoPermitido(f"Error de sintaxis en la línea {exc.lineno}: {exc.msg}") from exc
    for nodo in ast.walk(arbol):
        if isinstance(nodo, (ast.Import, ast.ImportFrom)):
            raise CodigoNoPermitido("No se permiten imports; ya están disponibles pd (pandas) y np (numpy).")
        if isinstance(nodo, (ast.While, ast.AsyncFor, ast.AsyncFunctionDef, ast.Await, ast.ClassDef,
                             ast.Global, ast.Nonlocal, ast.Try)):
            raise CodigoNoPermitido("No se permiten while, try, class, global ni async; usa operaciones vectorizadas.")
        if isinstance(nodo, ast.Name) and (nodo.id.startswith("__") or nodo.id in _NOMBRES_BLOQUEADOS):
            raise CodigoNoPermitido(f"No se permite usar «{nodo.id}».")
        if isinstance(nodo, ast.Attribute):
            a = nodo.attr
            if (a.startswith("_") or a in _ATRIBUTOS_BLOQUEADOS or a.startswith("read_")
                    or (a.startswith("to_") and a not in _TO_PERMITIDOS)):
                raise CodigoNoPermitido(f"No se permite usar el atributo «{a}».")
    return arbol


def _rango_seguro(*args):
    r = range(*args)
    if len(r) > MAX_RANGO:
        raise ValueError(f"range() demasiado grande (máximo {MAX_RANGO}).")
    return r


def _fuentes() -> dict[str, pd.DataFrame]:
    """Todas las tablas cargadas (Excel/CSV y bases de datos) por nombre de fuente."""
    out = {}
    for nombre, info in (st.session_state.get("df_fuentes") or {}).items():
        if isinstance(info, dict) and isinstance(info.get("df"), pd.DataFrame):
            out[nombre] = info["df"].copy()
    return out


def _ejecutar(codigo: str, df: pd.DataFrame) -> tuple[dict, str]:
    """Ejecuta el código validado; devuelve (espacio de nombres, texto impreso)."""
    arbol = validar_codigo(codigo)
    salida = io.StringIO()
    planificacion = st.session_state.get("proy_resultado")
    if isinstance(planificacion, pd.DataFrame):
        planificacion = planificacion.copy()

    def _print(*args, **kw):
        kw.pop("file", None)
        print(*args, file=salida, **kw)

    builtins = dict(_BUILTINS_SEGUROS, print=_print, range=_rango_seguro)
    espacio = {"__builtins__": builtins, "pd": pd, "np": np, "df": df, "fuentes": _fuentes(),
               "mapeo": dict(obtener_mapeo()), "planificacion": planificacion, "resultado": None}
    exec(compile(arbol, "<arex>", "exec"), espacio)  # noqa: S102  (entorno restringido, ver cabecera)
    return espacio, salida.getvalue()


def _texto(obj, limite: int = MAX_SALIDA) -> str:
    if obj is None:
        return ""
    if isinstance(obj, (pd.DataFrame, pd.Series)):
        if isinstance(obj, pd.DataFrame):
            txt = obj.to_string(max_rows=80, max_cols=30)
        else:
            txt = obj.to_string(max_rows=80)
    else:
        txt = str(obj)
    return txt if len(txt) <= limite else txt[:limite] + f"\n… (salida recortada a {limite} caracteres)"


# ----------------------------------------------------------------------------- respaldo / deshacer
def _clave_fuente_activa() -> str:
    origen = st.session_state.get("origen") or ""
    return origen.split(":", 1)[1] if origen.startswith("sql:") else "Excel / CSV"


def _publicar_df(nuevo: pd.DataFrame) -> None:
    """Deja ``nuevo`` como DataFrame activo y en la vista de su fuente (pestaña Datos lineal)."""
    st.session_state["df"] = nuevo
    fuentes = st.session_state.setdefault("df_fuentes", {})
    clave = _clave_fuente_activa()
    if clave in fuentes and isinstance(fuentes[clave], dict):
        fuentes[clave]["df"] = nuevo
    guardar_estado_persistente()


def hay_respaldos() -> bool:
    return bool(st.session_state.get("arex_respaldos") or st.session_state.get("arex_plan_respaldos"))


def deshacer_ultimo_cambio() -> str:
    """Restaura los datos previos al último cambio hecho por Arex."""
    orden = st.session_state.get("arex_orden_respaldos") or []
    tipo = orden.pop() if orden else None
    pila_plan = st.session_state.get("arex_plan_respaldos") or []
    pila_datos = st.session_state.get("arex_respaldos") or []
    if tipo == "planificacion" and pila_plan:
        respaldo = pila_plan.pop()
        st.session_state["proy_resultado"] = respaldo["resultado"].copy()
        for clave in (
            "proy_arex_resultado", "proy_arex_base_resultado", "proy_arex_fuente",
            "proy_arex_mapeo", "proy_arex_base_firma",
        ):
            if clave in respaldo:
                st.session_state[clave] = respaldo[clave]
            else:
                st.session_state.pop(clave, None)
        guardar_estado_persistente()
        return f"Deshice: {respaldo['descripcion']}"
    if not pila_datos:
        return "No hay cambios de Arex que deshacer."
    previo, descripcion, mapeo_previo = pila_datos.pop()
    _publicar_df(previo)
    for rol, col in mapeo_previo.items():
        _programar_widget(f"map_{rol}", col or SIN_ASIGNAR)
    return f"Deshice: {descripcion}"


def _registrar_orden_respaldo(tipo: str) -> None:
    orden = st.session_state.setdefault("arex_orden_respaldos", [])
    orden.append(tipo)
    del orden[:-MAX_RESPALDOS]


# ----------------------------------------------------------------------------- herramientas
def resaltar_grafico(grafico: str, motivo: str = "") -> str:
    """Resalta y AGRANDA un gráfico del Dashboard: abre una vista ampliada para el usuario.

    Úsala cuando el usuario pida resaltar, agrandar, ampliar, ver de cerca o mostrar un gráfico.
    Gráficos disponibles (usa el id): estado (Estado del stock), procedencia (Procedencia),
    ventas (Ventas mensuales), grupos (Valor de inventario por grupo), tendencia (Tendencia por SKU),
    lead (Lead time por proveedor).

    Args:
        grafico: id o nombre del gráfico, por ejemplo "ventas" o "Lead time por proveedor".
        motivo: una frase corta que se mostrará junto al gráfico ampliado (qué debe notar el usuario).

    Returns:
        Los datos del gráfico (para que los comentes) o el motivo por el que no se pudo mostrar.
    """
    try:
        from ui import catalogo_graficos as cg
        gid = cg.resolver_id(grafico)
        if gid is None:
            return ("No reconozco ese gráfico. Disponibles: "
                    + ", ".join(f"{i} ({cg.INFO[i][0]})" for i in cg.ids()))
        df, m, estado = cg.datos_actuales()
        if df is None:
            return "No hay datos cargados; no hay gráfico que mostrar."
        g = cg.construir(gid, df, m, estado)
        if g.chart is None:
            return f"No se puede mostrar «{g.titulo}»: {g.aviso}."
        st.session_state["arex_resaltar"] = {"id": gid, "nota": (motivo or "").strip()[:300]}
        st.session_state["arex_resaltado_card"] = gid
        _anotar_efecto()
        return (f"Se abrirá la vista ampliada de «{g.titulo}» para el usuario. Datos del gráfico (CSV):\n"
                + cg.resumen_texto(g))
    except Exception as exc:  # el modelo recibe el error y puede explicarlo
        return f"Error al resaltar el gráfico: {exc}"


def analizar_datos(codigo: str) -> str:
    """Analiza TODOS los datos cargados con pandas, SIN modificarlos (solo lectura).

    Úsala para estadística, rankings, filtros, correlaciones, proyecciones o escenarios cuando
    necesites cifras exactas de todo el conjunto (no solo de la muestra del contexto).

    En el código ya existen: df (DataFrame activo, copia), planificacion (resultado calculado de Proyectado o None),
    fuentes (dict nombre -> DataFrame de cada tabla cargada), mapeo, pd y np. No uses imports, while,
    ni atributos que empiecen por «_». Muestra resultados con print(...) o asignando la variable `resultado`.

    Args:
        codigo: código Python (pandas/numpy) a ejecutar.

    Returns:
        Lo impreso y/o `resultado`, o el mensaje de error para que corrijas el código.
    """
    try:
        espacio, impreso = _ejecutar(codigo, _df_activo().copy())
        partes = [impreso.strip(), _texto(espacio.get("resultado"))]
        salida = "\n".join(p for p in partes if p)
        return _texto(salida or "El código se ejecutó sin imprimir nada: usa print(...) o asigna `resultado`.")
    except Exception as exc:
        return f"Error: {type(exc).__name__}: {exc}"


def analizar_planificacion(codigo: str) -> str:
    """Analiza con pandas la tabla completa «Resultado de planificación» de Proyectado, sin modificarla.

    Usa esta herramienta cuando el usuario pida analizar, revisar, explicar o resumir el Resultado de planificación.
    En el código `df` y `planificacion` contienen una copia de ese resultado; también están disponibles `pd`, `np`,
    `mapeo`, `fuentes`, `print(...)` y la variable `resultado`. No uses imports ni while.

    Args:
        codigo: código Python de solo lectura para obtener cifras o segmentaciones de la planificación.

    Returns:
        Salida calculada sobre todas las filas del resultado, o el motivo por el que no fue posible analizarla.
    """
    try:
        actual = _df_proyectado()
        espacio, impreso = _ejecutar(codigo, actual.copy())
        partes = [impreso.strip(), _texto(espacio.get("resultado"))]
        salida = "\n".join(p for p in partes if p)
        return _texto(salida or "El análisis se ejecutó sin imprimir nada: usa print(...) o asigna `resultado`.")
    except Exception as exc:
        return f"Error: {type(exc).__name__}: {exc}"


def modificar_datos(codigo: str, descripcion: str) -> str:
    """MODIFICA los datos cargados (p. ej. añadir columnas de proyección o corregir valores).

    Úsala SOLO si el usuario lo pidió de forma explícita. Antes del cambio se guarda un respaldo y el usuario
    puede pulsar «Deshacer». Trabaja sobre la variable `df` (copia): deja en `df` el DataFrame final.
    Entorno igual que analizar_datos (df, fuentes, mapeo, pd, np; sin imports ni while). Prefiere AÑADIR columnas
    nuevas (por ejemplo «Proyección M+1») antes que sobrescribir las existentes. Si creas una columna que
    equivale a un rol (sugerido, predicción…), después usa asignar_columna para que el Dashboard la tome.

    Args:
        codigo: código Python que transforma `df`.
        descripcion: frase corta de lo que se hace, en español (se muestra al usuario y al deshacer).

    Returns:
        Resumen verificable del cambio (filas, columnas nuevas/eliminadas, celdas modificadas) o el error.
    """
    try:
        actual = _df_activo()
        espacio, impreso = _ejecutar(codigo, actual.copy())
        nuevo = espacio.get("df")
        if not isinstance(nuevo, pd.DataFrame):
            return "Error: `df` debe seguir siendo un DataFrame al terminar."
        if nuevo.empty or nuevo.shape[1] == 0:
            return "Error: el resultado quedó vacío; no se aplicó ningún cambio."
        nuevo = nuevo.reset_index(drop=True)
        nuevo.columns = [str(c) for c in nuevo.columns]
        if nuevo.columns.duplicated().any():
            return "Error: hay nombres de columna duplicados; no se aplicó ningún cambio."
        if len(nuevo) < 0.5 * len(actual):
            return (f"Error: el cambio elimina más de la mitad de las filas ({len(actual)} → {len(nuevo)}); "
                    "no se aplicó. Pide confirmación explícita al usuario.")

        nuevas = [c for c in nuevo.columns if c not in actual.columns]
        quitadas = [c for c in actual.columns if c not in nuevo.columns]
        comunes = [c for c in actual.columns if c in nuevo.columns]
        modificadas = 0
        if len(nuevo) == len(actual) and comunes:
            a, b = actual[comunes].reset_index(drop=True), nuevo[comunes]
            iguales = (a == b) | (a.isna() & b.isna())
            modificadas = int((~iguales).to_numpy().sum())

        pila = st.session_state.setdefault("arex_respaldos", [])
        pila.append((actual.copy(), (descripcion or "cambio de Arex").strip()[:200], dict(obtener_mapeo())))
        del pila[:-MAX_RESPALDOS]
        _registrar_orden_respaldo("datos")
        _publicar_df(nuevo)
        # las columnas eliminadas dejan de estar asignadas a un rol
        for rol, col in obtener_mapeo().items():
            if col in quitadas:
                _programar_widget(f"map_{rol}", SIN_ASIGNAR)
        _anotar_efecto(f"{(descripcion or 'cambio de Arex').strip()[:160]}")
        return ("Cambio aplicado y respaldado (el usuario puede deshacerlo). "
                f"Filas: {len(actual):,} → {len(nuevo):,}. Columnas nuevas: {nuevas or 'ninguna'}. "
                f"Columnas eliminadas: {quitadas or 'ninguna'}. Celdas modificadas en columnas existentes: {modificadas:,}."
                + (f"\nSalida: {impreso.strip()[:1500]}" if impreso.strip() else ""))
    except Exception as exc:
        return f"Error: {type(exc).__name__}: {exc}. No se aplicó ningún cambio."


def modificar_planificacion(codigo: str, descripcion: str) -> str:
    """Modifica la tabla Resultado de planificación, solo cuando el usuario pide explícitamente cambiarla.

    Trabaja sobre una copia de la tabla mediante `df`; mantiene el número de artículos y las columnas existentes,
    guarda respaldo y permite deshacer. El resultado ajustado se mantiene mientras no cambien los datos, mapeos
    o cálculo base de Proyectado. Usa analizar_planificacion si el usuario pidió solo análisis.

    Args:
        codigo: código pandas que modifica df sin eliminar filas o columnas existentes.
        descripcion: explicación breve del cambio que verá el usuario.

    Returns:
        Resumen del ajuste o el motivo por el que no se aplicó.
    """
    try:
        actual = _df_proyectado()
        espacio, impreso = _ejecutar(codigo, actual.copy())
        nuevo = espacio.get("df")
        if not isinstance(nuevo, pd.DataFrame) or nuevo.empty:
            return "Error: df debe seguir siendo un DataFrame no vacío. No se aplicó ningún cambio."
        nuevo = nuevo.reset_index(drop=True)
        nuevo.columns = [str(c) for c in nuevo.columns]
        if len(nuevo) != len(actual):
            return "Error: no se permite añadir ni eliminar artículos del resultado de planificación."
        if nuevo.columns.duplicated().any() or not set(actual.columns).issubset(nuevo.columns):
            return "Error: no se permite duplicar ni eliminar columnas existentes."
        if "Sugerido de compra" not in nuevo.columns:
            return "Error: se requiere conservar la columna «Sugerido de compra»."

        pila = st.session_state.setdefault("arex_plan_respaldos", [])
        respaldo = {"resultado": actual.copy(), "descripcion": (descripcion or "ajuste de planificación").strip()[:200]}
        for clave in (
            "proy_arex_resultado", "proy_arex_base_resultado", "proy_arex_fuente",
            "proy_arex_mapeo", "proy_arex_base_firma",
        ):
            if clave in st.session_state:
                respaldo[clave] = st.session_state[clave]
        pila.append(respaldo)
        del pila[:-MAX_RESPALDOS]
        _registrar_orden_respaldo("planificacion")

        if "proy_arex_base_resultado" not in st.session_state:
            base = st.session_state.get("proy_resultado_base")
            st.session_state["proy_arex_base_resultado"] = (
                base if isinstance(base, pd.DataFrame) else actual
            )
            st.session_state["proy_arex_base_firma"] = st.session_state.get("proy_resultado_firma")
        fuente = st.session_state.get("proy_datos_fuente")
        st.session_state["proy_arex_fuente"] = fuente if isinstance(fuente, pd.DataFrame) else None
        st.session_state["proy_arex_mapeo"] = dict(st.session_state.get("proy_mapeo") or {})
        st.session_state["proy_arex_resultado"] = nuevo
        st.session_state["proy_resultado"] = nuevo
        guardar_estado_persistente()
        _anotar_efecto((descripcion or "Ajuste de planificación").strip()[:160])
        comunes = [c for c in actual.columns if c in nuevo.columns]
        anterior = actual[comunes].reset_index(drop=True)
        actualizado = nuevo[comunes].reset_index(drop=True)
        iguales = anterior.eq(actualizado).fillna(False) | (anterior.isna() & actualizado.isna())
        modificadas = int((~iguales).to_numpy().sum())
        return (f"Resultado de planificación actualizado y respaldado. Artículos: {len(nuevo):,}; "
                f"celdas modificadas: {modificadas:,}. Puedes deshacerlo desde Arex."
                + (f"\nSalida: {impreso.strip()[:1200]}" if impreso.strip() else ""))
    except Exception as exc:
        return f"Error: {type(exc).__name__}: {exc}. No se aplicó ningún cambio."


_PARAMETROS = {
    "moneda": ("cfg_moneda", "opciones", ["US$", "RD$", "€", "MX$", "$"]),
    "empresa": ("cfg_empresa", "texto", None),
    "lead_time": ("cfg_leadtime", "entero", (0, 365)),
    "factor_seguridad": ("cfg_seg", "entero", (0, 100)),
    "nivel_servicio": ("cfg_servicio", "entero", (80, 99)),
    "meses_historico": ("cfg_hist", "opciones", [3, 6, 12, 18, 24]),
}


def cambiar_parametro(parametro: str, valor: str) -> str:
    """Cambia un parámetro de la aplicación o de la pestaña Proyectado. Úsala solo si el usuario lo pide.

    Parámetros: moneda (US$, RD$, €, MX$, $), empresa (texto), lead_time (días, 0-365),
    factor_seguridad (%, 0-100), nivel_servicio (%, 80-99), meses_historico (3, 6, 12, 18 o 24).

    Args:
        parametro: nombre del parámetro (de la lista anterior).
        valor: nuevo valor, como texto.

    Returns:
        Confirmación o el motivo por el que el valor no es válido.
    """
    try:
        nombre = normalizar(parametro)
        if nombre not in _PARAMETROS:
            return "Parámetro desconocido. Disponibles: " + ", ".join(_PARAMETROS)
        clave, tipo, regla = _PARAMETROS[nombre]
        texto = str(valor).strip()
        if tipo == "texto":
            nuevo = texto[:120]
        elif tipo == "entero":
            nuevo = int(float(texto.replace(",", ".")))
            if not regla[0] <= nuevo <= regla[1]:
                return f"Valor fuera de rango: {nombre} debe estar entre {regla[0]} y {regla[1]}."
        else:
            candidatos = [o for o in regla if str(o) == texto]
            if not candidatos:
                return f"Valor no válido para {nombre}. Opciones: {', '.join(map(str, regla))}."
            nuevo = candidatos[0]
        _programar_widget(clave, nuevo)
        _anotar_efecto(f"{nombre} = {nuevo}")
        if nombre in {"moneda", "empresa"}:
            return f"Listo: {nombre} se cambiará a {nuevo}."
        return f"Listo: {nombre} se cambiará a {nuevo} y actualizará el cálculo de Proyectado."
    except Exception as exc:
        return f"Error: {type(exc).__name__}: {exc}"


def asignar_columna(rol: str, columna: str) -> str:
    """Asigna una columna a una función del análisis (mapeo de Configuraciones). Úsala solo si el usuario lo pide.

    Roles: codigo, descripcion, grupo, similar, procedencia, pais, proveedor, leadtime, costo, stock, transito,
    minimo, maximo, venta_prom, prediccion, tendencia, sugerido, marca, numero_interno, fecha_llegada,
    descripcion_en. Usa columna "" para dejar el rol sin asignar.

    Args:
        rol: nombre del rol (de la lista anterior).
        columna: nombre exacto de la columna del DataFrame, o "" para desasignar.

    Returns:
        Confirmación o el motivo por el que no se pudo asignar.
    """
    try:
        r = normalizar(rol)
        if r not in ROLES:
            return "Rol desconocido. Disponibles: " + ", ".join(ROLES)
        df = _df_activo()
        col = (columna or "").strip()
        if col and col not in df.columns:
            parecidas = [c for c in df.columns if normalizar(c) == normalizar(col)]
            if not parecidas:
                return f"La columna «{col}» no existe. Columnas: {', '.join(map(str, df.columns))}"
            col = parecidas[0]
        _programar_widget(f"map_{r}", col or SIN_ASIGNAR)
        _anotar_efecto(f"{ROLES[r][0]} → {col or 'sin asignar'}")
        return f"Listo: «{ROLES[r][0]}» usará la columna «{col or 'sin asignar'}»."
    except Exception as exc:
        return f"Error: {type(exc).__name__}: {exc}"


HERRAMIENTAS = [resaltar_grafico, analizar_datos, analizar_planificacion, modificar_datos,
                modificar_planificacion, cambiar_parametro, asignar_columna]


# ----------------------------------------------------------------------------- utilidades internas
def _df_activo() -> pd.DataFrame:
    df = st.session_state.get("df")
    if df is None:
        raise ValueError("No hay datos cargados.")
    return df


def _df_proyectado() -> pd.DataFrame:
    df = st.session_state.get("proy_resultado")
    if not isinstance(df, pd.DataFrame) or df.empty:
        raise ValueError("No hay un Resultado de planificación calculado en Proyectado.")
    return df


def _programar_widget(clave: str, valor) -> None:
    """Los widgets ya dibujados en este ciclo no pueden modificarse; se aplican al inicio del siguiente."""
    st.session_state.setdefault("arex_pendientes", {})[clave] = valor


def _anotar_efecto(texto: Optional[str] = None) -> None:
    """Cuenta los efectos de este turno (para no repetirlos en un reintento) y guarda un resumen visible."""
    st.session_state["arex_efectos_turno"] = st.session_state.get("arex_efectos_turno", 0) + 1
    if texto:
        st.session_state.setdefault("arex_cambios_turno", []).append(texto)


def limpiar_turno() -> None:
    for k in ("arex_efectos_turno", "arex_cambios_turno"):
        st.session_state.pop(k, None)

