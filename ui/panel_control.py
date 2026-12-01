"""Panel de control global reservado al superadministrador de AREX."""
from __future__ import annotations

from datetime import datetime, timezone

import streamlit as st

from auth.session import revalidar_contexto_actual
from ui.estilos import espacio, mostrar_df, titulo_seccion


MIGRACION_PANEL = "20261201000100_panel_control_superadmin.sql"


def _normalizar_respuesta(datos) -> dict:
    if isinstance(datos, list) and len(datos) == 1 and isinstance(datos[0], dict):
        datos = datos[0]
    return datos if isinstance(datos, dict) else {}


def _formatear_fecha(valor) -> str:
    if not valor:
        return "Nunca"
    try:
        fecha = datetime.fromisoformat(str(valor).replace("Z", "+00:00"))
        if fecha.tzinfo is None:
            fecha = fecha.replace(tzinfo=timezone.utc)
        return fecha.astimezone().strftime("%Y-%m-%d %H:%M %Z")
    except (TypeError, ValueError):
        return str(valor)


def _cargar_datos(cliente) -> dict:
    respuesta = cliente.rpc("panel_control_listar_usuarios").execute()
    datos = _normalizar_respuesta(respuesta.data)
    if not isinstance(datos.get("totales"), dict) or not isinstance(datos.get("usuarios"), list):
        raise ValueError("La RPC devolvió un formato inesperado.")
    return datos


def _render_resumen(datos: dict) -> None:
    totales = datos.get("totales", {})
    columnas = st.columns(4)
    columnas[0].metric("Usuarios registrados", int(totales.get("total", 0) or 0))
    columnas[1].metric("Activos", int(totales.get("activos", 0) or 0))
    columnas[2].metric("Bloqueados", int(totales.get("bloqueados", 0) or 0))
    columnas[3].metric("Inicio en las últimas 24 h", int(totales.get("recientes", 0) or 0))

    for titulo, clave, columna in (
        ("Usuarios por empresa", "por_empresa", "empresa"),
        ("Usuarios por rol", "por_rol", "rol"),
    ):
        filas = datos.get(clave) or []
        if filas:
            titulo_seccion(titulo)
            import pandas as pd

            mostrar_df(pd.DataFrame([
                {
                    "Empresa" if columna == "empresa" else "Rol": fila.get(columna, "—"),
                    "Usuarios": fila.get("usuarios", 0),
                    "Bloqueados": fila.get("bloqueados", 0),
                }
                for fila in filas if isinstance(fila, dict)
            ]), hide_index=True)


def _render_usuarios(usuarios: list[dict], cliente) -> None:
    titulo_seccion("Usuarios y accesos", "El último inicio de sesión procede de Supabase Auth.")
    busqueda = st.text_input(
        "Buscar por nombre, correo, empresa o rol", key="panel_control_busqueda",
    ).strip().casefold()
    visibles = [
        usuario for usuario in usuarios
        if not busqueda or busqueda in " ".join(
            str(usuario.get(campo, ""))
            for campo in ("nombre", "email", "empresa", "rol", "estado")
        ).casefold()
    ]
    filas = [
        {
            "Nombre": usuario.get("nombre") or "—",
            "Correo": usuario.get("email") or "—",
            "Empresa": usuario.get("empresa") or "—",
            "Rol": usuario.get("rol") or "—",
            "Estado": usuario.get("estado") or "—",
            "Último inicio de sesión": _formatear_fecha(usuario.get("ultimo_inicio_sesion")),
        }
        for usuario in visibles
    ]
    if filas:
        import pandas as pd

        mostrar_df(pd.DataFrame(filas), hide_index=True)
    else:
        st.info("No hay usuarios que coincidan con la búsqueda.")

    if not usuarios:
        return

    usuarios_por_id = {
        str(usuario.get("usuario_id")): usuario
        for usuario in usuarios if usuario.get("usuario_id")
    }
    if not usuarios_por_id:
        return

    espacio(8)
    titulo_seccion("Cambiar acceso", "Cada cambio requiere confirmación y se valida nuevamente en el servidor.")
    with st.form("panel_control_cambiar_acceso"):
        usuario_id = st.selectbox(
            "Usuario",
            list(usuarios_por_id),
            format_func=lambda identificador: (
                f"{usuarios_por_id[identificador].get('nombre') or '—'} · "
                f"{usuarios_por_id[identificador].get('email') or '—'}"
            ),
        )
        accion = st.selectbox("Acción", ["Bloquear", "Desbloquear"])
        confirmar = st.checkbox("Confirmo que deseo aplicar este cambio de acceso.")
        enviar = st.form_submit_button("Aplicar cambio", type="primary")

    if not enviar:
        return
    if not confirmar:
        st.warning("Confirma explícitamente el cambio antes de continuar.")
        return

    bloquear = accion == "Bloquear"
    objetivo = usuarios_por_id[usuario_id]
    if bloquear and usuario_id == str(st.session_state.get("_auth_usuario_id", "")):
        st.error("No puedes bloquear tu propia cuenta.")
        return
    if bool(objetivo.get("bloqueado")) == bloquear:
        st.info("La cuenta ya tiene el estado solicitado.")
        return

    empresa_id = st.session_state.get("_auth_empresa_id")
    if not empresa_id or not revalidar_contexto_actual(
        cliente, empresa_id, roles_permitidos={"superadmin_arex"},
    ):
        st.error("Tu permiso de superadministrador ya no está vigente. Vuelve a iniciar sesión.")
        return

    try:
        cliente.functions.invoke(
            "control-accesos",
            invoke_options={"body": {"usuario_id": usuario_id, "bloquear": bloquear}},
        )
    except Exception:
        st.error(
            "No se pudo actualizar el acceso. El servidor pudo rechazar la acción por las "
            "protecciones de superadministrador; confirma que no sea tu propia cuenta ni "
            "el último superadministrador activo, y verifica que la migración y `control-accesos` "
            "estén desplegadas."
        )
        return
    st.success("El acceso fue bloqueado." if bloquear else "El acceso fue desbloqueado.")
    st.rerun()


def render() -> None:
    """Muestra métricas y operaciones de acceso solo para superadministradores."""
    if st.session_state.get("_auth_rol_actual") != "superadmin_arex":
        return
    cliente = st.session_state.get("_supabase_cliente")
    if cliente is None:
        st.warning("No se pudo inicializar Supabase. Verifica la configuración de autenticación.")
        return

    titulo_seccion("Panel de control del sistema", "Administración global de cuentas AREX.")
    try:
        datos = _cargar_datos(cliente)
    except Exception:
        st.warning(
            f"No se pudo consultar el panel. Aplica la migración `{MIGRACION_PANEL}` "
            "y verifica los permisos de Supabase."
        )
        return

    _render_resumen(datos)
    espacio(8)
    _render_usuarios(datos["usuarios"], cliente)