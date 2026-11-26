"""Datos de demostración con el esquema típico de un análisis de compras.

Sirven para probar la interfaz sin depender de un archivo real. Ejecutado como
script (``python -m core.demo``) genera ``datos_ejemplo.xlsx`` en la raíz del proyecto.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

# grupo -> (prefijo, artículos, especificaciones)
CATALOGO = {
    "Rodamientos": ("ROD", ["Rodamiento rígido de bolas", "Rodamiento cónico", "Rodamiento de agujas"],
                    ["6204", "6305", "6008", "32210", "NK 25"]),
    "Filtros": ("FIL", ["Filtro de aceite", "Filtro de aire", "Filtro de combustible", "Filtro hidráulico"],
                ["P550", "AF25", "FS19", "HF35"]),
    "Correas": ("COR", ["Correa trapezoidal", "Correa dentada", "Correa poly-V"],
                ["A-52", "B-60", "XPZ 1250", "6PK 1100"]),
    "Lubricantes": ("LUB", ["Aceite hidráulico", "Grasa multipropósito", "Aceite de motor", "Aceite de transmisión"],
                    ["ISO 46", "NLGI 2", "15W-40", "80W-90"]),
    "Sellos y empaques": ("SEL", ["Sello radial", "O-ring", "Empaque de culata", "Sello mecánico"],
                          ["35x52x7", "Ø 40 mm", "Ø 12 mm", "Kit 18 pzas"]),
    "Eléctricos": ("ELE", ["Contactor", "Relé térmico", "Sensor inductivo", "Breaker"],
                   ["24 V", "220 V", "M12 NPN", "3P 32 A"]),
    "Hidráulica": ("HID", ["Manguera hidráulica", "Válvula check", "Acople rápido", "Bomba de engranajes"],
                   ['1/2"', '3/4"', "R2 DN16", "Grupo 2"]),
    "Tornillería": ("TOR", ["Tornillo hexagonal", "Tuerca autofrenante", "Arandela plana", "Perno de anclaje"],
                    ["M8", "M10", "M12", "M16"]),
}

PROV_LOCALES = [
    "Distribuidora Central",
    "Suministros del Caribe",
    "Ferretería Industrial Plus",
    "Repuestos Norte",
    "Comercial Andina",
]
PROV_INTERNACIONALES = [
    ("Shanghai Parts Co.", "China"),
    ("Hamburg Industrial GmbH", "Alemania"),
    ("Midwest Supply Inc.", "Estados Unidos"),
    ("Osaka Bearings Ltd.", "Japón"),
    ("Milano Componenti", "Italia"),
    ("Monterrey Industrial", "México"),
]


def generar_demo(n_familias: int = 90, seed: int = 7) -> pd.DataFrame:
    """Genera un DataFrame de ~200 SKUs agrupados en familias de códigos similares."""
    rng = np.random.default_rng(seed)
    hoy = pd.Timestamp.today().normalize()
    grupos = list(CATALOGO)
    filas = []

    for f in range(n_familias):
        grupo = grupos[int(rng.integers(len(grupos)))]
        prefijo, articulos, medidas = CATALOGO[grupo]
        articulo = articulos[int(rng.integers(len(articulos)))]
        medida = medidas[int(rng.integers(len(medidas)))]
        familia = f"{prefijo}-{100 + f:03d}"

        if rng.random() < 0.45:
            procedencia, pais = "Local", "Nacional"
            proveedor = PROV_LOCALES[int(rng.integers(len(PROV_LOCALES)))]
            lead = int(rng.integers(3, 16))
        else:
            procedencia = "Internacional"
            proveedor, pais = PROV_INTERNACIONALES[int(rng.integers(len(PROV_INTERNACIONALES)))]
            lead = int(rng.integers(25, 76))

        n_var = int(rng.choice([1, 2, 3], p=[0.45, 0.35, 0.20]))
        for v in range(n_var):
            letra = "ABC"[v]
            base = float(rng.lognormal(2.6, 0.8))
            pendiente = float(rng.choice([-0.08, 0.0, 0.10], p=[0.25, 0.5, 0.25]))
            ventas = [
                max(0, int(round(base * (1 + pendiente * (k - 2.5)) + rng.normal(0, base * 0.15))))
                for k in range(6)
            ]
            prom = float(np.mean(ventas))
            ult3, prim3 = float(np.mean(ventas[3:])), float(np.mean(ventas[:3]))
            ratio = (ult3 + 1e-9) / (prim3 + 1e-9)
            tendencia = "Alza" if ratio > 1.08 else "Baja" if ratio < 0.92 else "Estable"
            prediccion = max(0, int(round(ult3 * (1 + pendiente * 1.5))))

            costo = round(float(rng.lognormal(3.2, 0.9)), 2)
            minimo = max(1, int(np.ceil(prom * lead / 30 + prom * 0.5)))
            maximo = max(minimo + 1, int(np.ceil(minimo + prom * 2)))

            r = rng.random()
            if r < 0.08:
                stock = 0
            elif r < 0.28:
                stock = int(rng.uniform(0.1, 0.95) * minimo)
            elif r < 0.85:
                stock = int(rng.uniform(minimo, maximo))
            else:
                stock = int(maximo * rng.uniform(1.1, 2.0))
            transito = int(rng.integers(1, max(2, maximo // 2))) if rng.random() < 0.3 else 0
            sugerido = max(0, maximo - stock - transito)

            desc = f"{articulo} {medida}" + (f" - var. {letra}" if n_var > 1 else "")
            filas.append({
                "Código": f"{familia}{letra}",
                "Descripción": desc,
                "Grupo": grupo,
                "Código similar": familia,
                "Procedencia": procedencia,
                "País": pais,
                "Proveedor": proveedor,
                "Lead time (días)": lead,
                "Costo unitario": costo,
                "Stock actual": stock,
                "Stock en tránsito": transito,
                "Mínimo": minimo,
                "Máximo": maximo,
                "Venta M-6": ventas[0],
                "Venta M-5": ventas[1],
                "Venta M-4": ventas[2],
                "Venta M-3": ventas[3],
                "Venta M-2": ventas[4],
                "Venta M-1": ventas[5],
                "Venta prom. mensual": round(prom, 1),
                "Predicción próx. mes": prediccion,
                "Tendencia": tendencia,
                "Sugerido compra": sugerido,
                "Última compra": hoy - pd.Timedelta(days=int(rng.integers(5, 240))),
            })

    return pd.DataFrame(filas)


def exportar_excel(ruta: Path) -> Path:
    """Escribe el Excel de ejemplo (hoja 'Datos' + hoja 'Léeme')."""
    from openpyxl.utils import get_column_letter

    df = generar_demo()
    notas = pd.DataFrame({
        "Hoja": ["Datos"],
        "Descripción": ["Datos ficticios para probar el Analizador de Compra (no corresponden a ninguna empresa)."],
    })
    with pd.ExcelWriter(ruta, engine="openpyxl", datetime_format="yyyy-mm-dd") as xw:
        df.to_excel(xw, index=False, sheet_name="Datos")
        notas.to_excel(xw, index=False, sheet_name="Léeme")
        ws = xw.sheets["Datos"]
        ws.freeze_panes = "A2"
        for i, col in enumerate(df.columns, start=1):
            ancho = max(len(str(col)), int(df[col].astype(str).str.len().max())) + 3
            ws.column_dimensions[get_column_letter(i)].width = min(ancho, 42)
    return ruta


if __name__ == "__main__":
    destino = Path(__file__).resolve().parent.parent / "datos_ejemplo.xlsx"
    print(f"Archivo generado: {exportar_excel(destino)}")
