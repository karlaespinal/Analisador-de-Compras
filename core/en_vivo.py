"""Motor independiente de monitoreo comercial para la pestaña En vivo."""
from __future__ import annotations

import hashlib
import re

import numpy as np
import pandas as pd

from core.carga import detectar_mapeo


def _parsear_fechas(valores: pd.Series) -> pd.Series:
    """Interpreta fechas comunes y fechas serializadas por Excel."""
    seriales = pd.to_numeric(valores, errors="coerce")
    es_serial_excel = seriales.between(20000, 80000)
    texto = valores.astype("string").str.strip()
    es_fecha_compacta = texto.str.fullmatch(r"\d{8}", na=False)
    if pd.api.types.is_numeric_dtype(valores):
        fechas = pd.Series(pd.NaT, index=valores.index, dtype="datetime64[ns]")
    else:
        try:
            fechas = pd.to_datetime(valores, errors="coerce", format="ISO8601")
            europeas = pd.to_datetime(valores, errors="coerce", dayfirst=True, format="mixed")
            fechas = fechas.fillna(europeas)
            alternativas = pd.to_datetime(valores, errors="coerce", dayfirst=False, format="mixed")
            fechas = fechas.fillna(alternativas)
        except (TypeError, ValueError):
            fechas = pd.to_datetime(valores, errors="coerce", format="ISO8601")
            fechas = fechas.fillna(pd.to_datetime(valores, errors="coerce", dayfirst=True))
    if es_fecha_compacta.any():
        fechas_compactas = pd.to_datetime(
            texto.loc[es_fecha_compacta], format="%Y%m%d", errors="coerce"
        )
        fechas.loc[es_fecha_compacta] = fechas_compactas
    es_numero_en_texto = texto.str.fullmatch(r"[+-]?\d+", na=False)
    no_es_fecha = es_numero_en_texto & ~es_serial_excel & ~es_fecha_compacta
    fechas.loc[no_es_fecha] = pd.NaT
    if es_serial_excel.any():
        fechas_excel = pd.to_datetime(seriales.loc[es_serial_excel], unit="D",
                                       origin="1899-12-30", errors="coerce")
        fechas.loc[es_serial_excel] = fechas_excel
    return fechas


def _parsear_numero_local(valor: object) -> float:
    """Convierte números con separadores decimales y de millares habituales."""
    if pd.isna(valor):
        return np.nan
    if not isinstance(valor, str):
        try:
            numero = float(valor)
            return numero if np.isfinite(numero) else np.nan
        except (TypeError, ValueError, OverflowError):
            return np.nan

    texto = valor.strip().replace("−", "-")
    if not texto:
        return np.nan
    negativo_parentesis = texto.startswith("(") and texto.endswith(")")
    if negativo_parentesis:
        texto = texto[1:-1].strip()
    texto = re.sub(r"(?i)\b(?:USD|EUR|DOP|MXN|COP|ARS|CLP|CAD|GBP)\b", "", texto)
    texto = re.sub(r"[$€£¥₡₹\s\u00a0\u202f'’]", "", texto)
    if not re.fullmatch(r"[+-]?(?:\d[\d.,]*|[.,]\d+)", texto):
        return np.nan

    if "," in texto and "." in texto:
        if texto.rfind(",") > texto.rfind("."):
            texto = texto.replace(".", "").replace(",", ".")
        else:
            texto = texto.replace(",", "")
    elif "," in texto or "." in texto:
        separador = "," if "," in texto else "."
        partes = texto.split(separador)
        if len(partes) > 2:
            if all(len(parte) == 3 for parte in partes[1:]):
                texto = "".join(partes)
            else:
                texto = "".join(partes[:-1]) + "." + partes[-1]
        elif len(partes) == 2 and len(partes[1]) == 3 and len(partes[0].lstrip("+-")) <= 3:
            texto = "".join(partes)
        elif separador == ",":
            texto = texto.replace(",", ".")

    try:
        numero = float(texto)
        if negativo_parentesis:
            numero = -abs(numero)
        return numero if np.isfinite(numero) else np.nan
    except (TypeError, ValueError, OverflowError):
        return np.nan


def _parsear_cantidades(valores: pd.Series) -> pd.Series:
    directas = pd.to_numeric(valores, errors="coerce")
    faltantes = directas.isna() & valores.notna()
    if faltantes.any():
        directas.loc[faltantes] = valores.loc[faltantes].map(_parsear_numero_local)
    return directas


def sugerir_campos_venta(df: pd.DataFrame) -> tuple[str, str, str]:
    """Sugiere fecha, artículo y cantidad usando encabezados y tipos de datos."""
    columnas = list(df.columns)
    if not columnas:
        raise ValueError("La fuente no contiene columnas para analizar.")

    mapeo = detectar_mapeo(columnas)
    fecha = mapeo.get("fecha_venta")
    if fecha is None:
        for columna in columnas:
            serie = df[columna]
            if pd.api.types.is_datetime64_any_dtype(serie):
                fecha = columna
                break
            if not pd.api.types.is_numeric_dtype(serie):
                muestra = serie.dropna().head(100)
                if not muestra.empty and _parsear_fechas(muestra).notna().mean() >= 0.6:
                    fecha = columna
                    break
    if fecha is None:
        fecha = columnas[0]

    articulo = mapeo.get("codigo") or mapeo.get("descripcion")
    if articulo is None or articulo == fecha:
        articulo = next(
            (columna for columna in columnas
             if columna != fecha and not pd.api.types.is_numeric_dtype(df[columna])),
            None,
        )
    if articulo is None:
        articulo = next((columna for columna in columnas if columna != fecha), fecha)

    cantidad = mapeo.get("unidades_venta")
    if cantidad is None or cantidad in {fecha, articulo}:
        cantidad = next(
            (columna for columna in columnas
             if columna not in {fecha, articulo} and pd.api.types.is_numeric_dtype(df[columna])),
            None,
        )
    if cantidad is None or cantidad in {fecha, articulo}:
        cantidad = next(
            (columna for columna in columnas if columna not in {fecha, articulo}), fecha
        )
    return fecha, articulo, cantidad


def analizar_ventas(df: pd.DataFrame, fecha: str, articulo: str, cantidad: str,
                    umbral_pico: float = 2.0, ventana_dias: int = 30) -> dict:
    """Calcula tendencias, baja rotación, picos y señales de reposición."""
    requeridas = [fecha, articulo, cantidad]
    faltantes = [c for c in requeridas if c not in df.columns]
    if faltantes:
        raise ValueError("No se encontraron las columnas: " + ", ".join(faltantes))

    datos = df[requeridas].copy()
    datos.columns = ["fecha", "articulo", "cantidad"]
    datos["fecha"] = _parsear_fechas(datos["fecha"])
    datos["cantidad"] = _parsear_cantidades(datos["cantidad"])
    datos["articulo"] = datos["articulo"].astype("string").fillna("Sin identificar")
    datos = datos.dropna(subset=["fecha", "cantidad"])
    datos = datos[datos["cantidad"] > 0]
    if datos.empty:
        raise ValueError(
            "No hay ventas válidas para analizar. "
            f"Filas con fecha interpretable: {_parsear_fechas(df[fecha]).notna().sum()}/{len(df)}; "
            f"filas con cantidad positiva: {_parsear_cantidades(df[cantidad]).gt(0).sum()}/{len(df)}. "
            "Verifica que los campos seleccionados correspondan a fecha de venta y unidades vendidas."
        )

    datos["dia"] = datos["fecha"].dt.date
    diario = datos.groupby(["dia", "articulo"], as_index=False)["cantidad"].sum()
    por_articulo = (datos.groupby("articulo")["cantidad"].agg(ventas_totales="sum",
                    transacciones="count", promedio="mean", desviacion="std").reset_index())
    dias = sorted(datos["fecha"].dt.date.unique())
    ultimo = max(dias)
    corte = pd.Timestamp(ultimo) - pd.Timedelta(days=ventana_dias - 1)
    recientes = datos[datos["fecha"] >= corte]
    anteriores = datos[(datos["fecha"] < corte) &
                       (datos["fecha"] >= corte - pd.Timedelta(days=ventana_dias))]
    rec = recientes.groupby("articulo")["cantidad"].sum()
    ant = anteriores.groupby("articulo")["cantidad"].sum()
    tendencia = pd.DataFrame({"articulo": sorted(datos["articulo"].unique())})
    tendencia["ventas_periodo"] = tendencia["articulo"].map(rec).fillna(0)
    tendencia["ventas_periodo_anterior"] = tendencia["articulo"].map(ant).fillna(0)
    tendencia["variacion_pct"] = np.where(
        tendencia["ventas_periodo_anterior"] > 0,
        (tendencia["ventas_periodo"] / tendencia["ventas_periodo_anterior"] - 1) * 100,
        np.where(tendencia["ventas_periodo"] > 0, 100.0, 0.0))
    tendencia["tendencia"] = np.select(
        [tendencia["variacion_pct"] >= 20, tendencia["variacion_pct"] <= -20],
        ["Al alza", "A la baja"], default="Estable")

    # Baja rotación: pocos movimientos en el periodo reciente, comparado con el universo observado.
    actividad = recientes.groupby("articulo").agg(
        unidades_periodo=("cantidad", "sum"), movimientos=("cantidad", "count")).reset_index()
    baja = por_articulo.merge(actividad, on="articulo", how="left").fillna(
        {"unidades_periodo": 0, "movimientos": 0})
    umbral = max(1, int(np.ceil(baja["movimientos"].quantile(0.25)))) if len(baja) else 1
    baja = baja[baja["movimientos"] <= umbral].sort_values(
        ["movimientos", "unidades_periodo"], ascending=[True, True])

    # Picos: suma diaria por artículo contra media + umbral * desviación de sus días históricos.
    diaria = datos.groupby([datos["fecha"].dt.normalize(), "articulo"])["cantidad"].sum().reset_index()
    estad = diaria.groupby("articulo")["cantidad"].agg(media="mean", desv="std").reset_index()
    diaria = diaria.merge(estad, on="articulo", how="left")
    diaria["desv"] = diaria["desv"].fillna(0)
    diaria["limite_pico"] = diaria["media"] + umbral_pico * diaria["desv"]
    picos = diaria[(diaria["cantidad"] > diaria["limite_pico"]) &
                   (diaria["cantidad"] > diaria["media"] * 1.5)].copy()
    picos = picos.sort_values("fecha", ascending=False)
    if not picos.empty:
        picos["desviacion_pct"] = np.where(
            picos["media"] > 0, (picos["cantidad"] / picos["media"] - 1) * 100, 0)

    resumen = {
        "filas_ventas": int(len(datos)),
        "articulos": int(datos["articulo"].nunique()),
        "unidades": float(datos["cantidad"].sum()),
        "ultima_venta": str(ultimo),
        "periodo_dias": int(ventana_dias),
        "picos": int(len(picos)),
        "baja_rotacion": int(len(baja)),
    }
    firma = hashlib.sha256(
        (picos.head(20).to_csv(index=False) + str(resumen)).encode("utf-8")
    ).hexdigest()[:16]
    return {"datos": datos, "diario": diario, "tendencias": tendencia.sort_values(
        "variacion_pct", ascending=False), "baja_rotacion": baja,
        "picos": picos, "resumen": resumen, "firma": firma}


def detectar_zona_compra(ventas: pd.DataFrame, stock_df: pd.DataFrame | None = None,
                         articulo_stock: str | None = None, columna_stock: str | None = None,
                         dias_cobertura: int = 30) -> pd.DataFrame:
    """Estima zona de compra usando ritmo de ventas; añade stock si se proporciona."""
    datos = ventas.copy()
    diario = datos.groupby("articulo").agg(
        unidades=("cantidad", "sum"),
        dias_activos=("fecha", lambda s: max(1, s.dt.date.nunique()))
    ).reset_index()
    diario["promedio_diario"] = diario["unidades"] / diario["dias_activos"]
    diario["demanda_objetivo"] = diario["promedio_diario"] * dias_cobertura
    if stock_df is not None and articulo_stock in stock_df.columns and columna_stock in stock_df.columns:
        stock = stock_df[[articulo_stock, columna_stock]].copy()
        stock.columns = ["articulo", "stock_actual"]
        stock["stock_actual"] = pd.to_numeric(stock["stock_actual"], errors="coerce")
        diario = diario.merge(stock, on="articulo", how="left")
        diario["sugerido"] = (diario["demanda_objetivo"] - diario["stock_actual"].fillna(0)).clip(lower=0)
    else:
        diario["stock_actual"] = np.nan
        diario["sugerido"] = np.nan
    diario["zona"] = np.where(diario["sugerido"].fillna(0) > 0, "Revisar compra", "Cobertura observada")
    return diario.sort_values("demanda_objetivo", ascending=False)

