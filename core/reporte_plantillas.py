"""Biblioteca editorial configurable para los informes ejecutivos de AREX."""
from __future__ import annotations

from copy import deepcopy
import unicodedata


PLANTILLAS = {
    "executive_board": {
        "nombre": "Executive Board",
        "descripcion": "Síntesis para dirección: estado del negocio, implicaciones y decisiones respaldadas por evidencia.",
        "publico": "Dirección general",
        "enfoque": "Análisis integral",
        "profundidad": "Ejecutiva",
        "alcance": "general",
        "capitulos": [
            {"id": "contexto", "titulo": "Contexto empresarial", "tema": "contexto", "requiere": "base"},
            {"id": "situacion", "titulo": "Situación general", "tema": "situacion", "requiere": "base"},
            {"id": "resultados", "titulo": "Resultados principales", "tema": "resultados", "requiere": "metricas"},
            {"id": "interpretacion", "titulo": "Interpretación de resultados", "tema": "interpretacion", "requiere": "metricas"},
            {"id": "implicaciones", "titulo": "Implicaciones estratégicas", "tema": "implicaciones", "requiere": "metricas"},
            {"id": "perspectivas", "titulo": "Perspectivas", "tema": "perspectivas", "requiere": "tendencias"},
            {"id": "decisiones", "titulo": "Decisiones a considerar", "tema": "decisiones", "requiere": "metricas"},
            {"id": "conclusiones", "titulo": "Conclusiones", "tema": "conclusiones", "requiere": "base"},
        ],
    },
    "bi_study": {
        "nombre": "Business Intelligence Study",
        "descripcion": "Estudio reproducible para analistas, con calidad, comportamiento, tendencias y relaciones estadísticas.",
        "publico": "Analistas de datos",
        "enfoque": "Análisis integral",
        "profundidad": "Detallada",
        "alcance": "general",
        "capitulos": [
            {"id": "introduccion", "titulo": "Introducción y objetivos", "tema": "contexto", "requiere": "base"},
            {"id": "metodologia", "titulo": "Metodología", "tema": "metodologia", "requiere": "base"},
            {"id": "calidad", "titulo": "Calidad de los datos", "tema": "calidad", "requiere": "calidad"},
            {"id": "indicadores", "titulo": "Comportamiento de indicadores", "tema": "resultados", "requiere": "metricas"},
            {"id": "tendencias", "titulo": "Tendencias", "tema": "perspectivas", "requiere": "tendencias"},
            {"id": "comparaciones", "titulo": "Comparaciones", "tema": "comparaciones", "requiere": "tendencias"},
            {"id": "relaciones", "titulo": "Relaciones entre variables", "tema": "relaciones", "requiere": "relaciones"},
            {"id": "interpretacion", "titulo": "Interpretación", "tema": "interpretacion", "requiere": "metricas"},
            {"id": "conclusiones", "titulo": "Conclusiones y límites", "tema": "conclusiones", "requiere": "base"},
        ],
    },
    "procurement_strategy": {
        "nombre": "Procurement Strategy",
        "descripcion": "Análisis de abastecimiento, costos, proveedores y correspondencia temporal con la actividad observada.",
        "publico": "Departamento de compras",
        "enfoque": "Compras",
        "profundidad": "Analítica",
        "alcance": "compras",
        "capitulos": [
            {"id": "contexto_compras", "titulo": "Contexto de compras", "tema": "contexto", "requiere": "base"},
            {"id": "evolucion_abastecimiento", "titulo": "Evolución del abastecimiento", "tema": "perspectivas", "requiere": "tendencias"},
            {"id": "costos", "titulo": "Comportamiento de costos", "tema": "costos", "requiere": "valores"},
            {"id": "proveedores", "titulo": "Concentración de proveedores", "tema": "concentracion", "requiere": "concentracion"},
            {"id": "distribucion_compras", "titulo": "Distribución de compras", "tema": "distribucion", "requiere": "distribuciones"},
            {"id": "demanda_compras", "titulo": "Relación temporal entre demanda y compras", "tema": "demanda", "requiere": "demanda"},
            {"id": "oportunidades_comerciales", "titulo": "Oportunidades comerciales a evaluar", "tema": "implicaciones", "requiere": "metricas"},
            {"id": "perspectivas_abastecimiento", "titulo": "Perspectivas de abastecimiento", "tema": "perspectivas", "requiere": "tendencias"},
            {"id": "recomendaciones_compras", "titulo": "Recomendaciones", "tema": "decisiones", "requiere": "metricas"},
        ],
    },
    "inventory_intelligence": {
        "nombre": "Inventory Intelligence",
        "descripcion": "Lectura operativa de existencias, rotación, cobertura, disponibilidad y demanda cuando existan datos.",
        "publico": "Equipo operativo",
        "enfoque": "Inventario",
        "profundidad": "Analítica",
        "alcance": "inventario",
        "capitulos": [
            {"id": "contexto_inventario", "titulo": "Contexto de inventario", "tema": "contexto", "requiere": "base"},
            {"id": "situacion_inventario", "titulo": "Situación general", "tema": "situacion", "requiere": "metricas"},
            {"id": "distribucion_inventario", "titulo": "Distribución del inventario", "tema": "distribucion", "requiere": "distribuciones"},
            {"id": "rotacion", "titulo": "Rotación", "tema": "rotacion", "requiere": "rotacion"},
            {"id": "cobertura", "titulo": "Cobertura", "tema": "cobertura", "requiere": "cobertura"},
            {"id": "disponibilidad", "titulo": "Disponibilidad", "tema": "disponibilidad", "requiere": "disponibilidad"},
            {"id": "productos_criticos", "titulo": "Productos críticos", "tema": "concentracion", "requiere": "concentracion"},
            {"id": "demanda", "titulo": "Comportamiento de la demanda", "tema": "demanda", "requiere": "demanda"},
            {"id": "optimizacion", "titulo": "Oportunidades de optimización", "tema": "implicaciones", "requiere": "metricas"},
        ],
    },
    "strategic_research": {
        "nombre": "Strategic Research",
        "descripcion": "Estructura adaptable a una pregunta de investigación y al propósito estratégico indicado por el usuario.",
        "publico": "Comité empresarial",
        "enfoque": "Análisis integral",
        "profundidad": "Analítica",
        "alcance": "general",
        "capitulos": [
            {"id": "pregunta_investigacion", "titulo": "Pregunta y alcance de investigación", "tema": "contexto", "requiere": "base"},
            {"id": "evidencia", "titulo": "Evidencia disponible", "tema": "resultados", "requiere": "metricas"},
            {"id": "comportamientos", "titulo": "Comportamientos y relaciones observadas", "tema": "relaciones", "requiere": "metricas"},
            {"id": "interpretacion_estrategica", "titulo": "Interpretación estratégica", "tema": "interpretacion", "requiere": "metricas"},
            {"id": "lineas_futuras", "titulo": "Perspectivas y análisis adicional", "tema": "perspectivas", "requiere": "base"},
            {"id": "conclusiones_estudio", "titulo": "Conclusiones", "tema": "conclusiones", "requiere": "base"},
        ],
    },
}

_TERMINOS_COMPRAS = ("compra", "abastec", "suministr", "proveedor", "procurement", "orden de compra")
_TERMINOS_INVENTARIO = ("inventario", "stock", "existencia", "rotacion", "cobertura", "disponibilidad", "articulo", "producto", "sku")


def _normalizar(texto: object) -> str:
    return unicodedata.normalize("NFKD", str(texto)).encode("ascii", "ignore").decode("ascii").casefold()


def obtener_plantilla(identificador: str | None = None) -> dict:
    """Devuelve una copia aislada de la configuración editorial solicitada."""
    return deepcopy(PLANTILLAS.get(identificador, PLANTILLAS["executive_board"]))


def opciones_plantillas() -> list[tuple[str, str]]:
    return [(identificador, plantilla["nombre"]) for identificador, plantilla in PLANTILLAS.items()]


def construir_plan_capitulos(
    identificador: str,
    reporte: dict,
    capitulos_seleccionados: list[str] | tuple[str, ...] | None = None,
) -> list[dict]:
    """Adapta el orden editorial a los datos disponibles y omite temas sin evidencia."""
    plantilla = obtener_plantilla(identificador)
    secciones = reporte.get("secciones", [])
    estadisticas = reporte.get("estadisticas", [])
    metricas = reporte.get("catalogo_metricas", [])
    alcance = plantilla["alcance"]
    if alcance == "compras":
        categorias = [
            item["categoria"] for item in secciones
            if any(termino in _normalizar(texto_fuentes_por_categoria(item)) for termino in _TERMINOS_COMPRAS)
        ]
    elif alcance == "inventario":
        categorias = [
            item["categoria"] for item in secciones
            if any(termino in _normalizar(texto_fuentes_por_categoria(item)) for termino in _TERMINOS_INVENTARIO)
        ]
    else:
        categorias = [item["categoria"] for item in secciones]
    if not categorias:
        return []

    metricas_alcance = [
        metrica for metrica in metricas
        if metrica.get("categoria") in categorias
        or (alcance == "general" and metrica.get("categoria") == "Indicador global")
    ]
    estadisticas_alcance = [item for item in estadisticas if item.get("categoria") in categorias]
    relaciones = [relacion for item in estadisticas_alcance for relacion in item.get("relaciones", [])]
    hay_tendencias = any(metrica.get("variacion_periodo_pct") is not None for metrica in metricas_alcance)
    hay_concentracion = any(metrica.get("grupos_principales") for metrica in metricas_alcance)
    hay_distribuciones = any(item.get("distribuciones") for item in estadisticas_alcance)
    hay_rotacion = any("rotacion" in _normalizar(metrica.get("nombre", "")) for metrica in metricas_alcance)
    hay_cobertura = any("cobertura" in _normalizar(metrica.get("nombre", "")) for metrica in metricas_alcance)
    hay_disponibilidad = any("disponibilidad" in _normalizar(metrica.get("nombre", "")) for metrica in metricas_alcance)
    hay_demanda = any(
        any(termino in _normalizar(metrica.get("nombre", "")) for termino in ("demanda", "ventas", "consumo"))
        for metrica in metricas_alcance
    )
    hay_valores = any(metrica.get("total") is not None for metrica in metricas_alcance)
    hay_calidad = any(item.get("disponibilidad_pct") is not None for item in estadisticas_alcance)

    seleccionados = None if capitulos_seleccionados is None else set(capitulos_seleccionados)
    reglas = {
        "base": bool(categorias), "metricas": bool(metricas), "tendencias": hay_tendencias,
        "calidad": hay_calidad, "relaciones": bool(relaciones) or hay_concentracion or hay_distribuciones,
        "concentracion": hay_concentracion, "distribuciones": hay_distribuciones,
        "valores": hay_valores, "rotacion": hay_rotacion, "cobertura": hay_cobertura,
        "disponibilidad": hay_disponibilidad, "demanda": hay_demanda,
    }
    plan = []
    recursos_usados = set()
    for capitulo in plantilla["capitulos"]:
        if seleccionados is not None and capitulo["id"] not in seleccionados:
            continue
        if not reglas.get(capitulo["requiere"], False):
            continue
        metricas_capitulo = [
            metrica["id"] for metrica in metricas_alcance
            if _metrica_relevante(capitulo["tema"], metrica)
        ]
        if capitulo["requiere"] in {
            "metricas", "tendencias", "concentracion", "valores", "rotacion", "cobertura",
            "disponibilidad", "demanda",
        } and not metricas_capitulo:
            continue
        recursos_capitulo = []
        if capitulo["tema"] not in {"contexto", "metodologia", "conclusiones"}:
            recursos_capitulo = [
                recurso["id"] for recurso in reporte.get("catalogo_visualizaciones", [])
                if recurso.get("categoria") in categorias and recurso["id"] not in recursos_usados
            ][:2]
            recursos_usados.update(recursos_capitulo)
        plan.append({
            **capitulo,
            "categorias": categorias,
            "metricas_disponibles": metricas_capitulo,
            "recursos_visualizacion": recursos_capitulo,
        })
    return plan


def texto_fuentes_por_categoria(seccion: dict) -> str:
    return " ".join((str(seccion.get("categoria", "")), str(seccion.get("descripcion", ""))))


def _metrica_relevante(tema: str, metrica: dict) -> bool:
    nombre = _normalizar(metrica.get("nombre", ""))
    if tema in {"contexto", "situacion", "resultados", "interpretacion", "implicaciones", "decisiones", "conclusiones", "metodologia", "calidad", "comparaciones", "relaciones", "perspectivas", "distribucion"}:
        return True
    if tema == "costos":
        return any(termino in nombre for termino in ("costo", "valor", "monto", "importe", "precio", "compra"))
    if tema == "concentracion":
        return bool(metrica.get("grupos_principales"))
    if tema == "rotacion":
        return "rotacion" in nombre
    if tema == "cobertura":
        return "cobertura" in nombre
    if tema == "disponibilidad":
        return "disponibilidad" in nombre
    if tema == "demanda":
        return any(termino in nombre for termino in ("demanda", "ventas", "consumo"))
    return True