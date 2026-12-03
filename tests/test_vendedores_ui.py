"""Prueba de humo del render de la configuración de Vendedores."""
from __future__ import annotations

import unittest

from streamlit.testing.v1 import AppTest


def _renderizar_configuracion_vendedores():
    from ui.vendedores import render_mapeo

    render_mapeo()


class PruebasInterfazVendedores(unittest.TestCase):
    def test_configuracion_se_renderiza_sin_fuentes_ni_autenticacion(self):
        app = AppTest.from_function(_renderizar_configuracion_vendedores).run()

        self.assertEqual(len(app.exception), 0)
        self.assertGreaterEqual(len(app.selectbox), 2)


if __name__ == "__main__":
    unittest.main()