"""Validación compartida de parámetros de análisis."""

MESES_HISTORICO_VALIDOS = (3, 6, 12, 18, 24)


def normalizar_meses_historico(valor) -> int:
    """Devuelve un período admitido o 12 ante valores nulos o inválidos."""
    try:
        numerico = float(valor)
        meses = int(numerico)
    except (TypeError, ValueError, OverflowError):
        return 12

    if not numerico.is_integer() or meses not in MESES_HISTORICO_VALIDOS:
        return 12
    return meses


def normalizar_porcentaje(valor, predeterminado: int = 50) -> int:
    """Devuelve un porcentaje entero entre 0 y 100 o el valor predeterminado."""
    try:
        porcentaje = int(float(valor))
    except (TypeError, ValueError, OverflowError):
        return predeterminado
    return min(max(porcentaje, 0), 100)


def normalizar_nivel_servicio(valor) -> int:
    """Devuelve un nivel de servicio válido para el control de Proyectado."""
    porcentaje = normalizar_porcentaje(valor, predeterminado=95)
    return min(max(porcentaje, 80), 99)


def normalizar_booleano(valor, predeterminado: bool = False) -> bool:
    """Acepta valores booleanos comunes y reemplaza estados nulos o inválidos."""
    if isinstance(valor, bool):
        return valor
    if isinstance(valor, (int, float)) and valor in (0, 1):
        return bool(valor)
    if isinstance(valor, str):
        texto = valor.strip().lower()
        if texto in ("true", "1", "sí", "si", "yes"):
            return True
        if texto in ("false", "0", "no"):
            return False
    return predeterminado