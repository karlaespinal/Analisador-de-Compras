"""Configuración independiente de fuentes y mapeos de Vendedores."""
from __future__ import annotations

import uuid

import pandas as pd
import streamlit as st

from core.estado import SIN_ASIGNAR, guardar_estado_persistente
from core.vendedores.mapeo import (
    CAMPOS,
    detectar_mapeo,
    diferencias_estructura,
    firma_estructura,
    indicadores_disponibles,
    validar_mapeo,
)
from core.vendedores.metricas import (
    construir_series_mensuales,
    resolver_columnas_historicas,
    resumir_por_entidad,
)
from ui import graficos


@st.cache_data(show_spinner=False, ttl=300, max_entries=8)
def _leer_archivo_cacheado(usuario_id, empresa_id, sesion, contenido, nombre, hoja, encabezado):
    from core.carga import leer_archivo

    return leer_archivo(contenido, nombre, hoja, encabezado)


def _clave_cache_usuario() -> tuple[str, str, str]:
    ss = st.session_state
    sesion = ss.get("_vend_cache_sesion")
    if not sesion:
        sesion = uuid.uuid4().hex
        ss["_vend_cache_sesion"] = sesion
    return (
        str(ss.get("_auth_usuario_id") or "local"),
        str(ss.get("_auth_empresa_id") or "local"),
        sesion,
    )


def _inicializar_tipo(bloque: str, fuente: dict) -> str:
    clave = f"_vend_tipo_{bloque}"
    if clave not in st.session_state:
        tipo_guardado = fuente.get("tipo")
        st.session_state[clave] = tipo_guardado if tipo_guardado in ("Excel", "CSV", "SQL") else "Excel"
    return st.selectbox("Origen de datos", ["Excel", "CSV", "SQL"], key=clave)


def _manejar_cambio_origen(bloque: str, tipo: str, fuente: dict) -> dict:
    clave_anterior = f"_vend_tipo_anterior_{bloque}"
    anterior = st.session_state.get(clave_anterior)
    if anterior is not None and anterior != tipo:
        st.session_state[f"vend_map_{bloque}"] = {}
        st.session_state.pop(f"_vend_datos_{bloque}", None)
        st.session_state.pop(f"_vend_firma_{bloque}", None)
        if bloque == "comercial":
            st.session_state.pop("vend_historico_unidades", None)
            st.session_state.pop("vend_historico_ventas_netas", None)
            for campo in ("unidades", "ventas_netas"):
                for mes in (1, 12):
                    st.session_state.pop(f"_vend_historico_{campo}_m{mes}", None)
        for campo in CAMPOS[bloque]:
            st.session_state.pop(f"_vend_campo_{bloque}_{campo}", None)
        fuente = {"tipo": tipo}
        st.session_state[f"vend_fuente_{bloque}"] = fuente
        guardar_estado_persistente()
    elif fuente.get("tipo") and fuente["tipo"] != tipo:
        st.session_state[f"vend_map_{bloque}"] = {}
        st.session_state.pop(f"_vend_datos_{bloque}", None)
        st.session_state.pop(f"_vend_firma_{bloque}", None)
        if bloque == "comercial":
            st.session_state.pop("vend_historico_unidades", None)
            st.session_state.pop("vend_historico_ventas_netas", None)
            for campo in ("unidades", "ventas_netas"):
                for mes in (1, 12):
                    st.session_state.pop(f"_vend_historico_{campo}_m{mes}", None)
        fuente = {"tipo": tipo}
        st.session_state[f"vend_fuente_{bloque}"] = fuente
        guardar_estado_persistente()
    st.session_state[clave_anterior] = tipo
    return fuente


def _fuente_archivo(bloque: str, tipo: str, fuente: dict) -> tuple[list[str], dict, object | None, dict | None]:
    from core.carga import listar_hojas

    slug = bloque
    extensiones = ["csv"] if tipo == "CSV" else ["xlsx", "xlsm"]
    archivo = st.file_uploader(
        f"Archivo {('comercial' if bloque == 'comercial' else 'de proveedores')}",
        type=extensiones,
        key=f"_vend_archivo_{slug}",
        help="El archivo y sus filas permanecen en la sesión; solo se guarda la configuración del mapeo.",
    )
    if archivo is None:
        st.session_state.pop(f"_vend_datos_{bloque}", None)
        st.session_state.pop(f"_vend_firma_{bloque}", None)
        if fuente.get("archivo"):
            st.info(f"Vuelve a cargar **{fuente['archivo']}** para revisar o cambiar este mapeo.")
        else:
            st.info("Carga un archivo para detectar columnas y ver una muestra.")
        return [], {}, None, None

    nombre = archivo.name
    contenido = archivo.getvalue()
    st.session_state.pop(f"_vend_datos_{bloque}", None)
    st.session_state.pop(f"_vend_firma_{bloque}", None)
    if tipo == "CSV" and not nombre.lower().endswith(".csv"):
        st.error("El origen CSV requiere un archivo .csv.")
        return [], {}, None, None
    if tipo == "Excel" and not nombre.lower().endswith((".xlsx", ".xlsm")):
        st.error("El origen Excel requiere un archivo .xlsx o .xlsm.")
        return [], {}, None, None

    hojas: list[str] = []
    try:
        if tipo == "Excel":
            hojas = listar_hojas(contenido, nombre)
            if not hojas:
                st.error("El archivo no contiene hojas de Excel disponibles.")
                return [], {}, None, None
    except Exception as exc:
        st.error(f"No se pudieron leer las hojas del archivo: {str(exc)[:300]}")
        return [], {}, None, None

    hoja = None
    if hojas:
        clave_hoja = f"_vend_hoja_{slug}"
        hoja_inicial = fuente.get("hoja") if fuente.get("archivo") == nombre else None
        if clave_hoja not in st.session_state:
            st.session_state[clave_hoja] = hoja_inicial if hoja_inicial in hojas else hojas[0]
        if st.session_state.get(clave_hoja) not in hojas:
            st.session_state[clave_hoja] = hojas[0]
        hoja = st.selectbox("Hoja", hojas, key=clave_hoja)

    clave_encabezado = f"_vend_encabezado_{slug}"
    if clave_encabezado not in st.session_state:
        encabezado_guardado = fuente.get("fila_encabezado", 1) if fuente.get("archivo") == nombre else 1
        st.session_state[clave_encabezado] = max(1, int(encabezado_guardado))
    encabezado = st.number_input(
        "Fila de encabezados", min_value=1, max_value=1000, step=1,
        key=clave_encabezado,
        help="Indica la fila que contiene los nombres de las columnas.",
    )

    try:
        usuario, empresa, sesion = _clave_cache_usuario()
        datos = _leer_archivo_cacheado(usuario, empresa, sesion, contenido, nombre, hoja, int(encabezado))
    except Exception as exc:
        st.error(f"No se pudo leer el archivo: {str(exc)[:400]}")
        return [], {}, None, None

    columnas = [str(columna) for columna in datos.columns]
    tipos = {str(columna): str(datos[columna].dtype) for columna in datos.columns}
    firma = firma_estructura(columnas, tipos)
    st.session_state[f"_vend_datos_{bloque}"] = datos
    st.session_state[f"_vend_firma_{bloque}"] = firma
    candidato = {
        "tipo": tipo,
        "archivo": nombre,
        "hoja": hoja,
        "fila_encabezado": int(encabezado),
        "firma_estructura": firma,
    }
    anterior = fuente.get("firma_estructura") or []
    if anterior and anterior != firma:
        diferencias = diferencias_estructura(anterior, firma)
        st.warning("La estructura cambió desde el último guardado. Revisa las diferencias y valida el mapeo antes de usar la fuente.")
        if diferencias["agregadas"]:
            st.caption("Columnas nuevas: " + ", ".join(diferencias["agregadas"]))
        if diferencias["eliminadas"]:
            st.caption("Columnas eliminadas: " + ", ".join(diferencias["eliminadas"]))
        if diferencias["cambiadas"]:
            st.caption("Tipos modificados: " + ", ".join(f"{col}: {viejo} → {nuevo}" for col, viejo, nuevo in diferencias["cambiadas"]))
    elif anterior:
        st.success("La estructura coincide con la firma guardada; se conserva el mapeo.")
    st.caption(f"Muestra de {min(10, len(datos))} filas de {len(datos):,} leídas para validar columnas y tipos.")
    st.dataframe(datos.head(10), use_container_width=True, hide_index=True)
    return columnas, tipos, datos, candidato


def _fuente_sql(bloque: str) -> tuple[list[str], dict, None, dict | None]:
    from database.consultas import listar_esquemas, listar_tablas, obtener_columnas

    motores = list(st.session_state.get("bd_engines", {}))
    if not motores:
        st.info("Conecta una base de datos en Configuraciones → Conexiones de datos para seleccionar una tabla SQL.")
        return [], {}, None, None

    clave_motor = f"_vend_motor_{bloque}"
    fuente = st.session_state.get(f"vend_fuente_{bloque}") or {}
    if st.session_state.get(clave_motor) not in motores:
        motor_guardado = fuente.get("motor")
        st.session_state[clave_motor] = motor_guardado if motor_guardado in motores else motores[0]
    motor = st.selectbox("Conexión existente", motores, key=clave_motor)
    engine = st.session_state["bd_engines"][motor]
    try:
        esquemas = listar_esquemas(engine)
        opciones_esquema = ["(predeterminado)"] + esquemas
        clave_esquema = f"_vend_esquema_{bloque}"
        esquema_guardado = fuente.get("esquema") or "(predeterminado)"
        if st.session_state.get(clave_esquema) not in opciones_esquema:
            st.session_state[clave_esquema] = esquema_guardado if esquema_guardado in opciones_esquema else opciones_esquema[0]
        esquema_ui = st.selectbox("Esquema", opciones_esquema, key=clave_esquema)
        esquema = None if esquema_ui == "(predeterminado)" else esquema_ui
        tablas = listar_tablas(engine, esquema)
        if not tablas:
            st.info("No hay tablas o vistas en el esquema seleccionado.")
            return [], {}, None, None
        clave_tabla = f"_vend_tabla_{bloque}"
        tabla_guardada = fuente.get("tabla")
        if st.session_state.get(clave_tabla) not in tablas:
            st.session_state[clave_tabla] = tabla_guardada if tabla_guardada in tablas else tablas[0]
        tabla = st.selectbox("Tabla o vista", tablas, key=clave_tabla)
        columnas_df = obtener_columnas(engine, tabla, esquema)
        columnas = [str(columna) for columna in columnas_df["Columna"].dropna().tolist()]
        tipos = {
            str(fila["Columna"]): str(fila["Tipo de dato"])
            for _, fila in columnas_df.iterrows()
        }
        st.dataframe(columnas_df, use_container_width=True, hide_index=True)
        st.caption("En esta etapa solo se consultan metadatos; la lectura de filas se configura en la etapa de carga.")
        return columnas, tipos, None, {
            "tipo": "SQL",
            "motor": motor,
            "esquema": esquema,
            "tabla": tabla,
            "firma_estructura": firma_estructura(columnas, tipos),
        }
    except Exception as exc:
        st.error(f"No se pudieron consultar metadatos de la tabla SQL: {str(exc)[:400]}")
        return [], {}, None, None


def _mostrar_validacion(bloque: str, mapeo: dict, columnas: list[str], tipos: dict, datos) -> None:
    resultado = validar_mapeo(bloque, mapeo, columnas, datos=datos, tipos=tipos)
    if resultado["faltantes_obligatorios"]:
        st.warning("Para habilitar el procesamiento: " + "; ".join(resultado["faltantes_obligatorios"]))
    else:
        st.success("Los campos obligatorios están asignados.")
    if resultado["columnas_ausentes"]:
        st.warning("Mapeo guardado con columnas que ya no existen: " + ", ".join(resultado["columnas_ausentes"]))
    if resultado["conflictos_columnas"]:
        for conflicto in resultado["conflictos_columnas"]:
            st.warning(f"La columna «{conflicto['columna']}» se asignó a campos incompatibles: {', '.join(conflicto['campos'])}.")
    if resultado["tipos_invalidos"]:
        for problema in resultado["tipos_invalidos"]:
            st.warning(f"Tipo no compatible para {problema['campo']}: se esperaba {problema['esperado']} en «{problema['columna']}».")
    porcentajes = [
        {"Campo": CAMPOS[bloque][campo].etiqueta, "% nulos": (f"{porcentaje:.2f} %" if porcentaje is not None else "N/D (sin filas consultadas)")}
        for campo, porcentaje in resultado["porcentaje_nulos"].items()
    ]
    if porcentajes:
        st.dataframe(porcentajes, use_container_width=True, hide_index=True)

    st.markdown("**Indicadores según el mapeo**")
    for indicador in indicadores_disponibles(bloque, mapeo, columnas):
        icono = "✅" if indicador["habilitado"] else "⏳"
        st.caption(f"{icono} {indicador['indicador']} — {indicador['motivo']}")


def _editar_mapeo(bloque: str, columnas: list[str], tipos: dict, datos, fuente_candidata: dict) -> None:
    columnas = [str(columna) for columna in columnas]
    guardado = st.session_state.get(f"vend_map_{bloque}")
    if not isinstance(guardado, dict):
        guardado = {}
    sugerido = detectar_mapeo(bloque, columnas)
    if st.button("Sugerir columnas", key=f"_vend_sugerir_{bloque}", help="La detección es una sugerencia editable y no asigna columnas de forma irreversible."):
        for campo, columna in sugerido.items():
            st.session_state[f"_vend_campo_{bloque}_{campo}"] = columna if columna in columnas else SIN_ASIGNAR

    opciones = [SIN_ASIGNAR] + columnas
    campos = list(CAMPOS[bloque].items())
    for inicio in range(0, len(campos), 3):
        for columna_ui, (campo, definicion) in zip(st.columns(3, gap="medium"), campos[inicio:inicio + 3]):
            clave = f"_vend_campo_{bloque}_{campo}"
            if clave not in st.session_state:
                asignada = guardado.get(campo)
                if asignada not in columnas:
                    asignada = sugerido.get(campo) if not guardado else None
                st.session_state[clave] = asignada if asignada in columnas else SIN_ASIGNAR
            elif st.session_state[clave] not in opciones:
                st.session_state[clave] = SIN_ASIGNAR
            columna_ui.selectbox(
                definicion.etiqueta,
                opciones,
                key=clave,
                help=f"{definicion.nivel.capitalize()} · tipo esperado: {definicion.tipo}.",
            )

    historicos = _editar_mapeo_historico(columnas) if bloque == "comercial" else {}

    mapeo_actual = {
        campo: (st.session_state.get(f"_vend_campo_{bloque}_{campo}") or SIN_ASIGNAR)
        for campo in CAMPOS[bloque]
    }
    _mostrar_validacion(bloque, mapeo_actual, columnas, tipos, datos)
    if st.button("Guardar configuración", key=f"_vend_guardar_{bloque}", type="primary"):
        mapeo_guardado = {
            campo: (None if valor == SIN_ASIGNAR else valor)
            for campo, valor in mapeo_actual.items()
        }
        st.session_state[f"vend_map_{bloque}"] = mapeo_guardado
        st.session_state[f"vend_fuente_{bloque}"] = dict(fuente_candidata)
        if bloque == "comercial":
            for campo, clave in (
                ("unidades", "vend_historico_unidades"),
                ("ventas_netas", "vend_historico_ventas_netas"),
            ):
                st.session_state[clave] = historicos.get(campo, [None] * 12)
        st.session_state["vend_config_version"] = 1
        guardar_estado_persistente()
        st.success("Configuración guardada. Los archivos y las credenciales SQL no se almacenan.")


def _render_bloque(bloque: str, titulo: str) -> None:
    clave_fuente = f"vend_fuente_{bloque}"
    fuente = st.session_state.get(clave_fuente)
    if not isinstance(fuente, dict):
        fuente = {}
    tipo = _inicializar_tipo(bloque, fuente)
    fuente = _manejar_cambio_origen(bloque, tipo, fuente)
    st.markdown(f"#### {titulo}")
    if tipo == "SQL":
        columnas, tipos, datos, candidata = _fuente_sql(bloque)
    else:
        columnas, tipos, datos, candidata = _fuente_archivo(bloque, tipo, fuente)
    if columnas and candidata:
        anterior = fuente.get("firma_estructura") or []
        actual = candidata.get("firma_estructura") or []
        if anterior and anterior != actual:
            st.caption("La firma nueva se guardará únicamente al confirmar la configuración.")
        _editar_mapeo(bloque, columnas, tipos, datos, candidata)
    elif st.session_state.get(f"vend_map_{bloque}"):
        st.caption("Mapeo guardado: " + ", ".join(
            f"{CAMPOS[bloque][campo].etiqueta} → {columna}"
            for campo, columna in st.session_state[f"vend_map_{bloque}"].items()
            if campo in CAMPOS[bloque] and columna
        ))


def render_mapeo() -> None:
    """Pinta configuración y persistencia de fuentes separadas por bloque."""
    with st.expander("Vendedores · Mapeo", expanded=False):
        st.caption("Configura las fuentes comerciales y de proveedores por separado; el mapeo general del inventario no se modifica.")
        st.caption("Con Supabase, las preferencias se aíslan por usuario y empresa. Sin Supabase, el archivo local es compartido y no aísla usuarios/empresas; en Render el disco es efímero, por lo que la persistencia requiere Supabase.")
        comercial, proveedores = st.tabs(["Comercial", "Proveedores"])
        with comercial:
            _render_bloque("comercial", "Fuente comercial")
        with proveedores:
            _render_bloque("proveedores", "Fuente de proveedores")


def _editar_mapeo_historico(columnas: list[str]) -> dict[str, list[str | None]]:
    st.markdown("**Histórico mensual (opcional)**")
    st.caption(
        "Selecciona M.12 y M.1 para cada serie; las columnas intermedias se detectan por su nomenclatura. "
        "Si no tienes columnas mensuales, el Dashboard las calcula con fecha, cantidad e importe."
    )
    opciones = [SIN_ASIGNAR] + columnas
    mapeos: dict[str, list[str | None]] = {}
    for campo, clave_guardado, titulo in (
        ("unidades", "vend_historico_unidades", "Ventas de unidades por mes"),
        ("ventas_netas", "vend_historico_ventas_netas", "Ventas netas por mes"),
    ):
        st.caption(titulo)
        guardadas = st.session_state.get(clave_guardado)
        if not isinstance(guardadas, list):
            guardadas = []
        extremos = st.columns(2, gap="small")
        for ui, mes, indice, etiqueta in (
            (extremos[0], 12, 0, "M.12 · más antiguo"),
            (extremos[1], 1, 11, "M.1 · más reciente"),
        ):
            clave = f"_vend_historico_{campo}_m{mes}"
            if clave not in st.session_state:
                anterior = guardadas[indice] if indice < len(guardadas) else None
                st.session_state[clave] = anterior if anterior in columnas else SIN_ASIGNAR
            elif st.session_state[clave] not in opciones:
                st.session_state[clave] = SIN_ASIGNAR
            ui.selectbox(etiqueta, opciones, key=clave)

        columna_m12 = st.session_state[f"_vend_historico_{campo}_m12"]
        columna_m1 = st.session_state[f"_vend_historico_{campo}_m1"]
        resueltas = resolver_columnas_historicas(columnas, columna_m12, columna_m1)
        if len(guardadas) == 12 and guardadas[0] == columna_m12 and guardadas[-1] == columna_m1:
            resueltas = [actual or anterior for actual, anterior in zip(resueltas, guardadas)]
        detectadas = sum(columna is not None for columna in resueltas)
        mapeos[campo] = resueltas
        if detectadas:
            st.caption(f"Columnas reconocidas: {detectadas}/12 (M.12 → M.1).")
        elif columna_m12 != SIN_ASIGNAR or columna_m1 != SIN_ASIGNAR:
            st.caption("No se reconoció una secuencia común M.12–M.1; verifica que los encabezados incluyan el número de mes.")
    return mapeos


def _datos_dashboard(bloque: str) -> tuple[pd.DataFrame | None, bool]:
    """Obtiene filas solo al abrir el Dashboard; SQL se limita a columnas mapeadas."""
    fuente = st.session_state.get(f"vend_fuente_{bloque}")
    mapeo = st.session_state.get(f"vend_map_{bloque}")
    if not isinstance(fuente, dict) or not isinstance(mapeo, dict):
        return None, False
    if fuente.get("tipo") != "SQL":
        datos = st.session_state.get(f"_vend_datos_{bloque}")
        firma = st.session_state.get(f"_vend_firma_{bloque}")
        if isinstance(datos, pd.DataFrame) and firma == fuente.get("firma_estructura"):
            return datos, False
        return None, False

    motor = st.session_state.get("bd_engines", {}).get(fuente.get("motor"))
    if motor is None:
        return None, False
    historial = []
    if bloque == "comercial":
        historial = (
            st.session_state.get("vend_historico_unidades", [])
            + st.session_state.get("vend_historico_ventas_netas", [])
        )
    columnas = list(dict.fromkeys(
        str(columna) for columna in [*mapeo.values(), *historial]
        if columna and columna != SIN_ASIGNAR
    ))
    if not columnas:
        return pd.DataFrame(), False

    from sqlalchemy import MetaData, Table, select

    tabla = Table(
        fuente["tabla"], MetaData(), schema=fuente.get("esquema"), autoload_with=motor,
    )
    seleccionadas = [columna for columna in columnas if columna in tabla.c]
    if not seleccionadas:
        return pd.DataFrame(), False
    consulta = select(*(tabla.c[columna] for columna in seleccionadas)).limit(100_000)
    with motor.connect() as conexion:
        filas = conexion.execute(consulta).fetchall()
    return pd.DataFrame.from_records(filas, columns=seleccionadas), len(filas) == 100_000


def _mostrar_dashboard_comercial() -> None:
    mapeo = st.session_state.get("vend_map_comercial") or {}
    try:
        datos, truncados = _datos_dashboard("comercial")
    except Exception as exc:
        st.error(f"No se pudieron leer los datos comerciales: {str(exc)[:400]}")
        return
    if datos is None:
        st.info("Configura y guarda la fuente comercial en Configuraciones → Vendedores · Mapeo; vuelve a cargar el archivo después de abrir la aplicación.")
        return
    if datos.empty:
        st.info("La fuente comercial no contiene filas o no tiene columnas mapeadas disponibles.")
        return

    series = construir_series_mensuales(
        datos,
        mapeo,
        st.session_state.get("vend_historico_unidades"),
        st.session_state.get("vend_historico_ventas_netas"),
    )
    unidades = series["Unidades"].dropna()
    ventas = series["Ventas netas"].dropna()
    columnas = st.columns(4)
    columnas[0].metric("Unidades vendidas · 12 meses", f"{unidades.sum():,.0f}" if len(unidades) else "No disponible",
                       help=f"Suma de los meses con datos asignados. Cobertura: {len(unidades)}/12 meses.")
    columnas[1].metric("Promedio mensual de unidades", f"{unidades.mean():,.1f}" if len(unidades) else "No disponible",
                       help=f"Unidades acumuladas divididas por los meses con datos. Cobertura: {len(unidades)}/12.")
    columnas[2].metric("Ventas netas · 12 meses", f"{ventas.sum():,.2f}" if len(ventas) else "No disponible",
                       help=f"Suma de ventas netas disponibles. Cobertura: {len(ventas)}/12 meses.")
    columnas[3].metric("Promedio mensual neto", f"{ventas.mean():,.2f}" if len(ventas) else "No disponible",
                       help=f"Ventas netas divididas por los meses con datos. Cobertura: {len(ventas)}/12.")

    st.caption("M.12 es el periodo más antiguo y M.1 el más reciente disponible. Los meses anteriores al inicio real de los datos no se cuentan como cero.")
    if truncados:
        st.warning("La consulta SQL alcanzó el límite de 100.000 filas; los indicadores se calcularon sobre las filas leídas.")
    grafico_unidades, grafico_ventas = st.columns(2)
    with grafico_unidades:
        st.markdown("#### Unidades por mes")
        if len(unidades):
            graficos.mostrar(graficos.area(series.dropna(subset=["Unidades"]), "Mes", "Unidades"))
        else:
            st.info("Falta mapear: columnas M.12–M.1 de unidades o Cantidad y Fecha de venta.")
    with grafico_ventas:
        st.markdown("#### Ventas netas por mes")
        if len(ventas):
            graficos.mostrar(graficos.area(series.dropna(subset=["Ventas netas"]), "Mes", "Ventas netas"))
        else:
            st.info("Falta mapear: columnas M.12–M.1 de ventas netas o Fecha de venta e importe.")

    ranking = resumir_por_entidad(datos, mapeo, "vendedor", "comercial")
    if not ranking.empty:
        st.markdown("#### Ventas por vendedor")
        st.dataframe(ranking.head(20), use_container_width=True, hide_index=True)
    elif not mapeo.get("vendedor"):
        st.caption("El ranking por vendedor estará disponible al mapear Vendedor.")


def _mostrar_dashboard_proveedores() -> None:
    mapeo = st.session_state.get("vend_map_proveedores") or {}
    try:
        datos, truncados = _datos_dashboard("proveedores")
    except Exception as exc:
        st.error(f"No se pudieron leer los datos de proveedores: {str(exc)[:400]}")
        return
    if datos is None:
        st.info("Configura y guarda la fuente de proveedores en Configuraciones → Vendedores · Mapeo.")
        return
    if datos.empty:
        st.info("La fuente de proveedores no contiene filas o no tiene columnas mapeadas disponibles.")
        return

    ranking = resumir_por_entidad(datos, mapeo, "proveedor", "proveedores")
    compras = ranking["Ventas netas"].dropna() if not ranking.empty else pd.Series(dtype="float64")
    unidades = ranking["Unidades"].dropna() if not ranking.empty else pd.Series(dtype="float64")
    columnas = st.columns(3)
    columnas[0].metric("Compras registradas", f"{compras.sum():,.2f}" if len(compras) else "No disponible",
                       help="Suma del importe de compra mapeado o cantidad por costo unitario.")
    columnas[1].metric("Unidades compradas", f"{unidades.sum():,.0f}" if len(unidades) else "No disponible")
    columnas[2].metric("Proveedores con actividad", f"{ranking['Proveedor'].nunique():,}" if not ranking.empty else "No disponible")
    if truncados:
        st.warning("La consulta SQL alcanzó el límite de 100.000 filas; los indicadores se calcularon sobre las filas leídas.")
    if not ranking.empty:
        ranking = ranking.rename(columns={"Ventas netas": "Compras"})
        st.markdown("#### Compras por proveedor")
        st.dataframe(ranking.head(20), use_container_width=True, hide_index=True)
        grafico = ranking.dropna(subset=["Compras"]).head(10)
        if not grafico.empty:
            graficos.mostrar(graficos.barras_h(grafico, "Proveedor", "Compras", alto=300))


def render_dashboard() -> None:
    """Renderiza los análisis independientes de fuentes comerciales y proveedores."""
    st.markdown("### Indicadores de Vendedores y Proveedores")
    comercial, proveedores = st.tabs(
        ["Comercial", "Proveedores"], key="vend_dashboard_secciones", on_change="rerun",
    )
    for tab, renderizador in (
        (comercial, _mostrar_dashboard_comercial),
        (proveedores, _mostrar_dashboard_proveedores),
    ):
        if not bool(getattr(tab, "open", True)):
            continue
        with tab:
            renderizador()