"""Lectura de membresías y gestión de usuarios dentro de la empresa activa."""
from __future__ import annotations

import pandas as pd
import streamlit as st


def _obtener_membresias_tablas(cliente, usuario_id: str) -> list[dict]:
    respuesta = cliente.table("empresa_usuarios").select(
        "empresa_id, rol_id, activo, empresas!inner(id, nombre, nombre_comercial, pais), roles!inner(id, codigo, nombre)"
    ).eq("usuario_id", usuario_id).eq("activo", True).execute()
    filas = respuesta.data or []
    membresias = [
        {**fila, "empresa": fila.get("empresas"), "rol": fila.get("roles")}
        for fila in filas if fila.get("empresas") and fila.get("roles")
    ]
    perfil_resp = cliente.table("perfiles").select("rol_global_id").eq(
        "usuario_id", usuario_id
    ).limit(1).execute()
    perfiles = perfil_resp.data or []
    if not perfiles or not perfiles[0].get("rol_global_id"):
        return membresias
    rol_resp = cliente.table("roles").select("id, codigo, nombre").eq(
        "id", perfiles[0]["rol_global_id"]
    ).limit(1).execute()
    roles = rol_resp.data or []
    if not roles or roles[0].get("codigo") != "superadmin_arex":
        return membresias
    empresas_resp = cliente.table("empresas").select("id, nombre, nombre_comercial, pais").execute()
    rol_global = roles[0]
    return [
        {
            "empresa_id": empresa["id"],
            "rol_id": rol_global["id"],
            "activo": True,
            "empresa": empresa,
            "rol": rol_global,
        }
        for empresa in (empresas_resp.data or [])
    ]


def _normalizar_contexto_rpc(datos) -> list[dict] | None:
    if isinstance(datos, list) and len(datos) == 1 and isinstance(datos[0], dict):
        datos = datos[0]
    if not isinstance(datos, dict) or not isinstance(datos.get("membresias"), list):
        return None
    membresias = [
        fila for fila in datos["membresias"]
        if isinstance(fila, dict) and fila.get("activo") is True
        and isinstance(fila.get("empresa"), dict) and isinstance(fila.get("rol"), dict)
    ]
    rol_global = datos.get("rol_global")
    if not isinstance(rol_global, dict) or rol_global.get("codigo") != "superadmin_arex":
        return membresias

    empresas = datos.get("empresas")
    if not isinstance(empresas, list):
        return None
    return [
        {
            "empresa_id": empresa["id"],
            "rol_id": rol_global["id"],
            "activo": True,
            "empresa": empresa,
            "rol": rol_global,
        }
        for empresa in empresas
        if isinstance(empresa, dict) and empresa.get("id")
    ]


def obtener_membresias(cliente, usuario_id: str) -> list[dict]:
    """Obtiene contexto con una RPC RLS; usa las consultas anteriores si no está disponible."""
    try:
        respuesta = cliente.rpc("obtener_contexto_usuario").execute()
        membresias = _normalizar_contexto_rpc(respuesta.data)
        if membresias is not None:
            return membresias
    except Exception:
        pass
    return _obtener_membresias_tablas(cliente, usuario_id)


def _revalidar_administrador(cliente, empresa_id: str) -> bool:
    from auth.session import revalidar_contexto_actual

    return revalidar_contexto_actual(
        cliente, empresa_id, roles_permitidos={"admin_empresa", "superadmin_arex"},
    )


def render_gestion_equipo() -> None:
    """Permite administrar miembros de la empresa activa; la autorización real vive en SQL."""
    if st.session_state.get("_auth_rol_actual") not in ("admin_empresa", "superadmin_arex"):
        return
    cliente = st.session_state.get("_supabase_cliente")
    empresa_id = st.session_state.get("_auth_empresa_id")
    if cliente is None or not empresa_id:
        return

    if not st.checkbox("Gestionar usuarios de la empresa", key="mostrar_gestion_usuarios"):
        return
    with st.expander("Usuarios y permisos de la empresa", expanded=True):
        try:
            miembros_resp = cliente.table("empresa_usuarios").select(
                "usuario_id, rol_id, activo"
            ).eq("empresa_id", empresa_id).execute()
            miembros = miembros_resp.data or []
            role_resp = cliente.table("roles").select("id, codigo, nombre").execute()
            roles = {fila["id"]: fila for fila in (role_resp.data or [])}
            perfil_resp = cliente.table("perfiles").select(
                "usuario_id, nombre_completo, email"
            ).in_("usuario_id", [fila["usuario_id"] for fila in miembros]).execute() if miembros else None
            perfiles = {fila["usuario_id"]: fila for fila in (perfil_resp.data or [])} if perfil_resp else {}
        except Exception:
            st.warning("No se pudo consultar la lista de usuarios. Verifica la migración RLS de Supabase.")
            return

        tabla = []
        for miembro in miembros:
            perfil = perfiles.get(miembro["usuario_id"], {})
            rol = roles.get(miembro["rol_id"], {})
            tabla.append({
                "Nombre": perfil.get("nombre_completo") or "—",
                "Correo": perfil.get("email") or "—",
                "Rol": rol.get("nombre") or "—",
                "Estado": "Activo" if miembro["activo"] else "Inactivo",
            })
        if tabla:
            st.dataframe(pd.DataFrame(tabla), hide_index=True, use_container_width=True)

        roles_empresa = {
            "admin_empresa": "Administrador de empresa",
            "analista": "Analista",
            "usuario_estandar": "Usuario estándar",
        }
        with st.form("invitar_usuario_empresa", clear_on_submit=True):
            nombre_nuevo = st.text_input("Nombre del nuevo usuario", max_chars=120)
            correo = st.text_input("Correo del nuevo usuario", max_chars=254)
            rol_nuevo = st.selectbox(
                "Rol inicial", list(roles_empresa), format_func=roles_empresa.get,
            )
            invitar = st.form_submit_button("Enviar invitación", type="primary")
        if invitar:
            if "@" not in correo.strip():
                st.error("Escribe un correo electrónico válido.")
            elif not _revalidar_administrador(cliente, empresa_id):
                st.error("Tu permiso de administrador ya no está vigente. Actualiza la sesión y vuelve a intentar.")
            else:
                try:
                    cliente.functions.invoke(
                        "invitar-usuario",
                        invoke_options={"body": {
                            "empresa_id": empresa_id,
                            "nombre": nombre_nuevo.strip(),
                            "email": correo.strip().lower(),
                            "rol": rol_nuevo,
                        }},
                    )
                    st.success("Invitación enviada. El usuario recibirá un enlace de confirmación.")
                except Exception:
                    st.error("No se pudo invitar al usuario. Verifica que la Edge Function esté desplegada y que el correo no esté registrado.")

        with st.form("agregar_usuario_existente", clear_on_submit=True):
            correo_existente = st.text_input("Correo de una cuenta AREX existente", max_chars=254)
            rol_existente = st.selectbox(
                "Rol de la cuenta existente", list(roles_empresa), format_func=roles_empresa.get,
            )
            agregar = st.form_submit_button("Agregar a esta empresa")
        if agregar:
            if "@" not in correo_existente.strip():
                st.error("Escribe un correo electrónico válido.")
            elif not _revalidar_administrador(cliente, empresa_id):
                st.error("Tu permiso de administrador ya no está vigente. Actualiza la sesión y vuelve a intentar.")
            else:
                try:
                    cliente.rpc("administrar_miembro_empresa", {
                        "p_empresa_id": empresa_id,
                        "p_email": correo_existente.strip().lower(),
                        "p_rol_codigo": rol_existente,
                        "p_activo": True,
                    }).execute()
                    st.success("El usuario fue asociado a esta empresa.")
                    st.rerun()
                except Exception:
                    st.error("No se pudo agregar. La cuenta debe existir, tener correo confirmado y no estar bloqueada por permisos.")

        opciones_miembros = {
            fila["usuario_id"]: (
                f'{perfiles.get(fila["usuario_id"], {}).get("email") or fila["usuario_id"]} · '
                f'{roles.get(fila["rol_id"], {}).get("nombre", "Sin rol")}'
            )
            for fila in miembros
        }
        if opciones_miembros:
            with st.form("editar_miembro_empresa"):
                usuario_id = st.selectbox(
                    "Usuario", list(opciones_miembros), format_func=opciones_miembros.get,
                )
                miembro_actual = next(fila for fila in miembros if fila["usuario_id"] == usuario_id)
                rol_actual = roles.get(miembro_actual["rol_id"], {}).get("codigo", "usuario_estandar")
                rol_actual = rol_actual if rol_actual in roles_empresa else "usuario_estandar"
                nuevo_rol = st.selectbox(
                    "Permiso", list(roles_empresa), index=list(roles_empresa).index(rol_actual),
                    format_func=roles_empresa.get,
                )
                activo = st.checkbox("Acceso habilitado", value=bool(miembro_actual["activo"]))
                guardar = st.form_submit_button("Guardar permisos")
            if guardar:
                perfil = perfiles.get(usuario_id, {})
                if not perfil.get("email"):
                    st.error("No se pudo resolver el correo del usuario seleccionado.")
                elif not _revalidar_administrador(cliente, empresa_id):
                    st.error("Tu permiso de administrador ya no está vigente. Actualiza la sesión y vuelve a intentar.")
                else:
                    try:
                        cliente.rpc("administrar_miembro_empresa", {
                            "p_empresa_id": empresa_id,
                            "p_email": perfil["email"],
                            "p_rol_codigo": nuevo_rol,
                            "p_activo": activo,
                        }).execute()
                        st.success("Permisos actualizados.")
                        st.rerun()
                    except Exception:
                        st.error("La operación fue rechazada por las políticas de permisos de Supabase.")