"""
GlosaGuard — PDF de Análise de Risco
Layout profissional fundo branco, logo vetorial, horário BRT.
"""
from __future__ import annotations
import io
from datetime import datetime, timezone, timedelta

from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.lib import colors
from reportlab.platypus import (
    SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, KeepTogether,
)
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.enums import TA_RIGHT, TA_CENTER, TA_LEFT
from reportlab.graphics.shapes import Drawing, Path, Circle, Rect, String, Group
from reportlab.graphics import renderPDF

# ── Paleta ───────────────────────────────────────────────────────────────────
WHITE       = colors.white
GRAY_50     = colors.HexColor("#f9fafb")
GRAY_100    = colors.HexColor("#f1f5f9")
GRAY_200    = colors.HexColor("#e2e8f0")
GRAY_400    = colors.HexColor("#94a3b8")
GRAY_600    = colors.HexColor("#64748b")
GRAY_800    = colors.HexColor("#1e293b")
HEADER_BG   = colors.HexColor("#0f172a")
ACCENT      = colors.HexColor("#f59e0b")
ACCENT_LIGHT= colors.HexColor("#fef3c7")
BLUE_MID    = colors.HexColor("#1e3a5f")

NIVEL_C = {
    "CRÍTICO": colors.HexColor("#dc2626"),
    "ALTO":    colors.HexColor("#ea580c"),
    "MÉDIO":   colors.HexColor("#d97706"),
    "BAIXO":   colors.HexColor("#16a34a"),
}
NIVEL_BG = {
    "CRÍTICO": colors.HexColor("#fef2f2"),
    "ALTO":    colors.HexColor("#fff7ed"),
    "MÉDIO":   colors.HexColor("#fffbeb"),
    "BAIXO":   colors.HexColor("#f0fdf4"),
}
NIVEL_BORDER = {
    "CRÍTICO": colors.HexColor("#fca5a5"),
    "ALTO":    colors.HexColor("#fdba74"),
    "MÉDIO":   colors.HexColor("#fcd34d"),
    "BAIXO":   colors.HexColor("#86efac"),
}

def _nc(n): return NIVEL_C.get(n, GRAY_400)
def _nbg(n): return NIVEL_BG.get(n, GRAY_100)
def _nbd(n): return NIVEL_BORDER.get(n, GRAY_200)

def _nivel_str(v) -> str:
    """Extrai string limpa do nível, seja str ou Enum."""
    s = v.value if hasattr(v, "value") else str(v)
    # Remove prefixo 'NivelAnalise.' se existir
    if "." in s:
        s = s.split(".")[-1]
    # Mapeia chaves do enum para display
    MAP = {"CRITICO": "CRÍTICO", "MEDIO": "MÉDIO", "ALTO": "ALTO", "BAIXO": "BAIXO"}
    return MAP.get(s.upper(), s)


# ── Logo vetorial (escudo + cruz médica) ─────────────────────────────────────
def _draw_logo(canvas, x, y, size=18):
    """
    Desenha o ícone do GlosaGuard:
    - Escudo preenchido em âmbar
    - Cruz médica branca no centro
    """
    s = size
    canvas.saveState()
    canvas.translate(x, y)

    # Escudo (usando curveTo — API correta do ReportLab)
    p = canvas.beginPath()
    p.moveTo(s*0.5, s)
    p.lineTo(s*0.95, s*0.78)
    p.lineTo(s*0.95, s*0.42)
    p.curveTo(s*0.95, s*0.18, s*0.72, s*0.02, s*0.5, 0)
    p.curveTo(s*0.28, s*0.02, s*0.05, s*0.18, s*0.05, s*0.42)
    p.lineTo(s*0.05, s*0.78)
    p.lineTo(s*0.5, s)
    canvas.setFillColor(ACCENT)
    canvas.setStrokeColor(colors.HexColor("#b45309"))
    canvas.setLineWidth(0.8)
    canvas.drawPath(p, fill=1, stroke=1)

    # Cruz médica branca
    bw = s * 0.14   # largura do braço
    bl = s * 0.42   # comprimento do braço
    cx, cy = s*0.5, s*0.45
    canvas.setFillColor(WHITE)
    canvas.rect(cx - bw/2, cy - bl/2, bw, bl, fill=1, stroke=0)
    canvas.rect(cx - bl/2, cy - bw/2, bl, bw, fill=1, stroke=0)

    canvas.restoreState()


# ── Estilos ───────────────────────────────────────────────────────────────────
def _st():
    s = {}
    s["logo_txt"]  = ParagraphStyle("lt",  fontName="Helvetica-Bold", fontSize=22, textColor=WHITE, leading=24)
    s["logo_sub"]  = ParagraphStyle("ls",  fontName="Helvetica", fontSize=8, textColor=GRAY_400, leading=10)
    s["score_lbl"] = ParagraphStyle("sl",  fontName="Helvetica", fontSize=7.5, textColor=GRAY_400, alignment=TA_RIGHT)
    s["score_val"] = ParagraphStyle("sv",  fontName="Helvetica-Bold", fontSize=28, alignment=TA_RIGHT, leading=30)
    s["score_niv"] = ParagraphStyle("sn",  fontName="Helvetica-Bold", fontSize=11, alignment=TA_RIGHT)
    s["sec"]       = ParagraphStyle("sec", fontName="Helvetica-Bold", fontSize=9, textColor=BLUE_MID, spaceBefore=8, spaceAfter=4)
    s["cell_lbl"]  = ParagraphStyle("cl",  fontName="Helvetica", fontSize=8, textColor=GRAY_600)
    s["cell_val"]  = ParagraphStyle("cv",  fontName="Helvetica-Bold", fontSize=8.5, textColor=GRAY_800)
    s["rtit"]      = ParagraphStyle("rt",  fontName="Helvetica-Bold", fontSize=9.5, textColor=GRAY_800, spaceBefore=2)
    s["rmsg"]      = ParagraphStyle("rm",  fontName="Helvetica", fontSize=8.5, textColor=GRAY_600, leading=12)
    s["rec"]       = ParagraphStyle("rc",  fontName="Helvetica", fontSize=8.5, textColor=GRAY_800, leading=12, leftIndent=6, spaceAfter=2)
    return s


def _tbase():
    return TableStyle([
        ("BACKGROUND",    (0,0),(-1,0),   BLUE_MID),
        ("TEXTCOLOR",     (0,0),(-1,0),   WHITE),
        ("FONTNAME",      (0,0),(-1,0),   "Helvetica-Bold"),
        ("FONTSIZE",      (0,0),(-1,0),   8),
        ("ROWBACKGROUNDS",(0,1),(-1,-1),  [WHITE, GRAY_50]),
        ("TEXTCOLOR",     (0,1),(-1,-1),  GRAY_800),
        ("FONTNAME",      (0,1),(-1,-1),  "Helvetica"),
        ("FONTSIZE",      (0,1),(-1,-1),  8.5),
        ("GRID",          (0,0),(-1,-1),  0.35, GRAY_200),
        ("LINEBELOW",     (0,0),(-1,0),   1.5, ACCENT),
        ("TOPPADDING",    (0,0),(-1,-1),  5),
        ("BOTTOMPADDING", (0,0),(-1,-1),  5),
        ("LEFTPADDING",   (0,0),(-1,-1),  8),
        ("RIGHTPADDING",  (0,0),(-1,-1),  8),
        ("VALIGN",        (0,0),(-1,-1),  "MIDDLE"),
    ])


# ── Gerador principal ─────────────────────────────────────────────────────────
def gerar_pdf_guia(guia, analise, riscos, score, nivel, convenio_nome):
    nivel = _nivel_str(nivel)

    buf = io.BytesIO()
    PW, PH = A4
    tw = PW - 36*mm

    # Horário local Brasil (BRT = UTC-3)
    BRT = timezone(timedelta(hours=-3))
    now_dt = datetime.now(tz=BRT)
    now_str = now_dt.strftime("%d/%m/%Y %H:%M") + " (BRT)"

    doc = SimpleDocTemplate(buf, pagesize=A4,
        leftMargin=18*mm, rightMargin=18*mm,
        topMargin=14*mm, bottomMargin=20*mm)

    s = _st()
    story = []
    rc = _nc(nivel)

    # ── CABEÇALHO ─────────────────────────────────────────────────────────────
    # Desenhado via canvas no onFirstPage para ter controle total
    HEADER_H = 28*mm

    def _draw_header(canvas, doc):
        canvas.saveState()
        x0 = 18*mm
        y0 = PH - 14*mm - HEADER_H
        W  = PW - 36*mm
        mid_y = y0 + HEADER_H / 2   # centro vertical do cabeçalho

        # Fundo
        canvas.setFillColor(HEADER_BG)
        canvas.roundRect(x0, y0, W, HEADER_H, 3, fill=1, stroke=0)

        # Linha âmbar inferior
        canvas.setStrokeColor(ACCENT)
        canvas.setLineWidth(2)
        canvas.line(x0, y0, x0+W, y0)

        # ── Logo ícone — centralizado verticalmente
        logo_size = 26
        logo_x = x0 + 7*mm
        logo_y = mid_y - logo_size / 2   # centro vertical
        _draw_logo(canvas, logo_x, logo_y, size=logo_size)

        # ── Texto "GlosaGuard" + subtítulo — centralizados como bloco
        text_x = logo_x + logo_size + 4*mm
        title_size   = 20
        sub_size     = 7.5
        line_gap     = 3.5   # espaço entre título e subtítulo
        block_h      = title_size + line_gap + sub_size
        title_y      = mid_y + line_gap + sub_size / 2 - 1
        sub_y        = title_y - title_size - line_gap + 3

        canvas.setFont("Helvetica-Bold", title_size)
        canvas.setFillColor(WHITE)
        canvas.drawString(text_x, title_y, "GlosaGuard")

        canvas.setFont("Helvetica", sub_size)
        canvas.setFillColor(GRAY_400)
        canvas.drawString(text_x, sub_y,
            f"RELATÓRIO DE ANÁLISE DE RISCO  ·  {convenio_nome}  ·  {now_str}")

        # ── Score — lado direito, centralizado verticalmente como bloco
        score_color = _nc(nivel)
        score_x     = x0 + W - 8*mm
        nivel_size  = 10
        score_size  = 28
        label_size  = 7.5
        gap         = 2
        # Bloco: nivel (topo) + score (meio) + label (base)
        bloco_h     = nivel_size + gap + score_size + gap + label_size
        nivel_y     = mid_y + bloco_h/2 - nivel_size
        score_y     = nivel_y - gap - score_size + 4
        label_y     = score_y - gap - label_size + 2

        canvas.setFont("Helvetica-Bold", nivel_size)
        canvas.setFillColor(score_color)
        canvas.drawRightString(score_x, nivel_y, nivel)

        canvas.setFont("Helvetica-Bold", score_size)
        canvas.setFillColor(score_color)
        canvas.drawRightString(score_x, score_y, str(score))

        canvas.setFont("Helvetica", label_size)
        canvas.setFillColor(GRAY_400)
        canvas.drawRightString(score_x, label_y, "Score de Risco")

        canvas.restoreState()

    def _draw_footer(canvas, doc):
        canvas.saveState()
        canvas.setStrokeColor(GRAY_200)
        canvas.setLineWidth(0.4)
        canvas.line(18*mm, 14*mm, PW-18*mm, 14*mm)
        canvas.setFont("Helvetica", 6.5)
        canvas.setFillColor(GRAY_400)
        canvas.drawString(18*mm, 9.5*mm,
            f"GlosaGuard · Relatório de Análise de Risco  ·  {convenio_nome}  ·  {now_str}")
        canvas.drawRightString(PW-18*mm, 9.5*mm, f"Página {doc.page}")
        canvas.restoreState()

    def _first_page(canvas, doc):
        _draw_header(canvas, doc)
        _draw_footer(canvas, doc)

    def _later_pages(canvas, doc):
        _draw_footer(canvas, doc)

    # Espaço reservado para o cabeçalho (só na pág 1)
    story.append(Spacer(1, HEADER_H + 5*mm))

    # ── DADOS DA GUIA ─────────────────────────────────────────────────────────
    story.append(Paragraph("▌  DADOS DA GUIA", s["sec"]))

    auth = guia.numero_autorizacao or "— Não informada —"
    orig = "Import TISS" if str(guia.origem) in ("tiss","OrigemGuia.TISS") else "Fila Manual"
    tipo = str(guia.tipo_atendimento.value) if hasattr(guia.tipo_atendimento,"value") else str(guia.tipo_atendimento)
    vf   = f"R$ {guia.valor_total:,.2f}".replace(",","X").replace(".",",").replace("X",".")

    dg = [["Campo","Valor"],
          ["Nº da Guia",          guia.numero_guia],
          ["Paciente",            guia.paciente_nome],
          ["Convênio",            convenio_nome],
          ["Tipo de Atendimento", tipo],
          ["CID Principal",       guia.cid_principal],
          ["Data do Atendimento", str(guia.data_atendimento)],
          ["Autorização",         auth],
          ["Dias de Internação",  str(guia.dias_internacao)],
          ["Valor Total",         vf],
          ["Origem",              orig]]

    t = Table(dg, colWidths=[tw*0.36, tw*0.64])
    ts = _tbase()
    if not guia.numero_autorizacao:
        ai = next((i for i,r in enumerate(dg) if r[0]=="Autorização"), None)
        if ai:
            ts.add("TEXTCOLOR",  (1,ai),(1,ai), colors.HexColor("#dc2626"))
            ts.add("FONTNAME",   (1,ai),(1,ai), "Helvetica-Bold")
            ts.add("BACKGROUND", (0,ai),(-1,ai), colors.HexColor("#fef2f2"))
    li = len(dg)-1
    ts.add("TEXTCOLOR",(1,li),(1,li), ACCENT)
    ts.add("FONTNAME", (1,li),(1,li), "Helvetica-Bold")
    t.setStyle(ts)
    story += [t, Spacer(1,4*mm)]

    # ── PROCEDIMENTOS ─────────────────────────────────────────────────────────
    story.append(Paragraph(f"▌  PROCEDIMENTOS EXECUTADOS  ({len(guia.procedimentos)})", s["sec"]))

    pd2 = [["Código","Descrição","Qtd","Valor"]]
    for p in guia.procedimentos:
        pv = f"R$ {p.valor:,.2f}".replace(",","X").replace(".",",").replace("X",".")
        pd2.append([p.codigo, p.descricao[:65], str(getattr(p,"quantidade",1)), pv])
    tf = f"R$ {guia.valor_total:,.2f}".replace(",","X").replace(".",",").replace("X",".")
    pd2.append(["", "TOTAL GERAL", "", tf])

    cw = [tw*0.16, tw*0.55, tw*0.09, tw*0.20]
    pt = Table(pd2, colWidths=cw)
    pts = _tbase()
    pts.add("ALIGN",     (2,0),(-1,-1), "RIGHT")
    pts.add("FONTNAME",  (0,-1),(-1,-1), "Helvetica-Bold")
    pts.add("TEXTCOLOR", (0,-1),(-1,-1), ACCENT)
    pts.add("BACKGROUND",(0,-1),(-1,-1), ACCENT_LIGHT)
    pts.add("LINEABOVE", (0,-1),(-1,-1), 1, ACCENT)
    pt.setStyle(pts)
    story += [pt, Spacer(1,4*mm)]

    # ── RISCOS ────────────────────────────────────────────────────────────────
    story.append(Paragraph(
        f"▌  ANÁLISE DE RISCO  ·  Score: {score}/100  ·  {nivel}  ·  {len(riscos)} ocorrência(s)",
        s["sec"]))

    if not riscos:
        ok = Table([["✓  Nenhum risco detectado — Guia aprovada para envio ao convênio."]], colWidths=[tw])
        ok.setStyle(TableStyle([
            ("BACKGROUND",(0,0),(-1,-1), colors.HexColor("#f0fdf4")),
            ("TEXTCOLOR", (0,0),(-1,-1), colors.HexColor("#16a34a")),
            ("FONTNAME",  (0,0),(-1,-1), "Helvetica-Bold"),
            ("FONTSIZE",  (0,0),(-1,-1), 10),
            ("TOPPADDING",(0,0),(-1,-1), 12),("BOTTOMPADDING",(0,0),(-1,-1),12),
            ("LEFTPADDING",(0,0),(-1,-1),14),
            ("BOX",(0,0),(-1,-1),1,colors.HexColor("#16a34a")),
        ]))
        story.append(ok)
    else:
        # Resumo contagem por nível
        cnt = {}
        for r in riscos:
            n = _nivel_str(r.nivel)
            cnt[n] = cnt.get(n,0)+1
        parts = [f'<font color="{_nc(n).hexval()}"><b>{n}: {c}</b></font>' for n,c in cnt.items()]
        story.append(Paragraph("   ".join(parts), ParagraphStyle(
            "sum", fontName="Helvetica", fontSize=8.5, textColor=GRAY_600, spaceAfter=5)))

        for r in riscos:
            n    = _nivel_str(r.nivel)
            rc2  = _nc(n)
            rbg  = _nbg(n)
            rbd  = _nbd(n)
            nome = getattr(r,"nome_regra",None) or getattr(r,"nome","")
            cat  = r.categoria
            cod  = getattr(r,"codigo_regra",None) or getattr(r,"codigo","")
            msg  = r.mensagem
            orig2 = r.origem

            # Badge nível
            nivel_badge = (
                f'<font color="{rc2.hexval()}"><b>{n}</b></font>'
            )

            rb = [
                [
                    Paragraph(f'{nivel_badge}  <font color="{GRAY_600.hexval()}">{cat}</font>',
                              ParagraphStyle("rh", fontName="Helvetica", fontSize=8.5)),
                    Paragraph(f'<font color="{GRAY_400.hexval()}">{cod}  ·  {orig2}</font>',
                              ParagraphStyle("rh2", fontName="Helvetica", fontSize=7.5, alignment=TA_RIGHT)),
                ],
                [Paragraph(f"<b>{nome}</b>", s["rtit"]), ""],
                [Paragraph(msg, s["rmsg"]), ""],
            ]
            rt = Table(rb, colWidths=[tw*0.62, tw*0.38])
            rt.setStyle(TableStyle([
                ("BACKGROUND",    (0,0),(-1,-1), rbg),
                ("TOPPADDING",    (0,0),(-1,-1), 6),
                ("BOTTOMPADDING", (0,0),(-1,-1), 7),
                ("LEFTPADDING",   (0,0),(-1,-1), 12),
                ("RIGHTPADDING",  (0,0),(-1,-1), 10),
                ("SPAN",          (0,1),(1,1)),
                ("SPAN",          (0,2),(1,2)),
                ("LINEBEFORE",    (0,0),(0,-1),  4, rc2),
                ("BOX",           (0,0),(-1,-1), 0.5, rbd),
                ("LINEBELOW",     (0,0),(-1,0),  0.4, rbd),
                ("VALIGN",        (0,0),(-1,-1), "TOP"),
            ]))
            story.append(KeepTogether([rt, Spacer(1,2.5*mm)]))

    story.append(Spacer(1,3*mm))

    # ── RECOMENDAÇÕES ─────────────────────────────────────────────────────────
    if riscos:
        story.append(Paragraph("▌  RECOMENDAÇÕES E PRÓXIMAS AÇÕES", s["sec"]))
        has_crit = any(_nivel_str(r.nivel)=="CRÍTICO" for r in riscos)
        has_auth = any(r.categoria=="Autorização" for r in riscos)
        recs = []
        if has_crit:
            recs.append(("URG","Esta guia possui risco CRÍTICO. Não enviar ao convênio sem resolver as pendências identificadas."))
        if has_auth:
            recs.append(("AUTH","Providenciar autorização prévia ou retroativa junto ao convênio antes do faturamento."))
        recs.append(("INFO","Revisar todos os procedimentos com a tabela CBHPM/TUSS vigente do convênio."))
        recs.append(("INFO","Consultar a equipe de auditoria interna antes de enviar guias com score acima de 40."))

        rrows = []
        for i,(tipo2,texto) in enumerate(recs):
            cor = "#dc2626" if tipo2=="URG" else ACCENT.hexval()
            rrows.append([
                Paragraph(f'<font color="{cor}"><b>{i+1}.</b></font>',
                          ParagraphStyle("rn", fontName="Helvetica-Bold", fontSize=9, alignment=TA_CENTER)),
                Paragraph(texto, s["rec"]),
            ])
        rect = Table(rrows, colWidths=[10*mm, tw-10*mm])
        rect.setStyle(TableStyle([
            ("BACKGROUND",(0,0),(-1,-1), WHITE),
            ("BOX",(0,0),(-1,-1), 0.5, GRAY_200),
            ("INNERGRID",(0,0),(-1,-1), 0.3, GRAY_200),
            ("TOPPADDING",(0,0),(-1,-1), 5),("BOTTOMPADDING",(0,0),(-1,-1),5),
            ("LEFTPADDING",(0,0),(-1,-1), 6),
            ("VALIGN",(0,0),(-1,-1),"TOP"),
        ]))
        story += [rect, Spacer(1,4*mm)]

    # ── ASSINATURA ────────────────────────────────────────────────────────────
    story.append(Paragraph("▌  VALIDAÇÃO E ASSINATURA", s["sec"]))
    sd = [
        ["Auditor / Faturista Responsável", "Médico Responsável / CRM"],
        ["\n\n\n_________________________\nNome: ______________________\nData: _____________",
         "\n\n\n_________________________\nNome: ______________________\nCRM:  ______________"],
    ]
    st2 = Table(sd, colWidths=[tw/2, tw/2])
    st2.setStyle(TableStyle([
        ("BACKGROUND",(0,0),(-1,0),  BLUE_MID),
        ("TEXTCOLOR", (0,0),(-1,0),  WHITE),
        ("FONTNAME",  (0,0),(-1,0),  "Helvetica-Bold"),
        ("FONTSIZE",  (0,0),(-1,-1), 8),
        ("BACKGROUND",(0,1),(-1,-1), WHITE),
        ("TEXTCOLOR", (0,1),(-1,-1), GRAY_600),
        ("TOPPADDING",(0,0),(-1,-1), 7),("BOTTOMPADDING",(0,0),(-1,-1),7),
        ("LEFTPADDING",(0,0),(-1,-1),12),
        ("BOX",(0,0),(-1,-1), 0.5, GRAY_200),
        ("LINEBEFORE",(1,0),(1,-1),  0.5, GRAY_200),
        ("LINEBELOW", (0,0),(-1,0),  1.5, ACCENT),
    ]))
    story.append(st2)

    doc.build(story, onFirstPage=_first_page, onLaterPages=_later_pages)
    return buf.getvalue()
