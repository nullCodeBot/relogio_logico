"""Motor de regras de classificação, sempre com fallback TRATAMENTO MANUAL."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import numpy as np
import pandas as pd

from .config import (
    COUNTER_MODULUS, MAX_LIBERAR_CONSUMPTION, NOTE_C151, NOTE_C161,
    NOTE_M121, NOTE_M141, NOTE_P111, NOTE_P151, NOTE_V100,
    PHASE_LIMITS, PLAUSIBILITY_LOWER, PLAUSIBILITY_UPPER,
    POSSIBLE_TL34_TOLERANCE, VALID_PHASES,
)


@dataclass
class ReadingPoint:
    order: int
    month_label: str
    raw: int
    extended: int
    source: str
    row: pd.Series


class RuleEngine:
    """Classifica uma instalação por vez usando regras em ordem de prioridade.

    A saída é uma única classificação por instalação. O detalhe da decisão é
    preservado para compor a aba de auditoria.
    """

    def __init__(self, start_month: int | None = None) -> None:
        if start_month is not None and start_month not in range(1, 13):
            raise ValueError("start_month deve ser um número de 1 a 12")
        self.start_month = start_month

    def classify_all(self, frame: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
        results: list[dict[str, Any]] = []
        for installation, group in frame.groupby("Instalação", sort=False):
            result = self.classify_installation(str(installation), group)
            result["Meses no Histórico"] = int(group["_mes_rotulo"].nunique())
            results.append(result)
        audit = pd.DataFrame(results)
        if audit.empty:
            audit = pd.DataFrame(columns=self._audit_columns())
        actionables = audit[audit["Caso"] != "LIBERAR"].copy()
        return actionables, audit

    @staticmethod
    def _audit_columns() -> list[str]:
        return [
            "Instalação", "Caso", "Leitura Estimada", "Regra Aplicada",
            "Justificativa", "Fase", "Dig", "Consumo Último",
            "Média Mensal", "Leituras Reais", "Meses no Histórico",
        ]

    def classify_installation(self, installation: str, original: pd.DataFrame) -> dict[str, Any]:
        group = original.copy()
        phase_values = sorted({v for v in group["Fase"].tolist() if v})
        dig_values = sorted({v for v in group["Dig"].tolist() if v is not None and not pd.isna(v)})
        phase = phase_values[0] if len(phase_values) == 1 else None
        dig = int(dig_values[0]) if len(dig_values) == 1 else None

        # A ordenação por mês é preparada por instalação para aceitar mês sem ano.
        group, month_problem = self._add_month_order(group, self.start_month)
        problems: list[str] = []
        if month_problem:
            problems.append(month_problem)
        if len(phase_values) != 1 or phase not in VALID_PHASES:
            problems.append("Fase ausente, inválida ou divergente dentro da instalação.")
        if len(dig_values) != 1 or dig not in COUNTER_MODULUS:
            problems.append("Dig ausente, inválido ou divergente dentro da instalação.")

        duplicate_rows = group.duplicated(subset=["_month_order", "ML"], keep=False)
        if duplicate_rows.any():
            problems.append("Há mais de uma linha para a mesma ML no mesmo mês.")

        # Regra de fallback para problemas estruturais: não tentar inferir consumo.
        if problems:
            return self._result(
                installation, "TRATAMENTO MANUAL", "VALIDAÇÃO DOS DADOS",
                " ".join(problems), phase, dig,
            )

        group = group.sort_values(["_month_order", "_linha_origem"], kind="stable")
        note_rows = group[group["ML"].isin(["01", "10"])].copy()
        ml01 = group[group["ML"] == "01"].copy()
        ml03 = group[group["ML"] == "03"].copy()
        ml06 = group[group["ML"] == "06"].copy()
        ml11 = group[group["ML"] == "11"].copy()
        ml21 = group[group["ML"] == "21"].copy()
        ml22 = group[group["ML"] == "22"].copy()

        # Preparar a série confiável (ML01 sem nota; V100 usa ML10 do mesmo mês).
        true_points, true_error = self._trusted_points(group, dig)
        consumptions = self._consumption_rates(true_points)
        mean_monthly = float(np.mean(consumptions)) if consumptions else None
        last_consumption = float(consumptions[-1]) if consumptions else None

        # ML22 é uma determinação absoluta: sempre classificar como IGUALAR ML22.
        if not ml22.empty:
            return self._result(installation, "IGUALAR ML22", "ML22", "A instalação possui ML22; a regra determina igualar ML22.", phase, dig, last_consumption, mean_monthly, len(true_points))

        # 1) C161: exceção explícita para correção de leitura subsequente.
        c161 = note_rows[note_rows["NtLeit"] == NOTE_C161]
        if not c161.empty:
            if dig == 4:
                return self._result(
                    installation, "TRATAMENTO MANUAL", "C161_DIG4",
                    "Foi encontrada NtLeit C161 em ML 01/10 e Dig é 4; a regra determina tratamento manual.",
                    phase, dig, last_consumption, mean_monthly, len(true_points),
                )
            c161_month = int(c161.iloc[0]["_month_order"])
            prior_points = [point for point in true_points if point.order < c161_month]
            prior_consumptions = self._consumption_rates(prior_points)
            c161_mean = float(np.mean(prior_consumptions)) if prior_consumptions else None
            estimate, reason = self._estimate_c161(group, c161.iloc[0], dig, c161_mean)
            if estimate is None:
                return self._result(
                    installation, "TRATAMENTO MANUAL", "C161_SEM_CORREÇÃO_PLAUSÍVEL",
                    reason, phase, dig, last_consumption, mean_monthly, len(true_points),
                )
            return self._result(
                installation, "C161", "C161_DIG5_6",
                reason, phase, dig, last_consumption, mean_monthly,
                len(true_points), leitura_estimada=estimate,
            )

        # 2-5) Notas de ML01/ML10.
        if (note_rows["NtLeit"] == NOTE_C151).any():
            return self._result(installation, "IGUALAR C151", "NOTA_C151", "NtLeit C151 encontrada em ML 01/10.", phase, dig, last_consumption, mean_monthly, len(true_points))
        if (note_rows["NtLeit"] == NOTE_P151).any():
            return self._result(installation, "IGUALAR P151", "NOTA_P151", "NtLeit P151 encontrada em ML 01/10.", phase, dig, last_consumption, mean_monthly, len(true_points))
        if note_rows["NtLeit"].isin([NOTE_M121, NOTE_M141]).any():
            codes = sorted(set(note_rows.loc[note_rows["NtLeit"].isin([NOTE_M121, NOTE_M141]), "NtLeit"]))
            return self._result(installation, "IGUALAR/REFAT - PARADO", "NOTA_M121_M141", f"NtLeit {', '.join(codes)} encontrada em ML 01/10.", phase, dig, last_consumption, mean_monthly, len(true_points))
        p111_count = note_rows.loc[note_rows["NtLeit"] == NOTE_P111, "_month_order"].nunique()
        if p111_count > 1:
            return self._result(installation, "TRATAMENTO MANUAL", "P111_REPETIDO", f"P111 ocorreu em {p111_count} meses diferentes.", phase, dig, last_consumption, mean_monthly, len(true_points))
        if p111_count == 1:
            return self._result(installation, "ESTIMAR P111", "P111_ÚNICO", "P111 ocorreu em apenas um mês.", phase, dig, last_consumption, mean_monthly, len(true_points))

        # V100 exige ML10 no mesmo mês para compor a série média.
        if true_error:
            return self._result(installation, "TRATAMENTO MANUAL", "V100_SEM_ML10", true_error, phase, dig, last_consumption, mean_monthly, len(true_points))

        # 6-7) Regras da sequência de leituras verdadeiras / estimadas.
        refat_case, refat_reason = self._check_refat_true_readings(group, true_points, dig)
        if refat_case:
            return self._result(installation, refat_case, refat_case, refat_reason, phase, dig, last_consumption, mean_monthly, len(true_points))

        # 8) Toda ML03 precisa possuir ML06 posterior.
        missing_followup = self._ml03_without_later_ml06(ml03, ml06)
        if missing_followup:
            months = ", ".join(missing_followup)
            return self._result(installation, "TRATAMENTO MANUAL", "ML03_SEM_ML06", f"ML03 sem ML06 em mês posterior: {months}.", phase, dig, last_consumption, mean_monthly, len(true_points))

        # 9) B6: ML06 >= ML03 anterior e ML06 > ML01 posterior.
        b6_reason = self._check_b6(ml03, ml06, ml01, dig)
        if b6_reason:
            return self._result(installation, "B6", "B6", b6_reason, phase, dig, last_consumption, mean_monthly, len(true_points))

        # 10-12) ML22, ML21 e ML11 (prioridade explícita entre coexistências).
        if self._ml01_after_control_ml(ml01, ml21):
            return self._result(installation, "TRATAMENTO MANUAL", "ML01_APÓS_ML21", "Existe ML01 em mês posterior a uma ML21.", phase, dig, last_consumption, mean_monthly, len(true_points))
        if self._ml01_after_control_ml(ml01, ml11):
            return self._result(installation, "PÓS ML11", "ML01_APÓS_ML11", "Existe ML01 em mês posterior a uma ML11.", phase, dig, last_consumption, mean_monthly, len(true_points))

        # 13-14) TL34/POSSIVEL TL34 usam apenas intervalos entre leituras confiáveis.
        tl_case, tl_reason = self._check_tl34(phase, consumptions)
        if tl_case:
            return self._result(installation, tl_case, tl_case, tl_reason, phase, dig, last_consumption, mean_monthly, len(true_points))

        # 15) LIBERAR quando último consumo <= 300 ou quando está na faixa de média.
        if last_consumption is not None and 0 <= last_consumption <= MAX_LIBERAR_CONSUMPTION:
            return self._result(
                installation, "LIBERAR", "CONSUMO_ÚLTIMO_ATÉ_300",
                f"Consumo mensal médio do último intervalo ({last_consumption:.2f}) está entre 0 e 300.",
                phase, dig, last_consumption, mean_monthly, len(true_points),
            )
        if last_consumption is not None and mean_monthly is not None:
            lower = mean_monthly * PLAUSIBILITY_LOWER
            upper = mean_monthly * PLAUSIBILITY_UPPER
            if lower <= last_consumption <= upper:
                return self._result(
                    installation, "LIBERAR", "CONSUMO_PLAUSÍVEL",
                    f"Último consumo ({last_consumption:.2f}) está na faixa de 85% a 123% da média ({mean_monthly:.2f}).",
                    phase, dig, last_consumption, mean_monthly, len(true_points),
                )
            return self._result(
                installation, "TRATAMENTO MANUAL", "CONSUMO_IMPLAUSÍVEL",
                f"Último consumo ({last_consumption:.2f}) fora da faixa plausível de 85% a 123% da média ({mean_monthly:.2f}); faixa calculada: {lower:.2f} a {upper:.2f}.",
                phase, dig, last_consumption, mean_monthly, len(true_points),
            )

        # Fallback obrigatório: nada sem classificação.
        reason = true_error or "Histórico insuficiente para comprovar uma regra específica ou plausibilidade do consumo."
        return self._result(installation, "TRATAMENTO MANUAL", "FALLBACK", reason, phase, dig, last_consumption, mean_monthly, len(true_points))

    def _result(
        self, installation: str, case: str, rule: str, reason: str,
        phase: str | None, dig: int | None,
        last_consumption: float | None = None,
        mean_monthly: float | None = None,
        true_count: int = 0,
        leitura_estimada: int | None = None,
    ) -> dict[str, Any]:
        return {
            "Instalação": installation,
            "Caso": case,
            "Leitura Estimada": leitura_estimada,
            "Regra Aplicada": rule,
            "Justificativa": reason,
            "Fase": phase,
            "Dig": dig,
            "Consumo Último": round(last_consumption, 3) if last_consumption is not None else None,
            "Média Mensal": round(mean_monthly, 3) if mean_monthly is not None else None,
            "Leituras Reais": true_count,
            "Meses no Histórico": None,
        }

    @staticmethod
    def _add_month_order(group: pd.DataFrame, start_month: int | None = None) -> tuple[pd.DataFrame, str | None]:
        group = group.copy()
        if group["_mes_num"].isna().any():
            return group, "Há mês vazio ou em formato não reconhecido."
        years = group["_ano"].dropna().unique().tolist()
        months = group["_mes_num"].astype(int).tolist()
        if years and group["_ano"].isna().any():
            return group, "A coluna Mês mistura registros com ano e sem ano."
        if years:
            if len(set(years)) != 1 and any(pd.isna(group["_ano"])):
                return group, "Não foi possível ordenar os anos do histórico."
            group["_month_order"] = group["_ano"].astype(int) * 12 + group["_mes_num"].astype(int)
        else:
            unique = list(dict.fromkeys(months))  # primeira aparição no arquivo
            gaps = []
            for index, current in enumerate(unique):
                following = unique[(index + 1) % len(unique)]
                gap = (following - current) % 12
                if gap == 0:
                    gap = 12
                gaps.append(gap)
            max_gap = max(gaps) if gaps else 12
            # Em empate, usa a primeira ocorrência no arquivo como âncora.
            gap_index = gaps.index(max_gap) if gaps else 0
            anchor_month = start_month if start_month is not None else ((unique[0] if max_gap <= 1 else unique[(gap_index + 1) % len(unique)]) if unique else 1)
            order = {month: (month - anchor_month) % 12 for month in unique}
            group["_month_order"] = group["_mes_num"].astype(int).map(order)
        return group, None

    @staticmethod
    def _trusted_points(group: pd.DataFrame, dig: int) -> tuple[list[ReadingPoint], str | None]:
        rows: list[pd.Series] = []
        for _, monthly in group.groupby("_month_order", sort=True):
            base_rows = monthly[monthly["ML"] == "01"]
            if base_rows.empty:
                continue
            row = base_rows.iloc[0]
            note = str(row["NtLeit"] or "").strip().upper()
            if note == NOTE_V100:
                ml10 = monthly[monthly["ML"] == "10"]
                if ml10.empty:
                    return [], f"ML01 com V100 no mês {row['_mes_rotulo']} sem ML10 correspondente no mesmo mês."
                rows.append(ml10.iloc[0])
            elif note == "":
                rows.append(row)
            # Qualquer nota preenchida (inclusive final 0) não é leitura verdadeira.

        raw_points: list[tuple[int, str, int, str, pd.Series]] = []
        for row in rows:
            reading = row["_leitura"]
            if reading is None or pd.isna(reading):
                return [], f"Leitura verdadeira ausente em {row['_mes_rotulo']} (ML {row['ML']})."
            raw_points.append((int(row["_month_order"]), str(row["_mes_rotulo"]), int(reading), str(row["ML"]), row))
        raw_points.sort(key=lambda item: item[0])
        modulus = COUNTER_MODULUS[dig]
        extended: list[ReadingPoint] = []
        offset = 0
        previous_raw: int | None = None
        previous_extended: int | None = None
        for order, label, raw, source, row in raw_points:
            if raw >= modulus:
                return [], f"Leitura {raw} excede o limite permitido para Dig {dig}."
            if previous_raw is not None and raw < previous_raw:
                offset += modulus
            value = raw + offset
            if previous_extended is not None and value <= previous_extended:
                return [], f"Leituras verdadeiras não crescem no relógio lógico entre {extended[-1].month_label} e {label}."
            extended.append(ReadingPoint(order, label, raw, value, source, row))
            previous_raw = raw
            previous_extended = value
        return extended, None

    @staticmethod
    def _consumption_rates(points: list[ReadingPoint]) -> list[float]:
        values: list[float] = []
        for previous, current in zip(points, points[1:]):
            months = current.order - previous.order
            if months <= 0:
                continue
            values.append((current.extended - previous.extended) / months)
        return values

    def _estimate_c161(
        self, group: pd.DataFrame, c161_row: pd.Series, dig: int,
        mean_monthly: float | None,
    ) -> tuple[int | None, str]:
        order = int(c161_row["_month_order"])
        reference = c161_row["_leitura"]
        if reference is None or pd.isna(reference):
            return None, "A linha C161 não possui PosMedLd. numérica para servir de referência."
        future = group[(group["ML"] == "01") & (group["_month_order"] > order)].sort_values("_month_order")
        if future.empty:
            return None, "Não existe ML01 posterior à ocorrência C161 para corrigir."
        target = future.iloc[0]
        raw_target = target["_leitura"]
        if raw_target is None or pd.isna(raw_target):
            return None, "A ML01 posterior à ocorrência C161 não possui leitura numérica."
        base = 10 ** (dig - 1)
        prefix = int(reference) // base
        months = int(target["_month_order"]) - order
        candidates = [prefix * base + int(raw_target) + step * base for step in range(0, 6)]
        candidates = [candidate for candidate in candidates if candidate > int(reference)]
        if not candidates:
            return None, "Não foi possível formar uma leitura C161 crescente com os dígitos existentes."
        if mean_monthly is None or mean_monthly <= 0:
            # Sem uma média histórica, não há como provar plausibilidade com segurança.
            return None, "Não há média histórica confiável suficiente para validar a leitura reconstruída C161."
        lower = mean_monthly * PLAUSIBILITY_LOWER * months
        upper = mean_monthly * PLAUSIBILITY_UPPER * months
        plausible = [value for value in candidates if lower <= value - int(reference) <= upper]
        if not plausible:
            return None, (
                f"Nenhum prefixo gerou consumo plausível entre {lower:.2f} e {upper:.2f} "
                f"para a ML01 de {target['_mes_rotulo']}."
            )
        expected = int(reference) + mean_monthly * months
        corrected = min(plausible, key=lambda value: abs(value - expected))
        return corrected, (
            f"Leitura da ML01 de {target['_mes_rotulo']} reconstruída de {int(raw_target)} para {corrected}, "
            f"usando prefixo compatível com Dig {dig}; consumo no intervalo de {months} mês(es) "
            f"dentro da faixa histórica plausível."
        )

    @staticmethod
    def _check_refat_true_readings(
        group: pd.DataFrame, points: list[ReadingPoint], dig: int,
    ) -> tuple[str | None, str]:
        if len(points) < 2:
            return None, ""
        estimated = group[
            (group["ML"] == "01")
            & (group["NtLeit"].astype(str).str.strip() != "")
            & (group["NtLeit"].astype(str).str.upper() != NOTE_V100)
        ]
        for previous, current in zip(points, points[1:]):
            intervening = estimated[
                (estimated["_month_order"] > previous.order)
                & (estimated["_month_order"] < current.order)
            ]
            if not intervening.empty:
                month_gap = current.order - previous.order
                if month_gap == 2:
                    return "REFAT 1M", (
                        f"Há ML01 estimada entre as leituras verdadeiras de {previous.month_label} "
                        f"e {current.month_label}; o intervalo contém exatamente um mês intermediário."
                    )
                if current.extended >= previous.extended:
                    return "REFAT MANUAL", (
                        f"Há leitura(s) estimada(s) entre {previous.month_label} e {current.month_label}; "
                        "a leitura verdadeira posterior é igual ou maior que a anterior."
                    )
        return None, ""

    @staticmethod
    def _ml03_without_later_ml06(ml03: pd.DataFrame, ml06: pd.DataFrame) -> list[str]:
        missing: list[str] = []
        for _, row in ml03.iterrows():
            later = ml06[ml06["_month_order"] > row["_month_order"]]
            if later.empty:
                missing.append(str(row["_mes_rotulo"]))
        return missing

    @staticmethod
    def _check_b6(ml03: pd.DataFrame, ml06: pd.DataFrame, ml01: pd.DataFrame, dig: int) -> str | None:
        modulus = COUNTER_MODULUS[dig]
        for _, six in ml06.iterrows():
            previous03 = ml03[ml03["_month_order"] < six["_month_order"]]
            next01 = ml01[ml01["_month_order"] > six["_month_order"]]
            if previous03.empty or next01.empty:
                continue
            three = previous03.sort_values("_month_order").iloc[-1]
            one = next01.sort_values("_month_order").iloc[0]
            values = [three["_leitura"], six["_leitura"], one["_leitura"]]
            if any(value is None or pd.isna(value) for value in values):
                continue
            unwrapped: list[int] = []
            offset = 0
            previous: int | None = None
            valid = True
            for value in values:
                raw = int(value)
                if raw >= modulus:
                    valid = False
                    break
                if previous is not None and raw < previous:
                    offset += modulus
                unwrapped.append(raw + offset)
                previous = raw
            if valid and unwrapped[1] >= unwrapped[0] and unwrapped[1] > unwrapped[2]:
                return (
                    f"ML06 de {six['_mes_rotulo']} ({six['_leitura']}) é igual/maior que a ML03 anterior "
                    f"({three['_leitura']}) e maior que a ML01 posterior ({one['_leitura']})."
                )
        return None

    @staticmethod
    def _ml01_after_control_ml(ml01: pd.DataFrame, control: pd.DataFrame) -> bool:
        if ml01.empty or control.empty:
            return False
        return any(
            not ml01[ml01["_month_order"] > month].empty
            for month in control["_month_order"].tolist()
        )

    @staticmethod
    def _check_tl34(phase: str, consumptions: list[float]) -> tuple[str | None, str]:
        if len(consumptions) < 2:
            return None, ""
        # Consumo mensal é a diferença dividida pelo número de meses entre leituras verdadeiras.
        if any(value < 0 for value in consumptions):
            return None, ""
        limit = PHASE_LIMITS[phase]
        tolerance = POSSIBLE_TL34_TOLERANCE[phase]
        if all(value <= limit for value in consumptions):
            return "TL34", f"Todos os consumos mensais entre leituras confiáveis são de 0 a {limit:g} para {phase}."
        if all(value <= limit + tolerance for value in consumptions) and any(value > limit for value in consumptions):
            return "POSSIVEL TL34", (
                f"Todos os consumos mensais estão até {limit + tolerance:g}; ao menos um supera o limite "
                f"de {limit:g} da fase {phase}, dentro da tolerância de {tolerance:g}."
            )
        return None, ""
