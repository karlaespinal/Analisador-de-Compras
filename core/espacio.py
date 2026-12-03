"""Modelo y validación aislados para los espacios visuales de usuario."""
from __future__ import annotations

import json
import re
import uuid
import base64
from copy import deepcopy

VERSION = 1
MAX_BYTES = 512 * 1024
MAX_WIDGETS = 40
MAX_PAGES = 20
TIPOS = frozenset({"grafico", "kpi", "tabla", "texto", "forma", "linea", "imagen"})
HEX = re.compile(r"^#[0-9a-fA-F]{6}(?:[0-9a-fA-F]{2})?$")
RGBA = re.compile(r"^rgba?\(\s*(?:\d{1,3}\s*,\s*){2}\d{1,3}(?:\s*,\s*(?:0|1|0?\.\d+))?\s*\)$")


def color_valido(color: object) -> bool:
    if not isinstance(color, str):
        return False
    if HEX.fullmatch(color):
        return True
    if not RGBA.fullmatch(color):
        return False
    numeros = [int(x) for x in re.findall(r"\d+", color.split(",", 3)[0] + "," + color.split(",", 3)[1] + "," + color.split(",", 3)[2])]
    return all(0 <= x <= 255 for x in numeros)


def color_contraste(color: str) -> str:
    """Elige negro o blanco con contraste AA para fondos sólidos hexadecimales."""
    if not isinstance(color, str) or not re.fullmatch(r"#[0-9a-fA-F]{6}(?:[0-9a-fA-F]{2})?", color):
        return "#0F172A"
    rgb = [int(color[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    luminancia = sum(p * w for p, w in zip([v / 12.92 if v <= .04045 else ((v + .055) / 1.055) ** 2.4 for v in rgb], (.2126, .7152, .0722)))
    return "#0F172A" if (luminancia + .05) / .05 >= 4.5 else "#FFFFFF"


def espacio_vacio() -> dict:
    return {"version": VERSION, "nombre": "Mi espacio", "aspecto": "16:9", "fondo": "#F5F6FA",
            "pagina_actual": 0, "paginas": [{"id": uuid.uuid4().hex, "nombre": "Página 1", "widgets": []}]}


def migrar(datos: object) -> dict:
    if not isinstance(datos, dict):
        return espacio_vacio()
    version = datos.get("version", 1)
    if version != VERSION:
        raise ValueError(f"No se reconoce la versión de espacio {version!r}.")
    salida = deepcopy(datos)
    salida.setdefault("nombre", "Mi espacio")
    salida.setdefault("aspecto", "16:9")
    salida.setdefault("fondo", "#F5F6FA")
    salida.setdefault("pagina_actual", 0)
    salida.setdefault("paginas", [{"id": "pagina-1", "nombre": "Página 1", "widgets": []}])
    return validar(salida)


def validar(datos: object) -> dict:
    if not isinstance(datos, dict) or datos.get("version") != VERSION:
        raise ValueError("El espacio debe ser un objeto JSON con version 1.")
    if not isinstance(datos.get("nombre"), str) or len(datos["nombre"]) > 100:
        raise ValueError("El nombre del espacio no es válido.")
    if datos.get("aspecto") not in {"16:9", "4:3", "A4 apaisado", "libre"}:
        raise ValueError("El aspecto del lienzo no es válido.")
    if not color_valido(datos.get("fondo")):
        raise ValueError("El color de fondo no es válido.")
    paginas = datos.get("paginas")
    if not isinstance(paginas, list) or not 1 <= len(paginas) <= MAX_PAGES:
        raise ValueError("El espacio debe tener entre 1 y 20 páginas.")
    for pagina in paginas:
        if not isinstance(pagina, dict) or not isinstance(pagina.get("nombre"), str) or len(pagina["nombre"]) > 100:
            raise ValueError("Hay una página con nombre inválido.")
        widgets = pagina.get("widgets")
        if not isinstance(widgets, list) or len(widgets) > MAX_WIDGETS:
            raise ValueError("Cada página admite como máximo 40 widgets.")
        for w in widgets:
            if not isinstance(w, dict) or w.get("tipo") not in TIPOS:
                raise ValueError("Tipo de widget no permitido.")
            for key, low, high in (("x", 0, 5000), ("y", 0, 5000), ("w", 40, 5000), ("h", 32, 5000)):
                value = w.get(key, 100 if key in ("w", "h") else 0)
                if isinstance(value, bool) or not isinstance(value, (int, float)):
                    raise ValueError(f"Coordenada {key} inválida.")
                w[key] = max(low, min(high, round(value)))
            for key in ("fondo", "color", "texto_color", "borde_color"):
                if key in w and not color_valido(w[key]):
                    raise ValueError(f"Color inválido: {key}.")
            for key in ("titulo", "texto", "subtitulo", "metrica", "grafico", "categoria", "formato", "icono", "forma"):
                if key in w and (not isinstance(w[key], str) or len(w[key]) > 2000):
                    raise ValueError(f"Texto inválido: {key}.")
            if "imagen" in w:
                imagen = w["imagen"]
                prefijo = re.match(r"^data:image/(png|jpeg|webp);base64,", imagen) if isinstance(imagen, str) else None
                if not prefijo:
                    raise ValueError("La imagen debe ser PNG, JPEG o WebP en formato data URI.")
                if len(imagen) > 205_000:
                    raise ValueError("Cada imagen puede ocupar como máximo 150 KB.")
                try:
                    contenido_imagen = base64.b64decode(imagen.split(",", 1)[1], validate=True)
                except Exception as exc:
                    raise ValueError("La imagen no tiene una codificación base64 válida.") from exc
                if len(contenido_imagen) > 150 * 1024:
                    raise ValueError("Cada imagen puede ocupar como máximo 150 KB.")
    indice = datos.get("pagina_actual", 0)
    if isinstance(indice, bool) or not isinstance(indice, int):
        raise ValueError("La página actual no es válida.")
    datos["pagina_actual"] = max(0, min(len(paginas) - 1, indice))
    return datos


def serializar(datos: object) -> str:
    seguro = validar(migrar(datos))
    contenido = json.dumps(seguro, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    if len(contenido.encode("utf-8")) > MAX_BYTES:
        raise ValueError("El espacio supera el límite de 512 KB. Reduce imágenes o widgets.")
    return contenido


def plantilla(nombre: str) -> dict:
    espacio = espacio_vacio()
    pagina = espacio["paginas"][0]
    espacio["nombre"] = nombre
    if nombre == "Resumen ejecutivo":
        pagina["widgets"] = [
            {"id": "titulo", "tipo": "texto", "x": 32, "y": 24, "w": 760, "h": 90, "titulo": "Resumen ejecutivo", "texto": "Indicadores clave de AREX"},
            {"id": "stock", "tipo": "kpi", "x": 32, "y": 140, "w": 220, "h": 130, "titulo": "SKUs", "metrica": "skus"},
            {"id": "valor", "tipo": "kpi", "x": 270, "y": 140, "w": 260, "h": 130, "titulo": "Valor inventario", "metrica": "valor_inventario"},
            {"id": "estado", "tipo": "grafico", "x": 32, "y": 300, "w": 420, "h": 280, "grafico": "estado"},
            {"id": "ventas", "tipo": "grafico", "x": 480, "y": 300, "w": 520, "h": 280, "grafico": "ventas"},
        ]
    elif nombre == "Foco en compras":
        pagina["widgets"] = [{"id": "compras", "tipo": "grafico", "x": 30, "y": 30, "w": 500, "h": 300, "grafico": "grupos"}, {"id": "lead", "tipo": "grafico", "x": 560, "y": 30, "w": 420, "h": 300, "grafico": "lead"}, {"id": "compra", "tipo": "kpi", "x": 30, "y": 360, "w": 270, "h": 150, "titulo": "Compra sugerida", "metrica": "compra_sugerida"}]
    elif nombre == "Salud de inventario":
        pagina["widgets"] = [{"id": "estado", "tipo": "grafico", "x": 30, "y": 30, "w": 450, "h": 300, "grafico": "estado"}, {"id": "rotacion", "tipo": "grafico", "x": 510, "y": 30, "w": 450, "h": 300, "grafico": "rotacion"}, {"id": "rotura", "tipo": "kpi", "x": 30, "y": 360, "w": 240, "h": 140, "titulo": "Rotura", "metrica": "rotura"}]
    else:
        raise ValueError("Plantilla no reconocida.")
    return espacio
