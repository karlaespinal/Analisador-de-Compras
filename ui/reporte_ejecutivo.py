"""Interfaz del exportador ejecutivo PDF integrado en Dashboard > Presentación."""
from __future__ import annotations

import re
from datetime import datetime

import streamlit as st

from core import reporte_ejecutivo as datos_reporte
from core import reporte_pdf

CLAVE_COLECTOR = "_arex_reporte_pdf_colector"
CLAVE_DIALOGO = "_arex_reporte_pdf_dialogo"
CLAVE_PDF_CACHE = "_arex_reporte_pdf_cache"
CLAVE_IA_CACHE = "_arex_reporte_ia_cache"


def iniciar_colector(categorias: list[str]) -> dict:
    alcance = (
        st.session_state.get("_auth_usuario_id"),
        st.session_state.get("_auth_empresa_id"),
    )
    alcance_anterior = st.session_state.get("_arex_reporte_pdf_alcance")
    if alcance_anterior is not None and alcance_anterior != alcance:
        for clave in (CLAVE_PDF_CACHE, CLAVE_IA_CACHE, CLAVE_DIALOGO):
            st.session_state.pop(clave, None)
    st.session_state["_arex_reporte_pdf_alcance"] = alcance
    colector = {"categoria_actual": None, "categorias": categorias, "secciones": {}}
    st.session_state[CLAVE_COLECTOR] = colector
    return colector


def seleccionar_categoria(categoria: str) -> None:
    colector = st.session_state.get(CLAVE_COLECTOR)
    if isinstance(colector, dict):
        colector["categoria_actual"] = categoria
        colector["secciones"].setdefault(categoria, {"graficos": [], "tablas": []})


def registrar_grafico(titulo: str, subtitulo: str, chart, datos,
                      orientacion: str = "portrait") -> None:
    colector = st.session_state.get(CLAVE_COLECTOR)
    if not isinstance(colector, dict) or not colector.get("categoria_actual"):
        return
    seccion = colector["secciones"].setdefault(
        colector["categoria_actual"], {"graficos": [], "tablas": []},
    )
    seccion["graficos"].append({
        "titulo": str(titulo), "subtitulo": str(subtitulo or ""),
        "chart": chart, "datos": datos,
        "orientacion": "landscape" if orientacion == "landscape" else "portrait",
    })


def registrar_tabla(titulo: str, datos, filas_total: int | None = None) -> None:
    colector = st.session_state.get(CLAVE_COLECTOR)
    if not isinstance(colector, dict) or not colector.get("categoria_actual"):
        return
    seccion = colector["secciones"].setdefault(
        colector["categoria_actual"], {"graficos": [], "tablas": []},
    )
    seccion["tablas"].append({
        "titulo": str(titulo), "datos": datos.copy(deep=False),
        "filas_total": int(filas_total if filas_total is not None else len(datos)),
    })


def boton_exportar() -> None:
    if st.button(
        "EXPORTAR PRESENTACIÓN PDF", key="arex_exportar_presentacion_pdf",
        type="primary", icon=":material/picture_as_pdf:",
    ):
        st.session_state[CLAVE_DIALOGO] = True


def _empresa_activa() -> str:
    empresa_id = st.session_state.get("_auth_empresa_id")
    membresias = st.session_state.get("_auth_membresias", [])
    if isinstance(membresias, dict):
        membresias = list(membresias.values())
    for membresia in membresias if isinstance(membresias, (list, tuple)) else []:
        empresa = membresia.get("empresa") if isinstance(membresia, dict) else None
        if isinstance(empresa, dict) and empresa.get("id") == empresa_id:
            return str(empresa.get("nombre_comercial") or empresa.get("nombre") or "")
    return str(st.session_state.get("_auth_empresa_nombre", "") or "")


def _filtros_actuales() -> str:
    etiquetas = (("f_proc", "Procedencia"), ("f_grupo", "Grupo"), ("f_prov", "Proveedor"))
    activos = []
    for clave, etiqueta in etiquetas:
        valores = st.session_state.get(clave) or []
        if not isinstance(valores, (list, tuple, set)):
            valores = [valores]
        if valores:
            activos.append(f"{etiqueta}: {', '.join(map(str, valores))}")
    return " · ".join(activos) if activos else "Sin filtros globales"


def dialogo_si_solicitado(colector: dict, kpis: dict, descripciones: dict) -> None:
    if st.session_state.get(CLAVE_DIALOGO):
        _dialogo_configuracion(colector, kpis, descripciones)


@st.dialog("Configurar presentación ejecutiva", width="large")
def _dialogo_configuracion(colector: dict, kpis: dict, descripciones: dict) -> None:
    empresa_sesion = _empresa_activa()
    usuario = st.session_state.get("_auth_usuario", {})
    nombre_usuario = " ".join(filter(None, (
        str(usuario.get("nombre_completo", "")).strip(),
        str(usuario.get("email", "")).strip(),
    ))) if isinstance(usuario, dict) else ""
    st.caption("El informe utilizará únicamente los análisis capturados en esta Presentación y sus filtros actuales.")

    with st.form("arex_formulario_exportacion_pdf"):
        opciones_plantilla = datos_reporte.reporte_plantillas.opciones_plantillas()
        plantilla_id = st.selectbox(
            "Plantilla editorial",
            options=[identificador for identificador, _ in opciones_plantilla],
            format_func=lambda identificador: dict(opciones_plantilla)[identificador],
            key="arex_pdf_plantilla",
        )
        plantilla = datos_reporte.reporte_plantillas.obtener_plantilla(plantilla_id)
        st.caption(plantilla["descripcion"])
        compania = st.text_input(
            "Nombre de la compañía *", value=empresa_sesion, max_chars=140,
            key="arex_pdf_compania",
        )
        proyecto = st.text_input("Nombre del proyecto *", max_chars=140, key="arex_pdf_proyecto")
        responsable = st.text_input(
            "Responsable del informe", value=nombre_usuario or "", max_chars=140,
            key="arex_pdf_responsable",
        )
        fecha_informe = st.date_input(
            "Fecha de elaboración", value=datetime.now().date(), key="arex_pdf_fecha",
        )
        logotipo = st.file_uploader(
            "Logotipo opcional", type=["png", "jpg", "jpeg"], key="arex_pdf_logotipo",
        )
        objetivo = st.text_area(
            "Objetivo estratégico de la presentación *", max_chars=1000,
            placeholder="¿Qué deseas investigar, qué preguntas debe responder y qué decisiones respaldará el informe?",
            key="arex_pdf_objetivo",
        )
        publico = st.selectbox(
            "Público objetivo", datos_reporte.PUBLICOS,
            index=datos_reporte.PUBLICOS.index(plantilla["publico"]),
            key=f"arex_pdf_publico_{plantilla_id}",
        )
        enfoque = st.selectbox(
            "Enfoque analítico", datos_reporte.ENFOQUES,
            index=datos_reporte.ENFOQUES.index(plantilla["enfoque"]),
            key=f"arex_pdf_enfoque_{plantilla_id}",
        )
        profundidad = st.selectbox(
            "Nivel de profundidad", datos_reporte.PROFUNDIDADES,
            index=datos_reporte.PROFUNDIDADES.index(plantilla["profundidad"]),
            help=("Ejecutiva: indicadores, hallazgos, riesgos y decisiones prioritarias. Analítica: "
                  "interpreta gráficos, tendencias y comparaciones. Detallada: profundiza en estadísticas, "
                  "tablas, metodología, limitaciones y anexos."),
            key=f"arex_pdf_profundidad_{plantilla_id}",
        )
        capitulos_disponibles = plantilla["capitulos"]
        capitulos_seleccionados = st.multiselect(
            "Capítulos a incluir",
            options=[capitulo["id"] for capitulo in capitulos_disponibles],
            default=[capitulo["id"] for capitulo in capitulos_disponibles],
            format_func=lambda identificador: next(
                capitulo["titulo"] for capitulo in capitulos_disponibles
                if capitulo["id"] == identificador
            ),
            key=f"arex_pdf_capitulos_{plantilla_id}",
            help="Los capítulos sin datos suficientes se omitirán automáticamente.",
        )
        orientacion = st.selectbox(
            "Orientación", ("Automática", "Vertical", "Horizontal"), key="arex_pdf_orientacion",
            help="El tamaño de papel es A4; la orientación automática se adapta al gráfico o tabla.",
        )
        st.caption("Tamaño de página: A4")
        fuentes = st.text_input(
            "Fuentes de información", value="Datos y visualizaciones capturados desde AREX",
            max_chars=300, key="arex_pdf_fuentes",
        )
        periodo = st.text_input(
            "Período analizado", max_chars=160, key="arex_pdf_periodo",
            help="Si se deja vacío, se intentará identificar el período a partir de las columnas de fecha o mes.",
        )
        c_indice, c_numero = st.columns(2)
        incluir_indice = c_indice.checkbox("Incluir índice", value=True, key="arex_pdf_indice")
        incluir_numeracion = c_numero.checkbox("Numerar páginas", value=True, key="arex_pdf_numeracion")
        c_encabezado, c_metodologia = st.columns(2)
        incluir_encabezado_pie = c_encabezado.checkbox(
            "Incluir encabezados y pies de página", value=True, key="arex_pdf_encabezado_pie",
        )
        incluir_metodologia = c_metodologia.checkbox(
            "Incluir metodología", value=True, key="arex_pdf_metodologia",
        )
        incluir_anexos = st.checkbox("Incluir anexos y tablas ampliadas", value=False, key="arex_pdf_anexos")
        incluir_fuentes_periodo = st.checkbox(
            "Incluir fuentes y período analizado", value=True, key="arex_pdf_fuentes_periodo",
        )
        c_generar, c_cancelar = st.columns(2)
        generar = c_generar.form_submit_button("Generar PDF", type="primary", use_container_width=True)
        cancelar = c_cancelar.form_submit_button("Cancelar", use_container_width=True)

    if cancelar:
        st.session_state[CLAVE_DIALOGO] = False
        st.rerun()
    if not generar:
        return
    if not compania.strip() or not proyecto.strip() or not objetivo.strip():
        st.error("Completa el nombre de la compañía, el proyecto y el objetivo antes de continuar.")
        return
    if not capitulos_seleccionados:
        st.error("Selecciona al menos un capítulo para estructurar el informe.")
        return

    opciones = {
        "publico": publico, "enfoque": enfoque, "orientacion": orientacion,
        "plantilla_id": plantilla_id,
        "capitulos_seleccionados": ",".join(capitulos_seleccionados),
        "incluir_indice": incluir_indice, "incluir_numeracion": incluir_numeracion,
        "incluir_encabezado_pie": incluir_encabezado_pie,
        "incluir_metodologia": incluir_metodologia, "incluir_anexos": incluir_anexos,
        "incluir_fuentes_periodo": incluir_fuentes_periodo,
    }
    bytes_logotipo = logotipo.getvalue() if logotipo is not None else None
    if bytes_logotipo and len(bytes_logotipo) > 2 * 1024 * 1024:
        st.error("El logotipo debe ocupar como máximo 2 MB.")
        return
    reporte = datos_reporte.preparar_reporte(colector, kpis, descripciones, profundidad, opciones)
    if not reporte["secciones"]:
        st.warning("No hay dashboards con gráficos o tablas que contengan datos válidos para exportar.")
        return

    filtros = f"{_filtros_actuales()} · Empresa activa: {empresa_sesion or 'No especificada'}"
    empresa_id = str(st.session_state.get("_auth_empresa_id") or "")
    usuario_id = str(st.session_state.get("_auth_usuario_id") or "")
    opciones_pdf = {
        **opciones, "logotipo": bytes_logotipo,
        "compania": compania.strip(), "proyecto": proyecto.strip(),
        "responsable": responsable.strip(), "fecha_informe": fecha_informe.isoformat(),
        "fuentes": fuentes.strip() or "Datos y visualizaciones capturados desde AREX",
        "filtros": filtros,
        "periodo_analizado": periodo.strip() or datos_reporte.periodo_reporte(reporte),
        "orientacion": {
            "Automática": "auto", "Vertical": "portrait", "Horizontal": "landscape",
        }[orientacion],
        "incluir_indice": incluir_indice, "incluir_numeracion": incluir_numeracion,
        "incluir_encabezado_pie": incluir_encabezado_pie,
        "incluir_metodologia": incluir_metodologia, "incluir_anexos": incluir_anexos,
    }
    clave = datos_reporte.clave_reporte(
        reporte, compania, proyecto, objetivo, empresa_id, usuario_id, filtros, opciones_pdf,
    )
    try:
        from core.arex import obtener_api_key
        clave += ":gemini" if obtener_api_key() else ":sin-gemini"
    except Exception:
        clave += ":sin-gemini"

    resultado_cache = st.session_state.get(CLAVE_PDF_CACHE)
    if isinstance(resultado_cache, dict) and resultado_cache.get("clave") == clave:
        resultado = resultado_cache
        st.info("Se reutilizó el PDF ya generado porque los datos, filtros, objetivo y nivel no han cambiado.")
    else:
        metadata = {
            "compania": compania.strip(),
            "proyecto": proyecto.strip(),
            "objetivo": objetivo.strip(),
            "fecha_generacion": datetime.now().astimezone().strftime("%d/%m/%Y %H:%M %Z"),
            "fecha_informe": fecha_informe.strftime("%d/%m/%Y"),
            "responsable": responsable.strip() or nombre_usuario or usuario_id,
            "usuario": responsable.strip() or nombre_usuario or usuario_id,
            "empresa_activa": empresa_sesion,
            "filtros": filtros,
            "fuentes": opciones_pdf["fuentes"],
            "periodo_analizado": opciones_pdf["periodo_analizado"],
            "logotipo": bytes_logotipo,
            "publico": publico, "enfoque": enfoque,
            "plantilla": reporte["plantilla"]["nombre"],
            "orientacion": opciones_pdf["orientacion"], "tamano_papel": "A4",
            "incluir_indice": incluir_indice,
            "incluir_numeracion": incluir_numeracion,
            "incluir_encabezado_pie": incluir_encabezado_pie,
            "incluir_metodologia": incluir_metodologia,
            "incluir_anexos": incluir_anexos,
            "incluir_fuentes_periodo": incluir_fuentes_periodo,
        }
        with st.status("Preparando información del informe…", expanded=True) as estado:
            estado.update(label="Identificando dashboards con información válida…", state="running")
            secciones_validas = len(reporte["secciones"])

            estado.update(label="Procesando visualizaciones existentes…", state="running")
            imagenes, errores_graficos = reporte_pdf.renderizar_graficos(reporte)

            estado.update(label="Generando interpretaciones agrupadas con Arex…", state="running")
            cache_ia = st.session_state.get(CLAVE_IA_CACHE, {})
            interpretaciones = cache_ia.get(clave) if isinstance(cache_ia, dict) else None
            motivo_ia = None
            if interpretaciones is None:
                interpretaciones, motivo_ia = datos_reporte.generar_interpretaciones(
                    reporte, objetivo.strip(), compania.strip(), proyecto.strip(), opciones_pdf,
                )
                if interpretaciones is not None:
                    cache_ia = dict(cache_ia) if isinstance(cache_ia, dict) else {}
                    cache_ia[clave] = interpretaciones
                    while len(cache_ia) > 4:
                        cache_ia.pop(next(iter(cache_ia)))
                    st.session_state[CLAVE_IA_CACHE] = cache_ia
            ia_disponible = interpretaciones is not None
            if not ia_disponible:
                interpretaciones = datos_reporte.interpretacion_contingencia(reporte, motivo_ia)

            estado.update(label="Construyendo el documento PDF…", state="running")
            try:
                pdf = reporte_pdf.crear_pdf(reporte, metadata, interpretaciones, imagenes, errores_graficos)
            except Exception as exc:
                estado.update(label="No se pudo construir el documento PDF.", state="error", expanded=True)
                st.error(f"No se pudo generar el PDF: {exc}")
                return
            nombre_archivo = _nombre_archivo(proyecto.strip())
            resultado = {
                "clave": clave, "pdf": pdf, "nombre_archivo": nombre_archivo,
                "dashboards_incluidos": secciones_validas,
                "dashboards_excluidos": reporte["dashboards_excluidos"],
                "graficos_incluidos": sum(len(s["graficos"]) for s in reporte["secciones"]),
                "graficos_no_renderizados": errores_graficos,
                "ia_disponible": ia_disponible,
                "motivo_ia": motivo_ia,
            }
            st.session_state[CLAVE_PDF_CACHE] = resultado
            imagenes.clear()
            estado.update(label="Presentación PDF finalizada.", state="complete", expanded=False)

    st.success(
        f"PDF listo: {resultado['dashboards_incluidos']} dashboards incluidos y "
        f"{resultado['dashboards_excluidos']} excluidos por falta de visualizaciones o datos válidos."
    )
    if not resultado["ia_disponible"]:
        st.warning("El PDF se generó sin interpretaciones automáticas. " + str(resultado.get("motivo_ia") or ""))
    if resultado.get("graficos_no_renderizados"):
        st.warning(
            f"{resultado['graficos_no_renderizados']} gráficos no se pudieron convertir a imagen; "
            "el informe conserva los datos representativos disponibles."
        )
    st.download_button(
        "Descargar presentación PDF", data=resultado["pdf"],
        file_name=resultado["nombre_archivo"], mime="application/pdf",
        key="arex_descargar_presentacion_pdf", type="primary", on_click="ignore",
    )


def _nombre_archivo(proyecto: str) -> str:
    limpio = re.sub(r"[^\w-]+", "_", proyecto, flags=re.UNICODE).strip("_")
    return f"informe_ejecutivo_arex_{limpio or 'presentacion'}.pdf"
