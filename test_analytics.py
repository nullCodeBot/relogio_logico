import pandas as pd
from relogio_logico.analytics import build_leiturista_statistics


def test_leiturista_stats_counts_distinct_installations_and_zero_notes():
    df = pd.DataFrame({
        "Instalação": ["1", "1", "2", "3"],
        "Leiturista": ["IA0", "IA0", "IA0", "37C"],
        "NtLeit": ["P120", "G100", "P120", ""],
    })
    readers, codes = build_leiturista_statistics(df)
    ia0 = readers[readers["Leiturista"] == "IA0"].iloc[0]
    assert ia0["Instalações"] == 2
    assert ia0["Instalações com NtLeit final 0"] == 2
    assert ia0["Ocorrências NtLeit final 0"] == 3
    assert set(codes["NtLeit"]) == {"P120", "G100"}
