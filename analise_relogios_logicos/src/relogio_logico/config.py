"""Configurações e constantes do motor de classificação."""
from __future__ import annotations

REQUIRED_COLUMNS = (
    "Instalação", "Fase", "Dig", "Mês", "ML", "NtLeit",
    "PosMedLd.", "Leiturista",
)

ALLOWED_ML = {"01", "03", "06", "10", "11", "21", "22"}
VALID_PHASES = {"MONOFASE", "BIFASE", "TRIFASE"}
PHASE_LIMITS = {
    "MONOFASE": 30.0,
    "BIFASE": 50.0,
    "TRIFASE": 100.0,
}
POSSIBLE_TL34_TOLERANCE = {
    "MONOFASE": 5.0,
    "BIFASE": 10.0,
    "TRIFASE": 15.0,
}
COUNTER_MODULUS = {4: 10_000, 5: 100_000, 6: 1_000_000}
PLAUSIBILITY_LOWER = 0.85  # média - 15%
PLAUSIBILITY_UPPER = 1.23  # média + 23%
MAX_LIBERAR_CONSUMPTION = 300.0

# Identificadores reconhecidos em NtLeit.
NOTE_C161 = "C161"
NOTE_C151 = "C151"
NOTE_P151 = "P151"
NOTE_M121 = "M121"
NOTE_M141 = "M141"
NOTE_P111 = "P111"
NOTE_V100 = "V100"
