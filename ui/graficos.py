"""Gráficos Altair con estilo unificado (Altair viene incluido con Streamlit)."""
from __future__ import annotations

import altair as alt
import pandas as pd
import streamlit as st

ACENTO = "#4F46E5"
CIELO = "#0EA5E9"
COLOR_ESTADO = {"Óptimo": "#10B981", "Bajo mínimo": "#F59E0B", "Rotura": "#EF4444", "Sobrestock": "#6366F1"}
COLOR_TENDENCIA = {
    "A Alza": "#10B981", "Moderada": "#94A3B8", "Ventas Bajas": "#EF4444",
    "Alza": "#10B981", "Estable": "#94A3B8", "Baja": "#EF4444",
}
COLORES_BASE = ["#4F46E5", "#0EA5E9", "#8B5CF6", "#14B8A6", "#F59E0B", "#EC4899"]
COLORES_MIDNIGHT = {
    "#4F46E5": "#3B82F6", "#6366F1": "#3B82F6", "#10B981": "#34D399",
    "#14B8A6": "#34D399", "#F59E0B": "#FBBF24", "#EF4444": "#F87171",
}


def _es_midnight() -> bool:
    return st.session_state.get("ui_tema") == "Midnight Pro"


def _color_tema(color: str) -> str:
    return COLORES_MIDNIGHT.get(color.upper(), color) if _es_midnight() else color


def asignar_colores(categorias, fijos: dict | None = None) -> dict:
    """Color por categoría: usa los fijos si existen y rota la paleta base para el resto."""
    fijos = fijos or {}
    paleta = ["#3B82F6", "#0EA5E9", "#8B5CF6", "#34D399", "#FBBF24", "#EC4899"] if _es_midnight() else COLORES_BASE
    colores, i = {}, 0
    for cat in dict.fromkeys(str(c) for c in categorias):
        if cat in fijos:
            colores[cat] = fijos[cat]
        else:
            colores[cat] = paleta[i % len(paleta)]
            i += 1
    return colores


def _estilo(chart, alto: int, padding: dict | None = None):
    props = {"height": alto}
    if padding:
        props["padding"] = padding
    oscuro = _es_midnight()
    return (
        chart.properties(**props)
        .configure(background="transparent")
        .configure_view(strokeWidth=0)
        .configure_axis(labelColor="#CBD5E1" if oscuro else "#64748B",
                        titleColor="#94A3B8" if oscuro else "#64748B",
                        gridColor="#263449" if oscuro else "#EEF0F5",
                        domain=False, tickSize=0, labelFontSize=12)
        .configure_legend(labelColor="#CBD5E1" if oscuro else "#475569",
                          orient="bottom", symbolType="circle", labelFontSize=12)
    )


def _escala(df, cat: str, colores: dict):
    presentes = [c for c in colores if c in set(df[cat].astype(str))]
    return alt.Scale(domain=presentes, range=[_color_tema(colores[c]) for c in presentes]), presentes


def donut(df, cat: str, val: str, colores: dict, alto: int = 230,
          formato_valor: str = ",.0f"):
    """Dona cuyo radio se calcula con el espacio real disponible.

    Streamlit ajusta el gráfico completo (leyenda incluida) a la altura indicada, así que un radio fijo
    en píxeles invade la leyenda. Con `min(width, height)` la dona siempre cabe sobre ella.
    """
    df = df.copy()
    df[cat] = df[cat].astype(str)
    total = pd.to_numeric(df[val], errors="coerce").fillna(0).sum()
    df["Porcentaje"] = pd.to_numeric(df[val], errors="coerce").fillna(0).div(total if total > 0 else 1)
    df["_Etiqueta pastel"] = df[cat] + " · " + df["Porcentaje"].map(lambda valor: f"{valor:.1%}")
    presentes = [categoria for categoria in colores if categoria in set(df[cat])]
    etiquetas = {categoria: f"{categoria} · {df.loc[df[cat] == categoria, 'Porcentaje'].iloc[0]:.1%}"
                 for categoria in presentes}
    escala = alt.Scale(
        domain=[etiquetas[categoria] for categoria in presentes],
        range=[_color_tema(colores[categoria]) for categoria in presentes],
    )
    leyenda = alt.Legend(
        title=None, offset=16, columns=2, labelLimit=180, columnPadding=18, rowPadding=6,
    )
    base = alt.Chart(df).encode(
        theta=alt.Theta(f"{val}:Q", stack=True),
        color=alt.Color("_Etiqueta pastel:N", scale=escala, legend=leyenda),
        tooltip=[
            alt.Tooltip(f"{cat}:N", title="Categoría"),
            alt.Tooltip(f"{val}:Q", title=val, format=formato_valor),
            alt.Tooltip("Porcentaje:Q", title="Participación", format=".1%"),
        ],
    )
    mark = base.mark_arc(
        outerRadius=alt.expr("min(width, height) / 2 - 6"),
        innerRadius=alt.expr("(min(width, height) / 2 - 6) * 0.6"),
        cornerRadius=5, padAngle=0.025,
    )
    return _estilo(mark, alto, padding={"top": 26, "bottom": 10, "left": 12, "right": 12})


def barras_h(df, cat: str, val: str, color: str = ACENTO, formato: str = "~s", alto: int = 280):
    chart = alt.Chart(df).mark_bar(cornerRadiusEnd=6, size=18, color=_color_tema(color)).encode(
        x=alt.X(f"{val}:Q", title=None, axis=alt.Axis(format=formato)),
        y=alt.Y(f"{cat}:N", sort="-x", title=None, axis=alt.Axis(labelLimit=170, grid=False)),
        tooltip=[alt.Tooltip(f"{cat}:N"), alt.Tooltip(f"{val}:Q", format=",.1f")],
    )
    return _estilo(chart, alto)


def barras_v(df, cat: str, val: str, colores: dict, alto: int = 280):
    df = df.copy()
    df[cat] = df[cat].astype(str)
    escala, presentes = _escala(df, cat, colores)
    chart = alt.Chart(df).mark_bar(cornerRadiusTopLeft=8, cornerRadiusTopRight=8, size=46).encode(
        x=alt.X(f"{cat}:N", sort=presentes, title=None, axis=alt.Axis(labelAngle=0, grid=False)),
        y=alt.Y(f"{val}:Q", title=None),
        color=alt.Color(f"{cat}:N", scale=escala, legend=None),
        tooltip=[alt.Tooltip(f"{cat}:N"), alt.Tooltip(f"{val}:Q", format=",.0f")],
    )
    return _estilo(chart, alto)


def area(df, x: str, y: str, alto: int = 250, temporal: bool = False):
    acento = _color_tema(ACENTO)
    chart = alt.Chart(df).mark_area(
        color=acento, fillOpacity=0.14, interpolate="monotone",
        line={"color": acento, "strokeWidth": 3},
        point=alt.OverlayMarkDef(color=acento, size=70, filled=True),
    ).encode(
        x=alt.X(f"{x}:{'T' if temporal else 'N'}", sort=None, title=None, axis=alt.Axis(labelAngle=0, grid=False)),
        y=alt.Y(f"{y}:Q", title=None, axis=alt.Axis(format="~s")),
        tooltip=[alt.Tooltip(f"{x}:{'T' if temporal else 'N'}"), alt.Tooltip(f"{y}:Q", format=",.0f")],
    )
    return _estilo(chart, alto)


def mostrar(chart) -> None:
    st.altair_chart(chart, theme=None)
