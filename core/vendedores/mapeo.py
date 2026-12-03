"""Campos, detección y validación del mapeo de fuentes de Vendedores."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Mapping

import pandas as pd

from core.carga import normalizar


@dataclass(frozen=True)
class CampoLogico:
    etiqueta: str
    tipo: str
    nivel: str
    sinonimos: tuple[str, ...] = ()


CAMPOS: dict[str, dict[str, CampoLogico]] = {
    "comercial": {
        "vendedor": CampoLogico("Vendedor", "texto", "obligatorio", ("vendedor", "asesor", "ejecutivo", "comercial", "sales_rep", "agente")),
        "fecha_venta": CampoLogico("Fecha de venta", "fecha", "obligatorio", ("fecha_venta", "fecha_factura", "fecha", "transaction_date", "date")),
        "importe_venta": CampoLogico("Importe de venta", "numerico", "alternativa", ("importe_venta", "total_venta", "sales_amount", "facturacion", "importe", "monto", "total")),
        "cantidad": CampoLogico("Cantidad", "numerico", "recomendado", ("cantidad", "unidades", "quantity", "qty", "units")),
        "precio_unitario": CampoLogico("Precio unitario", "numerico", "recomendado", ("precio_unitario", "unit_price", "price")),
        "operacion": CampoLogico("Operación / factura", "texto", "recomendado", ("operacion", "id_operacion", "factura", "numero_factura", "invoice", "transaction_id")),
        "codigo_producto": CampoLogico("Código de producto", "texto", "recomendado", ("codigo_articulo", "codigo_producto", "sku", "codigo", "item", "product_code")),
        "cliente": CampoLogico("Cliente", "texto", "recomendado", ("cliente", "customer", "client", "customer_id")),
        "costo_historico": CampoLogico("Costo histórico", "numerico", "recomendado", ("costo_historico", "historical_cost", "unit_cost", "costo_unitario")),
        "nombre_cliente": CampoLogico("Nombre de cliente", "texto", "opcional", ("nombre_cliente", "customer_name")),
        "descripcion_producto": CampoLogico("Descripción de producto", "texto", "opcional", ("descripcion_producto", "product_description", "descripcion", "producto")),
        "familia": CampoLogico("Familia", "texto", "opcional", ("familia", "family", "categoria")),
        "marca": CampoLogico("Marca", "texto", "opcional", ("marca", "brand")),
        "descuento": CampoLogico("Descuento", "numerico", "opcional", ("descuento", "discount")),
        "devolucion": CampoLogico("Devolución / nota de crédito", "numerico", "opcional", ("devolucion", "devoluciones", "nota_credito", "credit_note")),
        "importe_bruto": CampoLogico("Importe bruto", "numerico", "opcional", ("importe_bruto", "gross_amount")),
        "importe_neto": CampoLogico("Importe neto", "numerico", "opcional", ("importe_neto", "net_amount")),
        "costo_total_venta": CampoLogico("Costo total de venta", "numerico", "opcional", ("costo_total_venta", "total_costo_venta", "sales_cost")),
        "sucursal": CampoLogico("Sucursal", "texto", "opcional", ("sucursal", "branch", "store")),
        "moneda": CampoLogico("Moneda", "texto", "opcional", ("moneda", "currency")),
        "tipo_documento": CampoLogico("Tipo de documento", "texto", "opcional", ("tipo_documento", "document_type", "tipo_comprobante")),
        "estado_anulado": CampoLogico("Estado / anulado", "texto", "opcional", ("estado", "anulado", "cancelado", "status", "voided")),
    },
    "proveedores": {
        "proveedor": CampoLogico("Proveedor", "texto", "obligatorio", ("proveedor", "suplidor", "supplier", "vendor")),
        "fecha_compra": CampoLogico("Fecha de compra", "fecha", "obligatorio", ("fecha_compra", "fecha_orden", "purchase_date", "order_date", "fecha")),
        "importe_compra": CampoLogico("Importe de compra", "numerico", "alternativa", ("importe_compra", "total_compra", "purchase_amount", "importe", "monto", "total")),
        "cantidad": CampoLogico("Cantidad comprada", "numerico", "recomendado", ("cantidad", "cantidad_comprada", "quantity", "qty", "units")),
        "costo_unitario": CampoLogico("Costo unitario", "numerico", "recomendado", ("costo_unitario", "unit_cost", "purchase_price", "costo")),
        "orden": CampoLogico("Número de orden", "texto", "recomendado", ("orden", "numero_orden", "orden_compra", "purchase_order", "po_number")),
        "codigo_producto": CampoLogico("Código de producto", "texto", "recomendado", ("codigo_articulo", "codigo_producto", "sku", "codigo", "item", "product_code")),
        "moneda": CampoLogico("Moneda", "texto", "recomendado", ("moneda", "currency")),
        "descripcion": CampoLogico("Descripción", "texto", "opcional", ("descripcion", "description", "producto")),
        "familia": CampoLogico("Familia", "texto", "opcional", ("familia", "family", "categoria")),
        "marca": CampoLogico("Marca", "texto", "opcional", ("marca", "brand")),
        "fecha_prometida": CampoLogico("Fecha prometida", "fecha", "opcional", ("fecha_prometida", "promised_date", "due_date")),
        "fecha_real": CampoLogico("Fecha real de recepción", "fecha", "opcional", ("fecha_real", "fecha_recepcion", "received_date", "actual_date")),
        "estado_orden": CampoLogico("Estado de orden", "texto", "opcional", ("estado_orden", "order_status", "status")),
        "cantidad_recibida": CampoLogico("Cantidad recibida", "numerico", "opcional", ("cantidad_recibida", "received_quantity")),
        "cantidad_devuelta": CampoLogico("Cantidad devuelta", "numerico", "opcional", ("cantidad_devuelta", "returned_quantity")),
        "incidencias": CampoLogico("Incidencias", "texto", "opcional", ("incidencias", "incidencia", "issues", "claims")),
    },
}

_GENERICOS = {"total", "importe", "monto", "fecha", "date", "codigo", "producto", "cantidad", "precio", "costo", "cliente", "id"}


def detectar_mapeo(bloque: str, columnas: list[str]) -> dict[str, str | None]:
    """Sugiere columnas por coincidencia exacta y luego parcial controlada."""
    campos = CAMPOS[bloque]
    normalizadas = {str(columna): normalizar(columna) for columna in columnas}
    resultado: dict[str, str | None] = {campo: None for campo in campos}
    usadas: set[str] = set()

    for parcial in (False, True):
        for campo, definicion in campos.items():
            if resultado[campo] is not None:
                continue
            sinonimos = [normalizar(s) for s in definicion.sinonimos]
            for sinonimo in sorted(sinonimos, key=len, reverse=True):
                tokens_sinonimo = set(sinonimo.split("_"))
                if parcial and (
                    tokens_sinonimo <= _GENERICOS
                    or (len(tokens_sinonimo) < 2 and len(sinonimo) < 5)
                ):
                    continue
                for columna, normalizada in normalizadas.items():
                    if columna in usadas:
                        continue
                    coincide = (
                        normalizada == sinonimo
                        if not parcial
                        else tokens_sinonimo <= set(normalizada.split("_"))
                    )
                    if coincide:
                        resultado[campo] = columna
                        usadas.add(columna)
                        break
                if resultado[campo] is not None:
                    break
    return resultado


def firma_estructura(columnas: list[str], tipos: Mapping[str, object] | None = None) -> list[dict[str, str]]:
    """Devuelve la firma persistible de columnas y tipos, sin valores de filas."""
    tipos = tipos or {}
    return [
        {"columna": str(columna), "tipo": str(tipos.get(str(columna), "desconocido"))}
        for columna in columnas
    ]


def diferencias_estructura(anterior: list[dict], actual: list[dict]) -> dict[str, list]:
    """Compara firmas persistidas y expone altas, bajas y cambios de tipo."""
    previos = {item.get("columna"): item.get("tipo") for item in anterior if isinstance(item, dict)}
    nuevos = {item.get("columna"): item.get("tipo") for item in actual if isinstance(item, dict)}
    return {
        "agregadas": sorted(nuevos.keys() - previos.keys(), key=str.casefold),
        "eliminadas": sorted(previos.keys() - nuevos.keys(), key=str.casefold),
        "cambiadas": sorted(
            (columna, previos[columna], nuevos[columna])
            for columna in previos.keys() & nuevos.keys()
            if previos[columna] != nuevos[columna]
        ),
    }


def _es_asignado(mapeo: Mapping[str, str | None], campo: str, columnas: set[str]) -> bool:
    columna = mapeo.get(campo)
    return bool(columna and columna != "— Sin asignar —" and columna in columnas)


def _tipo_numerico_compatible(tipo: str) -> bool:
    return any(token in tipo.casefold() for token in ("int", "numeric", "decimal", "float", "double", "real", "number", "money"))


def _tipo_fecha_compatible(tipo: str) -> bool:
    return any(token in tipo.casefold() for token in ("date", "time", "timestamp"))


def _convertir_numeros(serie: pd.Series) -> pd.Series:
    texto = serie.astype("string").str.strip().str.replace(r"[^0-9,\.\-+]", "", regex=True)
    ambos = texto.str.contains(",", na=False) & texto.str.contains(r"\.", na=False)
    coma_decimal = ambos & (texto.str.rfind(",") > texto.str.rfind("."))
    texto = texto.mask(coma_decimal, texto.str.replace(".", "", regex=False).str.replace(",", ".", regex=False))
    punto_decimal = ambos & ~coma_decimal
    texto = texto.mask(punto_decimal, texto.str.replace(",", "", regex=False))
    solo_coma = texto.str.contains(",", na=False) & ~texto.str.contains(r"\.", na=False)
    coma_es_decimal = texto.str.contains(r",\d{1,2}$", na=False)
    texto = texto.mask(solo_coma & coma_es_decimal, texto.str.replace(",", ".", regex=False))
    texto = texto.mask(solo_coma & ~coma_es_decimal, texto.str.replace(",", "", regex=False))
    return pd.to_numeric(texto, errors="coerce")


def validar_mapeo(
    bloque: str,
    mapeo: Mapping[str, str | None],
    columnas: list[str],
    *,
    datos: pd.DataFrame | None = None,
    tipos: Mapping[str, object] | None = None,
) -> dict:
    """Valida campos requeridos, colisiones y compatibilidad observable de tipos."""
    campos = CAMPOS[bloque]
    conjunto = {str(columna) for columna in columnas}
    faltantes: list[str] = []
    tipo_fecha = "fecha_venta" if bloque == "comercial" else "fecha_compra"
    actor = "vendedor" if bloque == "comercial" else "proveedor"
    importe = "importe_venta" if bloque == "comercial" else "importe_compra"
    costo = "precio_unitario" if bloque == "comercial" else "costo_unitario"

    for campo in (actor, tipo_fecha):
        if not _es_asignado(mapeo, campo, conjunto):
            faltantes.append(f"Falta mapear: {campos[campo].etiqueta}")
    if not (
        _es_asignado(mapeo, importe, conjunto)
        or (_es_asignado(mapeo, "cantidad", conjunto) and _es_asignado(mapeo, costo, conjunto))
    ):
        faltantes.append(
            f"Falta mapear: {campos[importe].etiqueta} o Cantidad y {campos[costo].etiqueta}"
        )

    asignaciones: dict[str, list[str]] = {}
    ausentes: list[str] = []
    nulos: dict[str, float | None] = {}
    incompatibles: list[dict[str, str]] = []
    for campo, definicion in campos.items():
        columna = mapeo.get(campo)
        if not columna or columna == "— Sin asignar —":
            continue
        if columna not in conjunto:
            ausentes.append(definicion.etiqueta)
            continue
        asignaciones.setdefault(str(columna), []).append(campo)
        if datos is not None and columna in datos.columns and len(datos):
            nulos[campo] = round(float(datos[columna].isna().mean() * 100), 2)
        else:
            nulos[campo] = None

        tipo_origen = str((tipos or {}).get(str(columna), ""))
        serie = datos[columna] if datos is not None and columna in datos.columns else None
        if definicion.tipo == "numerico":
            valido_tipo = _tipo_numerico_compatible(tipo_origen) if tipo_origen else None
            if serie is not None:
                valores = serie.dropna()
                valido_tipo = bool(len(valores) and _convertir_numeros(valores).notna().mean() >= 0.8)
            if valido_tipo is False:
                incompatibles.append({"campo": definicion.etiqueta, "esperado": "numérico", "columna": str(columna)})
        elif definicion.tipo == "fecha":
            valido_tipo = _tipo_fecha_compatible(tipo_origen) if tipo_origen else None
            if serie is not None:
                valores = serie.dropna()
                valido_tipo = bool(len(valores) and pd.to_datetime(valores, errors="coerce").notna().mean() >= 0.8)
            if valido_tipo is False:
                incompatibles.append({"campo": definicion.etiqueta, "esperado": "fecha", "columna": str(columna)})

    conflictos = [
        {"columna": columna, "campos": [campos[campo].etiqueta for campo in nombres]}
        for columna, nombres in asignaciones.items() if len(nombres) > 1
    ]
    return {
        "faltantes_obligatorios": faltantes,
        "columnas_ausentes": ausentes,
        "conflictos_columnas": conflictos,
        "tipos_invalidos": incompatibles,
        "porcentaje_nulos": nulos,
    }


def indicadores_disponibles(bloque: str, mapeo: Mapping[str, str | None], columnas: list[str]) -> list[dict[str, str | bool]]:
    """Resume indicadores básicos habilitados y el motivo de los que no lo están."""
    conjunto = set(columnas)
    existe = lambda campo: _es_asignado(mapeo, campo, conjunto)
    if bloque == "comercial":
        ventas = existe("importe_venta") or (existe("cantidad") and existe("precio_unitario"))
        costo = existe("costo_historico") or existe("costo_total_venta")
        candidatos = [
            ("Ventas netas", ventas, "Falta mapear: Importe de venta o Cantidad y Precio unitario"),
            ("Margen bruto", ventas and costo, "Falta mapear: Costo histórico" if ventas else "Falta mapear: fuente de ventas"),
            ("Unidades vendidas", existe("cantidad"), "Falta mapear: Cantidad"),
            ("Operaciones y ticket promedio", ventas and existe("operacion"), "Falta mapear: Operación / factura" if ventas else "Falta mapear: fuente de ventas"),
            ("Clientes atendidos", existe("cliente"), "Falta mapear: Cliente"),
        ]
    else:
        compras = existe("importe_compra") or (existe("cantidad") and existe("costo_unitario"))
        fechas_entrega = existe("fecha_prometida") and existe("fecha_real")
        candidatos = [
            ("Compras netas", compras, "Falta mapear: Importe de compra o Cantidad y Costo unitario"),
            ("Órdenes de compra", existe("orden"), "Falta mapear: Número de orden"),
            ("Costo promedio ponderado", existe("cantidad") and (existe("importe_compra") or existe("costo_unitario")), "Falta mapear: Cantidad y costo de compra"),
            ("Lead time y cumplimiento", fechas_entrega, "Falta mapear: Fecha prometida y Fecha real de recepción"),
        ]
    return [
        {"indicador": nombre, "habilitado": disponible, "motivo": "Disponible" if disponible else motivo}
        for nombre, disponible, motivo in candidatos
    ]