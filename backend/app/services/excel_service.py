"""
app/services/excel_service.py
Exportação de relatório completo em .xlsx — GlosaGuard
"""

import io
from datetime import datetime
from zoneinfo import ZoneInfo
from openpyxl import Workbook
from openpyxl.styles import (
    Font, PatternFill, Alignment, Border, Side, numbers
)
from openpyxl.utils import get_column_letter


# ─── Paleta de cores ──────────────────────────────────────────────────────────
C = {
    "header_bg":    "1E293B",   # azul-escuro (dark slate)
    "header_fg":    "F8FAFC",   # branco
    "subheader_bg": "334155",
    "row_alt":      "F1F5F9",   # cinza bem claro
    "row_plain":    "FFFFFF",
    "CRITICO":      "DC2626",
    "ALTO":         "EA580C",
    "MEDIO":        "CA8A04",
    "BAIXO":        "16A34A",
    "APROVADA":     "16A34A",
    "GLOSADA":      "DC2626",
    "PENDENTE":     "64748B",
    "EM_REVISAO":   "CA8A04",
    "RECURSO":      "2563EB",
    "border":       "CBD5E1",
}

STATUS_LABEL = {
    "PENDENTE": "Pendente",
    "EM_REVISAO": "Em Revisão",
    "APROVADA": "Aprovada",
    "GLOSADA": "Glosada",
    "RECURSO": "Recurso",
}

TIPO_LABEL = {
    "CONSULTA": "Consulta",
    "INTERNACAO": "Internação",
    "AMBULATORIAL": "Ambulatorial",
    "URGENCIA": "Urgência",
    "ELETIVO": "Eletivo",
}

NIVEL_LABEL = {
    "CRITICO": "Crítico",
    "ALTO": "Alto",
    "MEDIO": "Médio",
    "BAIXO": "Baixo",
}


# ─── Helpers de estilo ────────────────────────────────────────────────────────

def _thin_border():
    s = Side(style="thin", color=C["border"])
    return Border(left=s, right=s, top=s, bottom=s)


def _header_cell(cell, value, width=None):
    cell.value = value
    cell.font = Font(name="Arial", bold=True, color=C["header_fg"], size=10)
    cell.fill = PatternFill("solid", fgColor=C["header_bg"])
    cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
    cell.border = _thin_border()


def _data_cell(cell, value, bold=False, align="left", color=None, bg=None, number_format=None):
    cell.value = value
    cell.font = Font(name="Arial", bold=bold, color=color or "1E293B", size=9)
    cell.alignment = Alignment(horizontal=align, vertical="center")
    cell.border = _thin_border()
    if bg:
        cell.fill = PatternFill("solid", fgColor=bg)
    if number_format:
        cell.number_format = number_format


def _color_badge(cell, value, color_map, label_map=None):
    """Pinta a célula com a cor correspondente ao valor do enum."""
    label = label_map.get(value, value) if label_map else value
    hex_color = color_map.get(value, "64748B")
    cell.value = label
    cell.font = Font(name="Arial", bold=True, color="FFFFFF", size=9)
    cell.fill = PatternFill("solid", fgColor=hex_color)
    cell.alignment = Alignment(horizontal="center", vertical="center")
    cell.border = _thin_border()


def _set_col_widths(ws, widths: dict):
    for col_letter, width in widths.items():
        ws.column_dimensions[col_letter].width = width


def _freeze_and_filter(ws, freeze_cell, filter_range):
    ws.freeze_panes = freeze_cell
    ws.auto_filter.ref = filter_range


# ─── Aba 1: Fila de Guias ─────────────────────────────────────────────────────

def _sheet_guias(wb, guias: list):
    ws = wb.create_sheet("Guias")
    ws.sheet_view.showGridLines = False
    ws.row_dimensions[1].height = 28

    headers = [
        "Nº Guia", "Paciente", "Convênio", "Tipo Atendimento",
        "Valor (R$)", "Status", "Data Criação", "Data Atualização",
    ]
    cols = ["A", "B", "C", "D", "E", "F", "G", "H"]

    for col, header in zip(cols, headers):
        _header_cell(ws[f"{col}1"], header)

    for i, g in enumerate(guias, start=2):
        row_bg = C["row_alt"] if i % 2 == 0 else C["row_plain"]

        _data_cell(ws[f"A{i}"], g.get("numero_guia", ""), align="center", bg=row_bg)
        _data_cell(ws[f"B{i}"], g.get("nome_paciente", ""), bg=row_bg)
        _data_cell(ws[f"C{i}"], g.get("convenio_nome", ""), bg=row_bg)
        _data_cell(ws[f"D{i}"], TIPO_LABEL.get(g.get("tipo_atendimento", ""), g.get("tipo_atendimento", "")), align="center", bg=row_bg)

        valor = g.get("valor_total") or 0
        _data_cell(ws[f"E{i}"], valor, align="right", bg=row_bg, number_format='R$ #,##0.00')

        status = g.get("status", "PENDENTE")
        _color_badge(ws[f"F{i}"], status, C, STATUS_LABEL)

        def _fmt_date(d):
            if not d:
                return ""
            if isinstance(d, str):
                try:
                    return datetime.fromisoformat(d).strftime("%d/%m/%Y")
                except Exception:
                    return d
            return d.strftime("%d/%m/%Y") if hasattr(d, "strftime") else str(d)

        _data_cell(ws[f"G{i}"], _fmt_date(g.get("criado_em")), align="center", bg=row_bg)
        _data_cell(ws[f"H{i}"], _fmt_date(g.get("atualizado_em")), align="center", bg=row_bg)

        ws.row_dimensions[i].height = 20

    _set_col_widths(ws, {
        "A": 14, "B": 28, "C": 22, "D": 16,
        "E": 14, "F": 14, "G": 14, "H": 16,
    })
    _freeze_and_filter(ws, "A2", f"A1:H{len(guias) + 1}")


# ─── Aba 2: Análises de Risco ─────────────────────────────────────────────────

def _sheet_analises(wb, analises: list):
    ws = wb.create_sheet("Análises de Risco")
    ws.sheet_view.showGridLines = False
    ws.row_dimensions[1].height = 28

    headers = [
        "Nº Guia", "Paciente", "Nível de Risco", "Qtd. Alertas",
        "Regra Disparada", "Descrição do Alerta", "Status Análise",
    ]
    cols = ["A", "B", "C", "D", "E", "F", "G"]

    for col, header in zip(cols, headers):
        _header_cell(ws[f"{col}1"], header)

    row = 2
    for a in analises:
        alertas = a.get("alertas", [])
        if not alertas:
            # linha única mesmo sem alerta
            alertas = [{}]

        for j, alerta in enumerate(alertas):
            row_bg = C["row_alt"] if row % 2 == 0 else C["row_plain"]
            _data_cell(ws[f"A{row}"], a.get("numero_guia", "") if j == 0 else "", align="center", bg=row_bg)
            _data_cell(ws[f"B{row}"], a.get("nome_paciente", "") if j == 0 else "", bg=row_bg)

            nivel = a.get("nivel_risco", "")
            if j == 0 and nivel:
                _color_badge(ws[f"C{row}"], nivel, C, NIVEL_LABEL)
            else:
                _data_cell(ws[f"C{row}"], "", bg=row_bg)

            _data_cell(ws[f"D{row}"], len(a.get("alertas", [])) if j == 0 else "", align="center", bg=row_bg)
            _data_cell(ws[f"E{row}"], alerta.get("regra_nome", ""), bg=row_bg)
            _data_cell(ws[f"F{row}"], alerta.get("descricao", ""), bg=row_bg)

            status_a = a.get("status", "")
            _data_cell(ws[f"G{row}"], status_a if j == 0 else "", align="center", bg=row_bg)
            ws.row_dimensions[row].height = 20
            row += 1

    _set_col_widths(ws, {
        "A": 14, "B": 26, "C": 14, "D": 12,
        "E": 26, "F": 45, "G": 14,
    })
    _freeze_and_filter(ws, "A2", f"A1:G{row - 1}")


# ─── Aba 3: Resumo por Convênio ───────────────────────────────────────────────

def _sheet_resumo(wb, resumo: list):
    ws = wb.create_sheet("Resumo por Convênio")
    ws.sheet_view.showGridLines = False
    ws.row_dimensions[1].height = 28

    headers = [
        "Convênio", "Total de Guias", "Aprovadas", "Glosadas",
        "Pendentes", "Valor Total (R$)", "Valor em Risco (R$)", "Taxa de Glosa (%)",
    ]
    cols = ["A", "B", "C", "D", "E", "F", "G", "H"]

    for col, header in zip(cols, headers):
        _header_cell(ws[f"{col}1"], header)

    for i, r in enumerate(resumo, start=2):
        row_bg = C["row_alt"] if i % 2 == 0 else C["row_plain"]
        _data_cell(ws[f"A{i}"], r.get("convenio_nome", ""), bold=True, bg=row_bg)
        _data_cell(ws[f"B{i}"], r.get("total", 0), align="center", bg=row_bg)
        _data_cell(ws[f"C{i}"], r.get("aprovadas", 0), align="center", bg=row_bg, color=C["APROVADA"])
        _data_cell(ws[f"D{i}"], r.get("glosadas", 0), align="center", bg=row_bg, color=C["GLOSADA"])
        _data_cell(ws[f"E{i}"], r.get("pendentes", 0), align="center", bg=row_bg)
        _data_cell(ws[f"F{i}"], r.get("valor_total", 0), align="right", bg=row_bg, number_format='R$ #,##0.00')
        _data_cell(ws[f"G{i}"], r.get("valor_risco", 0), align="right", bg=row_bg, number_format='R$ #,##0.00')

        # taxa de glosa via fórmula Excel
        ws[f"H{i}"].value = f"=IF(F{i}=0,0,G{i}/F{i})"
        ws[f"H{i}"].number_format = "0.0%"
        ws[f"H{i}"].font = Font(name="Arial", size=9, color="1E293B")
        ws[f"H{i}"].alignment = Alignment(horizontal="center", vertical="center")
        ws[f"H{i}"].border = _thin_border()
        ws[f"H{i}"].fill = PatternFill("solid", fgColor=row_bg)

        ws.row_dimensions[i].height = 20

    # Linha de totais
    last = len(resumo) + 1
    total_row = last + 2
    ws.row_dimensions[total_row].height = 24

    ws[f"A{total_row}"].value = "TOTAL"
    ws[f"A{total_row}"].font = Font(name="Arial", bold=True, color=C["header_fg"], size=10)
    ws[f"A{total_row}"].fill = PatternFill("solid", fgColor=C["subheader_bg"])
    ws[f"A{total_row}"].alignment = Alignment(horizontal="center", vertical="center")
    ws[f"A{total_row}"].border = _thin_border()

    for col in ["B", "C", "D", "E"]:
        col_idx = cols.index(col)
        ws[f"{col}{total_row}"].value = f"=SUM({col}2:{col}{last})"
        ws[f"{col}{total_row}"].font = Font(name="Arial", bold=True, color=C["header_fg"], size=10)
        ws[f"{col}{total_row}"].fill = PatternFill("solid", fgColor=C["subheader_bg"])
        ws[f"{col}{total_row}"].alignment = Alignment(horizontal="center", vertical="center")
        ws[f"{col}{total_row}"].border = _thin_border()

    for col in ["F", "G"]:
        ws[f"{col}{total_row}"].value = f"=SUM({col}2:{col}{last})"
        ws[f"{col}{total_row}"].number_format = 'R$ #,##0.00'
        ws[f"{col}{total_row}"].font = Font(name="Arial", bold=True, color=C["header_fg"], size=10)
        ws[f"{col}{total_row}"].fill = PatternFill("solid", fgColor=C["subheader_bg"])
        ws[f"{col}{total_row}"].alignment = Alignment(horizontal="right", vertical="center")
        ws[f"{col}{total_row}"].border = _thin_border()

    ws[f"H{total_row}"].value = f"=IF(F{total_row}=0,0,G{total_row}/F{total_row})"
    ws[f"H{total_row}"].number_format = "0.0%"
    ws[f"H{total_row}"].font = Font(name="Arial", bold=True, color=C["header_fg"], size=10)
    ws[f"H{total_row}"].fill = PatternFill("solid", fgColor=C["subheader_bg"])
    ws[f"H{total_row}"].alignment = Alignment(horizontal="center", vertical="center")
    ws[f"H{total_row}"].border = _thin_border()

    _set_col_widths(ws, {
        "A": 26, "B": 14, "C": 12, "D": 12,
        "E": 12, "F": 18, "G": 18, "H": 14,
    })
    _freeze_and_filter(ws, "A2", f"A1:H{last}")


# ─── Aba de capa / rodapé ─────────────────────────────────────────────────────

def _sheet_capa(wb, tenant_nome: str, total_guias: int, gerado_em: datetime,
                user_nome: str = "", valor_total: float = 0.0, valor_risco: float = 0.0):
    ws = wb.create_sheet("Capa", 0)
    ws.sheet_view.showGridLines = False
    ws.sheet_view.showRowColHeaders = False

    # Colunas: margem | avatar | nome/info | metricas x3 | margem
    ws.column_dimensions["A"].width = 2
    ws.column_dimensions["B"].width = 6   # avatar pequeno
    ws.column_dimensions["C"].width = 26  # nome/tenant
    ws.column_dimensions["D"].width = 18  # metrica 1
    ws.column_dimensions["E"].width = 18  # metrica 2
    ws.column_dimensions["F"].width = 18  # metrica 3
    ws.column_dimensions["G"].width = 18  # metrica 4
    ws.column_dimensions["H"].width = 2

    COLS = ["B", "C", "D", "E", "F", "G"]

    def _fill_row(row, color, height=None):
        if height:
            ws.row_dimensions[row].height = height
        for col in COLS:
            ws[f"{col}{row}"].fill = PatternFill("solid", fgColor=color)

    def _border_all(cell, color="E2E8F0"):
        s = Side(style="thin", color=color)
        cell.border = Border(left=s, right=s, top=s, bottom=s)

    # ── Cabeçalho escuro ───────────────────────────────────────────────────────
    _fill_row(1, C["header_bg"], 8)
    _fill_row(2, C["header_bg"], 10)
    _fill_row(3, C["header_bg"], 38)  # título GlosaGuard
    _fill_row(4, C["header_bg"], 22)  # subtítulo
    _fill_row(5, C["header_bg"], 20)  # confidencial
    _fill_row(6, C["header_bg"], 8)

    ws.merge_cells("B3:G3")
    ws["B3"].value = "GlosaGuard"
    ws["B3"].font = Font(name="Arial", bold=True, size=22, color="F59E0B")
    ws["B3"].alignment = Alignment(horizontal="left", vertical="center", indent=1)

    ws.merge_cells("B4:G4")
    ws["B4"].value = "Relatório de Faturamento Hospitalar"
    ws["B4"].font = Font(name="Arial", size=12, color="F1F5F9")
    ws["B4"].alignment = Alignment(horizontal="left", vertical="center", indent=1)

    ws.merge_cells("B5:G5")
    ws["B5"].value = "Gerado automaticamente  ·  Confidencial"
    ws["B5"].font = Font(name="Arial", size=9, color="64748B")
    ws["B5"].alignment = Alignment(horizontal="left", vertical="center", indent=1)

    # ── Faixa âmbar ────────────────────────────────────────────────────────────
    _fill_row(7, "F59E0B", 5)

    # ── Espaço + usuário ───────────────────────────────────────────────────────
    _fill_row(8,  "FFFFFF", 10)
    _fill_row(9,  "FFFFFF", 28)
    _fill_row(10, "FFFFFF", 20)
    _fill_row(11, "FFFFFF", 10)

    initials = "".join([p[0].upper() for p in (user_nome or tenant_nome).split()[:2]]) or "GG"

    # Avatar — célula quadrada pequena
    ws["B9"].value = initials
    ws["B9"].font = Font(name="Arial", bold=True, size=11, color="92400E")
    ws["B9"].fill = PatternFill("solid", fgColor="FEF3C7")
    ws["B9"].alignment = Alignment(horizontal="center", vertical="center")
    ws["B9"].border = Border(
        left=Side(style="medium", color="FCD34D"),
        right=Side(style="medium", color="FCD34D"),
        top=Side(style="medium", color="FCD34D"),
        bottom=Side(style="medium", color="FCD34D"),
    )
    ws["B10"].fill = PatternFill("solid", fgColor="FEF3C7")

    ws.merge_cells("C9:G9")
    ws["C9"].value = user_nome or tenant_nome
    ws["C9"].font = Font(name="Arial", bold=True, size=13, color="1E293B")
    ws["C9"].alignment = Alignment(horizontal="left", vertical="bottom")

    ws.merge_cells("C10:G10")
    ws["C10"].value = tenant_nome
    ws["C10"].font = Font(name="Arial", size=10, color="64748B")
    ws["C10"].alignment = Alignment(horizontal="left", vertical="top")

    # Separador fino
    _fill_row(12, "E2E8F0", 2)

    # ── Cards de métricas ──────────────────────────────────────────────────────
    _fill_row(13, "FFFFFF", 10)
    _fill_row(14, "FFFFFF", 16)  # label
    _fill_row(15, "FFFFFF", 36)  # valor grande
    _fill_row(16, "FFFFFF", 14)  # padding bottom
    _fill_row(17, "FFFFFF", 8)

    def _metric(cols_range, label, value, bg="F8FAFC", fg="1E293B", lc="94A3B8"):
        start_col, end_col = cols_range
        if start_col != end_col:
            ws.merge_cells(f"{start_col}14:{end_col}14")
            ws.merge_cells(f"{start_col}15:{end_col}15")
            ws.merge_cells(f"{start_col}16:{end_col}16")

        for r in ["14", "15", "16"]:
            cell = ws[f"{start_col}{r}"]
            cell.fill = PatternFill("solid", fgColor=bg)
            s_thin = Side(style="thin", color="E2E8F0")
            s_none = Side()
            cell.border = Border(
                left=Side(style="medium", color="E2E8F0"),
                right=Side(style="medium", color="E2E8F0"),
                top=s_thin if r == "14" else s_none,
                bottom=s_thin if r == "16" else s_none,
            )

        ws[f"{start_col}14"].value = label
        ws[f"{start_col}14"].font = Font(name="Arial", size=8, bold=True, color=lc)
        ws[f"{start_col}14"].alignment = Alignment(horizontal="left", vertical="bottom", indent=1)

        ws[f"{start_col}15"].value = value
        ws[f"{start_col}15"].font = Font(name="Arial", bold=True, size=16, color=fg)
        ws[f"{start_col}15"].alignment = Alignment(horizontal="left", vertical="center", indent=1)

    def _fmt_brl(v):
        return f"R$ {v:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")

    _metric(("D", "D"), "TOTAL DE GUIAS",  str(total_guias))
    _metric(("E", "E"), "VALOR TOTAL",     _fmt_brl(valor_total))
    _metric(("F", "F"), "VALOR EM RISCO",  _fmt_brl(valor_risco),
            bg="FFF7ED", fg="EA580C", lc="C2410C")
    _metric(("G", "G"), "GERADO EM",       gerado_em.strftime("%d/%m/%Y %H:%M"))

    # ── Rodapé ─────────────────────────────────────────────────────────────────
    _fill_row(18, "F1F5F9", 6)
    _fill_row(19, "F1F5F9", 18)
    _fill_row(20, "F1F5F9", 6)

    ws.merge_cells("B19:D19")
    ws["B19"].value = "GlosaGuard v1.0  ·  Confidencial"
    ws["B19"].font = Font(name="Arial", size=8, color="94A3B8")
    ws["B19"].alignment = Alignment(horizontal="left", vertical="center", indent=1)

    ws.merge_cells("E19:G19")
    ws["E19"].value = "glosaguard-app.vercel.app"
    ws["E19"].font = Font(name="Arial", size=8, color="94A3B8")
    ws["E19"].alignment = Alignment(horizontal="right", vertical="center")


# ─── Função principal ─────────────────────────────────────────────────────────

def gerar_excel(
    guias: list,
    analises: list,
    resumo_convenios: list,
    tenant_nome: str = "Hospital",
    user_nome: str = "",
    valor_total: float = 0.0,
    valor_risco: float = 0.0,
) -> bytes:
    """
    Retorna bytes de um .xlsx pronto para download.

    Parâmetros:
    - guias: lista de dicts com dados das guias
    - analises: lista de dicts com dados de análise + alertas
    - resumo_convenios: lista de dicts agrupados por convênio
    - tenant_nome: nome do tenant/hospital para a capa
    """
    wb = Workbook()
    # Remove a aba padrão
    wb.remove(wb.active)

    gerado_em = datetime.now(ZoneInfo("America/Sao_Paulo"))

    _sheet_capa(wb, tenant_nome, len(guias), gerado_em, user_nome=user_nome, valor_total=valor_total, valor_risco=valor_risco)
    _sheet_guias(wb, guias)
    _sheet_analises(wb, analises)
    _sheet_resumo(wb, resumo_convenios)

    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    return buf.read()
