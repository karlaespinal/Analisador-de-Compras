"""Interfaz de integración de libros Excel y CSV en Datos Lineal."""
from __future__ import annotations

import hashlib
import json
import re
import uuid
from datetime import datetime

import pandas as pd
import streamlit as st

from core import estado
from core.carga import detectar_mapeo
from core.integracion_datos import (
    EXTENSIONES_INTEGRACION,
    METODOS_DUPLICADOS,
    METODOS_INTEGRACION,
    analizar_conectores,
    exportar_excel_integracion,
    integrar_archivos,
    leer_archivo_integracion,
    listar_hojas_archivo,
    mascara_claves_duplicadas,
)
from ui.estilos import mostrar_df, rerun_fragmento, tarjeta, titulo_seccion

_MAX_HISTORIAL = 100


def _inicializar_estado() -> None:
    st.session_state.setdefault("integracion_archivos", [])
    st.session_state.setdefault("integracion_archivos_ignorados", set())
    st.session_state.setdefault("integracion_plantillas", [])
    st.session_state.setdefault("integracion_historial", [])
    st.session_state.setdefault("integracion_cache_diagnosticos", {})
    st.session_state.setdefault("integracion_cache_duplicados", {})
    st.session_state.setdefault("integracion_cargador_version", 0)
    if not isinstance(st.session_state["integracion_plantillas"], list):
        st.session_state["integracion_plantillas"] = []
    if not isinstance(st.session_state["integracion_historial"], list):
        st.session_state["integracion_historial"] = []
    st.session_state.setdefault("integracion_resultado", None)
    st.session_state.setdefault("integracion_confirmada", False)


def _id_archivo(nombre: str, contenido: bytes) -> str:
    return hashlib.sha256(nombre.casefold().encode("utf-8") + b"\0" + contenido).hexdigest()


def _limpiar_resultado() -> None:
    st.session_state["integracion_resultado"] = None
    st.session_state["integracion_confirmada"] = False


def _limpiar_modulo() -> None:
    """Reinicia la carga y configuración actual, conservando plantillas e historial."""
    conservar = {
        "integracion_plantillas", "integracion_historial", "integracion_cargador_version",
        "integracion_limpiar_datos",
    }
    for clave in list(st.session_state):
        if (clave.startswith("integracion_") and clave not in conservar
                and clave != "integracion_cargador_archivos"
                and not clave.startswith("integracion_cargador_archivos_")):
            st.session_state.pop(clave, None)
    try:
        version = int(st.session_state.get("integracion_cargador_version", 0))
    except (TypeError, ValueError, OverflowError):
        version = 0
    st.session_state["integracion_cargador_version"] = version + 1
    st.session_state["integracion_archivos"] = []
    st.session_state["integracion_archivos_ignorados"] = set()
    st.session_state["integracion_cache_diagnosticos"] = {}
    st.session_state["integracion_cache_duplicados"] = {}
    st.session_state["integracion_resultado"] = None
    st.session_state["integracion_confirmada"] = False


def _preparar_proyectado(resultado: dict) -> None:
    """Publica el consolidado como fuente activa para Proyectado y el Dashboard."""
    df = resultado.get("df")
    if not isinstance(df, pd.DataFrame) or df.empty:
        raise ValueError("El resultado integrado no contiene filas para analizar.")

    nombre = f"Integración · {resultado.get('nombre') or 'Datos consolidados'}"
    fuentes = st.session_state.get("df_fuentes")
    if not isinstance(fuentes, dict):
        fuentes = {}
    fuentes["Integración de datos"] = {
        "df": df,
        "nombre": nombre,
        "origen": "integracion",
    }
    st.session_state["df_fuentes"] = fuentes
    st.session_state["df"] = df
    st.session_state["archivo_nombre"] = nombre
    st.session_state["archivo_bytes"] = None
    st.session_state["hojas"] = []
    st.session_state["origen"] = "integracion"
    mapeo = detectar_mapeo(list(df.columns))
    for rol in estado.ROLES:
        st.session_state[f"map_{rol}"] = mapeo.get(rol) or estado.SIN_ASIGNAR

    st.session_state["proy_df"] = df
    st.session_state["proy_nombre"] = nombre
    st.session_state["proy_origen"] = "Excel / CSV independiente"
    for clave in (
        "proy_mapeo", "proy_mapeo_firma", "proy_datos_fuente", "proy_archivo_metricas",
        "proy_resultado", "proy_resultado_base", "proy_resultado_firma", "proy_resultado_firma_df",
        "proy_resultado_mapeo", "proy_resultado_fuente", "proy_arex_resultado",
        "proy_arex_base_resultado", "proy_arex_fuente", "proy_arex_mapeo", "proy_arex_base_firma",
    ):
        st.session_state.pop(clave, None)
    st.session_state["_ir_a_proyectado"] = True


def _boton_ver_proyectado(contenedor, resultado: dict) -> None:
    df = resultado.get("df")
    deshabilitado = not isinstance(df, pd.DataFrame) or df.empty
    if contenedor.button(
        "Ver en Proyectado", key="integracion_ver_en_proyectado", disabled=deshabilitado,
        help="Activa el resultado integrado para Proyectado y los gráficos del Dashboard.",
    ):
        try:
            _preparar_proyectado(resultado)
            # Activa otra pestaña principal y publica el resultado para Dashboard y Proyectado.
            st.rerun()
        except Exception as exc:
            st.error(f"No se pudieron enviar los datos a Proyectado: {exc}")


def _persistir_preferencias() -> None:
    if not all(st.session_state.get(clave) for clave in (
        "_supabase_cliente", "_auth_usuario_id", "_auth_empresa_id",
    )):
        return
    try:
        estado.guardar_estado_persistente()
    except Exception as exc:
        st.warning(f"No se pudieron guardar las preferencias de Integración de datos: {exc}")


def _registrar_archivos(archivos_subidos) -> None:
    fuentes = st.session_state["integracion_archivos"]
    ignorados = st.session_state["integracion_archivos_ignorados"]
    recibidos = []
    for archivo in archivos_subidos or []:
        contenido = archivo.getvalue()
        recibidos.append(_id_archivo(archivo.name, contenido))
    ignorados.intersection_update(recibidos)
    existentes = {fuente["id"] for fuente in fuentes}
    for archivo in archivos_subidos or []:
        contenido = archivo.getvalue()
        identificador = _id_archivo(archivo.name, contenido)
        if identificador in ignorados or identificador in existentes:
            continue
        fuente = {
            "id": identificador,
            "nombre": archivo.name,
            "contenido": contenido,
            "hojas": [],
            "hoja": None,
            "fila_encabezado": 1,
            "df": None,
            "firma_lectura": None,
            "error": None,
            "config": {},
        }
        try:
            fuente["hojas"] = listar_hojas_archivo(contenido, archivo.name)
            fuente["hoja"] = fuente["hojas"][0] if fuente["hojas"] else None
        except Exception as exc:
            fuente["error"] = str(exc)
        fuentes.append(fuente)
        existentes.add(identificador)


def _clave_widget(prefijo: str, fuente: dict) -> str:
    return f"integracion_{prefijo}_{fuente['id'][:12]}"


def _aplicar_plantilla(plantilla: dict, fuentes: list[dict]) -> tuple[str | None, list[str]]:
    advertencias = []
    por_nombre: dict[str, list[dict]] = {}
    for fuente in fuentes:
        por_nombre.setdefault(fuente["nombre"], []).append(fuente)
    seleccionadas = {}
    for config in plantilla.get("fuentes", []):
        coincidencias = por_nombre.get(config.get("nombre"), [])
        if len(coincidencias) != 1:
            advertencias.append(f"No se encontró de forma única el archivo «{config.get('nombre', '')}».")
            continue
        fuente = coincidencias[0]
        hoja = config.get("hoja")
        if hoja in fuente.get("hojas", []):
            fuente["hoja"] = hoja
            st.session_state[_clave_widget("hoja", fuente)] = hoja
        else:
            advertencias.append(f"La hoja «{hoja}» ya no existe en «{fuente['nombre']}».")
        encabezado = config.get("fila_encabezado", 1)
        try:
            encabezado = max(int(encabezado), 1)
        except (TypeError, ValueError):
            encabezado = 1
        fuente["fila_encabezado"] = encabezado
        st.session_state[_clave_widget("encabezado", fuente)] = encabezado
        fuente["config"] = dict(config)
        fuente["df"] = None
        fuente["firma_lectura"] = None
        conectores = config.get("conectores", [])
        st.session_state[_clave_widget("cantidad_conectores", fuente)] = max(len(conectores), 1)
        for n, par in enumerate(conectores):
            if len(par) == 2:
                st.session_state[_clave_widget(f"principal_{n}", fuente)] = par[0]
                st.session_state[_clave_widget(f"secundaria_{n}", fuente)] = par[1]
        st.session_state[_clave_widget("columnas", fuente)] = list(config.get("columnas", []))
        st.session_state[_clave_widget("duplicados", fuente)] = config.get("duplicados", "all")
        seleccionadas[fuente["nombre"]] = fuente["id"]
    principal_id = seleccionadas.get(plantilla.get("principal_nombre"))
    if principal_id is None:
        advertencias.append("No se pudo identificar el archivo principal de la plantilla.")
    st.session_state["integracion_metodo"] = plantilla.get("metodo", "left")
    st.session_state["integracion_normalizar"] = bool(plantilla.get("normalizar", False))
    if principal_id:
        st.session_state["integracion_principal"] = principal_id
    _limpiar_resultado()
    return principal_id, advertencias


def _mostrar_plantillas(fuentes: list[dict]) -> None:
    plantillas = st.session_state.get("integracion_plantillas", [])
    with st.expander("Plantillas de integración", expanded=False):
        if plantillas:
            nombres = [item.get("nombre", f"Plantilla {i + 1}") for i, item in enumerate(plantillas)]
            c1, c2 = st.columns([3, 1])
            seleccion = c1.selectbox("Plantilla guardada", range(len(plantillas)), format_func=lambda i: nombres[i],
                                    key="integracion_plantilla_seleccionada")
            if c2.button("Aplicar plantilla", key="integracion_aplicar_plantilla", disabled=len(fuentes) < 2):
                _, advertencias = _aplicar_plantilla(plantillas[seleccion], fuentes)
                if advertencias:
                    for advertencia in advertencias:
                        st.warning(advertencia)
                else:
                    st.success("Plantilla aplicada. Revisa las hojas y los conectores antes de integrar.")
        else:
            st.caption("Guarda una configuración para reutilizar sus hojas, conectores y reglas.")


def _cargar_fuente(fuente: dict, contenedor) -> None:
    if fuente.get("error"):
        contenedor.error(fuente["error"])
        return
    hojas = fuente.get("hojas") or []
    if hojas:
        clave_hoja = _clave_widget("hoja", fuente)
        valor_hoja = st.session_state.get(clave_hoja, fuente.get("hoja"))
        if valor_hoja not in hojas:
            valor_hoja = hojas[0]
        hoja = contenedor.selectbox("Hoja", hojas, index=hojas.index(valor_hoja), key=clave_hoja)
    else:
        hoja = None
    clave_encabezado = _clave_widget("encabezado", fuente)
    st.session_state.setdefault(clave_encabezado, fuente.get("fila_encabezado", 1))
    encabezado = contenedor.number_input(
        "Fila de encabezados", min_value=1, step=1, key=clave_encabezado,
    )
    firma = (hoja, int(encabezado))
    fuente["hoja"] = hoja
    fuente["fila_encabezado"] = int(encabezado)
    if fuente.get("firma_lectura") != firma:
        try:
            with contenedor.spinner(f"Leyendo {fuente['nombre']}…"):
                df = leer_archivo_integracion(
                    fuente["contenido"], fuente["nombre"], hoja, int(encabezado),
                )
            fuente["df"] = df
            fuente["firma_lectura"] = firma
            fuente["error"] = None
        except Exception as exc:
            fuente["df"] = None
            fuente["error"] = str(exc)
            contenedor.error(f"No se pudo leer el archivo: {exc}")
            return
    df = fuente.get("df")
    if df is None:
        return
    m1, m2, m3 = contenedor.columns(3)
    m1.metric("Registros", f"{len(df):,}")
    m2.metric("Columnas", f"{len(df.columns):,}")
    m3.metric("Hoja", hoja or "CSV")
    contenedor.caption("Vista previa · primeras 15 filas. Los datos y el libro original no se modifican.")
    mostrar_df(df.head(15), hide_index=True)
    config = fuente.get("config", {})
    columnas_esperadas = config.get("estructura_columnas")
    if columnas_esperadas is not None and list(df.columns) != columnas_esperadas:
        st.warning(
            f"La estructura de «{fuente['nombre']}» cambió respecto a la plantilla. "
            "Revisa los conectores y columnas seleccionadas antes de ejecutar."
        )


def _mostrar_archivos(fuentes: list[dict]) -> bool:
    eliminar = None
    for indice, fuente in enumerate(list(fuentes)):
        etiqueta = f"{fuente['nombre']} · {fuente.get('hoja') or 'CSV'}"
        with st.expander(etiqueta, expanded=indice < 2):
            c1, c2 = st.columns([5, 1])
            c1.caption(f"Formato .{fuente['nombre'].rsplit('.', 1)[-1].lower()} · {fuente['id'][:8]}")
            if c2.button("Quitar", key=f"integracion_quitar_{fuente['id'][:12]}"):
                eliminar = fuente
            _cargar_fuente(fuente, st)
        if eliminar is not None:
            fuentes.remove(eliminar)
            st.session_state["integracion_archivos_ignorados"].add(eliminar["id"])
            st.session_state["integracion_cache_diagnosticos"].clear()
            st.session_state["integracion_cache_duplicados"].clear()
            _limpiar_resultado()
            rerun_fragmento()
            return False
    return all(isinstance(fuente.get("df"), pd.DataFrame) for fuente in fuentes)


def _indice_valor(clave: str, opciones: list, predeterminado):
    valor = st.session_state.get(clave, predeterminado)
    if valor not in opciones:
        valor = predeterminado
    st.session_state[clave] = valor


def _diagnosticar_cacheado(principal: dict, fuente: dict, conectores: list[tuple[str, str]],
                           normalizar: bool, metodo: str, modo: str, filas_manuales: set[int]) -> dict:
    firma = json.dumps({
        "principal": (principal["id"], principal.get("hoja"), principal.get("fila_encabezado")),
        "secundaria": (fuente["id"], fuente.get("hoja"), fuente.get("fila_encabezado")),
        "conectores": conectores, "normalizar": normalizar, "metodo": metodo,
        "duplicados": modo, "filas_manuales": sorted(filas_manuales),
    }, ensure_ascii=False, sort_keys=True, default=str)
    clave = hashlib.sha256(firma.encode("utf-8")).hexdigest()
    cache = st.session_state["integracion_cache_diagnosticos"]
    if clave not in cache:
        cache[clave] = analizar_conectores(
            principal["df"], fuente["df"], conectores,
            normalizar=normalizar, metodo=metodo,
            modo_duplicados=modo, filas_manuales=filas_manuales,
        )
        if len(cache) > 100:
            cache.pop(next(iter(cache)))
    return cache[clave]


def _duplicados_cacheados(fuente: dict, columnas: list[str], normalizar: bool) -> pd.Series:
    firma = json.dumps((fuente["id"], fuente.get("hoja"), fuente.get("fila_encabezado"), columnas, normalizar))
    clave = hashlib.sha256(firma.encode("utf-8")).hexdigest()
    cache = st.session_state["integracion_cache_duplicados"]
    if clave not in cache:
        cache[clave] = mascara_claves_duplicadas(fuente["df"], columnas, normalizar).to_numpy()
        if len(cache) > 100:
            cache.pop(next(iter(cache)))
    return pd.Series(cache[clave], index=fuente["df"].index, dtype=bool)


def _configurar_fuentes(fuentes: list[dict]) -> tuple[dict, list[dict], list[str], list[dict]]:
    etiquetas = {fuente["id"]: f"{fuente['nombre']} · {fuente['id'][:8]}" for fuente in fuentes}
    ids = list(etiquetas)
    predeterminado = st.session_state.get("integracion_principal", ids[0])
    if predeterminado not in ids:
        predeterminado = ids[0]
    st.session_state["integracion_principal"] = predeterminado
    principal_id = st.selectbox(
        "Archivo principal", ids, format_func=etiquetas.get, key="integracion_principal",
    )
    principal = next(fuente for fuente in fuentes if fuente["id"] == principal_id)
    df_principal = principal["df"]
    c1, c2 = st.columns([2, 1])
    metodo = c1.selectbox(
        "Método de integración", list(METODOS_INTEGRACION.values()),
        format_func=lambda valor: next(etiqueta for etiqueta, clave in METODOS_INTEGRACION.items() if clave == valor),
        key="integracion_metodo",
    )
    normalizar = c2.checkbox(
        "Normalizar conectores", key="integracion_normalizar",
        help="Compara las claves como texto, sin espacios externos ni diferencias de mayúsculas. Los valores originales se conservan; no reconstruye ceros iniciales perdidos al guardar un código como número.",
    )
    st.caption("LEFT conserva el principal; INNER conserva coincidencias; FULL OUTER conserva filas de todos los archivos.")

    configuradas = []
    errores = []
    diagnosticos = []
    df_principal = principal["df"]
    for fuente in fuentes:
        if fuente["id"] == principal_id:
            continue
        df = fuente["df"]
        columnas_principal = list(df_principal.columns)
        columnas_secundaria = list(df.columns)
        with st.expander(f"Relacionar · {fuente['nombre']}", expanded=True):
            config_plantilla = fuente.get("config", {})
            conectores_guardados = config_plantilla.get("conectores", [])
            cantidad_maxima = min(len(columnas_principal), len(columnas_secundaria))
            if not cantidad_maxima:
                errores.append(f"«{fuente['nombre']}» no contiene columnas para relacionar.")
                continue
            clave_cantidad = _clave_widget("cantidad_conectores", fuente)
            cantidad_predeterminada = min(max(len(conectores_guardados), 1), cantidad_maxima)
            _indice_valor(clave_cantidad, list(range(1, cantidad_maxima + 1)), cantidad_predeterminada)
            cantidad = st.selectbox(
                "Cantidad de campos conectores", list(range(1, cantidad_maxima + 1)),
                key=clave_cantidad,
            )
            conectores = []
            for n in range(int(cantidad)):
                cizq, cder = st.columns(2)
                izquierda_key = _clave_widget(f"principal_{n}", fuente)
                derecha_key = _clave_widget(f"secundaria_{n}", fuente)
                guardado = conectores_guardados[n] if n < len(conectores_guardados) else []
                sugerido_izq = guardado[0] if len(guardado) == 2 and guardado[0] in columnas_principal else columnas_principal[0]
                coincidencia_nombre = next((col for col in columnas_secundaria if col == sugerido_izq), columnas_secundaria[0])
                sugerido_der = guardado[1] if len(guardado) == 2 and guardado[1] in columnas_secundaria else coincidencia_nombre
                _indice_valor(izquierda_key, columnas_principal, sugerido_izq)
                _indice_valor(derecha_key, columnas_secundaria, sugerido_der)
                izquierda = cizq.selectbox(
                    f"Campo del principal · {n + 1}", columnas_principal, key=izquierda_key,
                )
                derecha = cder.selectbox(
                    f"Campo de {fuente['nombre']} · {n + 1}", columnas_secundaria, key=derecha_key,
                )
                conectores.append((izquierda, derecha))

            derecha_claves = [derecha for _, derecha in conectores]
            columnas_default = [col for col in columnas_secundaria if col not in derecha_claves]
            guardadas = config_plantilla.get("columnas", columnas_default)
            columnas_key = _clave_widget("columnas", fuente)
            if columnas_key not in st.session_state:
                st.session_state[columnas_key] = [col for col in guardadas if col in columnas_secundaria]
            columnas = st.multiselect(
                "Columnas que se incorporarán", columnas_secundaria, key=columnas_key,
                help="Los campos conectores se usan para la unión; selecciónalos también si deseas mostrarlos en el resultado.",
            )
            modo_key = _clave_widget("duplicados", fuente)
            _indice_valor(modo_key, list(METODOS_DUPLICADOS.values()), config_plantilla.get("duplicados", "all"))
            modo = st.selectbox(
                "Si la fuente secundaria tiene conectores duplicados", list(METODOS_DUPLICADOS.values()),
                format_func=lambda valor: next(etiqueta for etiqueta, clave in METODOS_DUPLICADOS.items() if clave == valor),
                key=modo_key,
            )
            if len(set(col for col, _ in conectores)) != len(conectores) or len(set(col for _, col in conectores)) != len(conectores):
                errores.append(f"Los conectores de «{fuente['nombre']}» deben usar columnas distintas.")
            if not columnas:
                errores.append(f"Selecciona al menos una columna para incorporar desde «{fuente['nombre']}».")

            filas_manuales = set()
            confirmar_manual = True
            if modo == "manual" and len(conectores) == len(set(derecha_claves)):
                duplicadas = _duplicados_cacheados(fuente, derecha_claves, bool(normalizar))
                posiciones = list(pd.RangeIndex(len(df))[duplicadas.to_numpy()])
                if posiciones:
                    st.warning(f"Revisa manualmente las {len(posiciones):,} filas que comparten conectores.")
                    columnas_revision = list(dict.fromkeys(derecha_claves + columnas))
                    editor = df.iloc[posiciones][columnas_revision].reset_index(drop=True).copy()
                    editor.insert(0, "Fila de origen", posiciones)
                    editor.insert(0, "Incluir", True)
                    editor_key = _clave_widget("revision_manual", fuente) + "_" + hashlib.sha1(
                        repr((derecha_claves, columnas, bool(normalizar))).encode("utf-8")
                    ).hexdigest()[:8]
                    editado = st.data_editor(
                        editor, key=editor_key, hide_index=True, num_rows="fixed",
                        disabled=[col for col in editor.columns if col != "Incluir"],
                    )
                    filas_manuales = set(
                        int(fila) for fila in editado.loc[editado["Incluir"], "Fila de origen"].tolist()
                    )
                    confirmar_manual = st.checkbox(
                        "Confirmo la selección manual de filas duplicadas",
                        key=editor_key + "_confirmar",
                    )
                    if not confirmar_manual:
                        errores.append(f"Confirma la revisión manual de duplicados de «{fuente['nombre']}».")

            if len(set(col for col, _ in conectores)) == len(conectores) and len(set(derecha_claves)) == len(conectores):
                try:
                    diagnostico = _diagnosticar_cacheado(
                        principal, fuente, conectores, bool(normalizar), metodo, modo, filas_manuales,
                    )
                    diagnostico["archivo"] = fuente["nombre"]
                    diagnosticos.append(diagnostico)
                    if diagnostico["tipos_incompatibles"]:
                        detalles = ", ".join(
                            f"{item['principal']} ({item['tipo_principal']}) ↔ "
                            f"{item['secundaria']} ({item['tipo_secundaria']})"
                            for item in diagnostico["tipos_incompatibles"]
                        )
                        st.warning(
                            f"Tipos incompatibles en «{fuente['nombre']}»: {detalles}. "
                            "Activa Normalizar conectores para comparar como texto."
                        )
                        if not normalizar:
                            errores.append(f"Normaliza o corrige los tipos de los conectores de «{fuente['nombre']}».")
                    if diagnostico["grupos_duplicados"]:
                        st.caption(
                            f"Detectados {diagnostico['grupos_duplicados']:,} grupos duplicados "
                            f"({diagnostico['filas_en_grupos_duplicados']:,} filas involucradas). "
                            "La estrategia elegida se aplicará explícitamente."
                        )
                except Exception as exc:
                    errores.append(f"No se pudieron validar los conectores de «{fuente['nombre']}»: {exc}")
            config_actual = {
                "id": fuente["id"], "nombre": fuente["nombre"], "df": df, "conectores": conectores,
                "columnas": columnas, "duplicados": modo, "filas_manuales": filas_manuales,
                "manual_confirmada": confirmar_manual,
            }
            configuradas.append(config_actual)

    return {
        "principal": principal, "principal_id": principal_id,
        "metodo": metodo, "normalizar": bool(normalizar),
    }, configuradas, errores, diagnosticos


def _firma_configuracion(principal: dict, secundarias: list[dict], metodo: str, normalizar: bool) -> str:
    payload = {
        "principal": (principal["id"], principal.get("hoja"), principal.get("fila_encabezado"), list(principal["df"].columns)),
        "metodo": metodo,
        "normalizar": normalizar,
        "nombre_operacion": st.session_state.get("integracion_nombre_operacion", ""),
        "secundarias": [
            {
                "id": fuente.get("id"), "hoja": fuente.get("hoja"),
                "encabezado": fuente.get("fila_encabezado"), "columnas_df": list(fuente["df"].columns),
                "conectores": fuente["conectores"], "columnas": fuente["columnas"],
                "duplicados": fuente["duplicados"],
                "filas_manuales": sorted(fuente["filas_manuales"]),
                "manual_confirmada": fuente["manual_confirmada"],
            }
            for fuente in secundarias
        ],
    }
    serializado = json.dumps(payload, ensure_ascii=False, sort_keys=True, default=str)
    return hashlib.sha256(serializado.encode("utf-8")).hexdigest()


def _guardar_plantilla(nombre: str, principal: dict, secundarias: list[dict], metodo: str, normalizar: bool) -> None:
    plantilla = {
        "nombre": nombre,
        "principal_nombre": principal["nombre"],
        "metodo": metodo,
        "normalizar": normalizar,
        "fuentes": [],
    }
    for fuente in [principal] + [item for item in st.session_state["integracion_archivos"] if item["id"] != principal["id"]]:
        actual = next((item for item in secundarias if item.get("id") == fuente["id"]), None)
        if fuente["id"] == principal["id"]:
            actual = {"conectores": [], "columnas": [], "duplicados": "all"}
        config = fuente.get("config", {})
        if actual:
            config = {
                **config,
                "conectores": actual.get("conectores", []),
                "columnas": actual.get("columnas", []),
                "duplicados": actual.get("duplicados", "all"),
            }
        plantilla["fuentes"].append({
            "nombre": fuente["nombre"], "hoja": fuente.get("hoja"),
            "fila_encabezado": fuente.get("fila_encabezado", 1),
            "estructura_columnas": list(fuente["df"].columns),
            "conectores": config.get("conectores", []),
            "columnas": config.get("columnas", []),
            "duplicados": config.get("duplicados", "all"),
        })
    plantillas = st.session_state["integracion_plantillas"]
    existente = next((i for i, item in enumerate(plantillas) if item.get("nombre", "").casefold() == nombre.casefold()), None)
    if existente is None:
        plantillas.append(plantilla)
    else:
        plantillas[existente] = plantilla
    _persistir_preferencias()


def _mostrar_diagnostico(principal: dict, diagnosticos: list[dict], metodo: str) -> int:
    if not diagnosticos:
        return len(principal["df"])
    st.markdown("#### Diagnóstico de integración")
    filas_estimadas = len(principal["df"])
    total_principal = len(principal["df"])
    registros = []
    for dato in diagnosticos:
        registros.append({
            "Archivo secundario": dato["archivo"],
            "Coincidencias principal": dato["coincidencias_principal"],
            "Sin coincidencia principal": dato["sin_coincidencia_principal"],
            "Sin coincidencia secundaria": dato["sin_coincidencia_secundaria"],
            "Coincidencia": f"{dato['porcentaje_coincidencia']:.1%}",
            "Dup. en principal": dato["grupos_duplicados_principal"],
            "Dup. secundaria": dato["grupos_duplicados"],
            "Celdas conectoras vacías": dato["celdas_conector_vacias"],
            "Filas estimadas por fuente": dato["filas_estimadas"],
        })
        if total_principal:
            filas_estimadas = round(filas_estimadas * dato["filas_estimadas"] / total_principal)
        elif metodo == "outer":
            filas_estimadas += dato["filas_secundaria"]
        else:
            filas_estimadas = 0
    st.dataframe(pd.DataFrame(registros), hide_index=True, width="stretch")
    grafico = pd.DataFrame({
        "Archivo": [dato["archivo"] for dato in diagnosticos],
        "Con coincidencia": [dato["coincidencias_principal"] for dato in diagnosticos],
        "Sin coincidencia": [dato["sin_coincidencia_principal"] for dato in diagnosticos],
    }).set_index("Archivo")
    st.bar_chart(grafico)
    vacios_total = diagnosticos[0]["celdas_conector_vacias_principal"] + sum(
        dato["celdas_conector_vacias_secundaria"] for dato in diagnosticos
    )
    duplicados_total = diagnosticos[0]["filas_en_grupos_duplicados_principal"] + sum(
        dato["filas_en_grupos_duplicados"] for dato in diagnosticos
    )
    coincidencias_total = sum(dato["coincidencias_principal"] for dato in diagnosticos)
    sin_coincidencia_total = sum(dato["sin_coincidencia_principal"] for dato in diagnosticos)
    porcentaje = coincidencias_total / (total_principal * len(diagnosticos)) if total_principal else 0
    k1, k2, k3, k4 = st.columns(4)
    k1.metric("Archivos", len(diagnosticos) + 1)
    k2.metric("Coincidencias revisadas", f"{coincidencias_total:,}", f"{porcentaje:.1%} promedio")
    k3.metric("Filas sin coincidencia", f"{sin_coincidencia_total:,}")
    k4.metric("Filas finales estimadas", f"{filas_estimadas:,}")
    st.caption(
        f"El diagnóstico detecta {duplicados_total:,} filas en grupos duplicados y "
        f"{vacios_total:,} celdas conectoras vacías. La estimación final es orientativa "
        "para uniones encadenadas; el recuento exacto aparece en la vista previa."
    )
    return filas_estimadas


def _guardar_historial(registro: dict) -> None:
    historial = st.session_state["integracion_historial"]
    historial.append(registro)
    st.session_state["integracion_historial"] = historial[-_MAX_HISTORIAL:]
    _persistir_preferencias()


def _actualizar_estado_historial(id_operacion: str, estado_nuevo: str) -> None:
    for registro in st.session_state["integracion_historial"]:
        if registro.get("id") == id_operacion:
            registro["estado"] = estado_nuevo
            break
    _persistir_preferencias()


def _mostrar_historial() -> None:
    historial = st.session_state.get("integracion_historial", [])
    with st.expander("Historial de integraciones", expanded=False):
        if not historial:
            st.caption("Las integraciones ejecutadas en esta empresa aparecerán aquí.")
            return
        vista = pd.DataFrame([{
            "Operación": item.get("nombre", "Integración"),
            "Fecha y hora": item.get("fecha", ""),
            "Archivos": item.get("cantidad_archivos", 0),
            "Registros resultantes": item.get("filas_resultantes", 0),
            "Método": item.get("metodo", ""),
            "Estado": item.get("estado", ""),
        } for item in reversed(historial)])
        mostrar_df(vista, hide_index=True)
        opciones = list(reversed(historial))
        seleccionado = st.selectbox(
            "Consultar detalles", range(len(opciones)),
            format_func=lambda i: f"{opciones[i].get('nombre', 'Integración')} · {opciones[i].get('fecha', '')}",
            key="integracion_historial_detalle",
        )
        detalle = opciones[seleccionado]
        st.caption(
            f"Archivos: {', '.join(detalle.get('archivos', []))} · "
            f"Método: {detalle.get('metodo', '')} · Estado: {detalle.get('estado', '')}"
        )
        if detalle.get("error"):
            st.warning(detalle["error"])


def _vista_previa(resultado: dict) -> None:
    df = resultado["df"]
    st.markdown("#### Vista previa consolidada")
    c1, c2, c3 = st.columns(3)
    c1.metric("Registros finales", f"{len(df):,}")
    c2.metric("Columnas", f"{len(df.columns):,}")
    c3.metric("Método", resultado["metodo"])
    tamano_key = "integracion_resultado_filas_pagina"
    tamano = st.selectbox("Filas por página", [100, 500, 1000, 5000], index=1, key=tamano_key)
    paginas = max(1, (len(df) + tamano - 1) // tamano)
    pagina = st.number_input("Página de vista previa", min_value=1, max_value=paginas, step=1,
                             key="integracion_resultado_pagina")
    inicio = (int(pagina) - 1) * int(tamano)
    mostrar_df(df.iloc[inicio:inicio + tamano], hide_index=True, height=500)
    st.caption(f"Mostrando {min(inicio + 1, len(df)):,}–{min(inicio + tamano, len(df)):,} de {len(df):,} filas.")

    if not st.session_state.get("integracion_confirmada"):
        c_confirmar, c_proyectado, c_cancelar = st.columns(3)
        if c_confirmar.button("Confirmar resultado", type="primary", key="integracion_confirmar_resultado"):
            st.session_state["integracion_confirmada"] = True
            _actualizar_estado_historial(resultado["id_historial"], "Confirmada para exportación")
            rerun_fragmento()
        _boton_ver_proyectado(c_proyectado, resultado)
        if c_cancelar.button("Cancelar integración", key="integracion_cancelar_resultado"):
            _actualizar_estado_historial(resultado["id_historial"], "Cancelada")
            _limpiar_resultado()
            rerun_fragmento()
        st.info("Revisa la vista previa y confirma antes de habilitar la exportación.")
        return

    c_confirmado, c_proyectado = st.columns(2)
    c_confirmado.success("Resultado confirmado para exportación.")
    _boton_ver_proyectado(c_proyectado, resultado)
    nombre_base = re.sub(r"[^\w-]+", "_", resultado["nombre"], flags=re.UNICODE).strip("_") or "integracion_arex"
    excel = st.download_button(
        "Descargar Excel", data=lambda: exportar_excel_integracion(df),
        file_name=f"{nombre_base}.xlsx",
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        key="integracion_descargar_excel", on_click="ignore",
    )
    st.download_button(
        "Descargar CSV", data=lambda: df.to_csv(index=False).encode("utf-8-sig"),
        file_name=f"{nombre_base}.csv", mime="text/csv",
        key="integracion_descargar_csv", on_click="ignore",
    )
    if excel:
        st.toast("La exportación Excel está lista.", icon="✅")


def render() -> None:
    """Pinta el flujo independiente de carga, relación y exportación."""
    _inicializar_estado()
    with tarjeta("integracion_datos_lineal"):
        c_titulo, c_limpiar = st.columns([4, 1])
        with c_titulo:
            titulo_seccion(
                "Integración de datos",
                "Combina dos o más libros Excel o archivos CSV mediante conectores, sin modificar los originales.",
            )
        c_limpiar.button(
            "Limpiar Datos", key="integracion_limpiar_datos", on_click=_limpiar_modulo,
            help="Quita los archivos y el resultado actual para iniciar otra integración.",
        )
        archivos = st.file_uploader(
            "Añade dos o más archivos", type=EXTENSIONES_INTEGRACION,
            accept_multiple_files=True,
            key=f"integracion_cargador_archivos_{st.session_state['integracion_cargador_version']}",
            help="Admite .xls, .xlsx, .xlsm y .csv. Cada archivo se procesa en memoria dentro de esta sesión.",
        )
        _registrar_archivos(archivos)
        fuentes = st.session_state["integracion_archivos"]
        if len(fuentes) < 2:
            st.info("Carga al menos dos archivos para comenzar la integración.")
        _mostrar_plantillas(fuentes)
        if fuentes:
            st.markdown("#### Archivos y hojas")
            listos = _mostrar_archivos(fuentes)
        else:
            listos = False
        if not listos or len(fuentes) < 2:
            _mostrar_historial()
            return

        st.markdown("#### Configurar la integración")
        estado_cfg, secundarias, errores, diagnosticos = _configurar_fuentes(fuentes)
        principal = estado_cfg["principal"]
        metodo = estado_cfg["metodo"]
        normalizar = estado_cfg["normalizar"]
        _mostrar_diagnostico(principal, diagnosticos, metodo)

        for fuente in fuentes:
            if fuente["id"] == principal["id"]:
                continue
            config = next((item for item in secundarias if item["nombre"] == fuente["nombre"]), None)
            if config:
                fuente["config"] = {
                    "conectores": config["conectores"],
                    "columnas": config["columnas"],
                    "duplicados": config["duplicados"],
                }
        firma = _firma_configuracion(principal, secundarias, metodo, normalizar)
        resultado_previo = st.session_state.get("integracion_resultado")
        if resultado_previo and resultado_previo.get("firma") != firma:
            _actualizar_estado_historial(resultado_previo["id_historial"], "Vista previa invalidada por cambios")
            _limpiar_resultado()
            st.info("La configuración cambió; vuelve a ejecutar la integración para actualizar la vista previa.")

        nombre_operacion = st.text_input("Nombre de la integración", value="Integración de datos",
                                         key="integracion_nombre_operacion", max_chars=120)
        c_plantilla_nombre, c_guardar_plantilla = st.columns([3, 1])
        nombre_plantilla = c_plantilla_nombre.text_input(
            "Nombre de plantilla", key="integracion_nombre_nueva_plantilla", max_chars=80,
        )
        if c_guardar_plantilla.button("Guardar plantilla", key="integracion_guardar_plantilla"):
            if not nombre_plantilla.strip():
                st.warning("Escribe un nombre para la plantilla.")
            else:
                _guardar_plantilla(nombre_plantilla.strip(), principal, secundarias, metodo, normalizar)
                st.success("Plantilla guardada en las preferencias de la empresa.")
                rerun_fragmento()

        for error in errores:
            st.error(error)
        valido = not errores and len(secundarias) == len(fuentes) - 1
        c_ejecutar, _ = st.columns([1, 3])
        if c_ejecutar.button(
            "Ejecutar integración y mostrar vista previa", type="primary",
            key="integracion_ejecutar", disabled=not valido,
        ):
            progreso = st.progress(0, text="Preparando integración…")

            def actualizar_progreso(actual, total, mensaje):
                progreso.progress(actual / total if total else 1.0, text=mensaje)

            try:
                with st.spinner("Combinando las fuentes seleccionadas…"):
                    df_resultado = integrar_archivos(
                        principal["df"], secundarias, metodo, normalizar, progreso=actualizar_progreso,
                    )
                progreso.empty()
                id_operacion = uuid.uuid4().hex
                nombre = nombre_operacion.strip() or "Integración de datos"
                nombre_metodo = next(etiqueta for etiqueta, clave in METODOS_INTEGRACION.items() if clave == metodo)
                registro = {
                    "id": id_operacion,
                    "nombre": nombre,
                    "fecha": datetime.now().astimezone().isoformat(timespec="seconds"),
                    "cantidad_archivos": len(fuentes),
                    "filas_resultantes": len(df_resultado),
                    "metodo": nombre_metodo,
                    "estado": "Vista previa generada",
                    "archivos": [fuente["nombre"] for fuente in fuentes],
                }
                _guardar_historial(registro)
                st.session_state["integracion_resultado"] = {
                    "id_historial": id_operacion, "nombre": nombre, "metodo": nombre_metodo,
                    "df": df_resultado, "firma": firma,
                }
                st.session_state["integracion_confirmada"] = False
                rerun_fragmento()
            except Exception as exc:
                progreso.empty()
                st.error(f"No se completó la integración: {exc}")
                _guardar_historial({
                    "id": uuid.uuid4().hex,
                    "nombre": nombre_operacion.strip() or "Integración de datos",
                    "fecha": datetime.now().astimezone().isoformat(timespec="seconds"),
                    "cantidad_archivos": len(fuentes), "filas_resultantes": 0,
                    "metodo": metodo, "estado": "Error", "archivos": [fuente["nombre"] for fuente in fuentes],
                    "error": str(exc)[:500],
                })

        resultado = st.session_state.get("integracion_resultado")
        if resultado and resultado.get("firma") == firma:
            _vista_previa(resultado)
        _mostrar_historial()
