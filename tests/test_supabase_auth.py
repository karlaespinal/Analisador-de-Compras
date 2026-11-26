from __future__ import annotations

import json
import os
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

import pandas as pd

from auth.session import _usuario_dict
from auth import session as auth_session
from config.settings import obtener_configuracion_supabase
from core import estado
from streamlit.testing.v1 import AppTest


class ConsultaFalsa:
    def __init__(self, cliente, tabla):
        self.cliente = cliente
        self.tabla = tabla
        self.filtros = {}
        self.operacion = "select"
        self.carga = None

    def select(self, *_args):
        return self

    def eq(self, clave, valor):
        self.filtros[clave] = valor
        return self

    def limit(self, _limite):
        return self

    def upsert(self, carga, **_kwargs):
        self.operacion = "upsert"
        self.carga = carga
        return self

    def execute(self):
        self.cliente.consultas.append((self.tabla, self.operacion, dict(self.filtros), self.carga))
        if self.operacion == "select":
            return SimpleNamespace(data=[{"preferencias": self.cliente.preferencias}])
        return SimpleNamespace(data=[self.carga])


class ClienteFalso:
    def __init__(self, preferencias=None):
        self.preferencias = preferencias or {}
        self.consultas = []

    def table(self, nombre):
        return ConsultaFalsa(self, nombre)


class PruebasSupabaseAuth(unittest.TestCase):
    def test_configuracion_lee_variables_publicas_del_entorno(self):
        variables = {
            "SUPABASE_URL": "https://proyecto.example.supabase.co/",
            "SUPABASE_ANON_KEY": "clave-publica-prueba",
            "SUPABASE_REDIRECT_URL": "https://arex.example.app",
        }
        with patch.dict(os.environ, variables, clear=False):
            configuracion = obtener_configuracion_supabase()

        self.assertEqual(configuracion.url, "https://proyecto.example.supabase.co")
        self.assertEqual(configuracion.anon_key, "clave-publica-prueba")
        self.assertEqual(configuracion.redirect_url, "https://arex.example.app")

    def test_estado_restaurado_se_filtra_por_usuario_y_empresa(self):
        cliente = ClienteFalso({"cfg_hist": 6, "ui_tema": "Midnight Pro"})
        sesion = {
            "_supabase_cliente": cliente,
            "_auth_usuario_id": "usuario-a",
            "_auth_empresa_id": "empresa-a",
        }
        with patch.object(estado.st, "session_state", sesion):
            preferencias = estado._restaurar_estado()

        self.assertEqual(preferencias, {"cfg_hist": 6, "ui_tema": "Midnight Pro"})
        self.assertEqual(cliente.consultas[0][0:3], (
            "preferencias_usuario", "select", {"usuario_id": "usuario-a", "empresa_id": "empresa-a"},
        ))

    def test_guardado_remoto_no_escribe_json_compartido_ni_dataframes(self):
        cliente = ClienteFalso()
        sesion = {
            "_supabase_cliente": cliente,
            "_auth_usuario_id": "usuario-a",
            "_auth_empresa_id": "empresa-a",
            "cfg_hist": 12,
            "dash_fuente_ventas": "Automática",
            "df": pd.DataFrame({"SKU": ["secreto"]}),
        }
        with TemporaryDirectory() as carpeta:
            archivo_local = Path(carpeta) / "estado.json"
            with patch.object(estado, "ARCHIVO_PERSISTENCIA", archivo_local):
                with patch.object(estado.st, "session_state", sesion):
                    estado.guardar_estado_persistente()

            self.assertFalse(archivo_local.exists())
        guardado = cliente.consultas[0][3]
        self.assertEqual(guardado["usuario_id"], "usuario-a")
        self.assertEqual(guardado["empresa_id"], "empresa-a")
        self.assertEqual(guardado["preferencias"]["cfg_hist"], 12)
        self.assertEqual(guardado["preferencias"]["dash_fuente_ventas"], "Automática")
        self.assertNotIn("df", json.dumps(guardado))

    def test_usuario_auth_se_normaliza_sin_guardar_contrasena(self):
        usuario = SimpleNamespace(
            id="usuario-a", email="a@example.com", email_confirmed_at="2026-01-01",
            user_metadata={"full_name": "Analista"},
        )

        datos = _usuario_dict(usuario)

        self.assertEqual(datos["id"], "usuario-a")
        self.assertEqual(datos["nombre"], "Analista")
        self.assertTrue(datos["email_confirmado"])
        self.assertNotIn("password", datos)

    def test_sesion_expirada_limpia_datos_y_conserva_cliente_para_reingreso(self):
        class AuthFalsa:
            def get_user(self):
                raise RuntimeError("token vencido")

            def sign_out(self):
                return None

        cliente = SimpleNamespace(auth=AuthFalsa())
        sesion = {
            "_supabase_cliente": cliente,
            "_supabase_firma": ("url", "anon"),
            "_auth_usuario_id": "usuario-a",
            "_auth_usuario": {"id": "usuario-a"},
            "df": pd.DataFrame({"dato": ["privado"]}),
        }
        with patch.object(auth_session.st, "session_state", sesion):
            with patch.object(auth_session, "obtener_cliente_supabase", return_value=cliente):
                with patch.object(auth_session.password_reset, "procesar_enlace_otp", return_value=False):
                    with patch.object(auth_session.login, "render"):
                        acceso = auth_session.render_gate()

        self.assertFalse(acceso)
        self.assertIs(sesion["_supabase_cliente"], cliente)
        self.assertNotIn("df", sesion)
        self.assertNotIn("_auth_usuario_id", sesion)

    def test_aplicacion_no_muestra_dashboard_sin_cliente_configurado(self):
        app_path = Path(__file__).resolve().parents[1] / "app.py"
        app = AppTest.from_file(str(app_path))
        with patch.object(auth_session, "obtener_cliente_supabase", return_value=None):
            app.run(timeout=20)

        self.assertFalse(app.exception)
        self.assertEqual(len(app.tabs), 0)
        self.assertTrue(any("Autenticación no configurada" in str(element.value) for element in app.error))

    def test_migracion_declara_rls_y_limita_roles_privilegiados(self):
        ruta = Path(__file__).resolve().parents[1] / "supabase" / "migrations" / "20261126000100_auth_multiempresa.sql"
        sql = ruta.read_text(encoding="utf-8").lower()

        for tabla in ("roles", "empresas", "perfiles", "empresa_usuarios", "suscripciones", "preferencias_usuario"):
            self.assertIn(f"alter table public.{tabla} enable row level security", sql)
        self.assertIn("p_rol_codigo not in ('admin_empresa', 'analista', 'usuario_estandar')", sql)
        self.assertIn("usuario_id = (select auth.uid())", sql)
        self.assertIn("grant execute on function public.provisionar_usuario_arex() to supabase_auth_admin", sql)


if __name__ == "__main__":
    unittest.main()