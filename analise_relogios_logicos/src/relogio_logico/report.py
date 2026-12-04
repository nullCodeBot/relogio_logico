"""Geração do arquivo Excel final e seus gráficos nativos."""
from __future__ import annotations

from pathlib import Path

import pandas as pd
from openpyxl import load_workbook
from openpyxl.chart import BarChart, Reference
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from .analytics import build_leiturista_statistics


class ExcelReport:
    def __init__(self, input_frame: pd.DataFrame, actionables: pd.DataFrame, audit: pd.DataFrame):
        self.input_frame = input_frame
        self.actionables = actionables
        self.audit = audit

    def generate(self, output_path: Path) -> Path:
        output_path = Path(output_path)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        readers, codes = build_leiturista_statistics(self.input_frame)
        released = self.audit[self.audit["Caso"] == "LIBERAR"].copy()
        summary = (
            self.audit.groupby("Caso").size().reset_index(name="Quantidade")
            .sort_values("Quantidade", ascending=False)
        )
        counts = pd.DataFrame([
            {"Indicador": "Instalações analisadas", "Quantidade": len(self.audit)},
            {"Indicador": "Casos para tratamento", "Quantidade": len(self.actionables)},
            {"Indicador": "Instalações LIBERAR", "Quantidade": len(released)},
        ])

        # Resultado contém apenas casos acionáveis; LIBERAR fica em aba separada.
        result_columns = ["Instalação", "Caso", "Leitura Estimada"]
        with pd.ExcelWriter(output_path, engine="openpyxl") as writer:
            self.actionables.reindex(columns=result_columns).to_excel(writer, sheet_name="Casos", index=False)
            released.reindex(columns=result_columns).to_excel(writer, sheet_name="Liberar", index=False)
            self.audit.to_excel(writer, sheet_name="Auditoria", index=False)
            readers.to_excel(writer, sheet_name="Leituristas", index=False)
            codes.to_excel(writer, sheet_name="NtLeit final 0", index=False)
            counts.to_excel(writer, sheet_name="Resumo", index=False, startrow=0)
            summary.to_excel(writer, sheet_name="Resumo", index=False, startrow=5)
            # Dados brutos filtrados ficam disponíveis para rastreabilidade.
            exported = self.input_frame.drop(columns=[c for c in self.input_frame.columns if c.startswith("_")], errors="ignore")
            exported.to_excel(writer, sheet_name="Dados considerados", index=False)
            pd.DataFrame({"Gráficos": ["Os gráficos abaixo mostram os 20 maiores valores por indicador."]}).to_excel(
                writer, sheet_name="Gráficos", index=False
            )

        self._format_workbook(output_path)
        self._add_charts(output_path)
        return output_path

    @staticmethod
    def _format_workbook(path: Path) -> None:
        workbook = load_workbook(path)
        header_fill = PatternFill("solid", fgColor="1F4E78")
        header_font = Font(color="FFFFFF", bold=True)
        for ws in workbook.worksheets:
            ws.freeze_panes = "A2"
            ws.auto_filter.ref = ws.dimensions if ws.max_row > 1 else "A1"
            for cell in ws[1]:
                cell.fill = header_fill
                cell.font = header_font
                cell.alignment = Alignment(horizontal="center", vertical="center")
            for column_cells in ws.columns:
                max_length = 0
                column = column_cells[0].column
                for cell in column_cells[:5000]:
                    text = "" if cell.value is None else str(cell.value)
                    max_length = max(max_length, len(text))
                ws.column_dimensions[get_column_letter(column)].width = min(max(max_length + 2, 12), 55)
        workbook.save(path)

    @staticmethod
    def _add_charts(path: Path) -> None:
        workbook = load_workbook(path)
        charts_ws = workbook["Gráficos"]
        readers_ws = workbook["Leituristas"]
        codes_ws = workbook["NtLeit final 0"]

        def add_chart(source_ws, title: str, category_col: int, data_col: int, anchor: str, max_rows: int = 20):
            last_row = min(source_ws.max_row, max_rows + 1)
            if last_row < 2:
                return
            chart = BarChart()
            chart.type = "bar"
            chart.style = 10
            chart.title = title
            chart.y_axis.title = "Código"
            chart.x_axis.title = "Quantidade"
            chart.height = 8
            chart.width = 16
            data = Reference(source_ws, min_col=data_col, min_row=1, max_row=last_row)
            categories = Reference(source_ws, min_col=category_col, min_row=2, max_row=last_row)
            chart.add_data(data, titles_from_data=True)
            chart.set_categories(categories)
            chart.legend = None
            charts_ws.add_chart(chart, anchor)

        # Por leiturista: número de instalações e ocorrências de notas com final 0.
        add_chart(readers_ws, "Instalações por leiturista (top 20)", 1, 2, "A3")
        add_chart(readers_ws, "Ocorrências de NtLeit final 0 por leiturista (top 20)", 1, 4, "J3")
        add_chart(codes_ws, "Códigos NtLeit terminados em 0 (top 20)", 1, 2, "A20")
        workbook.save(path)
