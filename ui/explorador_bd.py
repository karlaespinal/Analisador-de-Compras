"""Interfaz de exploración de tablas y consultas SQL de solo lectura."""
from __future__ import annotations

import time

import streamlit as st

from database.consultas import (
    MAX_FILAS_ANALISIS, MAX_FILAS_SQL, consultar_pagina, ejecutar_select,
)
from core.carga import exportar_excel
from core.carga import limpiar
from core.estado import aplicar_dataframe, registrar_fuente
from core.actualizacion_sql import fuente_consulta_sql, fuente_tabla_sql
from core.medicion_lectura import formatear_metricas
from core.medicion_lectura import medir_dataframe
from ui.lectura_cache import (
    contar_registros_cacheados,
    consultar_pagina_cacheada,
    invalidar_cache_lectura,
    listar_bases_cacheadas,
    listar_esquemas_cacheados,
    listar_tablas_cacheadas,
    obtener_columnas_cacheadas,
)
from ui.estilos import pestañas_con_carga_diferida, rerun_fragmento
from ui.tablas_relacionadas import panel_explorador


def _descargar(df, nombre: str, sufijo: str = "sql") -> None:
    st.download_button(
        "Descargar página CSV",
        df.to_csv(index=False).encode("utf-8-sig"),
        file_name=f"{nombre}.csv",
        mime="text/csv", key=f"descargar_pagina_{sufijo}",
        use_container_width=True,
    )


def _consultar_tabla_medida(engine, *argumentos):
    inicio = time.perf_counter()
    with st.spinner("Leyendo registros desde la base de datos..."):
        df = consultar_pagina(engine, *argumentos)
    metricas = medir_dataframe(df)
    metricas["consulta_s"] = time.perf_counter() - inicio
    metricas["total_s"] = metricas["consulta_s"]
    return df, metricas


def _explorar(engine, motor: str | None = None) -> None:
    sufijo = (motor or engine.dialect.name).replace(" ", "_")
    st.subheader("Explorador de tablas")
    if st.button("Actualizar metadatos y datos desde la base", key=f"bd_refresh_{sufijo}"):
        invalidar_cache_lectura()
        st.session_state.pop(f"bd_export_df_{sufijo}", None)
    esquemas = listar_esquemas_cacheados(engine, motor)
    opciones_esquema = ["(predeterminado)"] + esquemas
    bases = listar_bases_cacheadas(engine, motor)
    if bases:
        st.caption("Bases de datos visibles: " + " · ".join(bases[:12]) + (" · …" if len(bases) > 12 else ""))
    esquema_sel = st.selectbox("Esquema", opciones_esquema, key=f"bd_esquema_sel_{motor or engine.dialect.name}")
    esquema = None if esquema_sel == "(predeterminado)" else esquema_sel
    tablas = listar_tablas_cacheadas(engine, esquema, motor)
    if not tablas:
        st.info("No se encontraron tablas o vistas en este esquema.")
        return
    tabla = st.selectbox("Tabla o vista", tablas, key=f"bd_tabla_sel_{motor or engine.dialect.name}")
    try:
        perfil = obtener_columnas_cacheadas(engine, tabla, esquema, motor)
        total = contar_registros_cacheados(engine, tabla, esquema, motor=motor)
    except Exception as exc:
        st.toast(f"No se pudo leer la estructura: {str(exc)[:400]}", icon="⚠️")
        return

    a, b = st.columns(2)
    a.metric("Registros totales", f"{total:,}")
    b.metric("Columnas", len(perfil))
    with st.expander("Estructura de columnas", expanded=False):
        st.dataframe(perfil, use_container_width=True, hide_index=True)
    panel_explorador(engine, motor, tabla, esquema)

    st.markdown("**Vista de datos**")
    c1, c2, c3 = st.columns([1.2, 1, 1.2])
    tamano = c1.selectbox("Filas por página", [100, 500, 1000], index=1, key=f"bd_page_size_{motor or engine.dialect.name}")
    buscar = c3.text_input("Buscar en columnas", key=f"bd_table_search_{motor or engine.dialect.name}", placeholder="Texto a buscar")
    nombres = perfil["Columna"].tolist()
    cf1, cf2 = st.columns([1, 2])
    filtro_col = cf1.selectbox("Filtrar columna", ["(sin filtro)"] + nombres, key=f"bd_filter_col_{motor or engine.dialect.name}")
    filtro_valor = cf2.text_input("Valor del filtro", key=f"bd_filter_value_{motor or engine.dialect.name}", placeholder="Contiene...")
    columna_filtro = None if filtro_col == "(sin filtro)" else filtro_col
    hay_filtros = bool(buscar.strip() or (columna_filtro and filtro_valor.strip()))
    total_filtrado = contar_registros_cacheados(
        engine, tabla, esquema, buscar, columna_filtro, filtro_valor, motor,
    ) if hay_filtros else total
    paginas = max(1, (total_filtrado + tamano - 1) // tamano)
    clave_pagina = f"bd_page_num_{motor or engine.dialect.name}"
    if int(st.session_state.get(clave_pagina, 1)) > paginas:
        st.session_state[clave_pagina] = paginas
    pagina = c2.number_input("Página", min_value=1, max_value=paginas, step=1, key=clave_pagina)
    visibles = st.multiselect("Columnas visibles", nombres, default=nombres, key=f"bd_cols_visible_{motor or engine.dialect.name}")
    orden = st.selectbox("Ordenar por", ["(sin ordenar)"] + nombres, key=f"bd_order_col_{motor or engine.dialect.name}")
    descendente = st.checkbox("Orden descendente", value=False, key=f"bd_order_desc_{motor or engine.dialect.name}")
    try:
        df, metricas = consultar_pagina_cacheada(
            engine, tabla, esquema, int(pagina), int(tamano), buscar,
            None if orden == "(sin ordenar)" else orden, descendente, visibles or nombres,
            columna_filtro, filtro_valor, motor,
        )
        st.caption(f"Mostrando {len(df):,} registros · {total_filtrado:,} coinciden con los filtros · página {pagina} de {paginas}.")
        st.caption("Medición de lectura: " + formatear_metricas(metricas))
        st.dataframe(df, use_container_width=True, hide_index=True, height=430)
        if st.button("Cargar esta página en el análisis", key=f"bd_load_table_page_{sufijo}"):
            especificacion = fuente_tabla_sql(
                motor or engine.dialect.name, tabla, esquema, pagina=int(pagina), tamano=int(tamano),
                buscar=buscar, ordenar=None if orden == "(sin ordenar)" else orden,
                descendente=descendente, columnas=visibles or nombres,
                filtro_columna=None if filtro_col == "(sin filtro)" else filtro_col,
                filtro_valor=filtro_valor,
            )
            aplicar_dataframe(df, f"{tabla} · página {pagina}", f"sql:{motor or engine.dialect.name}", especificacion)
            metricas_fuente = dict(metricas)
            metricas_fuente["fuente"] = f"{tabla} · página {pagina}"
            st.session_state["ultima_lectura_metricas"] = metricas_fuente
            st.toast("Datos incorporados al núcleo analítico. Ya están disponibles en Dashboard y Arex.", icon="✅")
            # La fuente activa actualiza Dashboard, Proyectado, alertas y Arex en otros fragments.
            st.rerun()
        if st.button("Guardar esta página para Selección Manual del Dashboard", key=f"bd_register_page_{sufijo}",
                      disabled=df.empty):
            esquema_nombre = f"{esquema}.{tabla}" if esquema else tabla
            nombre_fuente = f"{motor or engine.dialect.name} · {esquema_nombre} · página {pagina}"
            especificacion = fuente_tabla_sql(
                motor or engine.dialect.name, tabla, esquema, pagina=int(pagina), tamano=int(tamano),
                buscar=buscar, ordenar=None if orden == "(sin ordenar)" else orden,
                descendente=descendente, columnas=visibles or nombres,
                filtro_columna=None if filtro_col == "(sin filtro)" else filtro_col,
                filtro_valor=filtro_valor,
            )
            registrar_fuente(df, nombre_fuente, f"sql:{motor or engine.dialect.name}", nombre_fuente, especificacion)
            metricas_fuente = dict(metricas)
            metricas_fuente["fuente"] = nombre_fuente
            st.session_state[f"bd_metricas_{sufijo}"] = metricas_fuente
            st.toast(f"«{nombre_fuente}» guardada para las categorías del Dashboard.", icon="✅")
            # La lista de fuentes se muestra en el fragment independiente de Dashboard.
            st.rerun()
        if total_filtrado <= MAX_FILAS_ANALISIS:
            if st.button("Cargar todos los registros filtrados al análisis", key=f"bd_load_table_all_{sufijo}"):
                completo_analisis, metricas_completo = _consultar_tabla_medida(
                    engine,
                    tabla, esquema, 1, min(max(total_filtrado, 1), MAX_FILAS_ANALISIS), buscar,
                    None if orden == "(sin ordenar)" else orden, descendente, visibles or nombres,
                    None if filtro_col == "(sin filtro)" else filtro_col, filtro_valor,
                )
                especificacion = fuente_tabla_sql(
                    motor or engine.dialect.name, tabla, esquema, pagina=1, tamano=MAX_FILAS_ANALISIS,
                    buscar=buscar, ordenar=None if orden == "(sin ordenar)" else orden,
                    descendente=descendente, columnas=visibles or nombres,
                    filtro_columna=None if filtro_col == "(sin filtro)" else filtro_col,
                    filtro_valor=filtro_valor,
                )
                aplicar_dataframe(completo_analisis, f"{tabla} · extracción completa",
                                  f"sql:{motor or engine.dialect.name}", especificacion)
                metricas_completo["fuente"] = f"{tabla} · extracción completa"
                st.session_state["ultima_lectura_metricas"] = metricas_completo
                st.toast("Tabla incorporada al núcleo analítico.", icon="✅")
                # La extracción cambia la fuente común usada por las otras pestañas.
                st.rerun()
            if st.button("Guardar todos los registros para Selección Manual del Dashboard",
                          key=f"bd_register_table_all_{sufijo}", disabled=total_filtrado == 0):
                completo_dashboard, metricas_completo = _consultar_tabla_medida(
                    engine,
                    tabla, esquema, 1, min(max(total_filtrado, 1), MAX_FILAS_ANALISIS), buscar,
                    None if orden == "(sin ordenar)" else orden, descendente, visibles or nombres,
                    None if filtro_col == "(sin filtro)" else filtro_col, filtro_valor,
                )
                esquema_nombre = f"{esquema}.{tabla}" if esquema else tabla
                nombre_fuente = f"{motor or engine.dialect.name} · {esquema_nombre}"
                especificacion = fuente_tabla_sql(
                    motor or engine.dialect.name, tabla, esquema, pagina=1, tamano=MAX_FILAS_ANALISIS,
                    buscar=buscar, ordenar=None if orden == "(sin ordenar)" else orden,
                    descendente=descendente, columnas=visibles or nombres,
                    filtro_columna=None if filtro_col == "(sin filtro)" else filtro_col,
                    filtro_valor=filtro_valor,
                )
                registrar_fuente(completo_dashboard, nombre_fuente,
                                 f"sql:{motor or engine.dialect.name}", nombre_fuente, especificacion)
                metricas_completo["fuente"] = nombre_fuente
                st.session_state[f"bd_metricas_{sufijo}"] = metricas_completo
                st.toast(f"«{nombre_fuente}» ({len(completo_dashboard):,} filas) está disponible en el Dashboard.", icon="✅")
                # El Dashboard es otro fragment y debe ver la fuente recién registrada.
                st.rerun()
        else:
            st.info(f"La tabla supera {MAX_FILAS_ANALISIS:,} registros coincidentes. Para proteger la memoria, carga páginas o reduce los filtros.")
        _descargar(df, f"{tabla}_pagina_{pagina}", sufijo)
        metricas_registradas = st.session_state.get(f"bd_metricas_{sufijo}")
        if metricas_registradas:
            st.caption("Última carga registrada: " + formatear_metricas(metricas_registradas))
        st.download_button(
            "Descargar página Excel", lambda: exportar_excel(df),
            file_name=f"{tabla}_pagina_{pagina}.xlsx",
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            key=f"bd_page_xlsx_{sufijo}", on_click="ignore",
        )
        if total_filtrado <= 50000:
            if st.button("Preparar exportación completa (hasta 50,000 registros)", key=f"bd_export_full_{sufijo}"):
                completo = consultar_pagina(engine, tabla, esquema, 1, min(max(total_filtrado, 1), 50000), buscar,
                                            None if orden == "(sin ordenar)" else orden,
                                            descendente, visibles or nombres,
                                            None if filtro_col == "(sin filtro)" else filtro_col, filtro_valor)
                st.session_state[f"bd_export_df_{sufijo}"] = completo
                st.session_state[f"bd_export_name_{sufijo}"] = tabla
            export_df = st.session_state.get(f"bd_export_df_{sufijo}")
            if export_df is not None:
                export_name = st.session_state.get(f"bd_export_name_{sufijo}", tabla)
                ec1, ec2 = st.columns(2)
                ec1.download_button(
                    "Descargar resultado completo CSV",
                    lambda: export_df.to_csv(index=False).encode("utf-8-sig"),
                    file_name=f"{export_name}.csv",
                    mime="text/csv", key=f"bd_export_download_{sufijo}", on_click="ignore",
                )
                ec2.download_button(
                    "Descargar resultado completo Excel", lambda: exportar_excel(export_df),
                    file_name=f"{export_name}.xlsx",
                    mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    key=f"bd_export_download_xlsx_{sufijo}", on_click="ignore",
                )
    except Exception as exc:
        st.toast(f"No se pudo consultar la tabla: {str(exc)[:500]}", icon="⚠️")


def _consulta_sql(engine, motor: str | None = None) -> None:
    sufijo = (motor or engine.dialect.name).replace(" ", "_")
    st.subheader("Consulta SQL")
    st.caption(f"Solo lectura: se aceptan consultas SELECT / WITH SELECT. Máximo {MAX_FILAS_SQL:,} filas devueltas por ejecución.")
    clave_guardadas = f"bd_sql_saved_{sufijo}"
    guardadas = st.session_state.get(clave_guardadas, {})
    nombres_guardados = ["(nueva consulta)"] + list(guardadas)
    elegida = st.selectbox("Consultas frecuentes", nombres_guardados, key=f"bd_sql_saved_select_{sufijo}")
    texto_inicial = guardadas.get(elegida, st.session_state.get(f"bd_sql_text_{sufijo}", "SELECT *\\nFROM nombre_tabla;"))
    editor_key = f"bd_sql_editor_{sufijo}_" + str(abs(hash(elegida)))
    try:
        from streamlit_ace import st_ace
        sql = st_ace(
            value=texto_inicial, language="sql", theme="github", key=editor_key,
            min_lines=8, max_lines=20, font_size=13, tab_size=4,
            show_gutter=True, wrap=True,
        )
    except ImportError:
        sql = st.text_area("Editor SQL", value=texto_inicial, height=190, key=editor_key)
    if sql is None:
        sql = texto_inicial
    st.session_state[f"bd_sql_text_{sufijo}"] = sql

    c1, c2 = st.columns([1, 2])
    ejecutar = c1.button("Ejecutar SELECT", type="primary", key=f"bd_sql_run_{sufijo}")
    nombre = c2.text_input("Nombre para guardar consulta", key=f"bd_sql_name_{sufijo}", placeholder="Ej. Artículos bajo mínimo")
    if c1.button("Guardar consulta", key=f"bd_sql_save_{sufijo}") and nombre.strip():
        guardadas[nombre.strip()] = sql
        st.session_state[clave_guardadas] = guardadas
        st.toast("Consulta guardada para esta conexión durante la sesión.", icon="✅")
        rerun_fragmento()
    if ejecutar:
        try:
            with st.spinner("Ejecutando consulta..."):
                df, segundos = ejecutar_select(engine, sql)
            inicio_transformacion = time.perf_counter()
            df = limpiar(df)
            metricas = medir_dataframe(df)
            metricas["consulta_s"] = segundos
            metricas["transformacion_s"] = time.perf_counter() - inicio_transformacion
            metricas["total_s"] = metricas["consulta_s"] + metricas["transformacion_s"]
            st.session_state[f"bd_sql_result_{sufijo}"] = df
            st.session_state[f"bd_sql_elapsed_{sufijo}"] = segundos
            st.session_state[f"bd_sql_metricas_{sufijo}"] = metricas
            st.session_state[f"bd_sql_error_{sufijo}"] = None
        except Exception as exc:
            st.session_state[f"bd_sql_error_{sufijo}"] = str(exc)
    error = st.session_state.pop(f"bd_sql_error_{sufijo}", None)
    if error:
        st.toast(error, icon="⚠️")
    resultado = st.session_state.get(f"bd_sql_result_{sufijo}")
    if resultado is not None:
        x, y = st.columns(2)
        x.metric("Filas obtenidas", f"{len(resultado):,}")
        elapsed = st.session_state.get(f"bd_sql_elapsed_{sufijo}", 0)
        y.metric("Tiempo de ejecución", f"{elapsed:.3f} s")
        metricas = st.session_state.get(f"bd_sql_metricas_{sufijo}")
        if metricas:
            st.caption("Medición de lectura: " + formatear_metricas(metricas))
        if len(resultado) == MAX_FILAS_SQL:
            st.info(f"Se alcanzó el límite de {MAX_FILAS_SQL:,} filas. Ajusta la consulta para reducir el resultado.")
        st.dataframe(resultado, use_container_width=True, hide_index=True, height=400)
        if st.button("Enviar resultado al análisis", key=f"bd_sql_to_analysis_{sufijo}"):
            especificacion = fuente_consulta_sql(motor or engine.dialect.name, sql, MAX_FILAS_SQL)
            aplicar_dataframe(resultado, "Resultado de consulta SQL", f"sql:{motor or engine.dialect.name}", especificacion)
            st.toast("Resultado incorporado al núcleo analítico.", icon="✅")
            # El resultado ahora es la fuente compartida de Dashboard, Proyectado y Arex.
            st.rerun()
        dc1, dc2 = st.columns(2)
        dc1.download_button(
            "Descargar resultado CSV", lambda: resultado.to_csv(index=False).encode("utf-8-sig"),
            file_name="resultado_sql.csv", mime="text/csv", key=f"bd_sql_download_{sufijo}",
            on_click="ignore",
        )
        dc2.download_button(
            "Descargar resultado Excel", lambda: exportar_excel(resultado),
            file_name="resultado_sql.xlsx",
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            key=f"bd_sql_xlsx_{sufijo}", on_click="ignore",
        )


def render(engine=None, motor: str | None = None) -> None:
    engine = engine or st.session_state.get("bd_engine")
    if engine is None:
        st.info("Para explorar bases de datos, primero configura y prueba una conexión en Configuraciones.")
        return
    info = st.session_state.get("bd_conexiones_info", {}).get(motor or engine.dialect.name, st.session_state.get("bd_conexion_info", {}))
    st.success(f"Fuente activa: {info.get('motor', motor or engine.dialect.name)} · {info.get('base', '')}")
    pestañas, carga_diferida = pestañas_con_carga_diferida(
        ["Explorar tablas", "Editor SQL"], f"explorador_bd_{motor or engine.dialect.name}"
    )
    tab_explorar, tab_sql = pestañas
    with tab_explorar:
        if not carga_diferida or tab_explorar.open:
            _explorar(engine, motor)
    with tab_sql:
        if not carga_diferida or tab_sql.open:
            _consulta_sql(engine, motor)
