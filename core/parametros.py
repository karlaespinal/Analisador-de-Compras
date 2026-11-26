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