"""Lectura, diagnóstico, combinación y exportación de archivos tabulares."""
from __future__ import annotations

import csv
from collections import Counter
from io import BytesIO
from pathlib import Path
from typing import Callable

import numpy as np
import pandas as pd
from pandas.api.types import infer_dtype

from core.carga import limpiar, leer_archivo

EXTENSIONES_INTEGRACION = ["xlsx", "xlsm", "xls", "csv"]
METODOS_INTEGRACION = {
    "LEFT JOIN · conservar archivo principal": "left",
    "INNER JOIN · solo coincidencias": "inner",
    "FULL OUTER JOIN · conservar todos": "outer",
}
METODOS_DUPLICADOS = {
    "Combinar todas las coincidencias": "all",
    "Tomar el primer registro": "first",
    "Tomar el último registro": "last",
    "Solicitar revisión manual": "manual",
}


def listar_hojas_archivo(contenido: bytes, nombre: str) -> list[str]:
    """Devuelve las hojas; CSV se presenta como una única tabla."""
    extension = _extension(nombre)
    if not contenido:
        raise ValueError("El archivo está vacío.")
    if extension == "csv":
        return ["CSV"]
    if extension not in {"xlsx", "xlsm", "xls"}:
        raise ValueError("Formato no compatible. Usa Excel (.xls, .xlsx, .xlsm) o CSV.")

    motores = ("calamine",) if extension == "xls" else ("calamine", "openpyxl")
    ultimo_error = None
    for motor in motores:
        try:
            with pd.ExcelFile(BytesIO(contenido), engine=motor) as libro:
                return list(libro.sheet_names)
        except Exception as exc:
            ultimo_error = exc
    raise ValueError(f"No se pudieron leer las hojas de {nombre}: {ultimo_error}") from ultimo_error


def leer_archivo_integracion(
    contenido: bytes, nombre: str, hoja: str | None = None, fila_encabezado: int = 1,
) -> pd.DataFrame:
    """Lee una hoja o CSV y normaliza encabezados sin cambiar el archivo original."""
    extension = _extension(nombre)
    if not contenido:
        raise ValueError("El archivo está vacío.")
    if extension == "csv":
        return _leer_csv_integracion(contenido, fila_encabezado)
    if extension in {"xlsx", "xlsm"}:
        return leer_archivo(contenido, nombre, hoja, fila_encabezado)
    if extension != "xls":
        raise ValueError("Formato no compatible. Usa Excel (.xls, .xlsx, .xlsm) o CSV.")
    try:
        df = pd.read_excel(
            BytesIO(contenido), sheet_name=hoja or 0,
            header=max(int(fila_encabezado), 1) - 1, dtype=object, engine="calamine",
        )
    except Exception as exc:
        raise ValueError(
            f"No se pudo leer {nombre}. Para archivos .xls se requiere python-calamine. Detalle: {exc}"
        ) from exc
    return limpiar(df)


def _leer_csv_integracion(contenido: bytes, fila_encabezado: int) -> pd.DataFrame:
    encabezado = max(int(fila_encabezado), 1) - 1
    muestra = contenido[:65536].decode("utf-8-sig", errors="replace").splitlines()
    lineas = muestra[encabezado:encabezado + 30]
    separador = None
    if lineas:
        try:
            separador = csv.Sniffer().sniff("\n".join(lineas), delimiters=",;\t|").delimiter
        except csv.Error:
            pass
    ultimo_error = None
    for codificacion in ("utf-8-sig", "latin-1"):
        try:
            if separador:
                df = pd.read_csv(
                    BytesIO(contenido), sep=separador, engine="c",
                    encoding=codificacion, header=encabezado, dtype=object,
                )
            else:
                df = pd.read_csv(
                    BytesIO(contenido), sep=None, engine="python",
                    encoding=codificacion, header=encabezado, dtype=object,
                )
            return limpiar(df)
        except UnicodeDecodeError as exc:
            ultimo_error = exc
    raise ValueError(f"No se pudo decodificar el archivo CSV: {ultimo_error}") from ultimo_error


def _extension(nombre: str) -> str:
    return nombre.rsplit(".", 1)[-1].lower() if "." in nombre else ""


def _normalizar_serie(serie: pd.Series, normalizar: bool) -> pd.Series:
    if normalizar:
        return serie.astype("string").str.strip().str.casefold()
    # Igualar el dtype evita errores de Pandas cuando ambos lados no contienen filas válidas.
    return serie.astype("object")


def _matriz_claves(
    df: pd.DataFrame, columnas: list[str], normalizar: bool,
) -> tuple[pd.DataFrame, pd.Series]:
    if not columnas:
        raise ValueError("Configura al menos un campo conector.")
    faltantes = [columna for columna in columnas if columna not in df.columns]
    if faltantes:
        raise ValueError(f"No se encuentran las columnas conectoras: {', '.join(faltantes)}.")

    claves = pd.DataFrame(index=df.index)
    validas = pd.Series(True, index=df.index, dtype=bool)
    for indice, columna in enumerate(columnas):
        serie = _normalizar_serie(df[columna], normalizar)
        claves[f"k{indice}"] = serie.array
        vacia = serie.astype("string").str.strip().eq("").fillna(False)
        validas &= serie.notna() & ~vacia
    return claves, validas


def mascara_claves_duplicadas(
    df: pd.DataFrame, columnas: list[str], normalizar: bool = False,
) -> pd.Series:
    """Marca filas duplicadas por conector compuesto; las claves vacías no se agrupan."""
    claves, validas = _matriz_claves(df, columnas, normalizar)
    resultado = np.zeros(len(df), dtype=bool)
    posiciones = np.flatnonzero(validas.to_numpy())
    if len(posiciones):
        resultado[posiciones] = claves.iloc[posiciones].duplicated(keep=False).to_numpy()
    return pd.Series(resultado, index=df.index, dtype=bool)


def _frecuencias_claves(claves: pd.DataFrame, validas: pd.Series) -> Counter:
    posiciones = np.flatnonzero(validas.to_numpy())
    if not len(posiciones):
        return Counter()
    conteos = pd.MultiIndex.from_frame(claves.iloc[posiciones]).value_counts(sort=False)
    return Counter({clave: int(cantidad) for clave, cantidad in zip(conteos.index.to_list(), conteos.to_list())})


def _mascara_filas_duplicadas(
    df: pd.DataFrame, columnas: list[str], normalizar: bool,
) -> tuple[pd.Series, pd.Series, pd.DataFrame]:
    claves, validas = _matriz_claves(df, columnas, normalizar)
    duplicadas = np.zeros(len(df), dtype=bool)
    posiciones = np.flatnonzero(validas.to_numpy())
    if len(posiciones):
        duplicadas[posiciones] = claves.iloc[posiciones].duplicated(keep=False).to_numpy()
    return pd.Series(duplicadas, index=df.index, dtype=bool), validas, claves


def _filtrar_duplicados(
    df: pd.DataFrame,
    columnas: list[str],
    normalizar: bool,
    modo: str,
    filas_manuales: set[int] | None = None,
) -> pd.DataFrame:
    """Aplica la regla explícita solo a duplicados con claves completas."""
    if modo not in METODOS_DUPLICADOS.values():
        raise ValueError("El tratamiento de duplicados no es válido.")
    if modo == "all":
        return df

    duplicadas, validas, claves = _mascara_filas_duplicadas(df, columnas, normalizar)
    posiciones_duplicadas = np.flatnonzero(duplicadas.to_numpy())
    if not len(posiciones_duplicadas):
        return df

    conservar = np.ones(len(df), dtype=bool)
    conservar[posiciones_duplicadas] = False
    posiciones_validas = np.flatnonzero(validas.to_numpy())
    if modo in {"first", "last"}:
        keep = "first" if modo == "first" else "last"
        repetidas = claves.iloc[posiciones_validas].duplicated(keep=keep).to_numpy()
        conservar[posiciones_validas[~repetidas]] = True
    elif modo == "manual":
        permitidas = np.fromiter(
            (int(posicion) in (filas_manuales or set()) for posicion in posiciones_duplicadas),
            dtype=bool, count=len(posiciones_duplicadas),
        )
        conservar[posiciones_duplicadas[permitidas]] = True
    return df.iloc[np.flatnonzero(conservar)]


def _tipo_logico(serie: pd.Series) -> str:
    muestra = serie.dropna().head(1000)
    return infer_dtype(muestra, skipna=True) if len(muestra) else "empty"


def _tipos_compatibles(izquierda: pd.Series, derecha: pd.Series, normalizar: bool) -> bool:
    if normalizar:
        return True
    tipo_izq, tipo_der = _tipo_logico(izquierda), _tipo_logico(derecha)
    numericos = {"integer", "floating", "mixed-integer-float", "decimal", "complex"}
    return tipo_izq == tipo_der or (tipo_izq in numericos and tipo_der in numericos)


def analizar_conectores(
    principal: pd.DataFrame,
    secundaria: pd.DataFrame,
    conectores: list[tuple[str, str]],
    *,
    normalizar: bool = False,
    metodo: str = "left",
    modo_duplicados: str = "all",
    filas_manuales: set[int] | None = None,
) -> dict:
    """Calcula cobertura, vacíos, duplicados y estimación sin materializar el JOIN."""
    izquierda_cols = [par[0] for par in conectores]
    derecha_cols = [par[1] for par in conectores]
    if not conectores or len(set(izquierda_cols)) != len(izquierda_cols) or len(set(derecha_cols)) != len(derecha_cols):
        raise ValueError("Cada conector debe usar columnas distintas en ambos archivos.")
    left_keys, left_valid = _matriz_claves(principal, izquierda_cols, normalizar)
    right_keys, right_valid = _matriz_claves(secundaria, derecha_cols, normalizar)
    left_freq = _frecuencias_claves(left_keys, left_valid)
    right_original_freq = _frecuencias_claves(right_keys, right_valid)
    right_effective = _filtrar_duplicados(
        secundaria, derecha_cols, normalizar, modo_duplicados, filas_manuales,
    )
    right_keys_eff, right_valid_eff = _matriz_claves(right_effective, derecha_cols, normalizar)
    right_freq = _frecuencias_claves(right_keys_eff, right_valid_eff)

    coincidencias = left_freq.keys() & right_freq.keys()
    filas_principal_coinciden = sum(left_freq[clave] for clave in coincidencias)
    filas_secundaria_coinciden = sum(right_freq[clave] for clave in coincidencias)
    filas_cruce = sum(left_freq[clave] * right_freq[clave] for clave in coincidencias)
    if metodo == "inner":
        estimado = filas_cruce
    elif metodo == "outer":
        estimado = filas_cruce + len(principal) - filas_principal_coinciden + len(right_effective) - filas_secundaria_coinciden
    else:
        estimado = filas_cruce + len(principal) - filas_principal_coinciden

    duplicadas, _, _ = _mascara_filas_duplicadas(secundaria, derecha_cols, normalizar)
    grupos_duplicados = sum(cantidad > 1 for cantidad in right_original_freq.values())
    filas_en_grupos_duplicados = sum(cantidad for cantidad in right_original_freq.values() if cantidad > 1)
    grupos_duplicados_principal = sum(cantidad > 1 for cantidad in left_freq.values())
    filas_duplicadas_principal = sum(cantidad for cantidad in left_freq.values() if cantidad > 1)

    def contar_vacias(df, columnas):
        total_vacias = 0
        for columna in columnas:
            serie = df[columna]
            vacias = serie.isna() | serie.astype("string").str.strip().eq("").fillna(False)
            total_vacias += int(vacias.sum())
        return total_vacias

    celdas_vacias_principal = contar_vacias(principal, izquierda_cols)
    celdas_vacias_secundaria = contar_vacias(secundaria, derecha_cols)
    filas_con_clave_vacia_principal = int((~left_valid).sum())
    filas_con_clave_vacia_secundaria = int((~right_valid).sum())

    incompatibles = []
    for col_izq, col_der in conectores:
        if not _tipos_compatibles(principal[col_izq], secundaria[col_der], normalizar):
            incompatibles.append({
                "principal": col_izq,
                "tipo_principal": _tipo_logico(principal[col_izq]),
                "secundaria": col_der,
                "tipo_secundaria": _tipo_logico(secundaria[col_der]),
            })

    total_principal = len(principal)
    coincidencia_pct = filas_principal_coinciden / total_principal if total_principal else 0.0
    return {
        "filas_principal": total_principal,
        "filas_secundaria": len(secundaria),
        "coincidencias_principal": int(filas_principal_coinciden),
        "sin_coincidencia_principal": int(total_principal - filas_principal_coinciden),
        "coincidencias_secundaria": int(filas_secundaria_coinciden),
        "sin_coincidencia_secundaria": int(len(right_effective) - filas_secundaria_coinciden),
        "porcentaje_coincidencia": float(coincidencia_pct),
        "grupos_duplicados": int(grupos_duplicados),
        "filas_en_grupos_duplicados": int(filas_en_grupos_duplicados),
        "duplicados_adicionales": int(duplicadas.sum() - grupos_duplicados),
        "grupos_duplicados_principal": int(grupos_duplicados_principal),
        "filas_en_grupos_duplicados_principal": int(filas_duplicadas_principal),
        "celdas_conector_vacias": int(celdas_vacias_principal + celdas_vacias_secundaria),
        "celdas_conector_vacias_principal": int(celdas_vacias_principal),
        "celdas_conector_vacias_secundaria": int(celdas_vacias_secundaria),
        "filas_con_clave_vacia": int(filas_con_clave_vacia_principal + filas_con_clave_vacia_secundaria),
        "filas_con_clave_vacia_principal": int(filas_con_clave_vacia_principal),
        "filas_con_clave_vacia_secundaria": int(filas_con_clave_vacia_secundaria),
        "filas_estimadas": int(estimado),
        "tipos_incompatibles": incompatibles,
    }


def _nombre_disponible(nombre: str, usadas: set[str], identificador: str) -> str:
    if nombre not in usadas:
        return nombre
    base = f"{nombre} · {identificador}"
    candidato = base
    indice = 2
    while candidato in usadas:
        candidato = f"{base} ({indice})"
        indice += 1
    return candidato


def _mascara_valida_matriz(df: pd.DataFrame, columnas: list[str]) -> pd.Series:
    valida = pd.Series(True, index=df.index, dtype=bool)
    for columna in columnas:
        serie = df[columna]
        vacia = serie.astype("string").str.strip().eq("").fillna(False)
        valida &= serie.notna() & ~vacia
    return valida


def integrar_archivos(
    principal: pd.DataFrame,
    secundarias: list[dict],
    metodo: str = "left",
    normalizar: bool = False,
    *,
    progreso: Callable[[int, int, str], None] | None = None,
) -> pd.DataFrame:
    """Combina fuentes en cadena, preservando los originales y aplicando reglas explícitas."""
    if metodo in METODOS_INTEGRACION:
        metodo = METODOS_INTEGRACION[metodo]
    if metodo not in {"left", "inner", "outer"}:
        raise ValueError("El método de integración no es válido.")
    if principal is None or not isinstance(principal, pd.DataFrame):
        raise ValueError("Selecciona un archivo principal válido.")
    if not secundarias:
        raise ValueError("Carga al menos un archivo secundario además del principal.")

    resultado = principal.copy(deep=False)
    total = len(secundarias)
    for numero, fuente in enumerate(secundarias, start=1):
        df = fuente.get("df")
        if not isinstance(df, pd.DataFrame):
            raise ValueError(f"No se pudieron leer los datos de {fuente.get('nombre', 'la fuente secundaria')}.")
        pares = [tuple(par) for par in fuente.get("conectores", [])]
        left_cols = [par[0] for par in pares]
        right_cols = [par[1] for par in pares]
        if not pares or len(set(left_cols)) != len(left_cols) or len(set(right_cols)) != len(right_cols):
            raise ValueError(f"Configura conectores únicos para {fuente.get('nombre', 'la fuente secundaria')}.")
        if any(col not in resultado.columns for col in left_cols):
            raise ValueError(f"Una columna conectora ya no existe en el resultado para {fuente.get('nombre')}.")
        if any(col not in df.columns for col in right_cols):
            raise ValueError(f"Una columna conectora ya no existe en {fuente.get('nombre')}.")

        seleccionadas = list(dict.fromkeys(fuente.get("columnas", [])))
        if any(col not in df.columns for col in seleccionadas):
            raise ValueError(f"Una columna seleccionada ya no existe en {fuente.get('nombre')}.")
        right_df = _filtrar_duplicados(
            df, right_cols, normalizar, fuente.get("duplicados", "all"),
            fuente.get("filas_manuales"),
        )
        columnas_trabajo = list(dict.fromkeys(right_cols + seleccionadas))
        alias = {}
        usadas = set(resultado.columns)
        identificador = Path(str(fuente.get("nombre", f"Fuente {numero}"))).stem or f"Fuente {numero}"
        for columna in columnas_trabajo:
            nueva = _nombre_disponible(columna, usadas, identificador)
            alias[columna] = nueva
            usadas.add(nueva)
        derecha = right_df.loc[:, columnas_trabajo].rename(columns=alias).copy(deep=False)

        claves_temp = []
        usadas_temp = set(resultado.columns) | set(derecha.columns)
        izquierda = resultado.copy(deep=False)
        for indice, (col_izq, col_der) in enumerate(pares):
            temporal = _nombre_disponible(f"__arex_integracion_{numero}_{indice}__", usadas_temp, "key")
            usadas_temp.add(temporal)
            claves_temp.append(temporal)
            izquierda[temporal] = _normalizar_serie(resultado[col_izq], normalizar).array
            derecha[temporal] = _normalizar_serie(right_df[col_der], normalizar).array

        izquierda_valida = _mascara_valida_matriz(izquierda, claves_temp)
        derecha_valida = _mascara_valida_matriz(derecha, claves_temp)
        if metodo == "left":
            combinado = izquierda.merge(
                derecha.loc[derecha_valida], on=claves_temp, how="left", sort=False,
            )
        elif metodo == "inner":
            combinado = izquierda.loc[izquierda_valida].merge(
                derecha.loc[derecha_valida], on=claves_temp, how="inner", sort=False,
            )
        else:
            left_valid = izquierda.loc[izquierda_valida]
            right_valid = derecha.loc[derecha_valida]
            combinado = left_valid.merge(right_valid, on=claves_temp, how="outer", sort=False)
            left_invalid = izquierda.loc[~izquierda_valida]
            right_invalid = derecha.loc[~derecha_valida]
            if not left_invalid.empty:
                combinado = pd.concat([
                    combinado,
                    left_invalid.merge(derecha.iloc[0:0], on=claves_temp, how="left", sort=False),
                ], ignore_index=True, sort=False)
            if not right_invalid.empty:
                combinado = pd.concat([
                    combinado,
                    izquierda.iloc[0:0].merge(right_invalid, on=claves_temp, how="right", sort=False),
                ], ignore_index=True, sort=False)

        if metodo == "outer":
            for col_izq, col_der in pares:
                col_der_salida = alias[col_der]
                if col_der_salida in combinado.columns:
                    combinado[col_izq] = combinado[col_izq].combine_first(combinado[col_der_salida])
        columnas_a_conservar = set(seleccionadas)
        conectores_no_seleccionados = [
            alias[col_der] for col_der in right_cols if col_der not in columnas_a_conservar
        ]
        borrar = [col for col in claves_temp + conectores_no_seleccionados if col in combinado.columns]
        resultado = combinado.drop(columns=borrar).reset_index(drop=True)
        if progreso:
            progreso(numero, total, f"Integrado {fuente.get('nombre', f'archivo {numero}')}")
    return resultado


def exportar_excel_integracion(df: pd.DataFrame, nombre_hoja: str = "Integración") -> bytes:
    """Crea un XLSX con encabezados, filtros, tabla, panel congelado y anchos legibles."""
    salida = BytesIO()
    with pd.ExcelWriter(salida, engine="openpyxl") as escritor:
        df.to_excel(escritor, index=False, sheet_name=nombre_hoja)
        hoja = escritor.book[nombre_hoja]
        hoja.freeze_panes = "A2"
        if hoja.max_column:
            hoja.auto_filter.ref = hoja.dimensions
        if len(df) and len(df.columns):
            from openpyxl.worksheet.table import Table, TableStyleInfo

            tabla = Table(displayName="AREXIntegracion", ref=hoja.dimensions)
            tabla.tableStyleInfo = TableStyleInfo(
                name="TableStyleMedium2", showFirstColumn=False, showLastColumn=False,
                showRowStripes=True, showColumnStripes=False,
            )
            hoja.add_table(tabla)
        muestra = df.head(1000)
        for indice, columna in enumerate(df.columns, start=1):
            longitud = len(str(columna))
            if columna in muestra:
                valores = muestra[columna].dropna().astype(str)
                if not valores.empty:
                    longitud = max(longitud, int(valores.str.len().max()))
            hoja.column_dimensions[hoja.cell(row=1, column=indice).column_letter].width = min(longitud + 2, 60)
    return salida.getvalue()
