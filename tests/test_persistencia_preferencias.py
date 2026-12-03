"""Pruebas de hash, frecuencia y tolerancia a fallos en preferencias."""
from __future__ import annotations

import unittest
from unittest.mock import patch

from core import estado


class ConsultaPreferenciasFalsa:
    def __init__(self, cliente):
        self.cliente = cliente
        self.carga = None

    def upsert(self, carga, **_kwargs):
        self.carga = carga
        return self

    def execute(self):
        if self.cliente.fallar:
            raise RuntimeError("Supabase no disponible")
        self.cliente.escrituras.append(self.carga)
        return self


class ClientePreferenciasFalso:
    def __init__(self, fallar=False):
        self.fallar = fallar
        self.escrituras = []

    def table(self, _nombre):
        return ConsultaPreferenciasFalsa(self)


class PruebasPersistenciaPreferencias(unittest.TestCase):
    def _estado(self, cliente, **valores):
        return {
            "_supabase_cliente": cliente,
            "_auth_usuario_id": "usuario-1",
            "_auth_empresa_id": "empresa-1",
            **valores,
        }

    def test_hash_igual_y_orden_de_dict_no_generan_escrituras_repetidas(self):
        cliente = ClientePreferenciasFalso()
        estado_sesion = self._estado(
            cliente, cfg_hist=12, proy_mapeo={"z": "Z", "a": "A"},
        )
        with (
            patch.object(estado.st, "session_state", estado_sesion),
            patch.object(estado.time, "monotonic", return_value=100.0),
        ):
            estado.guardar_estado_persistente()
            estado.guardar_estado_persistente()
            estado_sesion["proy_mapeo"] = {"a": "A", "z": "Z"}
            estado.guardar_estado_persistente()

        self.assertEqual(len(cliente.escrituras), 1)

    def test_preferencias_persisten_la_opcion_de_consolidar_equivalencias(self):
        estado_sesion = {"cfg_consolidar_equivalentes": True}
        with patch.object(estado.st, "session_state", estado_sesion):
            preferencias = estado._construir_preferencias()

        self.assertIs(preferencias["cfg_consolidar_equivalentes"], True)

    def test_mapeo_vendedores_persiste_solo_configuracion_no_estado_temporal(self):
        estado_sesion = {
            "vend_fuente_comercial": {
                "tipo": "CSV",
                "archivo": "ventas.csv",
                "fila_encabezado": 2,
                "firma_estructura": [{"columna": "asesor", "tipo": "object"}],
            },
            "vend_map_comercial": {"vendedor": "asesor"},
            "_vend_upload_comercial": b"contenido temporal",
            "_vend_cache_sesion": "sesion-temporal",
        }
        with patch.object(estado.st, "session_state", estado_sesion):
            preferencias = estado._construir_preferencias()

        self.assertEqual(preferencias["vend_map_comercial"], {"vendedor": "asesor"})
        self.assertEqual(preferencias["vend_fuente_comercial"]["tipo"], "CSV")
        self.assertNotIn("_vend_upload_comercial", preferencias)
        self.assertNotIn("_vend_cache_sesion", preferencias)

    def test_cinco_cambios_rapidos_se_guarda_el_valor_final_en_el_siguiente_rerun(self):
        cliente = ClientePreferenciasFalso()
        estado_sesion = self._estado(cliente, _estado_inicializado=True, cfg_hist=12)
        with (
            patch.object(estado.st, "session_state", estado_sesion),
            patch.object(estado.time, "monotonic", return_value=100.0),
        ):
            estado.guardar_estado_persistente()
            for valor in (3, 6, 12, 18, 24):
                estado_sesion["cfg_hist"] = valor
                estado.guardar_estado_persistente()

        self.assertEqual(len(cliente.escrituras), 1)
        self.assertTrue(estado_sesion["_prefs_pendientes"])

        with (
            patch.object(estado.st, "session_state", estado_sesion),
            patch.object(estado.time, "monotonic", return_value=102.1),
        ):
            estado.iniciar_estado()

        self.assertEqual(len(cliente.escrituras), 2)
        self.assertEqual(cliente.escrituras[-1]["preferencias"]["cfg_hist"], 24)
        self.assertFalse(estado_sesion["_prefs_pendientes"])

    def test_fallo_remoto_se_guarda_como_error_y_no_rompe_inicio(self):
        cliente = ClientePreferenciasFalso(fallar=True)
        estado_sesion = self._estado(cliente, _estado_inicializado=True, cfg_hist=6)
        with (
            patch.object(estado.st, "session_state", estado_sesion),
            patch.object(estado.time, "monotonic", return_value=100.0),
        ):
            estado.guardar_estado_persistente()

        self.assertTrue(estado_sesion["_prefs_pendientes"])
        self.assertIn("Supabase no disponible", estado_sesion["error_persistencia"])

        with (
            patch.object(estado.st, "session_state", estado_sesion),
            patch.object(estado.time, "monotonic", return_value=103.0),
        ):
            estado.iniciar_estado()

        self.assertTrue(estado_sesion["_prefs_pendientes"])
        self.assertIn("Supabase no disponible", estado_sesion["error_persistencia"])


if __name__ == "__main__":
    unittest.main()