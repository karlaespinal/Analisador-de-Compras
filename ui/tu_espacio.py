"""Editor de presentaciones visuales bajo demanda dentro del Dashboard."""
from __future__ import annotations

import json
from pathlib import Path

import streamlit as st

from core import espacio as modelo

RAIZ = Path(__file__).resolve().parents[1]
COMPONENTE = Path(__file__).resolve().parent / "espacio_componente"
METRICAS = {
    "skus": "SKUs", "valor_inventario": "Valor inventario", "rotura": "Rotura",
    "bajo_minimo": "Bajo mínimo", "sugerido_valor": "Compra sugerida", "lead_prom": "Lead time",
}
PRESSETS = {
    "Ejecutivo oscuro": "#111827", "Papel claro": "#FFFDF7",
    "Corporativo AREX": "#4F46E5", "Neón": "#07111F", "Minimal": "#FFFFFF",
}


def _alcance() -> tuple:
    return (st.session_state.get("_auth_usuario_id"), st.session_state.get("_auth_empresa_id"))


def _cargar_layout() -> dict:
    alcance = _alcance()
    if st.session_state.get("_espacio_alcance") not in (None, alcance):
        for clave in list(st.session_state):
            if clave.startswith("espacio_"):
                st.session_state.pop(clave, None)
    st.session_state["_espacio_alcance"] = alcance
    actual = st.session_state.get("espacio_layout")
    if actual is None:
        actual = st.session_state.get("espacio_layout", modelo.espacio_vacio())
        st.session_state["espacio_layout"] = actual
    return modelo.migrar(actual)


def _widget_base(tipo: str, titulo: str, categoria: str = "Resumen", **extra) -> dict:
    return {"id": f"w-{len(st.session_state.get('espacio_layout', {}).get('paginas', [{}])[0].get('widgets', []))+1}",
            "tipo": tipo, "x": 32, "y": 32, "w": 360, "h": 240, "titulo": titulo,
            "categoria": categoria, **extra}


def _sincronizar_componente() -> None:
    """Captura el layout del navegador en el callback de estado del componente."""
    try:
        resultado = st.session_state.get("arex_tu_espacio")
        nuevo = resultado.get("space") if isinstance(resultado, dict) else None
        if not isinstance(nuevo, dict):
            return
        nuevo = modelo.migrar(nuevo)
        anterior = st.session_state.get("espacio_layout")
        if modelo.serializar(nuevo) != modelo.serializar(anterior):
            st.session_state["espacio_layout"] = nuevo
            from core.estado import guardar_estado_persistente
            guardar_estado_persistente()
    except Exception:
        # El render vuelve a validar el valor y presenta el error dentro de la pestaña.
        return


def _payload(espacio: dict, datos: dict, dashboard, catalogo) -> dict:
    salida = []
    fuentes: dict[str, tuple] = {}
    for pagina in espacio["paginas"]:
      for w in pagina["widgets"]:
        item = dict(w)
        if w.get("tipo") in {"grafico", "tabla"}:
            categoria = w.get("categoria", "Resumen")
            try:
                if categoria not in fuentes:
                    df_cat, m_cat = dashboard._datos_categoria_presentacion(categoria, datos["df"], datos["filtrado"], datos["m"])
                    if dashboard._ya_filtrado_globalmente(df_cat, datos["filtrado"], m_cat, datos["m"]):
                        fuentes[categoria] = (df_cat, m_cat)
                    else:
                        fuentes[categoria] = (dashboard._filtrar_fuente_categoria(df_cat, m_cat), m_cat)
                df_cat, m_cat = fuentes[categoria]
                if df_cat is None or df_cat.empty:
                    item["aviso"] = "No hay datos disponibles para esta categoría. Revisa la fuente y los filtros."
                    salida.append(item)
                    continue
            except Exception:
                item["aviso"] = "No hay datos disponibles para esta categoría. Revisa la fuente y los filtros."
                salida.append(item)
                continue
            if w["tipo"] == "grafico":
                gid = w.get("grafico", "estado")
                try:
                    estado = dashboard._estado_dashboard(df_cat, m_cat) if "stock" in m_cat else None
                    g = catalogo.construir(gid, df_cat, m_cat, estado)
                except Exception:
                    g = None
                if g is None:
                    item["aviso"] = "No se pudo construir el gráfico con la fuente actual."
                    salida.append(item)
                    continue
                item["aviso"] = g.aviso
                item["chart"] = g.chart.to_dict() if g.chart is not None else None
                if g.chart is not None:
                    # El spec contiene únicamente las agregaciones/top-N producidas por el catálogo.
                    item["chart"].setdefault("autosize", {"type": "fit", "contains": "padding"})
                    tinta = w.get("paleta_color")
                    if modelo.color_valido(tinta):
                        config = item["chart"].setdefault("config", {})
                        config["axis"] = {**config.get("axis", {}), "labelColor": w.get("texto_color", "#172033"), "titleColor": w.get("texto_color", "#172033"), "gridColor": "#CBD5E1"}
                        if isinstance(item["chart"].get("encoding", {}).get("color", {}).get("scale"), dict):
                            item["chart"]["encoding"]["color"]["scale"]["range"] = [tinta]
                        else:
                            mark = item["chart"].get("mark")
                            if isinstance(mark, dict): mark["color"] = tinta
            else:
                n = max(1, min(100, int(w.get("filas", 10))))
                columnas = w.get("columnas") or list(df_cat.columns[:6])
                columnas = [c for c in columnas if c in df_cat.columns][:12]
                item["filas_datos"] = df_cat[columnas].head(n).fillna("").astype(str).to_dict("records") if columnas else []
        elif w.get("tipo") == "kpi":
            item["valor"] = datos["kpis"].get(w.get("metrica", "skus"), "—")
        salida.append(item)
    altura = {"16:9": 675, "4:3": 900, "A4 apaisado": 848, "libre": 675}[espacio["aspecto"]]
    return {"space": espacio, "widgets": salida, "canvas_text": modelo.color_contraste(espacio["fondo"]), "canvas_size": [1200, altura]}


def render(df, filtrado, m: dict, kpis: dict) -> None:
    """Renderiza solo al abrir la pestaña Tu Espacio; errores contenidos localmente."""
    try:
        import streamlit.components.v2 as components_v2
        from ui import dashboard, catalogo_graficos

        espacio = _cargar_layout()
        st.markdown("#### Tu Espacio")
        st.caption("Diseña una presentación con gráficos del catálogo AREX. El diseño se guarda como configuración de usuario.")
        if df is None or filtrado is None:
            from ui.estilos import estado_vacio
            estado_vacio("📊", "Tu espacio está listo", "Carga datos para añadir gráficos e indicadores a tus páginas.")
            if st.button("Abrir Datos lineal", key="espacio_ir_datos"):
                st.session_state["pestanas_principales"] = "Datos lineal"
                st.rerun()
            return
        c1, c2, c3, c4 = st.columns([2, 1, 1, 1])
        with c1:
            espacio["nombre"] = st.text_input("Nombre del espacio", espacio["nombre"], key="espacio_nombre")
        with c2:
            plantilla = st.selectbox("Plantilla", ["En blanco", "Resumen ejecutivo", "Foco en compras", "Salud de inventario"], key="espacio_plantilla")
        with c3:
            color = st.color_picker("Fondo", espacio["fondo"], key="espacio_fondo")
        with c4:
            aspecto = st.selectbox("Formato", ["16:9", "4:3", "A4 apaisado", "libre"], index=["16:9", "4:3", "A4 apaisado", "libre"].index(espacio["aspecto"]), key="espacio_aspecto")
        espacio["fondo"], espacio["aspecto"] = color, aspecto
        preset = st.selectbox("Tema global", ["Personalizado", *PRESSETS], key="espacio_preset")
        if preset != "Personalizado":
            espacio["fondo"] = PRESSETS[preset]
        if plantilla != "En blanco" and st.button("Aplicar plantilla", key="espacio_aplicar_plantilla"):
            espacio = modelo.plantilla(plantilla)
        with st.expander("Añadir contenido", expanded=True):
            texto_busqueda = st.text_input("Buscar widget", key="espacio_busqueda", placeholder="Ventas, KPI, tabla...")
            cols = st.columns(4)
            seleccionado = cols[0].selectbox("Catálogo", ["Gráfico", "KPI", "Tabla", "Texto"], key="espacio_tipo_nuevo")
            catalogo = cols[1].selectbox("Elemento", list(catalogo_graficos.INFO) if seleccionado == "Gráfico" else (list(METRICAS.values()) if seleccionado == "KPI" else ["Atención", "Familias", "Sugeridas"] if seleccionado == "Tabla" else ["Texto enriquecido"]), key="espacio_elemento")
            categoria = cols[2].selectbox("Categoría de origen", list(dashboard.CATEGORIAS), key="espacio_categoria_nuevo")
            if cols[3].button("＋ Añadir", key="espacio_add"):
                pagina = espacio["paginas"][espacio["pagina_actual"]]
                if seleccionado == "Gráfico":
                    pagina["widgets"].append(_widget_base("grafico", catalogo_graficos.INFO[catalogo][0], categoria, grafico=catalogo))
                elif seleccionado == "KPI":
                    metrica = next((k for k,v in METRICAS.items() if v == catalogo), "skus")
                    pagina["widgets"].append(_widget_base("kpi", catalogo, categoria, metrica=metrica))
                elif seleccionado == "Tabla":
                    pagina["widgets"].append(_widget_base("tabla", catalogo, categoria, tabla=catalogo, filas=10))
                else:
                    pagina["widgets"].append(_widget_base("texto", "Texto enriquecido", categoria, texto="Escribe tu mensaje"))
                st.session_state["espacio_layout"] = espacio
                st.rerun()
            if texto_busqueda:
                hits = [f"{k}: {v[0]}" for k,v in catalogo_graficos.INFO.items() if texto_busqueda.lower() in (k+v[0]+v[1]).lower()]
                st.caption(" · ".join(hits) if hits else "Sin coincidencias en gráficos.")
        pcols = st.columns([1,1,3])
        if pcols[0].button("＋ Página", key="espacio_pagina_nueva") and len(espacio["paginas"]) < modelo.MAX_PAGES:
            espacio["paginas"].append({"id": f"pagina-{len(espacio['paginas'])+1}", "nombre": f"Página {len(espacio['paginas'])+1}", "widgets": []})
            espacio["pagina_actual"] = len(espacio["paginas"])-1
        pagina = espacio["paginas"][espacio["pagina_actual"]]
        pagina["nombre"] = pcols[1].text_input("Página", pagina["nombre"], key=f"espacio_pagina_nombre_{espacio['pagina_actual']}")
        for w in pagina["widgets"]:
            w.setdefault("categoria", "Resumen")
            with st.expander(f"Ajustes: {w.get('titulo', w.get('grafico', w['tipo']))}"):
                w["titulo"] = st.text_input("Título", w.get("titulo", ""), key=f"espacio_titulo_{w['id']}")
                w["fondo"] = st.color_picker("Fondo del widget", w.get("fondo", "#FFFFFF"), key=f"espacio_widget_fondo_{w['id']}")
                w["texto_color"] = modelo.color_contraste(w["fondo"])
                if w["tipo"] == "grafico":
                    w["paleta_color"] = st.color_picker("Color del gráfico", w.get("paleta_color", "#4F46E5"), key=f"espacio_widget_color_{w['id']}")
                    w["categoria"] = st.selectbox("Categoría de origen", list(dashboard.CATEGORIAS), index=list(dashboard.CATEGORIAS).index(w.get("categoria", "Resumen")), key=f"espacio_widget_categoria_{w['id']}")
                if w["tipo"] == "texto":
                    w["texto"] = st.text_area("Texto", w.get("texto", ""), key=f"espacio_texto_{w['id']}")
                if w["tipo"] == "tabla":
                    w["filas"] = st.number_input("Filas máximas", min_value=1, max_value=100, value=int(w.get("filas", 10)), key=f"espacio_filas_{w['id']}")
        if modelo.serializar(st.session_state.get("espacio_layout", modelo.espacio_vacio())) != modelo.serializar(espacio):
            st.session_state["espacio_layout"] = espacio
            from core.estado import guardar_estado_persistente
            guardar_estado_persistente()
        payload = _payload(espacio, {"df":df, "filtrado":filtrado, "m":m, "kpis":kpis}, dashboard, catalogo_graficos)
        html = (COMPONENTE / "index.html").read_text(encoding="utf-8")
        css = (COMPONENTE / "estilos.css").read_text(encoding="utf-8")
        js = (COMPONENTE / "app.js").read_text(encoding="utf-8")
        componente = components_v2.component("arex_tu_espacio", html=html, css=css, js=js)
        resultado = componente(data=payload, default={"space": espacio}, key="arex_tu_espacio", height=810, on_space_change=_sincronizar_componente)
        nuevo = resultado.get("space") if hasattr(resultado, "get") else getattr(resultado, "space", None)
        if isinstance(nuevo, dict):
            nuevo = modelo.migrar(nuevo)
            serializar_actual = modelo.serializar(espacio)
            serializar_nuevo = modelo.serializar(nuevo)
            if serializar_nuevo != serializar_actual:
                st.session_state["espacio_layout"] = nuevo
                from core.estado import guardar_estado_persistente
                guardar_estado_persistente()
        st.download_button("Exportar espacio JSON", modelo.serializar(espacio), file_name="mi_espacio_arex.json", mime="application/json", key="espacio_exportar")
        archivo = st.file_uploader("Importar espacio JSON", type=["json"], key="espacio_importar")
        if archivo is not None:
            try:
                importado = modelo.migrar(json.loads(archivo.getvalue().decode("utf-8")))
                st.session_state["espacio_layout"] = importado
                from core.estado import guardar_estado_persistente
                guardar_estado_persistente()
                st.success("Espacio importado.")
            except (ValueError, UnicodeDecodeError, json.JSONDecodeError) as exc:
                st.error(f"No se pudo importar el espacio: {exc}")
    except Exception as exc:
        st.warning(f"Tu Espacio no pudo abrirse: {exc}")
