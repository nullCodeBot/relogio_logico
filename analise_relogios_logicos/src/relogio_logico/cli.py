"""Interface de linha de comando."""
from __future__ import annotations

import argparse
import logging
from pathlib import Path

from .engine import RuleEngine
from .normalization import load_excel
from .report import ExcelReport


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="relogio-logico",
        description="Analisa históricos de medidores e gera relatório de classificação.",
    )
    parser.add_argument("arquivo", type=Path, help="Planilha de entrada .xlsx")
    parser.add_argument("-o", "--output", type=Path, default=Path("relatorio_relogios_logicos.xlsx"), help="Arquivo de saída .xlsx")
    parser.add_argument("--mes-inicial", type=int, choices=range(1, 13), metavar="1..12", default=None,
                        help="Mês que inicia a sequência quando a coluna Mês contém apenas 01..12 sem ano.")
    parser.add_argument("--log", choices=["DEBUG", "INFO", "WARNING", "ERROR"], default="INFO")
    return parser


def main() -> None:
    args = build_parser().parse_args()
    logging.basicConfig(level=getattr(logging, args.log), format="%(levelname)s: %(message)s")
    try:
        frame = load_excel(args.arquivo)
        if frame.empty:
            raise ValueError("Nenhuma linha com ML 01, 03, 06, 10, 11, 21 ou 22 foi encontrada.")
        engine = RuleEngine(start_month=args.mes_inicial)
        actionables, audit = engine.classify_all(frame)
        output = ExcelReport(frame, actionables, audit).generate(args.output)
        print(f"Análise concluída: {output}")
        print(f"Instalações analisadas: {len(audit)}")
        print(f"Casos para tratamento: {len(actionables)}")
        print(f"LIBERAR: {(audit['Caso'] == 'LIBERAR').sum()}")
    except Exception as exc:
        logging.error("Falha na análise: %s", exc)
        raise SystemExit(2) from exc


if __name__ == "__main__":
    main()
