"""Normalização e validação de dados de entrada."""
from __future__ import annotations

import re
from typing import Any

import pandas as pd

from .config import ALLOWED_ML, REQUIRED_COLUMNS


def clean_text(value: Any) -> str:
    if value is None or pd.isna(value):
        return ""
    return str(value).strip()


def normalize_installation(value: Any) -> str:
    """Preserva identificadores numéricos sem converter para float/científico."""
    text = clean_text(value)
    if not text:
        return ""
    # Excel pode entregar um inteiro numérico como "12345.0".
    if re.fullmatch(r"\d+\.0+", text):
        text = text.split(".", 1)[0]
    if not re.fullmatch(r"\d+", text):
        raise ValueError(f"Instalação deve conter somente números: {text!r}")
    return text


def normalize_ml(value: Any) -> str:
    text = clean_text(value)
    if not text:
        return ""
    if re.fullmatch(r"\d+\.0+", text):
        text = text.split(".", 1)[0]
    return text.zfill(2) if text.isdigit() else text.upper()


def normalize_dig(value: Any) -> int | None:
    text = clean_text(value)
    if not text:
        return None
    if re.fullmatch(r"\d+\.0+", text):
        text = text.split(".", 1)[0]
    if not text.isdigit():
        return None
    number = int(text)
    return number if number in {4, 5, 6} else None


def normalize_reading(value: Any) -> int | None:
    text = clean_text(value).replace(" ", "")
    if not text:
        return None
    # Aceita valores do Excel como 1234.0 e decimal com vírgula apenas se inteiro.
    text = text.replace(",", ".")
    try:
        number = float(text)
    except ValueError:
        return None
    if not number.is_integer() or number < 0:
        return None
    return int(number)


def normalize_month(value: Any) -> tuple[int | None, int | None, str]:
    """Retorna (ano, mês, rótulo). Aceita datas, YYYY-MM, YYYYMM ou mês 1..12."""
    if value is None or pd.isna(value):
        return None, None, ""

    if isinstance(value, (pd.Timestamp,)):
        return int(value.year), int(value.month), value.strftime("%Y-%m")

    if isinstance(value, (int, float)) and not pd.isna(value) and float(value).is_integer():
        value = str(int(value))
    text = clean_text(value)
    if not text:
        return None, None, ""
    if re.fullmatch(r"\d+\.0+", text):
        text = text.split(".", 1)[0]

    # Data em formato reconhecível (inclui datas que vieram como texto).
    parsed = pd.to_datetime(text, errors="coerce", dayfirst=True)
    if not pd.isna(parsed) and ("-" in text or "/" in text or len(text) >= 7):
        return int(parsed.year), int(parsed.month), parsed.strftime("%Y-%m")

    digits = re.sub(r"\D", "", text)
    if len(digits) == 6:
        year, month = int(digits[:4]), int(digits[4:])
        if 1 <= month <= 12:
            return year, month, f"{year:04d}-{month:02d}"
    if len(digits) == 4 and digits.isdigit():
        year, month = int(digits[:2]) + 2000, int(digits[2:])
        if 1 <= month <= 12:
            return year, month, f"{year:04d}-{month:02d}"
    if digits and len(digits) <= 2:
        month = int(digits)
        if 1 <= month <= 12:
            return None, month, f"{month:02d}"
    return None, None, text


def prepare_dataframe(df: pd.DataFrame) -> pd.DataFrame:
    """Valida cabeçalhos, normaliza campos e mantém apenas ML autorizadas."""
    df = df.copy()
    df.columns = [str(column).strip() for column in df.columns]
    missing = [column for column in REQUIRED_COLUMNS if column not in df.columns]
    if missing:
        raise ValueError("Colunas obrigatórias ausentes: " + ", ".join(missing))

    df["_linha_origem"] = range(2, len(df) + 2)
    df["Instalação"] = df["Instalação"].map(normalize_installation)
    if (df["Instalação"] == "").any():
        lines = df.loc[df["Instalação"] == "", "_linha_origem"].tolist()
        raise ValueError(f"Instalação vazia nas linhas: {lines[:10]}")

    df["Fase"] = df["Fase"].map(clean_text).str.upper()
    df["Dig"] = df["Dig"].map(normalize_dig)
    df["ML"] = df["ML"].map(normalize_ml)
    df["NtLeit"] = df["NtLeit"].map(clean_text).str.upper()
    df["Leiturista"] = df["Leiturista"].map(clean_text).str.upper()
    df["_leitura"] = df["PosMedLd."].map(normalize_reading)

    month_values = df["Mês"].map(normalize_month)
    df["_ano"] = month_values.map(lambda item: item[0])
    df["_mes_num"] = month_values.map(lambda item: item[1])
    df["_mes_rotulo"] = month_values.map(lambda item: item[2])

    # Mantém as ML solicitadas; a coluna original continua disponível para auditoria.
    return df[df["ML"].isin(ALLOWED_ML)].copy()


def load_excel(path: Path) -> pd.DataFrame:
    if not path.exists():
        raise FileNotFoundError(f"Arquivo não encontrado: {path}")
    if path.suffix.lower() != ".xlsx":
        raise ValueError("O arquivo de entrada deve possuir extensão .xlsx")
    frame = pd.read_excel(path, dtype=object, engine="openpyxl")
    return prepare_dataframe(frame)
