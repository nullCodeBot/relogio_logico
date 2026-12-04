import pandas as pd
import pytest

from relogio_logico.normalization import prepare_dataframe


@pytest.fixture
def make_frame():
    def _make(rows):
        frame = pd.DataFrame(rows, columns=[
            "Instalação", "Fase", "Dig", "Mês", "ML", "NtLeit",
            "PosMedLd.", "Leiturista",
        ])
        return prepare_dataframe(frame)
    return _make
