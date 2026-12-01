"""Pestaña «Tablas relacionadas»: relaciones entre tablas de una base de datos.

Cuatro vistas (solo se dibuja la elegida, para no consultar la base de más):
* Relaciones: lo que cada tabla referencia / lo que la referencia; relaciones manuales y sugeridas.
* Navegar: recorre las relaciones fila a fila (artículo → ventas → …) con migas de pan.
* Unir tablas: arma un JOIN seguro (con agregación opcional) y lo carga al análisis.
* Mapa: diagrama de las relaciones alrededor de una tabla.
"""
from __future__ import annotations

import hashlib
import html

import pandas as pd
import streamlit as st

from core import relaciones_estado as RE
from core.actualizacion_sql import fuente_consulta_sql
from core.estado import aplicar_dataframe
from database import relaciones as R
from database.consultas import contar_registros
from ui.estilos import aviso, espacio, estado_vacio, rerun_fragmento, tarjeta, titulo_seccion

LIMITE_NAVEGAR = 500
LIMITE_PREVIA = 200
VISTAS = ["🔗 Relaciones", "🧭 Navegar", "🧩 Unir tablas", "🗺️ Mapa"]
_ORIGEN_TXT = {"declarada": "declarada", "manual": "manual", "sugerida": "sugerida"}


# ----------------------------------------------------------------------------- utilidades
def _k(*partes) -> str:
    """Clave corta y estable para widgets (los nombres de tablas pueden tener espacios o símbolos)."""
    return "rel_" + hashlib.md5("|".join(map(str, partes)).encode("utf-8")).hexdigest()[:14]


def _selector(clave: str, opciones: list[str], etiqueta: str) -> str:
    """Control de pestañas ligero que nunca queda sin selección."""
    def mantener() -> None:
        if st.session_state.get(clave) is None:
            st.session_state[clave] = st.session_state.get(f"{clave}_prev", opciones[0])

    if clave in st.session_state and st.session_state[clave] not in opciones:
        st.session_state.pop(clave, None)  # p. ej. la conexión elegida ya no está activa
    kw = dict(label=etiqueta, options=opciones, selection_mode="single", key=clave,
              label_visibility="collapsed", on_change=mantener)
    if clave not in st.session_state:
        previa = st.session_state.get(f"{clave}_prev")
        kw["default"] = previa if previa in opciones else opciones[0]
    elegido = st.segmented_control(**kw) or opciones[0]
    st.session_state[f"{clave}_prev"] = elegido
    return elegido


def _cargar_al_analisis(df: pd.DataFrame, nombre: str, motor: str,
                        sql_refresh: dict | None = None) -> None:
    """Callback: envía un DataFrame al análisis (Dashboard y Arex) dentro de la pestaña de su motor."""
    try:
        aplicar_dataframe(df, nombre, f"sql:{motor}", sql_refresh)
        st.session_state["_rel_msg"] = (
            "ok", f"«{nombre}» ({len(df):,} filas) ya está en el análisis y en Datos lineal → {motor}. "
                  "Si el Dashboard no reconoce alguna columna, ajusta el mapeo en Configuraciones.")
    except Exception as exc:
        st.session_state["_rel_msg"] = ("err", f"No se pudo cargar: {str(exc)[:400]}")


def _pares(e: dict) -> str:
    return ", ".join(f"{a} = {b}" for a, b in zip(e["cols_base"], e["cols_otra"]))


# ----------------------------------------------------------------------------- panel dentro del explorador
def panel_explorador(engine, motor: str | None, tabla: str, esquema: str | None) -> None:
    """Lista compacta de relaciones de la tabla elegida en el explorador SQL (Datos lineal)."""
    if not motor:
        return
    with st.expander("Tablas relacionadas", expanded=False):
        try:
            esq_n = RE.normalizar(engine, motor, esquema)
            enlaces = R.enlaces_de(tabla, esq_n, RE.relaciones(engine, motor, esquema))
        except Exception as exc:
            st.toast(f"No se pudieron leer las relaciones: {str(exc)[:200]}", icon="⚠️")
            return
        if not enlaces:
            st.caption("Esta tabla no tiene relaciones declaradas. Puedes crear una manual en la pestaña "
                       "«Tablas relacionadas».")
            return
        a, b = st.columns(2)
        dep = [e for e in enlaces if e["sentido"] == "depende_de"]
        ref = [e for e in enlaces if e["sentido"] == "referenciada_por"]
        a.markdown(f"**{tabla} depende de**")
        b.markdown(f"**Referencian a {tabla}**")
        for e in dep:
            a.markdown(f"- `{R.etiqueta_enlace(e)}`")
        for e in ref:
            b.markdown(f"- `{R.etiqueta_enlace(e)}`")
        if not dep:
            a.caption("Ninguna")
        if not ref:
            b.caption("Ninguna")
        st.caption("Para navegar fila a fila o unir estas tablas, abre la pestaña «Tablas relacionadas».")


# ----------------------------------------------------------------------------- vista: relaciones
def _lista_enlaces(enlaces: list[dict], motor: str) -> None:
    if not enlaces:
        aviso("Sin relaciones en este sentido")
        return
    for e in enlaces:
        c1, c2 = st.columns([6, 1], vertical_alignment="center")
        origen = e["rel"].get("origen", "declarada")
        c1.markdown(f"**{html.escape(R.clave_tabla(e['otra_esq'], e['otra_tab']))}**  \n"
                    f"<span style='color:#64748B;font-size:.82rem'>{html.escape(_pares(e))} · "
                    f"{_ORIGEN_TXT.get(origen, origen)} · {e['rel'].get('card', 'N:1')}</span>",
                    unsafe_allow_html=True)
        if origen == "manual":
            c2.button("", icon=":material/delete:", key=_k(motor, "del", e["sentido"], R.firma(e["rel"])),
                      on_click=RE.quitar_manual, args=(motor, e["rel"]), help="Eliminar esta relación manual")


def _crear_manual(engine, motor: str, esq: str | None, esq_n: str | None, tablas: list[str], tabla: str,
                  vacio: bool) -> None:
    with st.expander("➕ Crear una relación manual", expanded=vacio):
        st.caption("Útil cuando la base no declara llaves foráneas (ERP, bases antiguas). Indica la tabla que "
                   "contiene la llave y la tabla a la que apunta; por ejemplo ventas.cod_art = articulos.cod.")
        a, b = st.columns(2, gap="medium")
        t_o = a.selectbox("Tabla origen (contiene la llave)", tablas, index=tablas.index(tabla), key=_k(motor, "mo_t"))
        c_o = a.multiselect("Columna(s) de la llave", RE.columnas(engine, motor, t_o, esq)["Columna"].tolist(),
                            key=_k(motor, "mo_c", t_o))
        t_d = b.selectbox("Tabla destino (referenciada)", tablas, key=_k(motor, "mo_td"))
        c_d = b.multiselect("Columna(s) referenciada(s)", RE.columnas(engine, motor, t_d, esq)["Columna"].tolist(),
                            key=_k(motor, "mo_cd", t_d))
        d, e = st.columns([2, 1], gap="medium")
        card = d.selectbox("Cardinalidad", list(R.CARDINALIDADES), key=_k(motor, "mo_card"),
                           format_func=lambda c: f"{c} · {R.CARDINALIDADES[c]}")
        nombre = e.text_input("Nombre (opcional)", key=_k(motor, "mo_nombre"))
        if st.button("Guardar relación", type="primary", key=_k(motor, "mo_guardar")):
            if not c_o or len(c_o) != len(c_d):
                st.toast("Elige el mismo número de columnas en origen y destino (al menos una).", icon="⚠️")
            elif RE.agregar_manual(motor, R.nueva_relacion(esq_n, t_o, c_o, esq_n, t_d, c_d, "manual", card, nombre)):
                st.session_state["_rel_msg"] = ("ok", "Relación guardada. Se conserva aunque actualices la página.")
                rerun_fragmento()
            else:
                st.toast("Esa relación ya existe.", icon="ℹ️")


def _sugerencias(engine, motor: str, esq: str | None, rels: list[dict]) -> None:
    with st.expander("💡 Sugerencias por nombre de columna"):
        st.caption("Busca columnas que se llaman igual que la llave primaria de otra tabla "
                   "(p. ej. articulos.cod_prov ↔ proveedores.cod_prov). Revísalas antes de aceptarlas.")
        if st.button("Buscar sugerencias", key=_k(motor, "sug_buscar")):
            try:
                with st.spinner("Analizando el catálogo…"):
                    RE.sugeridas(engine, motor, esq, forzar=True)
            except Exception as exc:
                st.toast(f"No se pudo analizar el catálogo: {str(exc)[:300]}", icon="⚠️")
        propuestas = RE.sugeridas(engine, motor, esq)
        if propuestas is None:
            return
        conocidas = {R.firma(r) for r in rels}
        pendientes = [r for r in propuestas if R.firma(r) not in conocidas]
        if not pendientes:
            st.info("No hay sugerencias nuevas.")
            return
        tabla = pd.DataFrame({
            "Aceptar": False,
            "Tabla": [r["tab_o"] for r in pendientes],
            "Columna": [", ".join(r["cols_o"]) for r in pendientes],
            "→ Tabla destino": [r["tab_d"] for r in pendientes],
            "Columna destino": [", ".join(r["cols_d"]) for r in pendientes],
            "Cardinalidad": [r["card"] for r in pendientes],
        })
        editado = st.data_editor(
            tabla, hide_index=True, width="stretch", key=_k(motor, "sug_ed", len(pendientes)),
            disabled=[c for c in tabla.columns if c != "Aceptar"],
            column_config={"Aceptar": st.column_config.CheckboxColumn("Aceptar", default=False)})
        marcadas = [pendientes[i] for i in editado.index[editado["Aceptar"]]]
        if st.button(f"Guardar {len(marcadas)} relación(es) marcada(s)", key=_k(motor, "sug_guardar"),
                     disabled=not marcadas, type="primary"):
            nuevas = sum(RE.agregar_manual(motor, r) for r in marcadas)
            st.session_state["_rel_msg"] = ("ok", f"{nuevas} relación(es) guardada(s).")
            rerun_fragmento()


def _todas(rels: list[dict]) -> None:
    with st.expander("📋 Todas las relaciones del esquema"):
        if not rels:
            st.caption("No hay relaciones.")
            return
        st.dataframe(pd.DataFrame({
            "Tabla origen": [R.clave_tabla(r["esq_o"], r["tab_o"]) for r in rels],
            "Columnas": [", ".join(r["cols_o"]) for r in rels],
            "→ Tabla destino": [R.clave_tabla(r["esq_d"], r["tab_d"]) for r in rels],
            "Columnas destino": [", ".join(r["cols_d"]) for r in rels],
            "Cardinalidad": [r.get("card", "N:1") for r in rels],
            "Origen": [r.get("origen", "declarada") for r in rels],
        }), hide_index=True, width="stretch")


def _vista_relaciones(engine, motor, esq, esq_n, tablas, rels) -> None:
    tabla = st.selectbox("Tabla", tablas, key=_k(motor, "rel_tabla"))
    enlaces = R.enlaces_de(tabla, esq_n, rels)
    a, b = st.columns(2, gap="medium")
    with a, tarjeta("rel_dep"):
        titulo_seccion(f"{tabla} depende de  →", "Tablas que esta tabla referencia")
        _lista_enlaces([e for e in enlaces if e["sentido"] == "depende_de"], motor)
    with b, tarjeta("rel_ref"):
        titulo_seccion(f"{tabla} es referenciada por  ←", "Tablas que apuntan a esta tabla")
        _lista_enlaces([e for e in enlaces if e["sentido"] == "referenciada_por"], motor)
    espacio(6)
    _crear_manual(engine, motor, esq, esq_n, tablas, tabla, vacio=not enlaces)
    _sugerencias(engine, motor, esq, rels)
    _todas(rels)


# ----------------------------------------------------------------------------- vista: navegar
def _nodo(esq_n: str | None, tabla: str, filtros: dict | None = None) -> dict:
    return {"esq": esq_n, "tab": tabla, "filtros": filtros or {}}


def _limpiar_niveles(clave: str, desde: int) -> None:
    """Olvida selección y búsqueda de los niveles de navegación a partir de ``desde``."""
    for k in list(st.session_state):
        for prefijo in (f"{clave}_df_", f"{clave}_q_"):
            if k.startswith(prefijo) and k[len(prefijo):].isdigit() and int(k[len(prefijo):]) >= desde:
                del st.session_state[k]


def _ir_a(clave: str, nivel: int) -> None:
    del st.session_state[clave][nivel + 1:]
    _limpiar_niveles(clave, nivel + 1)


def _abrir(clave: str, nodo: dict) -> None:
    _limpiar_niveles(clave, len(st.session_state[clave]))
    st.session_state[clave].append(nodo)


def _texto_nodo(n: dict, largo: int = 30) -> str:
    texto = n["tab"] + ("".join(f" · {v}" for v in n["filtros"].values()) if n["filtros"] else "")
    return texto if len(texto) <= largo else texto[: largo - 1] + "…"


def _vista_navegar(engine, motor, esq, esq_n, tablas, rels) -> None:
    clave = f"_nav_{_k(motor, esq or '')}"
    tabla = st.selectbox("Tabla de partida", tablas, key=_k(motor, "nav_tabla"))
    pila = st.session_state.get(clave)
    if not pila or pila[0]["tab"] != tabla or pila[0]["esq"] != esq_n:
        pila = [_nodo(esq_n, tabla)]
        st.session_state[clave] = pila
        _limpiar_niveles(clave, 0)

    # migas de pan: cada nivel se puede volver a abrir
    cols = st.columns([1] * len(pila) + [max(6 - len(pila), 1)])
    for i, n in enumerate(pila):
        ultimo = i == len(pila) - 1
        cols[i].button(_texto_nodo(n), key=f"{clave}_bc_{i}", on_click=_ir_a, args=(clave, i), disabled=ultimo,
                       type="primary" if ultimo else "secondary", use_container_width=True)

    nodo, nivel = pila[-1], len(pila) - 1
    try:
        with st.spinner("Consultando…"):
            df = R.consultar_exacto(engine, nodo["tab"], nodo["esq"], nodo["filtros"], LIMITE_NAVEGAR,
                                    RE.memoria(engine, motor))
    except Exception as exc:
        st.toast(f"No se pudo consultar {nodo['tab']}: {str(exc)[:400]}", icon="⚠️")
        return

    with tarjeta("rel_nav"):
        titulo_seccion(nodo["tab"], " · ".join(f"{c} = {v}" for c, v in nodo["filtros"].items())
                       or "Primeras filas de la tabla")
        q = st.text_input("Buscar", key=f"{clave}_q_{nivel}", placeholder="🔎 Buscar en estas filas…",
                          label_visibility="collapsed")
        vista = df
        if q:
            mascara = df.astype(str).apply(lambda s: s.str.contains(q, case=False, na=False, regex=False)).any(axis=1)
            vista = df[mascara]
        vista = vista.reset_index(drop=True)
        limite = " · se muestran las primeras %d filas" % LIMITE_NAVEGAR if len(df) >= LIMITE_NAVEGAR else ""
        st.caption(f"**{len(vista):,}** filas{limite}. Selecciona una fila para ver sus tablas relacionadas.")
        evento = st.dataframe(vista, hide_index=True, width="stretch", height=360, on_select="rerun",
                              selection_mode="single-row", key=f"{clave}_df_{nivel}")
        filas = list(evento.selection.rows) if evento is not None and evento.selection else []
        etiqueta = nodo["tab"] + (" · " + ", ".join(f"{c}={v}" for c, v in nodo["filtros"].items())
                                  if nodo["filtros"] else "")
        st.button("Cargar esta vista al análisis", key=f"{clave}_cargar_{nivel}", disabled=df.empty,
                  on_click=_cargar_al_analisis, args=(df, etiqueta, motor),
                  help=f"Carga las filas mostradas (máx. {LIMITE_NAVEGAR}). Para conjuntos completos usa «Unir tablas».")

    if not filas or filas[0] >= len(vista):
        return
    fila = vista.iloc[filas[0]]
    enlaces = R.enlaces_de(nodo["tab"], nodo["esq"], rels)
    with tarjeta("rel_saltos"):
        titulo_seccion("Ver relacionados", "Abre otra tabla ya filtrada por el valor de la llave de la fila elegida")
        if not enlaces:
            aviso("Esta tabla no tiene relaciones. Crea una manual en la vista «Relaciones».")
        for i, e in enumerate(enlaces):
            if not all(c in vista.columns for c in e["cols_base"]):
                continue
            valores = {co: R.valor_python(fila[cb]) for cb, co in zip(e["cols_base"], e["cols_otra"])}
            c1, c2 = st.columns([4, 1], vertical_alignment="center")
            c1.button(f"{R.etiqueta_enlace(e)}", key=f"{clave}_salto_{nivel}_{i}", use_container_width=True,
                      disabled=any(v is None for v in valores.values()),
                      on_click=_abrir, args=(clave, _nodo(e["otra_esq"], e["otra_tab"], valores)))
            c2.caption("1 → N" if e["uno_a_muchos"] else "1 → 1")


# ----------------------------------------------------------------------------- vista: unir por rutas encadenadas
def _vista_unir_encadenada(engine, motor, esq_n, tablas, rels, mem) -> None:
    """Permite elegir tablas indirectas; las relaciones intermedias se resuelven automáticamente."""
    with st.expander("🧬 Unión encadenada automática", expanded=False):
        st.caption("Selecciona una tabla principal y cualquier tabla alcanzable mediante relaciones. "
                   "Arex encontrará el camino más corto e incluirá las tablas intermedias sin exigir que las selecciones.")
        base_tab = st.selectbox("Tabla principal", tablas, key=_k(motor, "chain_base"))
        alcanzadas, _ = R.vecindad(esq_n, base_tab, rels, 8)
        disponibles = sorted(t for e, t in alcanzadas if (e, t) != (esq_n, base_tab) and t in tablas)
        if not disponibles:
            st.info("No hay tablas conectadas indirectamente o directamente a esta tabla.")
            return
        destinos_sel = st.multiselect("Tablas que deseas incorporar", disponibles,
                                      key=_k(motor, "chain_dest", base_tab))
        cols_base_df = RE.columnas(engine, motor, base_tab, esq_n)
        cols_base = st.multiselect("Columnas de la tabla principal", cols_base_df["Columna"].tolist(),
                                   default=cols_base_df["Columna"].tolist(),
                                   key=_k(motor, "chain_base_cols", base_tab))
        destinos = []
        for destino in destinos_sel:
            info = RE.columnas(engine, motor, destino, esq_n)
            columnas = st.multiselect(f"Columnas de {destino}", info["Columna"].tolist(),
                                      key=_k(motor, "chain_cols", base_tab, destino))
            tipo = st.radio(f"Coincidencias de {destino}", ["Conservar registros (LEFT JOIN)", "Solo coincidentes (INNER JOIN)"],
                            horizontal=True, key=_k(motor, "chain_tipo", base_tab, destino))
            destinos.append({"esquema": esq_n, "tabla": destino, "columnas": columnas,
                             "tipo": "left" if tipo.startswith("Conservar") else "inner"})
        if not destinos_sel:
            st.caption("Elige una o varias tablas para configurar sus columnas.")
            return
        base = {"esquema": esq_n, "tabla": base_tab, "columnas": cols_base}
        firma_cfg = repr((base, destinos))
        c1, c2 = st.columns([1, 1])
        if c1.button("Vista previa encadenada", key=_k(motor, "chain_preview"), disabled=not any(d["columnas"] for d in destinos)):
            try:
                with st.spinner("Resolviendo relaciones y construyendo consulta…"):
                    previa = R.ejecutar_union_encadenada(engine, base, destinos, rels, LIMITE_PREVIA, mem)
                    from sqlalchemy import func, select
                    stmt, _ = R.construir_union_encadenada(engine, base, destinos, rels, None, mem)
                    with engine.connect() as conn:
                        total = int(conn.execute(select(func.count()).select_from(stmt.subquery())).scalar_one())
                    st.session_state[_k(motor, "chain_prev_data")] = {
                        "firma": firma_cfg, "df": previa, "total": total,
                        "sql": R.sql_union_encadenada(engine, base, destinos, rels, LIMITE_PREVIA, mem)}
            except Exception as exc:
                st.session_state[_k(motor, "chain_prev_data")] = {"error": str(exc)[:600]}
        prev = st.session_state.get(_k(motor, "chain_prev_data"))
        if prev:
            if prev.get("error"):
                st.toast(f"No se pudo construir la integración: {prev['error']}", icon="⚠️")
                st.session_state.pop(_k(motor, "chain_prev_data"), None)
            else:
                if prev["firma"] != firma_cfg:
                    st.warning("Cambiaste la selección. Genera una nueva vista previa antes de cargar.")
                st.metric("Filas de la integración", f"{prev['total']:,}")
                st.dataframe(prev["df"], hide_index=True, width="stretch", height=280)
                with st.expander("Consultar SQL construido automáticamente"):
                    st.code(prev["sql"], language="sql")
                nombre = st.text_input("Nombre del conjunto integrado", value=f"Integración · {base_tab}",
                                       key=_k(motor, "chain_name", base_tab))
                if c2.button("Cargar integración al análisis", key=_k(motor, "chain_load"), type="primary",
                              disabled=prev["firma"] != firma_cfg):
                    try:
                        with st.spinner("Cargando conjunto integrado…"):
                            df = R.ejecutar_union_encadenada(engine, base, destinos, rels, R.MAX_FILAS_UNION, mem)
                        sql = R.sql_union_encadenada(engine, base, destinos, rels, R.MAX_FILAS_UNION, mem)
                        especificacion = fuente_consulta_sql(motor, sql, R.MAX_FILAS_UNION)
                        _cargar_al_analisis(df, nombre.strip() or f"Integración · {base_tab}", motor, especificacion)
                        # Publica un conjunto común que también consumen Dashboard, alertas y Arex.
                        st.rerun()
                    except Exception as exc:
                        st.toast(f"No se pudo cargar la integración: {str(exc)[:600]}", icon="⚠️")


# ----------------------------------------------------------------------------- vista: unir
def _vista_unir(engine, motor, esq, esq_n, tablas, rels) -> None:
    mem = RE.memoria(engine, motor)
    _vista_unir_encadenada(engine, motor, esq_n, tablas, rels, mem)

    def kb(*p) -> str:
        return _k(motor, "un", *p)

    a, b = st.columns([1, 2], gap="medium")
    base_tab = a.selectbox("Tabla base", tablas, key=kb("base"))
    nombres_base = RE.columnas(engine, motor, base_tab, esq)["Columna"].tolist()
    cols_base = b.multiselect("Columnas de la tabla base", nombres_base, default=nombres_base,
                              key=kb("cb", base_tab))

    enlaces = R.enlaces_de(base_tab, esq_n, rels)
    if not enlaces:
        st.info(f"«{base_tab}» no tiene relaciones. Crea una manual (o acepta una sugerencia) en la vista "
                "«Relaciones» para poder unirla con otras tablas.")
        return

    st.markdown("**Tablas relacionadas** · marca las que quieres unir y elige sus columnas")
    uniones, hay_n = [], False
    for i, e in enumerate(enlaces):
        def ke(*p, _i=i) -> str:
            return kb(base_tab, _i, *p)

        with st.expander(R.etiqueta_enlace(e), expanded=bool(st.session_state.get(ke("inc")))):
            if not st.checkbox("Incluir esta tabla en la unión", key=ke("inc")):
                continue
            info = RE.columnas(engine, motor, e["otra_tab"], e["otra_esq"])
            tipo = st.radio("Filas de la tabla base", ["Conservar todas (LEFT JOIN)", "Solo las que coinciden (INNER JOIN)"],
                            horizontal=True, key=ke("tipo"))
            columnas = st.multiselect("Columnas a traer", info["Columna"].tolist(), key=ke("cols"))
            agregar = None
            if e["uno_a_muchos"]:
                st.warning("Relación de uno a muchos: cada fila de la base puede tener varias filas relacionadas, "
                           "y unirlas tal cual **repite** la fila de la base.")
                if st.toggle("Agregar antes de unir (una fila por registro de la base)", value=True, key=ke("agg")):
                    if columnas:
                        agregar = {}
                        tipos = dict(zip(info["Columna"], info["Tipo de dato"]))
                        celdas = st.columns(min(len(columnas), 3))
                        for j, c in enumerate(columnas):
                            opciones = list(R.AGREGACIONES) if R.es_numerico(tipos.get(c, "")) else list(R.AGREGACIONES_TEXTO)
                            agregar[c] = celdas[j % len(celdas)].selectbox(c, opciones, key=ke("fn", c))
                elif columnas:
                    hay_n = True
            if columnas:
                uniones.append({
                    "otra_esq": e["otra_esq"], "otra_tab": e["otra_tab"], "cols_base": e["cols_base"],
                    "cols_otra": e["cols_otra"], "tipo": "left" if tipo.startswith("Conservar") else "inner",
                    "columnas": columnas, "agregar": agregar,
                })

    base = {"esquema": esq_n, "tabla": base_tab, "columnas": cols_base}
    firma_cfg = repr((base, uniones))
    espacio(4)
    with tarjeta("rel_union"):
        titulo_seccion("Resultado de la unión", "Revisa la vista previa antes de cargarla al análisis")
        if not uniones:
            st.caption("Marca al menos una tabla relacionada y elige las columnas que quieres traer.")
        if hay_n:
            st.warning("Hay relaciones de uno a muchos sin agregar: el resultado tendrá más filas que la tabla base.")

        if st.button("Vista previa", key=kb("prev_btn"), disabled=not uniones):
            try:
                with st.spinner("Generando la vista previa…"):
                    previa = R.ejecutar_union(engine, base, uniones, LIMITE_PREVIA, mem)
                    st.session_state[kb("prev")] = {
                        "firma": firma_cfg, "df": previa, "total": R.contar_union(engine, base, uniones, mem),
                        "base": contar_registros(engine, base_tab, esq_n),
                        "sql": R.sql_union(engine, base, uniones, LIMITE_PREVIA, mem),
                    }
            except Exception as exc:
                st.session_state[kb("prev")] = {"error": str(exc)[:600]}

        prev = st.session_state.get(kb("prev"))
        if prev and prev.get("error"):
            st.toast(f"No se pudo generar la unión: {prev['error']}", icon="⚠️")
            st.session_state.pop(kb("prev"), None)
        elif prev:
            if prev["firma"] != firma_cfg:
                st.warning("La configuración cambió desde esta vista previa; pulsa «Vista previa» para actualizarla.")
            m1, m2, m3 = st.columns(3)
            m1.metric("Filas de la tabla base", f"{prev['base']:,}")
            m2.metric("Filas del resultado", f"{prev['total']:,}")
            m3.metric("Columnas", prev["df"].shape[1])
            if prev["total"] > prev["base"]:
                st.warning("El resultado tiene más filas que la tabla base: una relación de uno a muchos está "
                           "repitiendo filas. Activa «Agregar antes de unir» en esa tabla.")
            if prev["total"] > R.MAX_FILAS_UNION:
                st.info(f"El resultado supera {R.MAX_FILAS_UNION:,} filas: al cargarlo se tomarán las primeras "
                        f"{R.MAX_FILAS_UNION:,}.")
            st.dataframe(prev["df"], hide_index=True, width="stretch", height=300)
            with st.expander("Ver SQL generado"):
                st.code(prev["sql"], language="sql")

        otras = ", ".join(u["otra_tab"] for u in uniones)
        c1, c2 = st.columns([2, 1], vertical_alignment="bottom")
        nombre = c1.text_input("Nombre del conjunto de datos", value=f"Unión · {base_tab} + {otras}"[:90],
                               key=kb("nombre", hashlib.md5(firma_cfg.encode("utf-8")).hexdigest()[:8]))
        cargar = c2.button("Cargar unión al análisis", type="primary", key=kb("cargar"), disabled=not uniones,
                           use_container_width=True)
        st.caption(f"Se cargan hasta {R.MAX_FILAS_UNION:,} filas. El conjunto aparece en Datos lineal → {motor} y lo usan "
                   "el Dashboard y Arex; se conserva al actualizar la página.")
        if cargar:
            try:
                with st.spinner("Cargando la unión completa…"):
                    completo = R.ejecutar_union(engine, base, uniones, R.MAX_FILAS_UNION, mem)
            except Exception as exc:
                st.toast(f"No se pudo cargar la unión: {str(exc)[:600]}", icon="⚠️")
            else:
                sql = R.sql_union(engine, base, uniones, R.MAX_FILAS_UNION, mem)
                especificacion = fuente_consulta_sql(motor, sql, R.MAX_FILAS_UNION)
                _cargar_al_analisis(completo, nombre.strip() or f"Unión · {base_tab}", motor, especificacion)
                # La unión se convierte en fuente compartida para las otras pestañas.
                st.rerun()


# ----------------------------------------------------------------------------- vista: mapa
def _vista_mapa(engine, motor, esq, esq_n, tablas, rels) -> None:
    a, b = st.columns([1, 2], gap="medium", vertical_alignment="bottom")
    foco = a.selectbox("Tabla en foco", tablas, key=_k(motor, "mapa_foco"))
    alcance = b.radio("Alcance", ["Relacionadas directas", "Hasta 2 saltos", "Todo el esquema"],
                      horizontal=True, key=_k(motor, "mapa_alcance"))
    if alcance == "Todo el esquema":
        visibles = rels
        if len({(r["esq_o"], r["tab_o"]) for r in visibles} | {(r["esq_d"], r["tab_d"]) for r in visibles}) > 60:
            st.info("Hay más de 60 tablas relacionadas; se muestra el entorno de la tabla en foco (2 saltos).")
            _, visibles = R.vecindad(esq_n, foco, rels, 2)
    else:
        _, visibles = R.vecindad(esq_n, foco, rels, 1 if alcance.startswith("Relacionadas") else 2)
    if not visibles:
        aviso("Esta tabla no tiene relaciones. Crea una manual en la vista «Relaciones».")
        return
    st.graphviz_chart(R.dot_relaciones(visibles, (esq_n, foco)))
    st.caption("La flecha va de la tabla que contiene la llave a la tabla que referencia. "
               "Línea discontinua: relación manual. La tabla en foco aparece resaltada.")


# ----------------------------------------------------------------------------- punto de entrada
@st.fragment
def render() -> None:
    mensaje = st.session_state.pop("_rel_msg", None)
    if mensaje:
        st.toast(mensaje[1], icon="✅" if mensaje[0] == "ok" else "⚠️")

    motores = RE.conectadas()
    if not motores:
        with tarjeta("rel_vacio"):
            estado_vacio(
                "🔗", "Conecta una base de datos para ver sus relaciones",
                "Configura PostgreSQL, SQL Server, MySQL u Oracle en Configuraciones. Aquí podrás navegar entre "
                "tablas (ventas, compras, inventario…), crear relaciones y unirlas para analizar cada artículo.")
        return

    with tarjeta("rel_barra"):
        titulo_seccion("Tablas relacionadas",
                       "Navega entre tablas y únelas para tener toda la información de cada artículo en un solo conjunto")
        c1, c2, c3 = st.columns([2, 1.3, 1], gap="medium", vertical_alignment="bottom")
        with c1:
            st.caption("Conexión")
            motor = _selector("rel_motor", motores, "Conexión")
        engine = st.session_state["bd_engines"][motor]
        try:
            esquemas = RE.esquemas(engine, motor)
        except Exception as exc:
            st.toast(f"No se pudo leer el catálogo de {motor}: {str(exc)[:300]}", icon="⚠️")
            return
        elegido = c2.selectbox("Esquema", ["(predeterminado)"] + esquemas, key=f"rel_esq_{motor}")
        esq = None if elegido == "(predeterminado)" else elegido
        c3.button("Actualizar catálogo", key=f"rel_refrescar_{motor}", on_click=RE.refrescar, args=(motor,),
                  icon=":material/refresh:", use_container_width=True,
                  help="Vuelve a leer tablas, columnas y relaciones de la base")

    try:
        with st.spinner("Leyendo el catálogo…"):
            esq_n = RE.normalizar(engine, motor, esq)
            tablas = RE.tablas(engine, motor, esq)
            rels = RE.relaciones(engine, motor, esq)
    except Exception as exc:
        st.toast(f"No se pudo leer el catálogo: {str(exc)[:400]}", icon="⚠️")
        return
    if not tablas:
        st.info("No se encontraron tablas ni vistas en este esquema.")
        return

    espacio(4)
    m1, m2, m3 = st.columns(3)
    m1.metric("Tablas y vistas", f"{len(tablas):,}")
    m2.metric("Relaciones declaradas", sum(1 for r in rels if r.get("origen") == "declarada"))
    m3.metric("Relaciones manuales", sum(1 for r in rels if r.get("origen") == "manual"))
    aviso_error = RE.error_deteccion(engine, motor, esq)
    if aviso_error:
        st.warning(f"No se pudieron leer las llaves foráneas ({aviso_error}). Puedes crear relaciones manuales.")
    elif not any(r.get("origen") == "declarada" for r in rels):
        st.info("Esta base no declara llaves foráneas en el esquema elegido. Crea relaciones manuales o usa las "
                "sugerencias en la vista «Relaciones».")

    espacio(6)
    vista = _selector("rel_vista", VISTAS, "Vista")
    espacio(6)
    args = (engine, motor, esq, esq_n, tablas, rels)
    if vista == VISTAS[0]:
        _vista_relaciones(*args)
    elif vista == VISTAS[1]:
        _vista_navegar(*args)
    elif vista == VISTAS[2]:
        _vista_unir(*args)
    else:
        _vista_mapa(*args)
