"""Dashboard reorganizado por categorías; conserva el catálogo y las métricas existentes."""
from __future__ import annotations

import time

import streamlit as st
import pandas as pd
import altair as alt

from core import metricas as mt
from core.actualizacion_sql import fuente_tabla_sql
from core.carga import ROLES, detectar_mapeo, normalizar, resolver_columnas_venta
from core.dashboard_datos import (columnas_coincidentes, combinar_fuentes,
                                  indicadores_stock_proyectado, preparar_sugerencias_dashboard)
from core.estado import CLAVES_FILTRO, SIN_ASIGNAR, guardar_estado_persistente, obtener_mapeo, registrar_fuente
from core.medicion_lectura import formatear_metricas, medir_dataframe
from ui import catalogo_graficos as cg
from ui import forecasting as forecasting_ui
from ui import graficos as gf
from ui import reporte_ejecutivo as reporte_ejecutivo_ui
from ui.estilos import (
    aviso, espacio, estado_vacio, fila_kpis, mostrar_df, rerun_fragmento,
    tarjeta, titulo_seccion,
)
from ui.lectura_cache import (
    contar_registros_cacheados,
    invalidar_cache_lectura,
    listar_esquemas_cacheados,
    listar_tablas_cacheadas,
)

FILTROS = (
    ("procedencia", "Procedencia", "f_proc"),
    ("grupo", "Grupo / Familia", "f_grupo"),
    ("proveedor", "Proveedor", "f_prov"),
)

MAX_ENTRADAS_CACHE_DASHBOARD = 12

CATEGORIAS = {
    "Resumen": "Visión ejecutiva del inventario, disponibilidad y comportamiento general.",
    "Ventas": "Evolución histórica disponible y distribución de tendencias por artículo.",
    "Inventario": "Estado de existencias, procedencia, composición por grupos y artículos que requieren atención.",
    "Compras": "Prioridades de reposición y tiempos de abastecimiento según los campos configurados.",
    "Proveedores": "Comparación de tiempos de entrega por proveedor y puntos de atención del abastecimiento.",
    "Finanzas": "Valor estimado del inventario por grupo y principales indicadores monetarios disponibles.",
}
PRESENTACION = "Presentación"

ROLES_CATEGORIA = {
    "Resumen": ("stock", "costo", "minimo", "maximo", "sugerido", "leadtime", "procedencia", "fecha_venta", "unidades_venta"),
    "Ventas": ("codigo", "descripcion", "tendencia", "fecha_venta", "unidades_venta", "venta_prom"),
    "Inventario": ("stock", "minimo", "maximo", "grupo", "costo", "procedencia", "similar", "codigo", "descripcion"),
    "Compras": ("stock", "minimo", "maximo", "sugerido", "costo", "leadtime", "proveedor", "procedencia", "valor_compra"),
    "Proveedores": ("proveedor", "leadtime", "pais", "procedencia"),
    "Finanzas": ("stock", "costo", "grupo", "sugerido", "precio_venta"),
}


def _clave_cache_estado(df, m: dict) -> tuple:
    roles = ("stock", "minimo", "maximo", "transito")
    alcance = _alcance_dataframe_dashboard(df)
    return (
        _propietario_cache_dashboard(), alcance[0], tuple((rol, m.get(rol)) for rol in roles),
        bool(st.session_state.get("cfg_transito_stock", False)),
    )


def _clave_cache_kpis(df, m: dict) -> tuple:
    roles = ("stock", "minimo", "maximo", "transito", "costo", "sugerido", "leadtime")
    alcance = _alcance_dataframe_dashboard(df)
    return (
        _propietario_cache_dashboard(), alcance[0], tuple((rol, m.get(rol)) for rol in roles),
        bool(st.session_state.get("cfg_transito_stock", False)),
    )


def _propietario_cache_dashboard() -> tuple:
    return (
        st.session_state.get("_auth_usuario_id"),
        st.session_state.get("_auth_empresa_id"),
    )


def _fuente_dashboard_estable(df) -> bool:
    if df is st.session_state.get("df") or df is st.session_state.get("proy_resultado"):
        return True
    fuentes = st.session_state.get("df_fuentes")
    return isinstance(fuentes, dict) and any(
        isinstance(info, dict) and info.get("df") is df for info in fuentes.values()
    )


def _alcance_dataframe_dashboard(df) -> tuple[tuple, object, bool]:
    """Devuelve un alcance estable sin inspeccionar el contenido completo del DataFrame."""
    filtro = st.session_state.get("_dashboard_filtro_scope")
    if isinstance(filtro, dict) and filtro.get("filtrado") is df:
        fuente = filtro["fuente"]
        return (
            ("filtros", id(fuente), filtro["seleccion"]),
            fuente,
            _fuente_dashboard_estable(fuente),
        )
    return (("dataframe", id(df)), df, _fuente_dashboard_estable(df))


def _cache_dashboard_obtener(cache: dict, clave: tuple, referencia, calcular):
    entrada = cache.get(clave)
    if isinstance(entrada, tuple) and len(entrada) == 2 and entrada[0] is referencia:
        return entrada[1]
    valor = calcular()
    cache[clave] = (referencia, valor)
    while len(cache) > MAX_ENTRADAS_CACHE_DASHBOARD:
        cache.pop(next(iter(cache)))
    return valor


def _iniciar_cache_dashboard() -> None:
    cache = st.session_state.setdefault("_dashboard_cache_persistente", {})
    for clave in ("estado_stock", "kpis", "valores_unicos"):
        if not isinstance(cache.get(clave), dict):
            cache[clave] = {}
    fuentes_activas = [st.session_state.get("df"), st.session_state.get("proy_resultado")]
    fuentes = st.session_state.get("df_fuentes")
    if isinstance(fuentes, dict):
        fuentes_activas.extend(
            info.get("df") for info in fuentes.values() if isinstance(info, dict)
        )
    propietario = _propietario_cache_dashboard()
    for valores in cache.values():
        if not isinstance(valores, dict):
            continue
        for clave, entrada in list(valores.items()):
            referencia = entrada[0] if isinstance(entrada, tuple) and entrada else None
            if (not isinstance(clave, tuple) or not clave or clave[0] != propietario
                    or not any(referencia is fuente for fuente in fuentes_activas)):
                valores.pop(clave, None)
    # Las uniones y DataFrames filtrados pueden ser grandes: se limitan a un rerun.
    st.session_state["_dashboard_cache_rerun"] = {
        "fuentes_integradas": {}, "fuentes_filtradas": {},
    }
    st.session_state["_dashboard_filtro_scope"] = None


def _estado_dashboard(df, m):
    _, referencia, persistente = _alcance_dataframe_dashboard(df)
    clave = _clave_cache_estado(df, m)
    if persistente:
        estados = st.session_state.setdefault("_dashboard_cache_persistente", {}).setdefault("estado_stock", {})
    else:
        estados = st.session_state.setdefault("_dashboard_cache_rerun", {}).setdefault("estado_stock", {})
    return _cache_dashboard_obtener(estados, clave, referencia, lambda: mt.estado_stock(df, m))


def _kpis_dashboard(df, m, estado):
    _, referencia, persistente = _alcance_dataframe_dashboard(df)
    clave = _clave_cache_kpis(df, m)
    if persistente:
        kpis = st.session_state.setdefault("_dashboard_cache_persistente", {}).setdefault("kpis", {})
    else:
        kpis = st.session_state.setdefault("_dashboard_cache_rerun", {}).setdefault("kpis", {})
    return _cache_dashboard_obtener(kpis, clave, referencia, lambda: mt.calcular_kpis(df, m, estado))


def _opciones_unicas_dashboard(df, columna: str) -> list[str]:
    persistente = _fuente_dashboard_estable(df)
    if persistente:
        valores = st.session_state.setdefault("_dashboard_cache_persistente", {}).setdefault("valores_unicos", {})
    else:
        valores = st.session_state.setdefault("_dashboard_cache_rerun", {}).setdefault("valores_unicos", {})
    clave = (_propietario_cache_dashboard(), id(df), columna)
    return _cache_dashboard_obtener(
        valores, clave, df,
        lambda: sorted({str(valor) for valor in pd.unique(df[columna].dropna())}),
    )


def _coincide_seleccion_textual(serie: pd.Series, seleccion: list[str]) -> pd.Series:
    dtype = serie.dtype
    if isinstance(dtype, pd.StringDtype):
        return serie.isin(seleccion)
    if pd.api.types.is_object_dtype(dtype):
        tipo_inferido = pd.api.types.infer_dtype(serie.array, skipna=True)
        if tipo_inferido in ("string", "unicode"):
            return serie.isin(seleccion)
    if isinstance(dtype, pd.CategoricalDtype) and all(
        isinstance(valor, str) for valor in dtype.categories
    ):
        return serie.isin(seleccion)
    return serie.astype(str).isin(seleccion)


def _slug(texto: str) -> str:
    return normalizar(texto)


def _fuentes_registradas() -> dict[str, dict]:
    fuentes = st.session_state.get("df_fuentes")
    if not isinstance(fuentes, dict):
        return {}
    return {nombre: fuente for nombre, fuente in fuentes.items()
            if isinstance(nombre, str) and isinstance(fuente, dict)
            and isinstance(fuente.get("df"), pd.DataFrame) and not fuente["df"].empty}


def _resultado_proyectado() -> pd.DataFrame | None:
    resultado = st.session_state.get("proy_resultado")
    return resultado if isinstance(resultado, pd.DataFrame) and not resultado.empty else None


def _mapa_integrado(df, m_base: dict, m_adicional: dict, columnas_adicionales: dict[str, str]) -> dict:
    mapeo = detectar_mapeo(list(df.columns))
    for rol, columna in m_base.items():
        if columna and columna in df.columns:
            mapeo[rol] = columna
    for rol, columna in m_adicional.items():
        integrada = columnas_adicionales.get(columna, columna) if columna else None
        if (not mapeo.get(rol) or mapeo[rol] not in df.columns) and integrada in df.columns:
            mapeo[rol] = integrada
    return mapeo


def _combinar_fuentes_cache(df_base, df_manual, llave_base: str, llave_manual: str):
    cache = st.session_state.setdefault("_dashboard_cache_rerun", {})
    uniones = cache.setdefault("fuentes_integradas", {})
    clave = (_propietario_cache_dashboard(), id(df_base), id(df_manual), llave_base, llave_manual)
    entrada = uniones.get(clave)
    if entrada and entrada[0] is df_base and entrada[1] is df_manual:
        return entrada[2]
    resultado = combinar_fuentes(df_base, df_manual, llave_base, llave_manual)
    uniones[clave] = (df_base, df_manual, resultado)
    return resultado


def _columna_importe_compra(columnas) -> str | None:
    nombres_directos = {
        "importe_compra", "importe_total_compra", "monto_compra", "monto_total_compra",
        "valor_compra", "valor_total_compra", "total_compra", "total_compras",
        "importe_total", "monto_total", "valor_total", "precio_total", "purchase_amount",
        "purchase_total", "subtotal",
    }
    palabras_importe = {"importe", "monto", "valor", "total", "amount", "subtotal"}
    for columna in columnas:
        nombre = _slug(columna)
        if nombre in nombres_directos:
            return columna
        if ("compra" in nombre or "purchase" in nombre) and any(
            palabra in nombre for palabra in palabras_importe
        ):
            return columna
    return None


def _serie_monetaria(serie: pd.Series) -> pd.Series:
    """Convierte valores numéricos o importes con símbolos/separadores habituales."""
    if (pd.api.types.is_numeric_dtype(serie.dtype)
            and not pd.api.types.is_bool_dtype(serie.dtype)
            and not pd.api.types.is_complex_dtype(serie.dtype)):
        return pd.to_numeric(serie, errors="coerce").astype("float64")

    def convertir(valor):
        if pd.isna(valor):
            return float("nan")
        texto = "".join(caracter for caracter in str(valor).strip() if caracter.isdigit() or caracter in ",.-")
        if not texto or texto in {"-", ".", ","}:
            return float("nan")
        if "," in texto and "." in texto:
            if texto.rfind(",") > texto.rfind("."):
                texto = texto.replace(".", "").replace(",", ".")
            else:
                texto = texto.replace(",", "")
        elif "," in texto:
            decimales = texto.rsplit(",", 1)[-1]
            texto = texto.replace(",", ".") if len(decimales) in (1, 2) else texto.replace(",", "")
        try:
            return float(texto)
        except ValueError:
            return float("nan")

    return serie.map(convertir)


def _datos_valor_compras_proveedor(df: pd.DataFrame, m: dict) -> tuple[pd.DataFrame, str]:
    proveedor = m.get("proveedor")
    if not proveedor or proveedor not in df.columns:
        return pd.DataFrame(), ""

    importe = m.get("valor_compra")
    if importe not in df.columns:
        importe = _columna_importe_compra(df.columns)
    if importe in df.columns:
        valores = _serie_monetaria(df[importe])
        origen = f"Importe registrado en «{importe}»"
    else:
        costo = m.get("costo")
        cantidad = m.get("compra") or m.get("sugerido")
        if not cantidad or cantidad not in df.columns or not costo or costo not in df.columns:
            return pd.DataFrame(), ""
        valores = _serie_monetaria(df[cantidad]) * _serie_monetaria(df[costo])
        etiqueta_cantidad = "compras abiertas" if cantidad == m.get("compra") else "compra sugerida"
        origen = f"Estimado: {etiqueta_cantidad} × costo unitario"

    datos = pd.DataFrame({
        "Proveedor": df[proveedor].astype("string").fillna("").str.strip().replace("", "Proveedor sin asignar"),
        "Valor": valores,
    })
    datos = datos.loc[datos["Valor"].notna() & datos["Valor"].gt(0)]
    if datos.empty:
        return pd.DataFrame(), origen
    resumen = datos.groupby("Proveedor", as_index=False, dropna=False)["Valor"].sum()
    total = float(resumen["Valor"].sum())
    if total <= 0:
        return pd.DataFrame(), origen
    resumen["Participacion"] = resumen["Valor"] / total
    return resumen.sort_values("Valor", ascending=False).reset_index(drop=True), origen


def _filtrar_fuente_categoria(df, m):
    cache = st.session_state.setdefault("_dashboard_cache_rerun", {})
    filtrados = cache.setdefault("fuentes_filtradas", {})
    filtros = []
    for rol, clave in (("procedencia", "f_proc"), ("grupo", "f_grupo"), ("proveedor", "f_prov")):
        seleccion = st.session_state.get(clave) or []
        if not isinstance(seleccion, (list, tuple, set, frozenset)):
            seleccion = [seleccion]
        columna = m.get(rol)
        filtros.append((rol, columna, tuple(sorted(str(valor) for valor in seleccion))))
    clave_cache = (_propietario_cache_dashboard(), id(df), tuple(filtros))
    entrada = filtrados.get(clave_cache)
    if entrada and entrada[0] is df:
        return entrada[1]

    filtrado = df
    for rol, clave in (("procedencia", "f_proc"), ("grupo", "f_grupo"), ("proveedor", "f_prov")):
        columna, seleccion = m.get(rol), st.session_state.get(clave) or []
        if not isinstance(seleccion, (list, tuple, set, frozenset)):
            seleccion = [seleccion]
        if columna and columna in filtrado.columns and seleccion:
            filtrado = filtrado[_coincide_seleccion_textual(filtrado[columna], seleccion)]
    filtrados[clave_cache] = (df, filtrado)
    return filtrado


def _ya_filtrado_globalmente(df_categoria, df_filtrado, m_categoria, m_global) -> bool:
    roles_filtro = ("procedencia", "grupo", "proveedor")
    return df_categoria is df_filtrado and all(
        m_categoria.get(rol) == m_global.get(rol) for rol in roles_filtro
    )


def _selector_sql_categoria(categoria: str, clave_fuente: str) -> None:
    slug = _slug(categoria)
    motores = list(st.session_state.get("bd_engines", {}).keys())
    if not motores:
        st.caption("Conecta una base de datos en Configuraciones para elegir tablas SQL.")
        return
    if not st.checkbox("Elegir una tabla de una base de datos conectada", key=f"dash_sql_seleccion_{slug}"):
        return

    clave_motor = f"dash_sql_motor_{slug}"
    if st.session_state.get(clave_motor) not in motores:
        st.session_state[clave_motor] = motores[0]
    motor = st.selectbox("Conexión", motores, key=clave_motor)
    engine = st.session_state["bd_engines"][motor]
    from database.consultas import MAX_FILAS_ANALISIS, consultar_pagina

    if st.button("Actualizar tablas desde la base", key=f"dash_sql_refresh_{slug}"):
        invalidar_cache_lectura()

    try:
        esquemas = listar_esquemas_cacheados(engine, motor)
    except Exception as exc:
        st.toast(f"No se pudieron consultar los esquemas: {str(exc)[:300]}", icon="⚠️")
        return
    opciones_esquema = ["(predeterminado)"] + esquemas
    clave_esquema = f"dash_sql_esquema_{slug}"
    if st.session_state.get(clave_esquema) not in opciones_esquema:
        st.session_state[clave_esquema] = opciones_esquema[0]
    esquema_seleccionado = st.selectbox("Esquema", opciones_esquema, key=clave_esquema)
    esquema = None if esquema_seleccionado == "(predeterminado)" else esquema_seleccionado
    try:
        tablas = listar_tablas_cacheadas(engine, esquema, motor)
    except Exception as exc:
        st.toast(f"No se pudieron consultar las tablas: {str(exc)[:300]}", icon="⚠️")
        return
    if not tablas:
        st.info("No hay tablas o vistas en el esquema seleccionado.")
        return
    clave_tabla = f"dash_sql_tabla_{slug}"
    if st.session_state.get(clave_tabla) not in tablas:
        st.session_state[clave_tabla] = tablas[0]
    tabla = st.selectbox("Tabla o vista", tablas, key=clave_tabla)
    try:
        total = contar_registros_cacheados(engine, tabla, esquema, motor=motor)
    except Exception as exc:
        st.toast(f"No se pudo contar la tabla seleccionada: {str(exc)[:300]}", icon="⚠️")
        return
    if total > MAX_FILAS_ANALISIS:
        st.warning(f"La tabla tiene {total:,} filas; para proteger memoria se cargarán hasta {MAX_FILAS_ANALISIS:,}.")
    if total == 0:
        st.info("La tabla no contiene registros para analizar.")
        return
    if st.button("Cargar tabla en la selección manual", key=f"dash_sql_cargar_{slug}"):
        try:
            inicio = time.perf_counter()
            with st.spinner("Cargando la tabla para el Dashboard..."):
                df_sql = consultar_pagina(engine, tabla, esquema, 1, min(total, MAX_FILAS_ANALISIS))
            metricas = medir_dataframe(df_sql)
            metricas["consulta_s"] = time.perf_counter() - inicio
            metricas["total_s"] = metricas["consulta_s"]
            nombre_tabla = f"{esquema}.{tabla}" if esquema else tabla
            nombre_fuente = f"{motor} · {nombre_tabla}"
            metricas["fuente"] = nombre_fuente
            especificacion = fuente_tabla_sql(motor, tabla, esquema, pagina=1, tamano=MAX_FILAS_ANALISIS)
            registrar_fuente(df_sql, nombre_fuente, f"sql:{motor}", nombre_fuente, especificacion)
            st.session_state[f"dash_fuente_metricas_{slug}"] = metricas
            st.session_state[clave_fuente] = nombre_fuente
            guardar_estado_persistente()
            rerun_fragmento()
        except Exception as exc:
            st.toast(f"No se pudo cargar la tabla: {str(exc)[:400]}", icon="⚠️")
    metricas = st.session_state.get(f"dash_fuente_metricas_{slug}")
    nombre_actual = f"{motor} · {esquema + '.' if esquema else ''}{tabla}"
    if metricas and metricas.get("fuente") == nombre_actual:
        st.caption("Medición de lectura: " + formatear_metricas(metricas))


def _selector_excel_categoria(categoria: str, clave_fuente: str) -> None:
    contenido = st.session_state.get("archivo_bytes")
    hojas = st.session_state.get("hojas") or []
    nombre = st.session_state.get("archivo_nombre")
    if not contenido or not hojas or not nombre:
        return
    slug = _slug(categoria)
    clave_hoja = f"dash_excel_hoja_{slug}"
    if st.session_state.get(clave_hoja) not in hojas:
        st.session_state[clave_hoja] = hojas[0]
    hoja = st.selectbox("Hoja del archivo Excel", hojas, key=clave_hoja)
    if st.button("Agregar esta hoja a las fuentes manuales", key=f"dash_excel_cargar_{slug}"):
        try:
            from core.carga import leer_archivo
            metricas = {}
            with st.spinner("Leyendo la hoja seleccionada..."):
                df_hoja = leer_archivo(
                    contenido, nombre, hoja, int(st.session_state.get("fila_enc", 1)), metricas=metricas,
                )
            nombre_fuente = f"{nombre} · {hoja}"
            metricas["fuente"] = nombre_fuente
            clave = f"Excel · {nombre_fuente}"
            registrar_fuente(df_hoja, nombre_fuente, "archivo", clave)
            st.session_state[f"dash_excel_metricas_{slug}"] = metricas
            st.session_state[clave_fuente] = clave
            guardar_estado_persistente()
            rerun_fragmento()
        except Exception as exc:
            st.toast(f"No se pudo agregar la hoja: {str(exc)[:400]}", icon="⚠️")
    metricas = st.session_state.get(f"dash_excel_metricas_{slug}")
    if metricas and metricas.get("fuente") == f"{nombre} · {hoja}":
        st.caption("Medición de lectura: " + formatear_metricas(metricas))


def _seleccion_manual(categoria: str, df_base, df_activo, m_activo: dict):
    """Devuelve la fuente y el mapeo para una categoría; la fuente automática es la opción inicial."""
    slug = _slug(categoria)
    clave_fuente = f"dash_fuente_{slug}"
    with st.expander(f"Selección Manual de los Datos · {categoria}", expanded=False):
        titulo_seccion("Fuente de datos", "Elige una hoja, CSV o tabla registrada desde Datos lineal.")
        _selector_excel_categoria(categoria, clave_fuente)
        _selector_sql_categoria(categoria, clave_fuente)
        fuentes = _fuentes_registradas()
        etiquetas = {"Datos automáticos": "Datos automáticos (fuente activa)"}
        opciones = ["Datos automáticos"]
        for clave, fuente in fuentes.items():
            if clave not in opciones:
                opciones.append(clave)
                etiquetas[clave] = f"{clave} · {len(fuente['df']):,} filas"
        if st.session_state.get(clave_fuente) not in opciones:
            st.session_state[clave_fuente] = opciones[0]
        seleccion = st.selectbox("Tabla para esta categoría", opciones, key=clave_fuente,
                                 format_func=lambda valor: etiquetas.get(valor, valor),
                                 on_change=guardar_estado_persistente)
        if seleccion == "Datos automáticos":
            return df_activo, m_activo

        fuente = fuentes[seleccion]
        df_manual = fuente["df"]
        m_manual = detectar_mapeo(list(df_manual.columns))
        integrar_key = f"dash_integrar_{slug}_{_slug(seleccion)}"
        integrar = st.checkbox("Relacionar con los datos automáticos", key=integrar_key,
                               on_change=guardar_estado_persistente,
                               help="Une la tabla elegida a los datos activos por una llave. Se rechazan llaves duplicadas en la tabla adicional para evitar inflar los resultados.")
        df_categoria = df_manual
        m_categoria = m_manual

        if integrar:
            comunes = columnas_coincidentes(df_base, df_manual)
            llaves_base = list(df_base.columns)
            llaves_manual = list(df_manual.columns)
            coincidencia = comunes[0] if comunes else (llaves_base[0], llaves_manual[0])
            kbase = f"dash_llave_base_{slug}_{_slug(seleccion)}"
            kadicional = f"dash_llave_adicional_{slug}_{_slug(seleccion)}"
            if st.session_state.get(kbase) not in llaves_base:
                st.session_state[kbase] = coincidencia[0]
            if st.session_state.get(kadicional) not in llaves_manual:
                st.session_state[kadicional] = coincidencia[1]
            a, b = st.columns(2)
            llave_base = a.selectbox("Llave en datos automáticos", llaves_base, key=kbase,
                                     on_change=guardar_estado_persistente)
            llave_adicional = b.selectbox("Llave en tabla elegida", llaves_manual, key=kadicional,
                                          on_change=guardar_estado_persistente)
            try:
                df_categoria, nombres_integrados = _combinar_fuentes_cache(
                    df_base, df_manual, llave_base, llave_adicional,
                )
                m_categoria = _mapa_integrado(df_categoria, m_activo, m_manual, nombres_integrados)
                st.caption(f"Unión válida: {len(df_categoria):,} filas; las filas automáticas se conservan.")
            except (ValueError, KeyError, TypeError) as exc:
                st.toast(f"No se integraron las fuentes: {exc} La categoría analizará la tabla elegida por separado.",
                         icon="⚠️")

        mapeables = [SIN_ASIGNAR] + list(df_categoria.columns)
        titulo_seccion("Mapeo para esta categoría", "Ajusta los campos si la detección automática no coincide.")
        roles = ROLES_CATEGORIA[categoria]
        for inicio in range(0, len(roles), 3):
            columnas_ui = st.columns(3, gap="small")
            for col_ui, rol in zip(columnas_ui, roles[inicio:inicio + 3]):
                widget_key = f"dash_map_{slug}_{_slug(seleccion)}_{rol}"
                if rol == "valor_compra" and not m_categoria.get(rol):
                    m_categoria[rol] = _columna_importe_compra(df_categoria.columns)
                valor_inicial = m_categoria.get(rol) or SIN_ASIGNAR
                if st.session_state.get(widget_key) not in mapeables:
                    st.session_state[widget_key] = valor_inicial
                etiqueta = ROLES[rol][0] if rol in ROLES else "Importe total de compra (opcional)"
                asignacion = col_ui.selectbox(etiqueta, mapeables, key=widget_key,
                                              on_change=guardar_estado_persistente)
                m_categoria[rol] = None if asignacion == SIN_ASIGNAR else asignacion

        if categoria in ("Resumen", "Ventas"):
            columnas_ventas = [SIN_ASIGNAR] + list(df_categoria.columns)
            for rol, etiqueta in (("_ventas_ultimo", "Último mes de ventas (M.12)"),
                                  ("_ventas_actual", "Mes de venta actual (M.1)")):
                widget_key = f"dash_map_{slug}_{_slug(seleccion)}{rol}"
                if st.session_state.get(widget_key) not in columnas_ventas:
                    st.session_state[widget_key] = SIN_ASIGNAR
                valor = st.selectbox(etiqueta, columnas_ventas, key=widget_key,
                                     on_change=guardar_estado_persistente)
                m_categoria[rol] = None if valor == SIN_ASIGNAR else valor

    return df_categoria, m_categoria


def _datos_categoria_presentacion(categoria: str, df_base, df_activo, m_activo: dict):
    """Resuelve la selección guardada sin renderizar los controles de categorías ocultas."""
    slug = _slug(categoria)
    fuentes = _fuentes_registradas()
    seleccion = st.session_state.get(f"dash_fuente_{slug}", "Datos automáticos")
    if seleccion == "Datos automáticos" or seleccion not in fuentes:
        return df_activo, m_activo

    fuente = fuentes[seleccion]
    df_categoria = fuente["df"]
    m_categoria = detectar_mapeo(list(df_categoria.columns))
    integrar_key = f"dash_integrar_{slug}_{_slug(seleccion)}"
    if st.session_state.get(integrar_key) and df_base is not None and not df_base.empty:
        comunes = columnas_coincidentes(df_base, df_categoria)
        llaves_base, llaves_manual = list(df_base.columns), list(df_categoria.columns)
        if llaves_base and llaves_manual:
            coincidencia = comunes[0] if comunes else (llaves_base[0], llaves_manual[0])
            llave_base = st.session_state.get(
                f"dash_llave_base_{slug}_{_slug(seleccion)}", coincidencia[0],
            )
            llave_manual = st.session_state.get(
                f"dash_llave_adicional_{slug}_{_slug(seleccion)}", coincidencia[1],
            )
            if llave_base not in llaves_base:
                llave_base = coincidencia[0]
            if llave_manual not in llaves_manual:
                llave_manual = coincidencia[1]
            try:
                df_categoria, nombres = _combinar_fuentes_cache(
                    df_base, df_categoria, llave_base, llave_manual,
                )
                m_categoria = _mapa_integrado(
                    df_categoria, m_activo, m_categoria, nombres,
                )
            except (ValueError, KeyError, TypeError):
                df_categoria = fuente["df"]
                m_categoria = detectar_mapeo(list(df_categoria.columns))

    for rol in ROLES_CATEGORIA[categoria]:
        clave = f"dash_map_{slug}_{_slug(seleccion)}_{rol}"
        if clave in st.session_state:
            columna = st.session_state[clave]
            m_categoria[rol] = columna if columna in df_categoria.columns else None
    for rol in ("_ventas_ultimo", "_ventas_actual"):
        clave = f"dash_map_{slug}_{_slug(seleccion)}{rol}"
        valor = st.session_state.get(clave, SIN_ASIGNAR)
        m_categoria[rol] = valor if valor in df_categoria.columns else None
    return df_categoria, m_categoria


def _datos_indicadores_stock(df_base, df_activo, m_activo):
    """Resuelve la fuente seleccionada en Inventario para los KPIs globales de stock."""
    categoria = "Inventario"
    slug = _slug(categoria)
    seleccion = st.session_state.get(f"dash_fuente_{slug}", "Datos automáticos")
    if seleccion == "Datos automáticos":
        return df_activo, m_activo, len(df_base), "Datos automáticos (fuente activa)"

    fuente = _fuentes_registradas().get(seleccion)
    if fuente is None:
        return df_activo, m_activo, len(df_base), "Datos automáticos (fuente activa)"

    df_manual = fuente["df"]
    df_kpis = df_manual
    m_kpis = detectar_mapeo(list(df_manual.columns))
    integrar_key = f"dash_integrar_{slug}_{_slug(seleccion)}"
    if st.session_state.get(integrar_key) and df_base is not None and not df_base.empty:
        comunes = columnas_coincidentes(df_base, df_manual)
        llaves_base, llaves_manual = list(df_base.columns), list(df_manual.columns)
        if llaves_base and llaves_manual:
            coincidencia = comunes[0] if comunes else (llaves_base[0], llaves_manual[0])
            kbase = f"dash_llave_base_{slug}_{_slug(seleccion)}"
            kadicional = f"dash_llave_adicional_{slug}_{_slug(seleccion)}"
            llave_base = st.session_state.get(kbase)
            llave_manual = st.session_state.get(kadicional)
            if llave_base not in llaves_base:
                llave_base = coincidencia[0]
            if llave_manual not in llaves_manual:
                llave_manual = coincidencia[1]
            try:
                df_kpis, nombres = _combinar_fuentes_cache(
                    df_base, df_manual, llave_base, llave_manual,
                )
                m_kpis = _mapa_integrado(df_kpis, m_activo, m_kpis, nombres)
            except (ValueError, KeyError, TypeError):
                df_kpis = df_manual
                m_kpis = detectar_mapeo(list(df_manual.columns))

    for rol in ROLES_CATEGORIA[categoria]:
        clave_mapeo = f"dash_map_{slug}_{_slug(seleccion)}_{rol}"
        if clave_mapeo not in st.session_state:
            continue
        columna = st.session_state[clave_mapeo]
        m_kpis[rol] = columna if columna in df_kpis.columns else None

    total = len(df_kpis)
    filtrado = _filtrar_fuente_categoria(df_kpis, m_kpis)
    nombre = fuente.get("nombre", seleccion)
    return filtrado, m_kpis, total, nombre


def _compacto(v: float) -> str:
    a = abs(v)
    if a >= 1e9: return f"{v / 1e9:,.2f}B"
    if a >= 1e6: return f"{v / 1e6:,.2f}M"
    if a >= 1e4: return f"{v / 1e3:,.1f}K"
    return f"{v:,.0f}"


def _pct(parte: int | None, total: int) -> str:
    return "" if parte is None or not total else f"{parte / total:.1%} del total"


def _moneda_segura(moneda) -> str:
    if not isinstance(moneda, str) or not moneda.strip() or moneda.strip().lower() in {"none", "null"}:
        return "US$"
    return moneda.strip()


def _datos_graficos_abc(df: pd.DataFrame, columnas_ventas: list[str]) -> dict | None:
    """Resume artículos, valor disponible y ventas históricas por clase ABC de Proyectado."""
    if df is None or df.empty or "Categoría ABC" not in df.columns:
        return None

    firma = (
        _propietario_cache_dashboard(), id(df), len(df),
        tuple(map(str, df.columns)), tuple(map(str, df.dtypes)),
    )
    columnas = tuple(columna for columna in columnas_ventas if columna in df.columns)
    return _datos_graficos_abc_cache(firma, df, columnas)


@st.cache_data(show_spinner=False, ttl=300, max_entries=12)
def _datos_graficos_abc_cache(firma: tuple, _df: pd.DataFrame, columnas: tuple[str, ...]) -> dict:
    df = _df

    def normalizar_clase(valor) -> str:
        texto = _slug(str(valor)) if pd.notna(valor) else ""
        for clase in ("a", "b", "c"):
            if texto == clase or texto.startswith(f"{clase}_") or texto.endswith(f"_{clase}"):
                return clase.upper()
        return "Sin clasificación"

    categorias = df["Categoría ABC"].map(normalizar_clase)
    articulos = (pd.DataFrame({"Categoría ABC": categorias})
                 .groupby("Categoría ABC", as_index=False, sort=False)
                 .size().rename(columns={"size": "Artículos"}))

    stock_col = next((col for col in ("Stock considerado", "Stock actual", "Disponibilidad proyectada")
                      if col in df.columns), None)
    valores = pd.DataFrame(columns=["Categoría ABC", "Valor"])
    if stock_col and "Costo unitario" in df.columns:
        stock = pd.to_numeric(df[stock_col], errors="coerce").fillna(0).clip(lower=0)
        costo = pd.to_numeric(df["Costo unitario"], errors="coerce").fillna(0).clip(lower=0)
        inventario = pd.DataFrame({"Categoría ABC": categorias, "Valor": stock * costo})
        valores = (inventario.groupby("Categoría ABC", as_index=False, sort=False)["Valor"]
                   .sum().loc[lambda resumen: resumen["Valor"] > 0].reset_index(drop=True))

    tendencia = pd.DataFrame(columns=["Mes", "Categoría ABC", "Ventas", "Participación"])
    if columnas:
        historico = pd.DataFrame({"Categoría ABC": categorias})
        for columna in columnas:
            historico[columna] = pd.to_numeric(df[columna], errors="coerce").fillna(0).clip(lower=0)
        ventas_abc = historico.groupby("Categoría ABC", sort=False)[list(columnas)].sum()
        tendencia = ventas_abc.reset_index().melt(
            id_vars="Categoría ABC", value_vars=columnas, var_name="Mes", value_name="Ventas",
        )
        totales = tendencia.groupby("Mes")["Ventas"].transform("sum")
        tendencia["Participación"] = tendencia["Ventas"].div(totales.where(totales > 0, 1))

    return {"articulos": articulos, "valores": valores, "tendencia": tendencia, "meses": list(columnas)}


def _limpiar_filtros() -> None:
    for clave in CLAVES_FILTRO:
        st.session_state[clave] = []


def _vista_vacia() -> None:
    fila_kpis([
        dict(titulo="SKUs analizados", valor="—", detalle="Sin datos", icono="📦", tono="indigo"),
        dict(titulo="Valor de inventario", valor="—", detalle="Stock × costo", icono="💰", tono="cielo"),
        dict(titulo="En rotura", valor="—", detalle="Stock en cero", icono="🚨", tono="rojo"),
        dict(titulo="Bajo mínimo", valor="—", detalle="Requieren reposición", icono="⚠️", tono="ambar"),
        dict(titulo="Compra sugerida", valor="—", detalle="Valor estimado", icono="🛒", tono="verde"),
        dict(titulo="Lead time prom.", valor="—", detalle="Días", icono="⏱️", tono="violeta"),
    ])
    espacio(10)
    with tarjeta("vacio"):
        estado_vacio("📊", "Aún no hay datos cargados",
                     "Importa un Excel o CSV, o conecta una base de datos desde «Datos lineal» para comenzar el análisis.")


def _render_vendedores() -> None:
    try:
        from ui.vendedores import render_dashboard

        render_dashboard()
    except Exception as exc:
        st.warning(f"No se pudo preparar el Dashboard de Vendedores: {str(exc)[:400]}")


def _pestana_vendedores_sola() -> None:
    st.markdown("### Centro de análisis")
    st.caption("El análisis de Vendedores y Proveedores utiliza fuentes independientes del inventario.")
    pestaña = st.tabs(["Vendedores"], key="categorias_dashboard_vendedores")[0]
    with pestaña:
        _render_vendedores()


def _filtros(df, m):
    filtrado = df
    seleccion_filtros = []
    with tarjeta("filtros"):
        cols = st.columns([1, 1, 1, 0.7], gap="medium")
        for col_ui, (rol, etiqueta, clave) in zip(cols, FILTROS):
            col = m.get(rol)
            with col_ui:
                if col and col in df.columns:
                    opciones = _opciones_unicas_dashboard(df, col)
                    st.session_state[clave] = [v for v in st.session_state.get(clave, []) if v in opciones]
                    sel = st.multiselect(etiqueta, opciones, key=clave, placeholder="Todos")
                    seleccion_filtros.append((rol, col, tuple(sorted(str(valor) for valor in sel))))
                    if sel: filtrado = filtrado[_coincide_seleccion_textual(filtrado[col], sel)]
                else:
                    st.session_state[clave] = []
                    seleccion_filtros.append((rol, None, ()))
                    st.multiselect(etiqueta, [], key=clave, disabled=True, placeholder="Sin columna asignada")
        with cols[3]:
            st.caption(f"Mostrando **{len(filtrado):,}** de **{len(df):,}** SKUs")
            st.button("Limpiar filtros", on_click=_limpiar_filtros, key="btn_limpiar_filtros")
    st.session_state["_dashboard_filtro_scope"] = {
        "fuente": df, "filtrado": filtrado, "seleccion": tuple(seleccion_filtros),
    }
    return filtrado


def _kpis(k: dict, total: int, filtrados: int, moneda: str, k_stock: dict | None = None,
          k_compra: dict | None = None) -> None:
    moneda = _moneda_segura(moneda)
    n = k["skus"]
    valor_inv = k.get("valor_inventario")
    k_compra = k if k_compra is None else k_compra
    sug_val, sug_uni = k_compra.get("sugerido_valor"), k_compra.get("sugerido_unidades")
    lead = k.get("lead_prom")
    k_stock = k if k_stock is None else k_stock
    n_stock = k_stock.get("skus", n)
    rotura, bajo_minimo = k_stock.get("rotura"), k_stock.get("bajo_minimo")
    fila_kpis([
        dict(titulo="SKUs analizados", valor=f"{n:,}", detalle=f"de {total:,} en total" if filtrados != total else "en la base cargada", icono="📦", tono="indigo"),
        dict(titulo="Valor de inventario", valor="—" if valor_inv is None else f"{moneda} {_compacto(valor_inv)}", detalle="stock × costo unitario" if valor_inv is not None else "Asigna stock y costo", icono="💰", tono="cielo"),
        dict(titulo="En rotura", valor="—" if rotura is None else f"{rotura:,}", detalle=_pct(rotura, n_stock) or "Asigna la columna de stock", icono="🚨", tono="rojo"),
        dict(titulo="Bajo mínimo", valor="—" if bajo_minimo is None else f"{bajo_minimo:,}", detalle=_pct(bajo_minimo, n_stock) or "Asigna stock y mínimo", icono="⚠️", tono="ambar"),
        dict(titulo="Compra sugerida", valor="—" if sug_val is None else f"{moneda} {_compacto(sug_val)}", detalle="Asigna sugerido y costo" if sug_uni is None else f"{sug_uni:,.0f} unidades", icono="🛒", tono="verde"),
        dict(titulo="Lead time prom.", valor="—" if lead is None else f"{lead:,.0f} d", detalle="promedio de reposición" if lead is not None else "Asigna la columna de lead time", icono="⏱️", tono="violeta"),
    ])


def _grafico(gid: str, df, m, estado, alto: int | None = None,
             granularidad: str | None = None, preferir_fecha: bool = False) -> None:
    g = cg.construir(gid, df, m, estado, alto=alto, granularidad=granularidad,
                     preferir_fecha=preferir_fecha)
    if g.chart is not None and g.datos is not None and not g.datos.empty:
        orientacion = "landscape" if gid in {"ventas", "grupos", "lead", "rotacion"} else "portrait"
        reporte_ejecutivo_ui.registrar_grafico(g.titulo, g.subtitulo, g.chart, g.datos, orientacion)
    if g.chart is None: aviso(g.aviso or "Sin datos para este gráfico")
    else: gf.mostrar(g.chart)


def _tarjeta_grafico(gid: str, titulo: str, subtitulo: str, df, m, estado, key: str,
                     granularidad: str | None = None, preferir_fecha: bool = False,
                     sufijo: str = "") -> None:
    with tarjeta(f"{key}{sufijo}"):
        titulo_seccion(titulo, subtitulo)
        _grafico(gid, df, m, estado, granularidad=granularidad, preferir_fecha=preferir_fecha)


def _tabla_atencion(df, m, estado) -> None:
    titulo_seccion("Productos que requieren atención", "Rotura y bajo mínimo · prioridad por sugerido")
    tabla = mt.atencion(df, m, estado)
    if tabla is not None and not tabla.empty:
        reporte_ejecutivo_ui.registrar_tabla("Productos que requieren atención", tabla, len(tabla))
    if tabla is None:
        aviso("Asigna la columna de stock en Configuraciones")
    elif tabla.empty:
        st.success("Ningún producto en rotura ni bajo mínimo.")
    else:
        config = {}
        if "Nivel vs máx." in tabla.columns:
            config["Nivel vs máx."] = st.column_config.ProgressColumn("Nivel vs máx.", min_value=0, max_value=100, format="%d%%")
        mostrar_df(tabla, hide_index=True, column_config=config, height=min(36 * (len(tabla) + 1) + 3, 560))


def _tabla_sugerencias_proyectadas(key: str = "compras_sugeridas_proyectado") -> None:
    proyectado = _resultado_proyectado()
    if proyectado is None:
        return
    detalle, resumen = preparar_sugerencias_dashboard(proyectado)
    if not detalle.empty:
        reporte_ejecutivo_ui.registrar_tabla("Artículos con compra sugerida", detalle, len(detalle))
    with tarjeta(key):
        titulo_seccion("Artículos con compra sugerida", "Incluye los artículos con necesidad de reposición calculada en Proyectado.")
        if detalle.empty:
            st.caption("El cálculo de Proyectado no encontró cantidades pendientes de compra.")
            return
        columnas = [col for col in (
            "Código", "Descripción", "Stock actual", "Stock mínimo", "Sugerido de compra", "Estado de compra",
        ) if col in detalle.columns]
        mostrar_df(detalle[columnas], hide_index=True,
                   height=min(36 * (len(detalle) + 1) + 3, 560))
        st.caption(f"{len(detalle):,} artículos · {resumen['sugerido_unidades']:,.0f} unidades · "
                   f"Fuente: {st.session_state.get('proy_resultado_fuente', 'Proyectado')}")


def _grafico_valor_compras_proveedor(df: pd.DataFrame, m: dict, moneda: str, sufijo: str = "") -> None:
    moneda = _moneda_segura(moneda)
    with tarjeta(f"compras_valor_proveedor{sufijo}"):
        titulo_seccion(
            "Valor de compras por proveedor",
            "Participación de cada proveedor en el importe total de compra.",
        )
        resumen, origen = _datos_valor_compras_proveedor(df, m)
        if resumen.empty:
            aviso("Asigna Proveedor y un importe de compra, o cantidad de compra junto con costo unitario.")
            return

        resumen = resumen.copy()
        resumen["Porcentaje"] = resumen["Participacion"].map(lambda valor: f"{valor:.1%}")
        resumen["Leyenda"] = resumen.apply(
            lambda fila: f"{fila['Proveedor']} · {fila['Porcentaje']}", axis=1,
        )
        colores = gf.asignar_colores(resumen["Leyenda"])
        chart = alt.Chart(resumen).mark_arc(outerRadius=115).encode(
            theta=alt.Theta("Valor:Q", stack=True),
            color=alt.Color(
                "Leyenda:N",
                scale=alt.Scale(domain=list(colores), range=list(colores.values())),
                legend=alt.Legend(title="Proveedor · participación", orient="bottom", columns=2,
                                  labelLimit=220, columnPadding=16, rowPadding=6),
            ),
            tooltip=[
                alt.Tooltip("Proveedor:N", title="Proveedor"),
                alt.Tooltip("Valor:Q", title=f"Valor ({moneda})", format=",.2f"),
                alt.Tooltip("Participacion:Q", title="Participación", format=".1%"),
            ],
        ).properties(height=340).configure(background="transparent").configure_view(strokeWidth=0)
        reporte_ejecutivo_ui.registrar_grafico(
            "Valor de compras por proveedor",
            "Participación del importe estimado por proveedor",
            chart, resumen, "portrait",
        )
        st.altair_chart(chart, use_container_width=True)
        st.caption(f"Base: {origen}. Los porcentajes se calculan sobre el valor total mostrado.")


def _tarjeta_tendencias(df, m, sufijo: str = "") -> None:
    proyectado = _resultado_proyectado()
    if proyectado is not None and "Tendencia" in proyectado.columns:
        datos = _filtrar_fuente_categoria(
            proyectado, st.session_state.get("proy_resultado_mapeo", {}),
        )
        m_tendencia = {**st.session_state.get("proy_resultado_mapeo", {}), "tendencia": "Tendencia"}
        fuente = st.session_state.get("proy_resultado_fuente", "Proyectado")
    else:
        datos, m_tendencia = df, m
        fuente = "fuente activa"

    columna = m_tendencia.get("tendencia")
    if not columna or columna not in datos.columns:
        with tarjeta(f"ventas_tendencias{sufijo}"):
            titulo_seccion("Tendencia por artículo", "Clasificación según ventas M.12…M.1")
            aviso("Calcula Proyectado con columnas de ventas mensuales para visualizar tendencias por artículo.")
        return

    valores = datos[columna].fillna("Sin datos").astype(str)
    categorias = ["A Alza", "Moderada", "Ventas Bajas"]
    valores_unicos = set(valores)
    if not valores_unicos.intersection(categorias):
        categorias = sorted(valores_unicos)
    elif "Sin datos" in valores_unicos:
        categorias.append("Sin datos")
    clave_filtro = f"dash_tendencias_filtro{sufijo}"
    seleccionadas = st.session_state.get(clave_filtro, categorias)
    st.session_state[clave_filtro] = [c for c in seleccionadas if c in categorias]
    with tarjeta(f"ventas_tendencias{sufijo}"):
        titulo_seccion("Tendencia por artículo", "Filtra los artículos por la dirección de sus ventas mensuales")
        st.multiselect("Categorías de tendencia", categorias, key=clave_filtro,
                       placeholder="Selecciona una o varias categorías")
        vista = datos[valores.isin(st.session_state[clave_filtro])].copy()
        if vista.empty:
            st.info("No hay artículos para las categorías seleccionadas.")
            return
        _grafico("tendencia", vista, {**m_tendencia, "tendencia": columna}, None)
        columnas = [c for c in (
            "Código", "Descripción", columna, "Tendencia (%)", "Venta promedio mensual", "Comentario de tendencia",
        ) if c in vista.columns]
        if columnas:
            mostrar_df(vista[columnas], hide_index=True, height=min(36 * (len(vista) + 1) + 3, 400))
        st.caption(f"Clasificación calculada desde Proyectado · Fuente: {fuente}")


def _tabla_familias(df, m) -> None:
    titulo_seccion("Familias de códigos similares", "Top 10 por cantidad de SKUs")
    fam = mt.familias_similares(df, m)
    if fam is not None and not fam.empty:
        reporte_ejecutivo_ui.registrar_tabla("Familias de códigos similares", fam, len(fam))
    if fam is None: aviso("Asigna el código similar en Configuraciones")
    else: mostrar_df(fam, hide_index=True, height=min(36 * (len(fam) + 1) + 3, 560))


def _contenido_clasificacion_abc(sufijo: str = "") -> None:
    planificacion = _resultado_proyectado()
    if planificacion is None:
        with tarjeta(f"abc_planificacion{sufijo}"):
            titulo_seccion("Clasificación ABC", "Indicadores construidos desde Resultado de planificación")
            aviso("Calcula primero Proyectado con la clasificación ABC activada para ver estos indicadores.")
        return

    mapeo = st.session_state.get("proy_resultado_mapeo", {})
    planificacion = _filtrar_fuente_categoria(planificacion, mapeo)
    if "Categoría ABC" not in planificacion.columns:
        with tarjeta(f"abc_planificacion{sufijo}"):
            titulo_seccion("Clasificación ABC", "Indicadores construidos desde Resultado de planificación")
            aviso("Activa la clasificación ABC en Parámetros de análisis de Proyectado y vuelve a calcular.")
        return

    columnas_ventas = resolver_columnas_venta(
        list(planificacion.columns),
        st.session_state.get("map_ventas_ultimo"),
        st.session_state.get("map_ventas_actual"),
    )
    resumen = _datos_graficos_abc(planificacion, columnas_ventas)
    if not resumen:
        return

    categorias = resumen["articulos"]["Categoría ABC"].tolist()
    c1, c2 = st.columns(2, gap="large")
    with c1, tarjeta(f"abc_articulos{sufijo}"):
        titulo_seccion("Artículos por clasificación ABC", "Cantidad de líneas de artículo en cada clase")
        if resumen["articulos"].empty:
            aviso("No hay artículos clasificados para mostrar.")
        else:
            chart_articulos = gf.donut(
                resumen["articulos"], "Categoría ABC", "Artículos",
                gf.asignar_colores(categorias), alto=280,
            )
            reporte_ejecutivo_ui.registrar_grafico(
                "Artículos por clasificación ABC", "Cantidad de líneas de artículo en cada clase",
                chart_articulos, resumen["articulos"], "portrait",
            )
            gf.mostrar(chart_articulos)

    with c2, tarjeta(f"abc_valor{sufijo}"):
        titulo_seccion("Valor del inventario por ABC", "Stock considerado × costo unitario")
        if resumen["valores"].empty:
            aviso("Asigna stock y costo unitario en Proyectado para calcular el valor por clase.")
        else:
            chart_valores = gf.donut(
                resumen["valores"], "Categoría ABC", "Valor",
                gf.asignar_colores(resumen["valores"]["Categoría ABC"]), alto=280,
                formato_valor=",.2f",
            )
            reporte_ejecutivo_ui.registrar_grafico(
                "Valor del inventario por ABC", "Stock considerado × costo unitario",
                chart_valores, resumen["valores"], "portrait",
            )
            gf.mostrar(chart_valores)
            st.caption(f"Importes estimados en {_moneda_segura(st.session_state.get('cfg_moneda'))}.")

    with tarjeta(f"abc_tendencia{sufijo}"):
        titulo_seccion("Tendencia mensual por clasificación ABC", "Ventas históricas agrupadas por clase · M.12 es el período más antiguo")
        datos = resumen["tendencia"]
        if datos.empty:
            aviso("No se encontraron columnas de ventas mensuales en Resultado de planificación.")
            return
        categorias_tendencia = [
            categoria for categoria in ("A", "B", "C", "Sin clasificación")
            if categoria in set(datos["Categoría ABC"])
        ]
        colores = gf.asignar_colores(
            categorias_tendencia,
            {"A": "#4F46E5", "B": "#F59E0B", "C": "#0EA5E9", "Sin clasificación": "#94A3B8"},
        )
        datos = datos.copy()
        datos["Orden ABC"] = datos["Categoría ABC"].map(
            {categoria: orden for orden, categoria in enumerate(categorias_tendencia)},
        )
        chart = alt.Chart(datos).mark_area(interpolate="monotone", opacity=0.82).encode(
            x=alt.X("Mes:N", sort=resumen["meses"], title=None, axis=alt.Axis(labelAngle=0, grid=False)),
            y=alt.Y("Ventas:Q", stack="zero", title="Unidades vendidas", axis=alt.Axis(format="~s")),
            order=alt.Order("Orden ABC:Q", sort="ascending"),
            color=alt.Color(
                "Categoría ABC:N",
                scale=alt.Scale(domain=list(colores), range=list(colores.values())),
                legend=alt.Legend(title="Clasificación ABC", orient="bottom", columns=4),
            ),
            tooltip=[
                alt.Tooltip("Mes:N", title="Período"),
                alt.Tooltip("Categoría ABC:N", title="Clasificación"),
                alt.Tooltip("Ventas:Q", title="Unidades", format=",.0f"),
                alt.Tooltip("Participación:Q", title="Participación mensual", format=".1%"),
            ],
        ).properties(height=320).configure(background="transparent").configure_view(strokeWidth=0)
        reporte_ejecutivo_ui.registrar_grafico(
            "Tendencia mensual por clasificación ABC",
            "Ventas históricas por clase · M.12 es el período más antiguo",
            chart, datos, "landscape",
        )
        gf.mostrar(chart)


def _consultar_arex(categoria: str) -> None:
    st.session_state["arex_seccion"] = "Dashboard"
    st.session_state["arex_categoria_dashboard"] = categoria
    st.session_state["arex_cola"] = (f"Estoy viendo la categoría {categoria} del Dashboard. "
        f"Explícame qué significan sus indicadores y gráficos, cómo se calculan con los datos disponibles, "
        "qué limitaciones tienen y qué conclusiones o acciones recomiendas. No inventes datos faltantes.")
    st.session_state["arex_abierto"] = True


def _encabezado_categoria(nombre: str) -> None:
    st.caption(CATEGORIAS[nombre])
    st.button("Preguntar a Arex sobre esta categoría", key=f"ask_arex_{nombre}", icon=":material/auto_awesome:",
              on_click=_consultar_arex, args=(nombre,))


def _contenido_resumen(df, m, estado, sufijo: str = "") -> None:
    c1, c2 = st.columns([1, 1], gap="large")
    with c1: _tarjeta_grafico("estado", "Estado del stock", "Distribución de SKUs por nivel de inventario", df, m, estado, f"estado{sufijo}")
    with c2: _tarjeta_grafico("ventas", "Ventas mensuales", "Unidades según el histórico de ventas disponible", df, m, estado, f"ventas{sufijo}", granularidad="Mensual")
    espacio(6)
    c1, c2 = st.columns([1, 1], gap="large")
    with c1: _tarjeta_grafico("procedencia", "Procedencia", "Distribución local e internacional", df, m, estado, f"proc{sufijo}")
    with c2, tarjeta(f"resumen_atencion{sufijo}"):
        _tabla_atencion(df, m, estado)
    _tabla_sugerencias_proyectadas(f"resumen_sugerencias_proyectadas{sufijo}")


def _contenido_ventas(df, m, estado, sufijo: str = "") -> None:
    if sufijo:
        granularidad = st.session_state.get("dash_periodo_ventas", "Mensual")
        if granularidad not in ("Diaria", "Mensual", "Anual"):
            granularidad = "Mensual"
    else:
        granularidad = st.radio("Agrupar ventas por", ["Diaria", "Mensual", "Anual"], index=1, horizontal=True,
                                key="dash_periodo_ventas", on_change=guardar_estado_persistente)
    c1, c2 = st.columns([1.4, 1], gap="large")
    with c1: _tarjeta_grafico("ventas", "Evolución de ventas", f"Histórico agrupado por período · {granularidad.lower()}", df, m, estado, f"ventas_detalle{sufijo}", granularidad=granularidad, preferir_fecha=True)
    with c2: _tarjeta_tendencias(df, m, sufijo)
    if not sufijo:
        forecasting_ui.render(df, m)
    st.caption("El agrupamiento diario, mensual o anual requiere las columnas Fecha de venta y Unidades vendidas; las columnas M.12…M.1 ya representan meses.")
    st.info("Forecasting utiliza las columnas mensuales M.12…M.1. El análisis diario, mensual o anual de transacciones y las alertas de actividad en vivo requieren Fecha de venta y Unidades vendidas.", icon="ℹ️")


def _contenido_inventario(df, m, estado, sufijo: str = "") -> None:
    c1, c2 = st.columns(2, gap="large")
    with c1: _tarjeta_grafico("estado", "Estado de existencias", "Óptimo, bajo mínimo, rotura y sobrestock", df, m, estado, f"estado_inv{sufijo}")
    with c2: _tarjeta_grafico("procedencia", "Procedencia del inventario", "Cantidad de artículos por origen", df, m, estado, f"proc_inv{sufijo}")
    _contenido_clasificacion_abc(sufijo)
    espacio(6)
    with tarjeta(f"grupos_inv{sufijo}"):
        _tarjeta_grafico("grupos", "Valor de inventario por grupo", "Top de grupos según stock × costo", df, m, estado, f"grupos_inv_chart{sufijo}")
    espacio(6)
    _tarjeta_grafico("rotacion", "Artículos de baja rotación", "Menores ventas acumuladas en los meses disponibles", df, m, estado, f"rotacion_inv{sufijo}")
    espacio(6)
    with tarjeta(f"familias_inv{sufijo}"): _tabla_familias(df, m)
    espacio(6)
    with tarjeta(f"atencion_inv{sufijo}"): _tabla_atencion(df, m, estado)


def _contenido_compras(df, m, estado, moneda: str | None = None, sufijo: str = "") -> None:
    moneda = moneda or st.session_state.get("cfg_moneda", "US$")
    c1, c2 = st.columns([1.2, 1], gap="large")
    with c1, tarjeta(f"compras_atencion{sufijo}"): _tabla_atencion(df, m, estado)
    with c2: _tarjeta_grafico("lead", "Lead time de abastecimiento", "Días promedio por proveedor", df, m, estado, f"lead_compra{sufijo}")
    _grafico_valor_compras_proveedor(df, m, moneda, sufijo)
    _tabla_sugerencias_proyectadas(f"compras_sugeridas_proyectado{sufijo}")
    st.caption("Las recomendaciones dependen de que estén asignadas las columnas de stock, mínimo, máximo, sugerido, costo y lead time.")


def _contenido_proveedores(df, m, estado, sufijo: str = "") -> None:
    _tarjeta_grafico("lead", "Tiempo de entrega por proveedor", "Comparación de lead time promedio · principales proveedores", df, m, estado, f"lead_prov{sufijo}")
    st.info("Este panel compara el plazo registrado. Para medir cumplimiento, retrasos y calidad de servicio se necesitarán fechas de pedido y recepción por orden.", icon="ℹ️")


def _contenido_finanzas(df, m, estado, moneda: str, sufijo: str = "") -> None:
    moneda = _moneda_segura(moneda)
    k = _kpis_dashboard(df, m, estado)
    valor = k.get("valor_inventario")
    sugerido = k.get("sugerido_valor")
    a, b = st.columns(2)
    a.metric("Valor estimado del inventario", "—" if valor is None else f"{moneda} {valor:,.2f}", help="Stock multiplicado por costo unitario, si ambos campos están asignados.")
    b.metric("Valor estimado de compra sugerida", "—" if sugerido is None else f"{moneda} {sugerido:,.2f}", help="Unidades sugeridas multiplicadas por costo unitario, si los campos están disponibles.")
    espacio(6)
    _tarjeta_grafico("grupos", "Distribución del valor por grupo", "Valor estimado de inventario por familia", df, m, estado, f"grupos_fin{sufijo}")
    st.caption("Los importes son estimaciones calculadas con los costos y cantidades cargados; no representan contabilidad ni flujo de caja.")


def _contenido_presentacion(contenidos: dict, moneda: str, kpis: dict | None = None,
                            errores: dict | None = None) -> None:
    titulo_seccion("Presentación ejecutiva", "Recorre los análisis en el mismo orden de las pestañas del Dashboard.")
    reporte_ejecutivo_ui.boton_exportar()
    colector = reporte_ejecutivo_ui.iniciar_colector(list(CATEGORIAS))
    sufijo = "_presentacion"
    for nombre in CATEGORIAS:
        reporte_ejecutivo_ui.seleccionar_categoria(nombre)
        st.markdown(f"### {nombre}")
        st.caption(CATEGORIAS[nombre])
        datos = contenidos.get(nombre)
        if datos is None:
            if errores and nombre in errores:
                st.warning(f"Se excluyó {nombre} de la presentación por un error al preparar sus datos: {errores[nombre]}")
            else:
                aviso("No hay registros para mostrar en esta categoría con la fuente y filtros seleccionados.")
            espacio(8)
            continue
        if datos[0] is None or datos[0].empty:
            aviso("No hay registros para mostrar en esta categoría con la fuente y filtros seleccionados.")
            espacio(8)
            continue

        df_categoria, m_categoria = datos
        try:
            estado_categoria = _estado_dashboard(df_categoria, m_categoria)
            if nombre == "Resumen":
                _contenido_resumen(df_categoria, m_categoria, estado_categoria, sufijo)
            elif nombre == "Ventas":
                _contenido_ventas(df_categoria, m_categoria, estado_categoria, sufijo)
            elif nombre == "Inventario":
                _contenido_inventario(df_categoria, m_categoria, estado_categoria, sufijo)
            elif nombre == "Compras":
                _contenido_compras(df_categoria, m_categoria, estado_categoria, moneda, sufijo)
            elif nombre == "Proveedores":
                _contenido_proveedores(df_categoria, m_categoria, estado_categoria, sufijo)
            elif nombre == "Finanzas":
                _contenido_finanzas(df_categoria, m_categoria, estado_categoria, moneda, sufijo)
        except Exception as exc:
            st.warning(f"No se pudo preparar la categoría {nombre} para la presentación: {exc}")
        espacio(10)
    colector["categoria_actual"] = None
    reporte_ejecutivo_ui.dialogo_si_solicitado(colector, kpis or {}, CATEGORIAS)


@st.fragment
def render() -> None:
    _iniciar_cache_dashboard()
    df = st.session_state.get("df")
    m = obtener_mapeo()
    if df is None or df.empty:
        proyectado = _resultado_proyectado()
        fuentes = _fuentes_registradas()
        if proyectado is not None:
            df = proyectado
            m = detectar_mapeo(list(df.columns))
        elif fuentes:
            primera = next(iter(fuentes.values()))
            df = primera["df"]
            m = detectar_mapeo(list(df.columns))
        else:
            _vista_vacia()
            _pestana_vendedores_sola()
            return
    if df.empty:
        _vista_vacia()
        _pestana_vendedores_sola()
        return
    moneda = st.session_state.get("cfg_moneda", "US$")
    filtrado = _filtros(df, m)
    espacio(6)
    if filtrado.empty:
        aviso("Ningún SKU coincide con los filtros seleccionados")
        _pestana_vendedores_sola()
        return
    estado = _estado_dashboard(filtrado, m)
    k = _kpis_dashboard(filtrado, m, estado)
    df_stock, m_stock, total_stock, fuente_stock = _datos_indicadores_stock(df, filtrado, m)
    estado_stock = _estado_dashboard(df_stock, m_stock)
    k_stock = _kpis_dashboard(df_stock, m_stock, estado_stock)
    k_compra = k
    proyectado = _resultado_proyectado()
    if proyectado is not None:
        _, k_proyectado = preparar_sugerencias_dashboard(proyectado)
        if k_proyectado:
            k_compra = {**k, **k_proyectado}
            if not st.session_state.get("proy_resultado_mapeo", {}).get("costo"):
                k_compra.pop("sugerido_valor", None)
        mapeo_proyectado = st.session_state.get("proy_resultado_mapeo", {})
        k_proyectado_stock = indicadores_stock_proyectado(proyectado, mapeo_proyectado)
        if k_proyectado_stock:
            k_stock = {**k_stock, **k_proyectado_stock}
            df_stock = proyectado
            fuente_stock = f"Proyectado · {st.session_state.get('proy_resultado_fuente', 'fuente activa')}"
            total_stock = len(proyectado)
    _kpis(k, len(df), len(filtrado), moneda, k_stock, k_compra)
    st.caption(f"Indicadores de stock calculados con: {fuente_stock} · {len(df_stock):,} de {total_stock:,} filas")
    espacio(12)
    st.markdown("### Centro de análisis")
    st.caption("Selecciona una categoría para explorar sus gráficos, indicadores y explicaciones.")
    nombres_categorias = list(CATEGORIAS)
    nombres_pestanas = nombres_categorias + ["Vendedores", PRESENTACION]
    # Este selector conserva la carga bajo demanda, pero solo reejecuta este fragment.
    tabs = st.tabs(nombres_pestanas, key="categorias_dashboard", on_change="rerun")
    renderizadores = {
        "Resumen": _contenido_resumen,
        "Ventas": _contenido_ventas,
        "Inventario": _contenido_inventario,
        "Compras": _contenido_compras,
        "Proveedores": _contenido_proveedores,
        "Finanzas": _contenido_finanzas,
    }
    for tab, nombre in zip(tabs, nombres_pestanas):
        if not bool(getattr(tab, "open", True)):
            continue
        with tab:
            if nombre == "Vendedores":
                _render_vendedores()
                continue
            if nombre == PRESENTACION:
                contenidos_presentacion = {}
                errores_presentacion = {}
                for categoria in nombres_categorias:
                    try:
                        df_categoria, m_categoria = _datos_categoria_presentacion(
                            categoria, df, filtrado, m,
                        )
                        filtrado_categoria = (
                            df_categoria if _ya_filtrado_globalmente(
                                df_categoria, filtrado, m_categoria, m,
                            ) else _filtrar_fuente_categoria(df_categoria, m_categoria)
                        )
                        contenidos_presentacion[categoria] = (filtrado_categoria, m_categoria)
                    except Exception as exc:
                        contenidos_presentacion[categoria] = None
                        errores_presentacion[categoria] = str(exc)
                _contenido_presentacion(
                    contenidos_presentacion, moneda, {**k, **k_stock, **k_compra}, errores_presentacion,
                )
                continue
            _encabezado_categoria(nombre)
            df_categoria, m_categoria = _seleccion_manual(nombre, df, filtrado, m)
            filtrado_categoria = (
                df_categoria if _ya_filtrado_globalmente(
                    df_categoria, filtrado, m_categoria, m,
                ) else _filtrar_fuente_categoria(df_categoria, m_categoria)
            )
            if filtrado_categoria.empty:
                aviso("Ningún registro coincide con los filtros y la fuente de esta categoría")
                continue
            estado_categoria = _estado_dashboard(filtrado_categoria, m_categoria)
            renderizador = renderizadores[nombre]
            if nombre == "Finanzas":
                renderizador(filtrado_categoria, m_categoria, estado_categoria, moneda)
            else:
                renderizador(filtrado_categoria, m_categoria, estado_categoria)
