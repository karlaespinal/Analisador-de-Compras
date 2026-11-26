import unittest
from unittest.mock import patch

import pandas as pd

from ui import estilos


class PruebasEstilos(unittest.TestCase):
    def test_mostrar_df_ignora_theme_no_compatible_con_streamlit(self):
        df = pd.DataFrame({"Artículo": ["A"]})

        with patch.object(estilos.st, "dataframe") as mostrar_dataframe:
            estilos.mostrar_df(df, hide_index=True, theme="dark")

        mostrar_dataframe.assert_called_once_with(df, width="stretch", hide_index=True)


if __name__ == "__main__":
    unittest.main()