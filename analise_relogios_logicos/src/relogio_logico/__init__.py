"""Analisador de relógios lógicos de medidores."""
from .engine import RuleEngine
from .normalization import load_excel, prepare_dataframe

__all__ = ["RuleEngine", "load_excel", "prepare_dataframe"]
__version__ = "1.0.0"
