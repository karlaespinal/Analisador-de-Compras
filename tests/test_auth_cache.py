"""Pruebas de caché temporal, renovación y autorización Supabase sin red."""
from __future__ import annotations

import base64
import json
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from auth import session as auth_session
from auth import logout as auth_logout
from auth.companies import obtener_membresias


def _token(expiracion: float) -> str:
    payload = base64.urlsafe_b64encode(
        json.dumps({"exp": expiracion}).encode("utf-8")
    ).decode("ascii").rstrip("=")
    return f"header.{payload}.signature"


def _contexto(rol: str = "admin_empresa", activo: bool = True) -> dict:
    empresa = {
        "id": "empresa-1", "nombre": "Empresa", "nombre_comercial": None, "pais": "ES",
    }
    rol_data = {"id": "rol-1", "codigo": rol, "nombre": rol}
    return {
        "membresias": [{
            "empresa_id": "empresa-1", "rol_id": "rol-1", "activo": activo,
            "empresa": empresa, "rol": rol_data,
        }],
        "rol_global": None,
        "empresas": [],
    }


class AuthFalsa:
    def __init__(self, usuario=None, expiracion=None):
        self.usuario = usuario or SimpleNamespace(
            id="usuario-1", email="usuario@example.com", email_confirmed_at="2026-01-01",
            confirmed_at=None, user_metadata={},
        )
        self.sesion = SimpleNamespace(access_token=_token(expiracion or time.time() + 3600))
        self.get_user_llamadas = 0
        self.refresh_llamadas = 0
        self.sign_out_llamadas = 0

    def get_session(self):
        return self.sesion

    def get_user(self):
        self.get_user_llamadas += 1
        return SimpleNamespace(user=self.usuario)

    def refresh_session(self):
        self.refresh_llamadas += 1
        self.sesion = SimpleNamespace(access_token=_token(time.time() + 3600))
        return SimpleNamespace(session=self.sesion)

    def sign_out(self):
        self.sign_out_llamadas += 1


class ClienteAuthFalso:
    def __init__(self, contexto=None, auth=None, bloqueado=False):
        self.auth = auth or AuthFalsa()
        self.contexto = contexto or _contexto()
        self.bloqueado = bloqueado
        self.rpc_llamadas = 0
        self.rpc_nombres = []

    def rpc(self, nombre):
        self.rpc_llamadas += 1
        self.rpc_nombres.append(nombre)
        datos = self.bloqueado if nombre == "arex_usuario_actual_bloqueado" else self.contexto
        return SimpleNamespace(
            execute=lambda: SimpleNamespace(data=datos),
        )


class ConsultaLegacyFalsa:
    def __init__(self, cliente, tabla):
        self.cliente = cliente
        self.tabla = tabla

    def select(self, *_args):
        return self

    def eq(self, *_args):
        return self

    def limit(self, *_args):
        return self

    def execute(self):
        return SimpleNamespace(data=self.cliente.filas.get(self.tabla, []))


class ClienteLegacyFalso:
    def __init__(self):
        self.filas = {
            "empresa_usuarios": [{
                "empresa_id": "empresa-1", "rol_id": "rol-1", "activo": True,
                "empresas": _contexto()["membresias"][0]["empresa"],
                "roles": _contexto()["membresias"][0]["rol"],
            }],
            "perfiles": [],
        }

    def rpc(self, _nombre):
        raise RuntimeError("La RPC todavía no está instalada.")

    def table(self, nombre):
        return ConsultaLegacyFalsa(self, nombre)


class PruebasCacheAutenticacion(unittest.TestCase):
    def _render_gate_con_cliente(self, cliente, estado, mostrar=True):
        with (
            patch.object(auth_session.st, "session_state", estado),
            patch.object(auth_session, "obtener_cliente_supabase", return_value=cliente),
            patch.object(auth_session.password_reset, "procesar_enlace_otp", return_value=False),
            patch.object(auth_session, "_mostrar_empresa_activa", return_value=mostrar),
        ):
            return auth_session.render_gate()

    def test_diez_reruns_no_consultan_red_y_expiracion_revalida_una_vez(self):
        cliente = ClienteAuthFalso()
        estado = {"_auth_usuario_id": "usuario-1"}

        self.assertTrue(self._render_gate_con_cliente(cliente, estado))
        for _ in range(10):
            self.assertTrue(self._render_gate_con_cliente(cliente, estado))
        self.assertEqual(cliente.auth.get_user_llamadas, 1)
        self.assertEqual(cliente.rpc_llamadas, 2)
        metricas_auth = estado["_auth_metricas"]
        self.assertEqual(metricas_auth["solicitudes_remotas"], 3)
        self.assertEqual(metricas_auth["llamadas_supabase"], 14)

        estado["_auth_validado_en"] = time.monotonic() - auth_session.TTL_VALIDACION_SEGUNDOS - 1
        self.assertTrue(self._render_gate_con_cliente(cliente, estado))
        self.assertEqual(cliente.auth.get_user_llamadas, 2)
        self.assertEqual(cliente.rpc_llamadas, 4)
        self.assertEqual(metricas_auth["solicitudes_remotas"], 6)
        self.assertEqual(metricas_auth["llamadas_supabase"], 18)

    def test_token_a_menos_de_sesenta_segundos_se_renueva_antes_de_usar_cache(self):
        cliente = ClienteAuthFalso(auth=AuthFalsa(expiracion=time.time() + 30))
        estado = {
            "_auth_usuario_id": "usuario-1",
            "_auth_usuario": {
                "id": "usuario-1", "email": "usuario@example.com", "email_confirmado": True,
            },
            "_auth_membresias": _contexto()["membresias"],
            "_auth_validado_en": time.monotonic(),
        }

        self.assertTrue(self._render_gate_con_cliente(cliente, estado))
        self.assertEqual(cliente.auth.refresh_llamadas, 1)
        self.assertEqual(cliente.auth.get_user_llamadas, 0)
        self.assertEqual(cliente.rpc_llamadas, 0)

    def test_sesion_expirada_se_renueva_antes_de_usar_contexto_cacheado(self):
        cliente = ClienteAuthFalso(auth=AuthFalsa(expiracion=time.time() - 30))
        estado = {
            "_auth_usuario_id": "usuario-1",
            "_auth_usuario": {
                "id": "usuario-1", "email": "usuario@example.com", "email_confirmado": True,
            },
            "_auth_membresias": _contexto()["membresias"],
            "_auth_validado_en": time.monotonic(),
        }

        self.assertTrue(self._render_gate_con_cliente(cliente, estado))

        self.assertEqual(cliente.auth.refresh_llamadas, 1)
        self.assertEqual(cliente.auth.get_user_llamadas, 0)
        self.assertEqual(cliente.rpc_llamadas, 0)

    def test_usuario_con_varias_empresas_puede_seleccionar_membresia_autorizada(self):
        primera = _contexto()["membresias"][0]
        segunda = {
            **primera,
            "empresa_id": "empresa-2",
            "rol_id": "rol-2",
            "empresa": {"id": "empresa-2", "nombre": "Empresa dos"},
            "rol": {"id": "rol-2", "codigo": "analista", "nombre": "Analista"},
        }
        estado = {
            "_auth_empresa_selector": "empresa-2",
            "_auth_usuario": {"email": "usuario@example.com"},
        }
        sidebar = Mock()
        sidebar.selectbox.return_value = "empresa-2"
        sidebar.button.return_value = False

        with (
            patch.object(auth_session.st, "session_state", estado),
            patch.object(auth_session.st, "sidebar", sidebar),
        ):
            acceso = auth_session._mostrar_empresa_activa(
                object(), "usuario-1", [primera, segunda],
            )

        self.assertTrue(acceso)
        self.assertEqual(estado["_auth_empresa_id"], "empresa-2")
        self.assertEqual(estado["_auth_rol_actual"], "analista")

    def test_fallo_de_refresh_cierra_sesion_y_descarta_cache(self):
        class AuthRefreshFalla(AuthFalsa):
            def refresh_session(self):
                self.refresh_llamadas += 1
                raise RuntimeError("refresh rechazado")

        cliente = ClienteAuthFalso(auth=AuthRefreshFalla(expiracion=time.time() + 30))
        estado = {
            "_auth_usuario_id": "usuario-1",
            "_auth_usuario": {
                "id": "usuario-1", "email": "usuario@example.com", "email_confirmado": True,
            },
            "_auth_membresias": _contexto()["membresias"],
            "_auth_validado_en": time.monotonic(),
            "df": object(),
        }
        with patch.object(auth_session.login, "render"):
            self.assertFalse(self._render_gate_con_cliente(cliente, estado))

        self.assertEqual(cliente.auth.refresh_llamadas, 1)
        self.assertEqual(cliente.auth.sign_out_llamadas, 1)
        self.assertNotIn("_auth_usuario_id", estado)
        self.assertNotIn("_auth_membresias", estado)
        self.assertNotIn("df", estado)

    def test_correo_sin_confirmar_y_membresia_inactiva_no_acceden(self):
        usuario_sin_confirmar = SimpleNamespace(
            id="usuario-1", email="usuario@example.com", email_confirmed_at=None,
            confirmed_at=None, user_metadata={},
        )
        cliente_sin_confirmar = ClienteAuthFalso(auth=AuthFalsa(usuario_sin_confirmar))
        estado_sin_confirmar = {"_auth_usuario_id": "usuario-1"}
        with patch.object(auth_session.login, "render"):
            self.assertFalse(self._render_gate_con_cliente(cliente_sin_confirmar, estado_sin_confirmar))
        self.assertEqual(cliente_sin_confirmar.auth.sign_out_llamadas, 1)

        cliente_inactivo = ClienteAuthFalso(contexto=_contexto(activo=False))
        estado_inactivo = {"_auth_usuario_id": "usuario-1"}
        with (
            patch.object(auth_session.st, "session_state", estado_inactivo),
            patch.object(auth_session, "obtener_cliente_supabase", return_value=cliente_inactivo),
            patch.object(auth_session.password_reset, "procesar_enlace_otp", return_value=False),
            patch.object(auth_session.st, "warning"),
            patch.object(auth_session.st, "button", return_value=False),
        ):
            self.assertFalse(auth_session.render_gate())
        self.assertEqual(estado_inactivo["_auth_membresias"], [])

    def test_accion_sensible_revalida_y_rechaza_rol_revocado(self):
        cliente = ClienteAuthFalso(contexto=_contexto(rol="analista"))
        estado = {
            "_auth_usuario_id": "usuario-1",
            "_auth_empresa_id": "empresa-1",
            "_auth_usuario": {
                "id": "usuario-1", "email": "usuario@example.com", "email_confirmado": True,
            },
            "_auth_rol_actual": "admin_empresa",
            "_auth_membresias": _contexto()["membresias"],
            "_auth_validado_en": time.monotonic(),
        }
        with patch.object(auth_session.st, "session_state", estado):
            permitido = auth_session.revalidar_contexto_actual(
                cliente, "empresa-1", {"admin_empresa", "superadmin_arex"},
            )

        self.assertFalse(permitido)
        self.assertEqual(estado["_auth_rol_actual"], "analista")
        self.assertEqual(cliente.auth.get_user_llamadas, 1)
        self.assertEqual(cliente.rpc_llamadas, 2)

    def test_usuario_bloqueado_se_expulsa_en_la_siguiente_revalidacion(self):
        cliente = ClienteAuthFalso(bloqueado=True)
        estado = {
            "_auth_usuario_id": "usuario-1",
            "_auth_empresa_id": "empresa-1",
            "_auth_rol_actual": "admin_empresa",
            "_auth_usuario": {
                "id": "usuario-1", "email": "usuario@example.com", "email_confirmado": True,
            },
            "_auth_membresias": _contexto()["membresias"],
            "_auth_validado_en": time.monotonic(),
        }
        with (
            patch.object(auth_session.st, "session_state", estado),
            patch.object(auth_session.login, "render"),
        ):
            permitido = auth_session.revalidar_contexto_actual(cliente, "empresa-1")

        self.assertFalse(permitido)
        self.assertEqual(cliente.auth.sign_out_llamadas, 1)
        self.assertEqual(cliente.rpc_nombres, ["arex_usuario_actual_bloqueado"])
        self.assertNotIn("_auth_usuario_id", estado)

    def test_rpc_ausente_usa_consultas_de_membresia_compatibles(self):
        membresias = obtener_membresias(ClienteLegacyFalso(), "usuario-1")

        self.assertEqual(len(membresias), 1)
        self.assertEqual(membresias[0]["empresa"]["id"], "empresa-1")

    def test_limpieza_y_logout_invalidan_cache_de_contexto(self):
        estado = {
            "_auth_usuario_id": "usuario-1",
            "_auth_validado_en": time.monotonic(),
            "_auth_membresias": _contexto()["membresias"],
            "df": object(),
        }
        with patch.object(auth_session.st, "session_state", estado):
            auth_session.limpiar_datos_aplicacion()

        self.assertNotIn("_auth_validado_en", estado)
        self.assertNotIn("_auth_membresias", estado)
        self.assertNotIn("df", estado)
        self.assertEqual(estado["_auth_usuario_id"], "usuario-1")

        cliente = ClienteAuthFalso()
        estado_logout = {
            "_auth_validado_en": time.monotonic(),
            "_auth_membresias": _contexto()["membresias"],
        }
        with (
            patch.object(auth_logout.st, "session_state", estado_logout),
            patch.object(auth_logout.st, "rerun"),
        ):
            auth_logout.cerrar_sesion(cliente)
        self.assertEqual(estado_logout, {})
        self.assertEqual(cliente.auth.sign_out_llamadas, 1)

    def test_cambiar_usuario_limpia_empresa_y_datos_del_usuario_anterior(self):
        estado = {
            "_auth_usuario_id": "usuario-anterior",
            "_auth_empresa_id": "empresa-anterior",
            "_auth_rol_actual": "admin_empresa",
            "_auth_empresa_selector": "empresa-anterior",
            "_auth_validado_en": time.monotonic(),
            "_auth_membresias": _contexto()["membresias"],
            "_auth_metricas": {"reruns": 1},
            "df": object(),
        }
        usuario_nuevo = SimpleNamespace(
            id="usuario-nuevo", email="nuevo@example.com", email_confirmed_at="2026-01-01",
            confirmed_at=None, user_metadata={},
        )
        with patch.object(auth_session.st, "session_state", estado):
            auth_session.guardar_usuario_autenticado(usuario_nuevo)

        self.assertEqual(estado["_auth_usuario_id"], "usuario-nuevo")
        self.assertNotIn("_auth_empresa_id", estado)
        self.assertNotIn("_auth_rol_actual", estado)
        self.assertNotIn("_auth_empresa_selector", estado)
        self.assertNotIn("_auth_membresias", estado)
        self.assertNotIn("df", estado)
        self.assertEqual(estado["_auth_metricas"], {"reruns": 1})

    def test_dos_sesiones_usan_usuario_y_cliente_independientes(self):
        cliente_a = ClienteAuthFalso()
        cliente_b = ClienteAuthFalso(contexto={
            "membresias": [{
                **_contexto()["membresias"][0],
                "empresa_id": "empresa-b",
                "empresa": {"id": "empresa-b", "nombre": "Empresa B"},
            }],
            "rol_global": None,
            "empresas": [],
        }, auth=AuthFalsa(SimpleNamespace(
            id="usuario-b", email="b@example.com", email_confirmed_at="2026-01-01",
            confirmed_at=None, user_metadata={},
        )))
        estado_a = {"_auth_usuario_id": "usuario-1"}
        estado_b = {"_auth_usuario_id": "usuario-b"}

        self.assertTrue(self._render_gate_con_cliente(cliente_a, estado_a))
        self.assertTrue(self._render_gate_con_cliente(cliente_b, estado_b))

        self.assertEqual(estado_a["_auth_usuario"]["id"], "usuario-1")
        self.assertEqual(estado_b["_auth_usuario"]["id"], "usuario-b")
        self.assertEqual(cliente_a.auth.get_user_llamadas, 1)
        self.assertEqual(cliente_b.auth.get_user_llamadas, 1)
        self.assertEqual(cliente_a.rpc_llamadas, 2)
        self.assertEqual(cliente_b.rpc_llamadas, 2)

    def test_migracion_rpc_es_invoker_y_respeta_rls(self):
        ruta = Path(__file__).resolve().parents[1] / "supabase" / "migrations" / "20261126000200_contexto_usuario.sql"
        sql = ruta.read_text(encoding="utf-8").lower()

        self.assertIn("security invoker", sql)
        self.assertIn("set search_path = ''", sql)
        self.assertIn("(select auth.uid())", sql)
        self.assertIn("and eu.activo", sql)
        self.assertIn("to authenticated", sql)


if __name__ == "__main__":
    unittest.main()