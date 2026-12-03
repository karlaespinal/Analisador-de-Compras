"""Renderizado de figuras y construcción en memoria de informes ejecutivos PDF."""
from __future__ import annotations

import hashlib
import json
from html import escape
from io import BytesIO


def renderizar_graficos(reporte: dict) -> tuple[dict[str, bytes], int]:
    """Exporta figuras Altair a PNG; los fallos individuales no cancelan el informe."""
    try:
        import vl_convert as vlc
    except ImportError:
        return {}, sum(len(seccion["graficos"]) for seccion in reporte["secciones"])

    imagenes: dict[str, bytes] = {}
    errores = 0
    renderizados = {}
    for indice_seccion, seccion in enumerate(reporte["secciones"]):
        for indice_grafico, grafico in enumerate(seccion["graficos"]):
            try:
                especificacion = grafico["chart"].to_dict()
                firma = hashlib.sha256(
                    json.dumps(especificacion, sort_keys=True, ensure_ascii=False, default=str).encode("utf-8"),
                ).hexdigest()
                if firma not in renderizados:
                    renderizados[firma] = vlc.vegalite_to_png(especificacion, scale=2)
                imagenes[f"{indice_seccion}:{indice_grafico}"] = renderizados[firma]
            except Exception:
                errores += 1
    return imagenes, errores


def crear_pdf(reporte: dict, metadatos: dict, interpretaciones: dict,
              imagenes: dict[str, bytes], errores_graficos: int = 0) -> bytes:
    """Genera un PDF A4 con portadas, secciones, gráficos, tablas y paginación."""
    try:
        from reportlab.lib import colors
        from reportlab.lib.enums import TA_CENTER
        from reportlab.lib.pagesizes import A4, landscape
        from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
        from reportlab.lib.units import cm
        from reportlab.platypus import (
            BaseDocTemplate, Frame, Image, KeepTogether, NextPageTemplate,
            PageBreak, PageTemplate, Paragraph, Spacer, Table, TableStyle,
        )
        from reportlab.platypus.tableofcontents import TableOfContents
    except ImportError as exc:
        raise RuntimeError(
            "Falta ReportLab para generar el PDF. Instala las dependencias de requirements.txt."
        ) from exc

    color_azul = colors.HexColor("#1D4ED8")
    color_navy = colors.HexColor("#0B1120")
    color_texto = colors.HexColor("#1E293B")
    color_secundario = colors.HexColor("#64748B")
    color_borde = colors.HexColor("#D8E1EF")
    salida = BytesIO()
    fecha = str(metadatos.get("fecha_generacion", ""))
    proyecto = str(metadatos.get("proyecto", "AREX"))
    incluir_encabezado_pie = bool(metadatos.get("incluir_encabezado_pie", True))
    incluir_numeracion = bool(metadatos.get("incluir_numeracion", True))

    class DocumentoEjecutivo(BaseDocTemplate):
        def __init__(self, buffer):
            super().__init__(
                buffer, pagesize=A4, leftMargin=1.6 * cm, rightMargin=1.6 * cm,
                topMargin=1.55 * cm, bottomMargin=1.55 * cm,
                title="Informe ejecutivo de análisis · AREX",
                author="AREX",
            )
            self.proyecto = proyecto
            self.fecha = fecha
            self.incluir_encabezado_pie = incluir_encabezado_pie
            self.incluir_numeracion = incluir_numeracion
            for nombre, tamano in (("portrait", A4), ("landscape", landscape(A4))):
                ancho, alto = tamano
                margen_lateral = 1.6 * cm
                frame = Frame(
                    margen_lateral, 1.45 * cm,
                    ancho - 2 * margen_lateral, alto - 3.05 * cm,
                    id=f"frame_{nombre}", leftPadding=0, rightPadding=0,
                    topPadding=0, bottomPadding=0,
                )
                self.addPageTemplates(PageTemplate(
                    id=nombre, frames=[frame], pagesize=tamano, onPage=self._encabezado_pie,
                ))

        def _encabezado_pie(self, canvas, doc):
            canvas.saveState()
            ancho, alto = doc.pagesize
            if self.incluir_encabezado_pie:
                canvas.setStrokeColor(color_borde)
                canvas.setLineWidth(0.5)
                canvas.line(1.6 * cm, alto - 1.12 * cm, ancho - 1.6 * cm, alto - 1.12 * cm)
                canvas.setFont("Helvetica-Bold", 8)
                canvas.setFillColor(color_azul)
                canvas.drawString(1.6 * cm, alto - 0.88 * cm, "AREX · EXECUTIVE INTELLIGENCE REPORT")
                canvas.setFont("Helvetica", 8)
                canvas.setFillColor(color_secundario)
                from reportlab.pdfbase.pdfmetrics import stringWidth

                texto_pie = f"{self.proyecto} · {self.fecha}"
                ancho_pie = ancho - 4.2 * cm
                if stringWidth(texto_pie, "Helvetica", 8) > ancho_pie:
                    while texto_pie and stringWidth(texto_pie + "…", "Helvetica", 8) > ancho_pie:
                        texto_pie = texto_pie[:-1]
                    texto_pie += "…"
                canvas.drawString(1.6 * cm, 0.82 * cm, texto_pie)
            if self.incluir_numeracion:
                canvas.setFont("Helvetica", 8)
                canvas.setFillColor(color_secundario)
                canvas.drawRightString(ancho - 1.6 * cm, 0.82 * cm, f"Página {doc.page}")
            canvas.restoreState()

        def afterFlowable(self, flowable):
            if isinstance(flowable, Paragraph) and flowable.style.name in {"ArexH1", "ArexH2"}:
                nivel = 0 if flowable.style.name == "ArexH1" else 1
                self.notify("TOCEntry", (nivel, flowable.getPlainText(), self.page))

    estilos = getSampleStyleSheet()
    estilos.add(ParagraphStyle(
        name="ArexTitle", parent=estilos["Title"], fontName="Helvetica-Bold",
        fontSize=26, leading=31, textColor=color_navy, alignment=TA_CENTER,
        spaceAfter=12,
    ))
    estilos.add(ParagraphStyle(
        name="ArexSubTitle", parent=estilos["Normal"], fontName="Helvetica-Bold",
        fontSize=13, leading=18, textColor=color_azul, alignment=TA_CENTER,
        spaceAfter=9,
    ))
    estilos.add(ParagraphStyle(
        name="ArexH1", parent=estilos["Heading1"], fontName="Helvetica-Bold",
        fontSize=17, leading=21, textColor=color_navy, spaceBefore=5, spaceAfter=9,
        keepWithNext=True,
    ))
    estilos.add(ParagraphStyle(
        name="ArexH2", parent=estilos["Heading2"], fontName="Helvetica-Bold",
        fontSize=11, leading=14, textColor=color_azul, spaceBefore=7, spaceAfter=5,
        keepWithNext=True,
    ))
    estilos.add(ParagraphStyle(
        name="ArexBody", parent=estilos["BodyText"], fontName="Helvetica",
        fontSize=9.2, leading=13, textColor=color_texto, spaceAfter=6,
    ))
    estilos.add(ParagraphStyle(
        name="ArexSmall", parent=estilos["BodyText"], fontName="Helvetica",
        fontSize=8, leading=10, textColor=color_secundario, spaceAfter=4,
    ))
    estilos.add(ParagraphStyle(
        name="ArexCover", parent=estilos["BodyText"], fontName="Helvetica",
        fontSize=10.5, leading=16, textColor=color_texto, alignment=TA_CENTER,
        spaceAfter=8,
    ))
    estilos.add(ParagraphStyle(
        name="ArexTableHeader", parent=estilos["BodyText"], fontName="Helvetica-Bold",
        fontSize=8, leading=10, textColor=colors.white,
    ))
    estilos.add(ParagraphStyle(
        name="ArexKpiLabel", parent=estilos["BodyText"], fontName="Helvetica-Bold",
        fontSize=7.5, leading=9, textColor=color_secundario, alignment=TA_CENTER,
    ))
    estilos.add(ParagraphStyle(
        name="ArexKpiValue", parent=estilos["BodyText"], fontName="Helvetica-Bold",
        fontSize=13, leading=16, textColor=color_navy, alignment=TA_CENTER,
    ))
    estilos.add(ParagraphStyle(
        name="ArexTOC", parent=estilos["Normal"], fontName="Helvetica",
        fontSize=9, leading=13, textColor=color_texto, leftIndent=12,
    ))
    estilos.add(ParagraphStyle(
        name="ArexTOCLevel2", parent=estilos["Normal"], fontName="Helvetica",
        fontSize=8, leading=11, textColor=color_secundario, leftIndent=25,
    ))

    def parrafo(valor, estilo="ArexBody"):
        return Paragraph(escape(str(valor or "")).replace("\n", "<br/>"), estilos[estilo])

    def tabla_pdf(cabeceras: list[str], filas: list[list], ancho: float):
        if not cabeceras:
            return None
        matriz = [[parrafo(valor, "ArexTableHeader") for valor in cabeceras]]
        for fila in filas:
            matriz.append([parrafo(valor, "ArexSmall") for valor in fila])
        pesos = []
        for indice, cabecera in enumerate(cabeceras):
            muestra = [str(cabecera)] + [str(fila[indice]) for fila in filas[:20] if indice < len(fila)]
            pesos.append(max(1.0, min(3.2, max(map(len, muestra), default=8) / 15)))
        suma_pesos = sum(pesos)
        anchos = [ancho * peso / suma_pesos for peso in pesos]
        tabla = Table(
            matriz, colWidths=anchos, repeatRows=1, hAlign="LEFT", splitByRow=1,
        )
        tabla.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), color_navy),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F3F6FB")]),
            ("GRID", (0, 0), (-1, -1), 0.35, color_borde),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("LEFTPADDING", (0, 0), (-1, -1), 5),
            ("RIGHTPADDING", (0, 0), (-1, -1), 5),
            ("TOPPADDING", (0, 0), (-1, -1), 5),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
        ]))
        return tabla

    def filas_a_tabla(filas: list[dict], ancho: float):
        if not filas:
            return []
        columnas = list(dict.fromkeys(columna for fila in filas for columna in fila))
        grupos = [columnas] if len(columnas) <= 8 else [
            [columnas[0], *columnas[inicio:inicio + 7]]
            for inicio in range(1, len(columnas), 7)
        ]
        tablas = []
        for columnas_grupo in grupos:
            filas_grupo = [
                [_formato_celda(fila.get(columna)) for columna in columnas_grupo]
                for fila in filas
            ]
            tabla = tabla_pdf([str(columna) for columna in columnas_grupo], filas_grupo, ancho)
            if tabla:
                tablas.append(tabla)
        return tablas

    def agregar_imagen(story, imagen: bytes, ancho_max: float, alto_max: float):
        from reportlab.lib.utils import ImageReader

        lector = ImageReader(BytesIO(imagen))
        ancho_img, alto_img = lector.getSize()
        escala = min(ancho_max / ancho_img, alto_max / alto_img, 1.0)
        story.append(Image(BytesIO(imagen), width=ancho_img * escala, height=alto_img * escala))

    doc = DocumentoEjecutivo(salida)
    story = [Spacer(1, 2.2 * cm)]
    logo = metadatos.get("logotipo")
    if logo:
        try:
            from reportlab.lib.utils import ImageReader

            lector_logo = ImageReader(BytesIO(logo))
            ancho_logo, alto_logo = lector_logo.getSize()
            escala_logo = min(5.2 * cm / ancho_logo, 3.2 * cm / alto_logo, 1.0)
            story.append(Image(BytesIO(logo), width=ancho_logo * escala_logo, height=alto_logo * escala_logo, hAlign="CENTER"))
            story.append(Spacer(1, 0.5 * cm))
        except Exception:
            pass
    story.extend([
        parrafo("AREX", "ArexTitle"),
        parrafo("EXECUTIVE INTELLIGENCE REPORT", "ArexSubTitle"),
        Spacer(1, 0.8 * cm),
        parrafo(metadatos.get("compania", ""), "ArexTitle"),
        parrafo(metadatos.get("proyecto", ""), "ArexSubTitle"),
        Spacer(1, 0.4 * cm),
        parrafo("Objetivo estratégico", "ArexH2"),
        parrafo(metadatos.get("objetivo", ""), "ArexCover"),
        Spacer(1, 0.6 * cm),
        parrafo(f"Responsable: {metadatos.get('responsable') or metadatos.get('usuario') or 'No especificado'}", "ArexCover"),
        parrafo(f"Fecha: {metadatos.get('fecha_informe') or fecha}", "ArexCover"),
        parrafo(f"Plantilla: {metadatos.get('plantilla') or reporte.get('plantilla', {}).get('nombre', 'Executive Board')}", "ArexCover"),
        parrafo(f"Público: {metadatos.get('publico') or 'Dirección general'} · Enfoque: {metadatos.get('enfoque') or 'Análisis integral'}", "ArexCover"),
    ])
    if metadatos.get("incluir_fuentes_periodo", True):
        story.append(parrafo(f"Período analizado: {metadatos.get('periodo_analizado') or 'No identificado'}", "ArexCover"))
        story.append(parrafo(f"Fuentes: {metadatos.get('fuentes') or 'Datos capturados desde AREX'}", "ArexCover"))
    if metadatos.get("filtros"):
        story.append(parrafo(f"Alcance de filtros: {metadatos['filtros']}", "ArexCover"))
    empresa_activa = metadatos.get("empresa_activa")
    if empresa_activa:
        story.append(parrafo(f"Empresa activa en AREX: {empresa_activa}", "ArexCover"))
    story.append(NextPageTemplate(
        metadatos.get("orientacion") if metadatos.get("orientacion") in {"portrait", "landscape"} else "portrait"
    ))
    story.append(PageBreak())
    if metadatos.get("incluir_indice", True):
        story.append(parrafo("Índice", "ArexH1"))
        indice = TableOfContents()
        indice.levelStyles = [estilos["ArexTOC"], estilos["ArexTOCLevel2"]]
        story.extend([indice, PageBreak()])
    story.append(parrafo("Resumen ejecutivo", "ArexH1"))

    resumen = interpretaciones.get("resumen")
    if resumen:
        story.append(parrafo(resumen))
    elif not interpretaciones.get("ia_disponible", True):
        story.append(parrafo("La explicación automática no estuvo disponible; se presentan únicamente los datos calculados."))

    story.append(parrafo("Contexto del análisis", "ArexH2"))
    story.append(parrafo(
        interpretaciones.get("contexto") or
        f"El informe analiza los datos capturados para el enfoque {metadatos.get('enfoque') or 'integral'} "
        f"y el público {metadatos.get('publico') or 'de dirección general'}.",
    ))
    if interpretaciones.get("introduccion"):
        story.append(parrafo(interpretaciones["introduccion"]))
    for clave, etiqueta in (("hallazgos_principales", "Hallazgos prioritarios"),
                            ("riesgos", "Riesgos prioritarios"),
                            ("oportunidades", "Oportunidades")):
        elementos = interpretaciones.get(clave, [])
        if elementos:
            story.append(parrafo(etiqueta, "ArexH2"))
            for elemento in elementos[:5]:
                story.append(parrafo(f"• {elemento}"))
    if not interpretaciones.get("ia_disponible", True):
        story.append(parrafo(
            "Lectura descriptiva local; Gemini no respondió y no se generaron recomendaciones empresariales.",
            "ArexSmall",
        ))
    ancho_retrato = A4[0] - 3.2 * cm
    orientacion_configurada = metadatos.get("orientacion", "auto")
    if orientacion_configurada not in {"auto", "portrait", "landscape"}:
        orientacion_configurada = "auto"
    orientacion_actual = "portrait"
    catalogo_visualizaciones = {
        recurso["id"]: recurso for recurso in reporte.get("catalogo_visualizaciones", [])
    }
    nombres_metricas = {
        metrica["id"]: f"{metrica.get('nombre', 'Indicador')} · {metrica.get('categoria', '')}"
        for metrica in reporte.get("catalogo_metricas", [])
    }
    def etiquetas_metricas(identificadores):
        return ", ".join(nombres_metricas.get(identificador, "Indicador") for identificador in identificadores)

    graficos_en_capitulos = set()
    tablas_en_capitulos = set()
    capitulos = interpretaciones.get("capitulos", [])
    if capitulos:
        story.append(parrafo("Desarrollo narrativo", "ArexH1"))
    for capitulo in capitulos:
        story.extend([NextPageTemplate("portrait"), PageBreak()])
        orientacion_actual = "portrait"
        story.append(parrafo(capitulo.get("titulo", "Análisis"), "ArexH1"))
        if capitulo.get("introduccion"):
            story.append(parrafo(capitulo["introduccion"]))
        for desarrollo in capitulo.get("desarrollo", []):
            story.append(parrafo(desarrollo))
        for lectura in capitulo.get("interpretaciones", []):
            referencia = etiquetas_metricas(lectura.get("metricas_referenciadas", []))
            detalle = (
                f"Evidencia: {lectura.get('evidencia', '')} "
                f"Interpretación: {lectura.get('interpretacion', '')} "
                f"Implicación: {lectura.get('implicacion', '')} "
                f"Perspectiva: {lectura.get('perspectiva', '')} "
                f"Limitación: {lectura.get('limitacion', '')}"
            )
            story.append(parrafo(f"Indicadores relacionados: {referencia}", "ArexSmall"))
            story.append(parrafo(detalle))
        for recomendacion in capitulo.get("recomendaciones", []):
            referencias = etiquetas_metricas(recomendacion.get("metricas_referenciadas", []))
            story.append(parrafo(
                f"{recomendacion.get('prioridad', 'Prioridad')}: {recomendacion.get('accion', '')} "
                f"Justificación: {recomendacion.get('justificacion', '')} "
                f"Indicadores relacionados: {referencias}"
            ))
        for visualizacion in capitulo.get("visualizaciones", []):
            recurso = catalogo_visualizaciones.get(visualizacion.get("id"))
            if recurso is None:
                continue
            story.append(parrafo(f"Evidencia visual · {recurso.get('titulo', 'Visualización')}", "ArexH2"))
            story.append(parrafo(visualizacion.get("lectura", ""), "ArexSmall"))
            tipo, indice_seccion, indice_elemento = recurso["id"].split(":")
            indice_seccion, indice_elemento = int(indice_seccion), int(indice_elemento)
            seccion_fuente = reporte["secciones"][indice_seccion]
            if tipo == "grafico":
                grafico = seccion_fuente["graficos"][indice_elemento]
                clave_grafico = f"{indice_seccion}:{indice_elemento}"
                graficos_en_capitulos.add(clave_grafico)
                orientacion_grafico = (
                    orientacion_configurada if orientacion_configurada != "auto"
                    else ("landscape" if grafico.get("orientacion") == "landscape" else "portrait")
                )
                if orientacion_grafico != orientacion_actual:
                    story.extend([NextPageTemplate(orientacion_grafico), PageBreak()])
                    orientacion_actual = orientacion_grafico
                ancho_pagina = (landscape(A4)[0] if orientacion_grafico == "landscape" else A4[0]) - 3.2 * cm
                alto_pagina = 14.5 * cm if orientacion_grafico == "landscape" else 11.4 * cm
                imagen = imagenes.get(clave_grafico)
                if imagen:
                    elementos = [parrafo(grafico["titulo"], "ArexSmall"), parrafo(visualizacion.get("lectura", ""), "ArexSmall")]
                    agregar_imagen(elementos, imagen, ancho_pagina, alto_pagina)
                    story.append(KeepTogether(elementos))
                else:
                    story.append(parrafo("La imagen no pudo generarse; se muestran registros representativos.", "ArexSmall"))
                    story.extend(filas_a_tabla(grafico.get("filas_incluidas", []), ancho_pagina))
            else:
                tabla_datos = seccion_fuente["tablas"][indice_elemento]
                filas = tabla_datos.get("filas_incluidas", [])
                clave_tabla = f"{indice_seccion}:{indice_elemento}"
                tablas_en_capitulos.add(clave_tabla)
                columnas = len(filas[0]) if filas else 0
                orientacion_tabla = (
                    orientacion_configurada if orientacion_configurada != "auto"
                    else ("landscape" if columnas > 4 else "portrait")
                )
                if orientacion_tabla != orientacion_actual:
                    story.extend([NextPageTemplate(orientacion_tabla), PageBreak()])
                    orientacion_actual = orientacion_tabla
                ancho_tabla = (landscape(A4)[0] if orientacion_tabla == "landscape" else A4[0]) - 3.2 * cm
                story.extend(filas_a_tabla(filas, ancho_tabla))
                story.append(parrafo(
                    f"Se muestran {len(filas)} de {tabla_datos.get('filas_total', len(filas))} filas; "
                    "las métricas se calcularon sobre todos los registros válidos.", "ArexSmall",
                ))

    if reporte["kpis"]:
        story.append(parrafo("Indicadores disponibles", "ArexH2"))
        ancho_tarjeta = ancho_retrato / 3
        tarjetas = []
        for kpi in reporte["kpis"]:
            tarjeta = Table([
                [parrafo(kpi["nombre"], "ArexKpiLabel")],
                [parrafo(_formato_celda(kpi["valor"]), "ArexKpiValue")],
            ], colWidths=[ancho_tarjeta - 0.12 * cm])
            tarjeta.setStyle(TableStyle([
                ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#F3F7FC")),
                ("BOX", (0, 0), (-1, -1), 0.6, color_borde),
                ("LEFTPADDING", (0, 0), (-1, -1), 5), ("RIGHTPADDING", (0, 0), (-1, -1), 5),
                ("TOPPADDING", (0, 0), (-1, -1), 8), ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
            ]))
            tarjetas.append(tarjeta)
        filas_tarjetas = [tarjetas[inicio:inicio + 3] for inicio in range(0, len(tarjetas), 3)]
        if filas_tarjetas and len(filas_tarjetas[-1]) < 3:
            filas_tarjetas[-1].extend([""] * (3 - len(filas_tarjetas[-1])))
        story.append(Table(filas_tarjetas, colWidths=[ancho_tarjeta] * 3, hAlign="LEFT"))
        story.append(Spacer(1, 0.35 * cm))

    hechos = []
    for estadistica in reporte.get("estadisticas", []):
        for indicador in estadistica.get("indicadores", []):
            hechos.append([
                f"{estadistica.get('categoria')} · {estadistica.get('titulo')}", indicador.get("nombre"),
                indicador.get("total"), indicador.get("promedio"), indicador.get("minimo"),
                indicador.get("maximo"), indicador.get("variacion_periodo_pct"),
            ])
    if hechos:
        story.append(parrafo("Hallazgos cuantitativos verificables", "ArexH2"))
        tabla_hechos = tabla_pdf(
            ["Fuente", "Indicador", "Total", "Promedio", "Mínimo", "Máximo", "Variación %"],
            [[_formato_celda(valor) for valor in fila] for fila in hechos[:12]], ancho_retrato,
        )
        if tabla_hechos:
            story.append(tabla_hechos)

    if errores_graficos:
        story.append(parrafo(
            f"Nota: {errores_graficos} visualización(es) no pudieron convertirse a imagen; "
            "se conserva el resumen de datos disponible.", "ArexSmall",
        ))
    if not reporte["secciones"]:
        story.append(parrafo("No se encontraron análisis con datos suficientes para incluir en esta presentación."))

    mapa_ia = {
        item.get("categoria"): item for item in interpretaciones.get("secciones", [])
        if isinstance(item, dict)
    }
    orientacion_configurada = metadatos.get("orientacion", "auto")
    if orientacion_configurada not in {"auto", "portrait", "landscape"}:
        orientacion_configurada = "auto"

    if reporte["secciones"]:
        story.extend([NextPageTemplate("portrait"), PageBreak(), parrafo("Datos y evidencia de soporte", "ArexH1")])
        story.append(parrafo(
            "Esta sección conserva estadísticas completas y registros de referencia. "
            "Las visualizaciones citadas en los capítulos narrativos se presentan allí junto a su lectura.",
        ))

    def texto_recomendacion(recomendacion):
        if isinstance(recomendacion, dict):
            partes = [
                f"{recomendacion.get('prioridad', 'Prioridad no especificada')}: {recomendacion.get('accion', '')}",
                f"Justificación: {recomendacion.get('justificacion', '')}",
            ]
            seguimiento = recomendacion.get("indicadores_seguimiento", [])
            if seguimiento:
                partes.append(f"Seguimiento: {', '.join(map(str, seguimiento))}")
            referencias = etiquetas_metricas(recomendacion.get("metricas_referenciadas", []))
            if referencias:
                partes.append(f"Indicadores relacionados: {referencias}")
            return " ".join(parte for parte in partes if parte.strip())
        return str(recomendacion)

    for indice_seccion, seccion in enumerate(reporte["secciones"]):
        graficos = seccion["graficos"]
        if orientacion_configurada != "auto":
            orientacion = orientacion_configurada
        elif graficos:
            orientacion = "landscape" if graficos[0].get("orientacion") == "landscape" else "portrait"
        else:
            columnas = len(seccion["tablas"][0].get("filas_incluidas", [{}])[0]) if seccion["tablas"] else 0
            orientacion = "landscape" if columnas > 4 else "portrait"
        story.extend([NextPageTemplate(orientacion), PageBreak()])
        orientacion_actual = orientacion
        story.append(parrafo(seccion["categoria"], "ArexH1"))
        story.append(parrafo(seccion["descripcion"], "ArexSmall"))
        interpretacion = mapa_ia.get(seccion["categoria"], {})
        for clave, etiqueta in (("explicacion", "Contexto de la categoría"),
                                ("interpretacion", "Interpretación ejecutiva")):
            if interpretacion.get(clave):
                story.append(parrafo(etiqueta, "ArexH2"))
                story.append(parrafo(interpretacion[clave]))
        for clave, etiqueta in (("hallazgos", "Hallazgos"), ("indicadores", "Interpretación por indicador"),
                                ("tendencias", "Tendencias"), ("riesgos", "Riesgos"),
                                ("oportunidades", "Oportunidades"), ("recomendaciones", "Recomendaciones")):
            elementos = interpretacion.get(clave, [])
            if elementos:
                story.append(parrafo(etiqueta, "ArexH2"))
                for elemento in elementos[:8]:
                    if isinstance(elemento, dict) and clave == "indicadores":
                        detalle = (
                            f"{elemento.get('nombre', 'Indicador')}: {elemento.get('interpretacion', '')} "
                            f"Evidencia: {elemento.get('evidencia', '')}"
                        )
                    elif clave == "recomendaciones":
                        detalle = texto_recomendacion(elemento)
                    else:
                        detalle = str(elemento)
                    story.append(parrafo(f"• {detalle}"))

        for estadistica in reporte.get("estadisticas", []):
            if estadistica.get("categoria") != seccion["categoria"]:
                continue
            indicadores = estadistica.get("indicadores", [])
            if indicadores:
                story.append(parrafo(f"Indicadores estadísticos · {estadistica.get('titulo')}", "ArexH2"))
                filas_resumen = [[
                    indicador.get("nombre"), indicador.get("registros_validos"), indicador.get("total"),
                    indicador.get("promedio"), indicador.get("mediana"),
                ] for indicador in indicadores]
                tabla_resumen = tabla_pdf(
                    ["Indicador", "Válidos", "Total", "Promedio", "Mediana"],
                    [[_formato_celda(valor) for valor in fila] for fila in filas_resumen],
                    (landscape(A4)[0] if orientacion_actual == "landscape" else A4[0]) - 3.2 * cm,
                )
                if tabla_resumen:
                    story.append(tabla_resumen)
                filas_dispersion = [[
                    indicador.get("nombre"), indicador.get("minimo"), indicador.get("maximo"),
                    indicador.get("desviacion_poblacional"), indicador.get("variacion_periodo_pct"),
                ] for indicador in indicadores]
                tabla_dispersion = tabla_pdf(
                    ["Indicador", "Mínimo", "Máximo", "Desviación", "Variación %"],
                    [[_formato_celda(valor) for valor in fila] for fila in filas_dispersion],
                    (landscape(A4)[0] if orientacion_actual == "landscape" else A4[0]) - 3.2 * cm,
                )
                if tabla_dispersion:
                    story.append(tabla_dispersion)
                for indicador in indicadores:
                    motivos = []
                    if indicador.get("motivo_variacion_no_disponible"):
                        motivos.append(f"variación: {indicador['motivo_variacion_no_disponible']}")
                    if indicador.get("motivo_concentracion_no_disponible"):
                        motivos.append(f"concentración: {indicador['motivo_concentracion_no_disponible']}")
                    if motivos:
                        story.append(parrafo(
                            f"No disponible para {indicador.get('nombre')}: {'; '.join(motivos)}",
                            "ArexSmall",
                        ))
            for indicador in indicadores:
                grupos = indicador.get("grupos_principales", [])
                if grupos:
                    story.append(parrafo(
                        f"Participación por grupo · {indicador.get('nombre')} "
                        f"(concentración top 5: {_formato_celda(indicador.get('concentracion_top5_pct'))}%)",
                        "ArexSmall",
                    ))
                    tabla_grupos = tabla_pdf(
                        ["Grupo", "Total", "Participación %"],
                        [[grupo.get("grupo"), _formato_celda(grupo.get("total")),
                          _formato_celda(grupo.get("participacion_pct"))] for grupo in grupos],
                        (landscape(A4)[0] if orientacion_actual == "landscape" else A4[0]) - 3.2 * cm,
                    )
                    if tabla_grupos:
                        story.append(tabla_grupos)
            for distribucion in estadistica.get("distribuciones", []):
                story.append(parrafo(f"Distribución · {distribucion.get('nombre')}", "ArexSmall"))
                if distribucion.get("criterio"):
                    story.append(parrafo(f"Criterio: {distribucion['criterio']}.", "ArexSmall"))
                tabla_distribucion = tabla_pdf(
                    ["Clasificación", "Registros", "Participación %"],
                    [[item.get("categoria"), _formato_celda(item.get("registros")),
                      _formato_celda(item.get("participacion_pct"))]
                     for item in distribucion.get("valores", [])],
                    (landscape(A4)[0] if orientacion_actual == "landscape" else A4[0]) - 3.2 * cm,
                )
                if tabla_distribucion:
                    story.append(tabla_distribucion)
                if distribucion.get("cobertura_valor_pct") is not None:
                    story.append(parrafo(
                        f"Cobertura de valor para ABC: {distribucion['cobertura_valor_pct']}%; "
                        f"registros no clasificables: {distribucion.get('registros_sin_identificador_o_medida', 0)}.",
                        "ArexSmall",
                    ))
            relaciones = estadistica.get("relaciones", [])
            if relaciones:
                story.append(parrafo("Asociaciones observadas · correlación de Pearson", "ArexSmall"))
                tabla_relaciones = tabla_pdf(
                    ["Medida A", "Medida B", "Correlación", "Pares válidos"],
                    [[relacion.get("indicador_a"), relacion.get("indicador_b"),
                      _formato_celda(relacion.get("correlacion_pearson")), relacion.get("pares_validos")]
                     for relacion in relaciones],
                    (landscape(A4)[0] if orientacion_actual == "landscape" else A4[0]) - 3.2 * cm,
                )
                if tabla_relaciones:
                    story.append(tabla_relaciones)
                story.append(parrafo(
                    "Las asociaciones describen covariación en los pares observados; no prueban causalidad.",
                    "ArexSmall",
                ))

        for indice_grafico, grafico in enumerate(graficos):
            clave = f"{indice_seccion}:{indice_grafico}"
            if clave in graficos_en_capitulos:
                continue
            orientacion_grafico = (
                orientacion_configurada if orientacion_configurada != "auto"
                else ("landscape" if grafico.get("orientacion") == "landscape" else "portrait")
            )
            if orientacion_grafico != orientacion_actual:
                story.extend([NextPageTemplate(orientacion_grafico), PageBreak()])
                orientacion_actual = orientacion_grafico
            imagen = imagenes.get(clave)
            ancho_pagina = (landscape(A4)[0] if orientacion_grafico == "landscape" else A4[0]) - 3.2 * cm
            alto_pagina = 14.5 * cm if orientacion_grafico == "landscape" else 11.4 * cm
            if imagen:
                elementos_grafico = [parrafo(grafico["titulo"], "ArexH2")]
                if grafico.get("subtitulo"):
                    elementos_grafico.append(parrafo(grafico["subtitulo"], "ArexSmall"))
                imagen_story = []
                agregar_imagen(imagen_story, imagen, ancho_pagina, alto_pagina)
                elementos_grafico.extend(imagen_story)
                story.append(KeepTogether(elementos_grafico))
            else:
                story.extend([
                    parrafo(grafico["titulo"], "ArexH2"),
                    parrafo("La imagen no pudo generarse; se muestran los registros representativos disponibles.", "ArexSmall"),
                ])
                story.extend(filas_a_tabla(grafico.get("filas_incluidas", []), ancho_pagina))

        for indice_tabla, tabla_datos in enumerate(seccion["tablas"]):
            clave_tabla = f"{indice_seccion}:{indice_tabla}"
            if clave_tabla in tablas_en_capitulos:
                continue
            filas_tabla = tabla_datos.get("filas_incluidas", [])
            num_columnas = len(filas_tabla[0]) if filas_tabla else 0
            orientacion_tabla = (
                orientacion_configurada if orientacion_configurada != "auto"
                else ("landscape" if num_columnas > 4 else "portrait")
            )
            if orientacion_tabla != orientacion_actual:
                story.extend([NextPageTemplate(orientacion_tabla), PageBreak()])
                orientacion_actual = orientacion_tabla
            story.append(parrafo(tabla_datos["titulo"], "ArexH2"))
            ancho_tabla = (landscape(A4)[0] if orientacion_tabla == "landscape" else A4[0]) - 3.2 * cm
            story.extend(filas_a_tabla(filas_tabla, ancho_tabla))
            story.append(parrafo(
                f"Se muestran {len(filas_tabla)} de {tabla_datos.get('filas_total', len(filas_tabla))} filas. "
                "Las métricas estadísticas se calcularon sobre todos los registros válidos recibidos.",
                "ArexSmall",
            ))

    story.extend([NextPageTemplate("portrait"), PageBreak(), parrafo("Conclusiones y recomendaciones", "ArexH1")])
    for clave, etiqueta in (("hallazgos_principales", "Hallazgos principales"), ("conclusiones", "Conclusiones"),
                            ("riesgos", "Riesgos prioritarios"), ("oportunidades", "Oportunidades")):
        elementos = interpretaciones.get(clave, [])
        if elementos:
            story.append(parrafo(etiqueta, "ArexH2"))
            for elemento in elementos[:8]:
                story.append(parrafo(f"• {elemento}"))
    recomendaciones = interpretaciones.get("recomendaciones", interpretaciones.get("recomendaciones_generales", []))
    if recomendaciones:
        story.append(parrafo("Recomendaciones priorizadas", "ArexH2"))
        for recomendacion in recomendaciones[:8]:
            story.append(parrafo(f"• {texto_recomendacion(recomendacion)}"))
    elif not interpretaciones.get("ia_disponible", True):
        story.append(parrafo("No se incluyen recomendaciones automáticas: el informe se generó sin interpretación generativa."))
    if interpretaciones.get("limitaciones"):
        story.append(parrafo("Limitaciones", "ArexH2"))
        for limitacion in interpretaciones["limitaciones"][:8]:
            story.append(parrafo(f"• {limitacion}"))

    if metadatos.get("incluir_metodologia", True):
        story.extend([NextPageTemplate("portrait"), PageBreak(), parrafo("Metodología y alcance", "ArexH1")])
        story.append(parrafo(f"Nivel de profundidad: {reporte.get('profundidad', 'Analítica')}."))
        story.append(parrafo(f"Público objetivo: {metadatos.get('publico') or 'Dirección general'}. Enfoque: {metadatos.get('enfoque') or 'Análisis integral'}."))
        if metadatos.get("incluir_fuentes_periodo", True):
            story.append(parrafo(f"Fuentes: {metadatos.get('fuentes') or 'Datos y visualizaciones capturados desde AREX'}."))
            story.append(parrafo(f"Período analizado: {metadatos.get('periodo_analizado') or 'No identificado en los datos recibidos'}."))
            if metadatos.get("filtros"):
                story.append(parrafo(f"Filtros aplicados: {metadatos['filtros']}."))
        story.append(parrafo("Criterios y fórmulas estadísticas", "ArexH2"))
        metodologia = interpretaciones.get("metodologia")
        if metodologia:
            story.append(parrafo(f"Síntesis metodológica: {metodologia}"))
        for formula in reporte.get("metodologia", []):
            if isinstance(formula, str):
                story.append(parrafo(f"• {formula}"))
        story.append(parrafo(
            "Las métricas no disponibles no se estiman. La clasificación ABC, rotación y cobertura se "
            "describen solo si están explícitamente presentes en los datos; no se presuponen unidades ni moneda.",
            "ArexSmall",
        ))
        for estadistica in reporte.get("estadisticas", []):
            disponibilidad = estadistica.get("disponibilidad_pct")
            texto_disponibilidad = (
                f"disponibilidad {disponibilidad}%" if disponibilidad is not None
                else "disponibilidad no disponible"
            )
            story.append(parrafo(
                f"{estadistica.get('categoria')} · {estadistica.get('titulo')}: "
                f"{estadistica.get('filas_validas')} filas válidas de {estadistica.get('filas_totales')}; "
                f"{texto_disponibilidad}.", "ArexSmall",
            ))
            for no_disponible in estadistica.get("metricas_no_disponibles", []):
                story.append(parrafo(f"No disponible · {no_disponible}", "ArexSmall"))

    if metadatos.get("incluir_anexos"):
        story.extend([NextPageTemplate("portrait"), PageBreak(), parrafo("Anexos · detalle tabular", "ArexH1")])
        anexos_agregados = 0
        for seccion in reporte.get("secciones", []):
            for tabla_datos in seccion.get("tablas", []):
                filas_anexo = tabla_datos.get("filas_anexo", [])
                if not filas_anexo:
                    continue
                num_columnas = len(filas_anexo[0])
                orientacion_tabla = "landscape" if num_columnas > 4 else "portrait"
                if orientacion_tabla != orientacion_actual:
                    story.extend([NextPageTemplate(orientacion_tabla), PageBreak()])
                    orientacion_actual = orientacion_tabla
                story.append(parrafo(f"{seccion['categoria']} · {tabla_datos['titulo']}", "ArexH2"))
                ancho_tabla = (landscape(A4)[0] if orientacion_tabla == "landscape" else A4[0]) - 3.2 * cm
                story.extend(filas_a_tabla(filas_anexo, ancho_tabla))
                story.append(parrafo(
                    f"Anexo limitado a {len(filas_anexo)} filas de {tabla_datos.get('filas_total', len(filas_anexo))}; "
                    "las estadísticas del informe utilizan todos los registros válidos.", "ArexSmall",
                ))
                anexos_agregados += 1
        if not anexos_agregados:
            story.append(parrafo("No se recibieron tablas aptas para incluir en los anexos."))

    if metadatos.get("incluir_indice", True):
        doc.multiBuild(story)
    else:
        doc.build(story)
    return salida.getvalue()


def _formato_celda(valor) -> str:
    if valor is None:
        return "—"
    if isinstance(valor, (int, float)) and not isinstance(valor, bool):
        import math

        if not math.isfinite(float(valor)):
            return "—"
        return f"{valor:,.2f}" if not float(valor).is_integer() else f"{valor:,.0f}"
    return str(valor)[:600] or "—"
