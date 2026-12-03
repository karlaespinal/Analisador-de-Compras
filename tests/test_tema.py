from __future__ import annotations

import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from textwrap import dedent
from unittest.mock import patch

from streamlit.testing.v1 import AppTest

from core import estado
from tests.test_supabase_auth import ClienteFalso
from ui import estilos


APP_TEMA = dedent("""
    import streamlit as st
    from core.estado import iniciar_estado
    from auth.session import limpiar_datos_aplicacion
    from ui.configuraciones import _generales
    from ui.estilos import pestañas_con_carga_diferida

    iniciar_estado()
    nombres = ["Dashboard", "Datos lineal", "Tablas relacionadas", "En vivo", "Proyectado", "Configuraciones"]
    tabs, diferido = pestañas_con_carga_diferida(nombres, "pestanas_principales")
    for nombre, tab in zip(nombres, tabs):
        if not diferido or tab.open:
            with tab:
                if nombre == "Configuraciones":
                    _generales()
                else:
                    st.write(nombre)
    if st.button("Simular cambio de empresa", key="simular_cambio_empresa"):
        limpiar_datos_aplicacion()
        iniciar_estado()
""")


class PruebasTema(unittest.TestCase):
    def test_pestanas_cambian_en_cliente_y_respetan_salto_programatico(self):
        etiquetas = ["Dashboard", "📈 Proyectado"]
        estado = {"pestanas_principales": "📈 Proyectado"}
        with (
            patch.object(estilos.st, "session_state", estado),
            patch.object(estilos.st, "tabs", autospec=True, return_value=("tab",)) as tabs,
        ):
            resultado, diferido = estilos.pestañas_con_carga_diferida(
                etiquetas, "pestanas_principales",
            )

        self.assertEqual(resultado, ("tab",))
        self.assertFalse(diferido)
        self.assertEqual(tabs.call_args.args[0], etiquetas)
        self.assertEqual(tabs.call_args.kwargs["key"], "pestanas_principales")
        self.assertEqual(tabs.call_args.kwargs.get("default"), "📈 Proyectado")
        self.assertNotIn("on_change", tabs.call_args.kwargs)

    def test_solo_se_ofrece_el_tema_claro(self):
        self.assertEqual(estilos.TEMAS, (estilos.TEMA_CLARO,))

    def test_preferencia_midnight_antigua_se_descarta_al_iniciar(self):
        sesion = {
            "_estado_inicializado": True,
            "ui_tema": "Midnight Pro",
            "ui_tema_widget": "Midnight Pro",
            "_ui_tema_guardado": "Midnight Pro",
        }
        with patch.object(estado.st, "session_state", sesion):
            estado.iniciar_estado()

        self.assertNotIn("ui_tema", sesion)
        self.assertNotIn("ui_tema_widget", sesion)
        self.assertNotIn("_ui_tema_guardado", sesion)

    def test_preferencia_midnight_antigua_no_se_guarda_de_nuevo(self):
        sesion = {"ui_tema": "Midnight Pro", "_ui_tema_guardado": "Midnight Pro"}
        with (
            patch.object(estado.st, "session_state", sesion),
            patch.object(estado, "_persistir_preferencias") as persistir,
            patch.object(estado.time, "monotonic", return_value=200.0),
        ):
            estado.guardar_estado_persistente(inmediato=True)

        preferencias = json.loads(persistir.call_args.args[0])
        self.assertNotIn("ui_tema", preferencias)

    def test_tema_claro_conserva_la_paleta_actual(self):
        tokens = estilos.obtener_tokens_tema(estilos.TEMA_CLARO)
        self.assertEqual(tokens["fondo"], "#FFFFFF")
        self.assertEqual(tokens["borde"], "#E8EAF0")
        self.assertEqual(tokens["acento"], "#4F46E5")
        self.assertEqual(tokens["hero_fin"], "#0EA5E9")

    def test_css_generado_siempre_usa_el_tema_claro(self):
        css = estilos.generar_css_tema("Midnight Pro")
        self.assertIn("ui-tema-claro", css)
        self.assertIn("color-scheme: light", css)
        self.assertNotIn("ui-tema-midnight", css)

    def test_fondos_disponibles_se_muestran_y_se_ajustan_a_pantalla(self):
        fondos = estilos.listar_fondos()
        self.assertIn("fondo1.jpg", fondos)

        css = estilos.generar_css_fondo("fondo1.jpg")
        self.assertIn("background-size: cover", css)
        self.assertIn("data:image/jpeg;base64,", css)
        self.assertEqual(estilos.generar_css_fondo("../login_hero.jpg"), "")

    def test_preferencias_generales_se_guardan_en_archivo_local(self):
        sesion = {"cfg_empresa": "Compras Norte", "cfg_fondo": "fondo1.jpg"}
        with TemporaryDirectory() as carpeta:
            archivo = Path(carpeta) / "preferencias.json"
            with (
                patch.object(estado, "ARCHIVO_PERSISTENCIA", archivo),
                patch.object(estado.st, "session_state", sesion),
                patch.object(estado.time, "monotonic", return_value=200.0),
            ):
                estado.guardar_estado_persistente(inmediato=True)
            guardado = json.loads(archivo.read_text(encoding="utf-8"))

        self.assertEqual(guardado["cfg_empresa"], "Compras Norte")
        self.assertEqual(guardado["cfg_fondo"], "fondo1.jpg")
        self.assertNotIn("ui_tema", guardado)

    def test_preferencias_generales_se_guardan_en_supabase(self):
        cliente = ClienteFalso()
        sesion = {
            "_supabase_cliente": cliente,
            "_auth_usuario_id": "usuario-prueba",
            "_auth_empresa_id": "empresa-prueba",
            "cfg_empresa": "Compras Norte",
        }
        with (
            patch.object(estado.st, "session_state", sesion),
            patch.object(estado.time, "monotonic", return_value=200.0),
        ):
            estado.guardar_estado_persistente(inmediato=True)

        guardado = cliente.consultas[0][3]["preferencias"]
        self.assertEqual(guardado["cfg_empresa"], "Compras Norte")
        self.assertNotIn("ui_tema", guardado)


if __name__ == "__main__":
    unittest.main()