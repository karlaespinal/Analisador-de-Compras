import unittest
from unittest.mock import patch

from sqlalchemy import create_engine, text

from ui.explorador_bd import _consultar_tabla_medida
from ui import lectura_cache


class PruebasCacheLectura(unittest.TestCase):
    def test_carga_manual_sql_devuelve_metricas_y_respeta_la_pagina(self):
        engine = create_engine("sqlite://")
        try:
            with engine.begin() as conn:
                conn.execute(text("CREATE TABLE articulos (sku TEXT, stock INTEGER)"))
                conn.execute(text("INSERT INTO articulos VALUES ('A', 1), ('B', 2)"))

            df, metricas = _consultar_tabla_medida(engine, "articulos", None, 1, 1)

            self.assertEqual(len(df), 1)
            self.assertEqual(metricas["filas"], 1)
            self.assertGreaterEqual(metricas["total_s"], 0)
        finally:
            engine.dispose()
    def test_pagina_se_reutiliza_y_la_invalidacion_consulta_de_nuevo(self):
        engine = create_engine("sqlite://")
        try:
            with engine.begin() as conn:
                conn.execute(text("CREATE TABLE articulos (sku TEXT, stock INTEGER)"))
                conn.execute(text("INSERT INTO articulos VALUES ('A', 1), ('B', 2)"))

            lectura_cache.invalidar_cache_lectura()
            with patch.object(lectura_cache, "consultar_pagina", wraps=lectura_cache.consultar_pagina) as consultar:
                primera, metrica_primera = lectura_cache.consultar_pagina_cacheada(
                    engine, "articulos", motor="sqlite"
                )
                segunda, metrica_segunda = lectura_cache.consultar_pagina_cacheada(
                    engine, "articulos", motor="sqlite"
                )
                self.assertEqual(consultar.call_count, 1)
                self.assertEqual(primera.to_dict("list"), segunda.to_dict("list"))
                self.assertIn("consulta_s", metrica_primera)
                self.assertIn("respuesta_s", metrica_segunda)

                lectura_cache.invalidar_cache_lectura()
                lectura_cache.consultar_pagina_cacheada(engine, "articulos", motor="sqlite")
                self.assertEqual(consultar.call_count, 2)
        finally:
            lectura_cache.invalidar_cache_lectura()
            engine.dispose()


if __name__ == "__main__":
    unittest.main()