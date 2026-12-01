"""Renderizado de figuras y construcción en memoria de informes ejecutivos PDF."""
from __future__ import annotations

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
    for indice_seccion, seccion in enumerate(reporte["secciones"]):
        for indice_grafico, grafico in enumerate(seccion["graficos"]):
            try:
                imagenes[f"{indice_seccion}:{indice_grafico}"] = vlc.vegalite_to_png(
                    grafico["chart"].to_dict(), scale=2,
                )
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
            canvas.setStrokeColor(color_borde)
            canvas.setLineWidth(0.5)
            canvas.line(1.6 * cm, alto - 1.12 * cm, ancho - 1.6 * cm, alto - 1.12 * cm)
            canvas.setFont("Helvetica-Bold", 8)
            canvas.setFillColor(color_azul)
            canvas.drawString(1.6 * cm, alto - 0.88 * cm, "AREX · INFORME EJECUTIVO")
            canvas.setFont("Helvetica", 8)
            canvas.setFillColor(color_secundario)
            canvas.drawString(1.6 * cm, 0.82 * cm, f"{self.proyecto} · {self.fecha}")
            canvas.drawRightString(ancho - 1.6 * cm, 0.82 * cm, f"Página {doc.page}")
            canvas.restoreState()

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
    ))
    estilos.add(ParagraphStyle(
        name="ArexH2", parent=estilos["Heading2"], fontName="Helvetica-Bold",
        fontSize=11, leading=14, textColor=color_azul, spaceBefore=7, spaceAfter=5,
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

    def parrafo(valor, estilo="ArexBody"):
        return Paragraph(escape(str(valor or "")).replace("\n", "<br/>"), estilos[estilo])

    def tabla_pdf(cabeceras: list[str], filas: list[list], ancho: float):
        if not cabeceras:
            return None
        max_columnas = 6
        cabeceras = cabeceras[:max_columnas]
        matriz = [[parrafo(valor, "ArexTableHeader") for valor in cabeceras]]
        for fila in filas:
            matriz.append([parrafo(valor, "ArexSmall") for valor in fila[:max_columnas]])
        tabla = Table(matriz, colWidths=[ancho / len(cabeceras)] * len(cabeceras), repeatRows=1, hAlign="LEFT")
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
            return None
        columnas = list(filas[0])[:6]
        datos = [[str(columna) for columna in columnas]]
        for fila in filas:
            datos.append([_formato_celda(fila.get(columna)) for columna in columnas])
        return tabla_pdf(datos[0], datos[1:], ancho)

    def agregar_imagen(story, imagen: bytes, ancho_max: float, alto_max: float):
        from reportlab.lib.utils import ImageReader

        lector = ImageReader(BytesIO(imagen))
        ancho_img, alto_img = lector.getSize()
        escala = min(ancho_max / ancho_img, alto_max / alto_img, 1.0)
        story.append(Image(BytesIO(imagen), width=ancho_img * escala, height=alto_img * escala))

    doc = DocumentoEjecutivo(salida)
    story = [
        Spacer(1, 3.0 * cm),
        parrafo("AREX", "ArexTitle"),
        parrafo("INFORME EJECUTIVO DE ANÁLISIS", "ArexSubTitle"),
        Spacer(1, 0.9 * cm),
        parrafo(metadatos.get("compania", ""), "ArexTitle"),
        parrafo(metadatos.get("proyecto", ""), "ArexSubTitle"),
        Spacer(1, 0.4 * cm),
        parrafo("Objetivo de la presentación", "ArexH2"),
        parrafo(metadatos.get("objetivo", ""), "ArexCover"),
        Spacer(1, 0.9 * cm),
        parrafo(f"Generado: {fecha}"),
    ]
    if metadatos.get("filtros"):
        story.append(parrafo(f"Alcance de filtros: {metadatos['filtros']}", "ArexCover"))
    usuario = metadatos.get("usuario")
    empresa_activa = metadatos.get("empresa_activa")
    if usuario:
        story.append(parrafo(f"Preparado por: {usuario}", "ArexCover"))
    if empresa_activa:
        story.append(parrafo(f"Empresa activa en AREX: {empresa_activa}", "ArexCover"))
    story.extend([PageBreak(), NextPageTemplate("portrait"), parrafo("Resumen ejecutivo", "ArexH1")])

    resumen = interpretaciones.get("resumen")
    if resumen:
        story.append(parrafo(resumen))
    elif not interpretaciones.get("ia_disponible", True):
        story.append(parrafo("La explicación automática no estuvo disponible; se presentan únicamente los datos calculados."))

    ancho_retrato = A4[0] - 3.2 * cm
    if reporte["kpis"]:
        story.append(parrafo("Indicadores disponibles", "ArexH2"))
        filas_kpi = [[kpi["nombre"], _formato_celda(kpi["valor"])] for kpi in reporte["kpis"]]
        tabla = tabla_pdf(["Indicador", "Valor"], filas_kpi, ancho_retrato)
        if tabla:
            story.append(tabla)
            story.append(Spacer(1, 0.35 * cm))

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
    for indice_seccion, seccion in enumerate(reporte["secciones"]):
        graficos = seccion["graficos"]
        orientacion = next((g.get("orientacion", "portrait") for g in graficos), "portrait")
        orientacion = "landscape" if orientacion == "landscape" else "portrait"
        story.extend([NextPageTemplate(orientacion), PageBreak()])
        orientacion_actual = orientacion
        story.append(parrafo(seccion["categoria"], "ArexH1"))
        story.append(parrafo(seccion["descripcion"], "ArexSmall"))
        interpretacion = mapa_ia.get(seccion["categoria"], {})
        for clave, etiqueta in (("explicacion", "Interpretación ejecutiva"),
                                ("interpretacion", "Lectura empresarial")):
            if interpretacion.get(clave):
                story.append(parrafo(etiqueta, "ArexH2"))
                story.append(parrafo(interpretacion[clave]))
        for clave, etiqueta in (("hallazgos", "Hallazgos"), ("recomendaciones", "Recomendaciones")):
            elementos = interpretacion.get(clave, [])
            if elementos:
                story.append(parrafo(etiqueta, "ArexH2"))
                for elemento in elementos[:5]:
                    story.append(parrafo(f"- {elemento}"))

        for indice_grafico, grafico in enumerate(graficos):
            orientacion_grafico = "landscape" if grafico.get("orientacion") == "landscape" else "portrait"
            if orientacion_grafico != orientacion_actual:
                story.extend([NextPageTemplate(orientacion_grafico), PageBreak()])
                orientacion_actual = orientacion_grafico
            clave = f"{indice_seccion}:{indice_grafico}"
            imagen = imagenes.get(clave)
            if imagen:
                elementos_grafico = [parrafo(grafico["titulo"], "ArexH2")]
                if grafico.get("subtitulo"):
                    elementos_grafico.append(parrafo(grafico["subtitulo"], "ArexSmall"))
                ancho_pagina = (landscape(A4)[0] if grafico.get("orientacion") == "landscape" else A4[0]) - 3.2 * cm
                alto_pagina = 14.5 * cm if grafico.get("orientacion") == "landscape" else 11.4 * cm
                imagen_story = []
                agregar_imagen(imagen_story, imagen, ancho_pagina, alto_pagina)
                elementos_grafico.extend(imagen_story)
                story.append(KeepTogether(elementos_grafico))
            else:
                elementos_grafico = [
                    parrafo(grafico["titulo"], "ArexH2"),
                    parrafo("La imagen de esta visualización no pudo generarse; se incluyen los datos representativos disponibles.", "ArexSmall"),
                ]
                tabla = filas_a_tabla(grafico.get("filas_incluidas", []), ancho_retrato)
                if tabla:
                    elementos_grafico.append(tabla)
                story.append(KeepTogether(elementos_grafico))

        for tabla_datos in seccion["tablas"]:
            if orientacion_actual != "portrait":
                story.extend([NextPageTemplate("portrait"), PageBreak()])
                orientacion_actual = "portrait"
            story.append(parrafo(tabla_datos["titulo"], "ArexH2"))
            tabla = filas_a_tabla(tabla_datos.get("filas_incluidas", []), ancho_retrato)
            if tabla:
                story.append(tabla)
                story.append(parrafo(
                    f"Se muestran hasta {len(tabla_datos.get('filas_incluidas', []))} filas de "
                    f"{tabla_datos.get('filas_total', len(tabla_datos.get('filas_incluidas', [])))} disponibles.",
                    "ArexSmall",
                ))

    story.extend([NextPageTemplate("portrait"), PageBreak(), parrafo("Conclusiones", "ArexH1")])
    conclusiones = interpretaciones.get("conclusiones", [])
    if conclusiones:
        for conclusion in conclusiones[:5]:
            story.append(parrafo(f"- {conclusion}"))
    else:
        story.append(parrafo("Las conclusiones automatizadas no están disponibles; consulte los indicadores y gráficos incluidos."))

    recomendaciones = interpretaciones.get("recomendaciones_generales", [])
    if recomendaciones:
        story.append(parrafo("Recomendaciones", "ArexH1"))
        for recomendacion in recomendaciones[:5]:
            story.append(parrafo(f"- {recomendacion}"))
    elif not interpretaciones.get("ia_disponible", True):
        story.append(parrafo("No se incluyen recomendaciones automáticas porque la explicación de IA no estuvo disponible."))

    doc.build(story)
    return salida.getvalue()


def _formato_celda(valor) -> str:
    if valor is None:
        return "—"
    if isinstance(valor, (int, float)) and not isinstance(valor, bool):
        return f"{valor:,.2f}" if not float(valor).is_integer() else f"{valor:,.0f}"
    return str(valor)[:240]
