"""Estatísticas dos leituristas e dos códigos NtLeit terminados em zero."""
from __future__ import annotations

import pandas as pd


def build_leiturista_statistics(frame: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Retorna resumo por leiturista e distribuição de NtLeit terminada em 0.

    Apenas códigos de leiturista com exatamente três caracteres entram no resumo,
    conforme o requisito. A contagem de instalações é distinta, não de linhas.
    """
    source = frame.copy()
    source["Leiturista"] = source["Leiturista"].fillna("").astype(str).str.strip().str.upper()
    source["NtLeit"] = source["NtLeit"].fillna("").astype(str).str.strip().str.upper()
    source = source[source["Leiturista"].str.len() == 3]

    note_zero = source[source["NtLeit"].str.endswith("0", na=False) & (source["NtLeit"] != "")]
    total_by_reader = source.groupby("Leiturista")["Instalação"].nunique().rename("Instalações")
    zero_installations = note_zero.groupby("Leiturista")["Instalação"].nunique().rename("Instalações com NtLeit final 0")
    zero_occurrences = note_zero.groupby("Leiturista").size().rename("Ocorrências NtLeit final 0")

    readers = pd.concat([total_by_reader, zero_installations, zero_occurrences], axis=1).fillna(0).reset_index()
    for column in ["Instalações", "Instalações com NtLeit final 0", "Ocorrências NtLeit final 0"]:
        readers[column] = readers[column].astype(int)
    readers["Percentual instalações com nota final 0 (%)"] = readers.apply(
        lambda row: round(100 * row["Instalações com NtLeit final 0"] / row["Instalações"], 2)
        if row["Instalações"] else 0.0,
        axis=1,
    )
    readers = readers.sort_values(
        ["Instalações", "Ocorrências NtLeit final 0", "Leiturista"],
        ascending=[False, False, True],
    ).reset_index(drop=True)

    codes = (
        note_zero.groupby("NtLeit")
        .agg(Ocorrências=("NtLeit", "size"), Instalações=("Instalação", "nunique"))
        .reset_index()
        .sort_values(["Ocorrências", "NtLeit"], ascending=[False, True])
        .reset_index(drop=True)
    )
    return readers, codes
