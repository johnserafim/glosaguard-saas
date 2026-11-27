from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func, delete as sql_delete
from pydantic import BaseModel
from decimal import Decimal
from datetime import date
import uuid

from app.database import get_db
from app.models.guia import Guia, Procedimento, TipoAtendimento, OrigemGuia, StatusGuia
from app.models.analise import Analise, Risco
from app.models.convenio import Convenio
from app.models.user import User
from app.routers.auth import get_current_user
from app.services.tiss_parser import parse_tiss
from sqlalchemy.orm import selectinload

router = APIRouter(prefix="/guias", tags=["guias"])

MAX_UPLOAD_SIZE = 10 * 1024 * 1024  # 10MB


# ── Schemas ────────────────────────────────────────────────────────────────────
class ProcedimentoSchema(BaseModel):
    codigo: str
    descricao: str
    valor: Decimal
    quantidade: int = 1

    class Config:
        from_attributes = True

class GuiaCreate(BaseModel):
    convenio_id: uuid.UUID
    numero_guia: str
    numero_autorizacao: str | None = None
    paciente_nome: str
    paciente_carteira: str | None = None
    data_atendimento: date
    tipo_atendimento: TipoAtendimento
    cid_principal: str
    dias_internacao: int = 0
    valor_total: Decimal
    procedimentos: list[ProcedimentoSchema]


class GuiaOut(BaseModel):
    id: uuid.UUID
    convenio_id: uuid.UUID
    numero_guia: str
    numero_autorizacao: str | None
    paciente_nome: str
    data_atendimento: date
    tipo_atendimento: str
    cid_principal: str
    dias_internacao: int
    valor_total: Decimal
    origem: str
    status: str | None = "Pendente"
    procedimentos: list[ProcedimentoSchema] = []

    class Config:
        from_attributes = True


class GuiasPage(BaseModel):
    items: list[GuiaOut]
    total: int
    page: int
    pages: int
    page_size: int


class GuiaDetalhada(GuiaOut):
    procedimentos: list[ProcedimentoSchema]
    numero_lote_tiss: str | None

    class Config:
        from_attributes = True


class TissUploadResult(BaseModel):
    guias_extraidas: int
    guias_salvas: int
    lote_info: dict
    logs: list[dict]
    guia_ids: list[uuid.UUID]


# ── Endpoints ──────────────────────────────────────────────────────────────────
@router.get("/", response_model=GuiasPage)
async def listar_guias(
    convenio_id: uuid.UUID | None = None,
    origem: str | None = None,
    numero_lote: str | None = None,
    status: str | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    tid = current_user.tenant_id
    base = select(Guia).where(Guia.tenant_id == tid).options(selectinload(Guia.procedimentos))
    if convenio_id:
        base = base.where(Guia.convenio_id == convenio_id)
    if origem:
        base = base.where(Guia.origem == origem)
    if numero_lote:
        base = base.where(Guia.numero_lote_tiss == numero_lote)
    if status:
        base = base.where(Guia.status == status)

    total = (await db.execute(
        select(func.count()).select_from(base.subquery())
    )).scalar_one() or 0

    skip = (page - 1) * page_size
    result = await db.execute(
        base.order_by(Guia.criado_em.desc()).offset(skip).limit(page_size)
    )
    items = result.scalars().unique().all()
    pages = max(1, -(-total // page_size))  # ceil division
    return GuiasPage(items=items, total=total, page=page, pages=pages, page_size=page_size)


@router.post("/", response_model=GuiaDetalhada, status_code=201)
async def criar_guia(
    data: GuiaCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    await _verificar_convenio(data.convenio_id, current_user.tenant_id, db)

    guia = Guia(
        tenant_id=current_user.tenant_id,
        convenio_id=data.convenio_id,
        numero_guia=data.numero_guia,
        numero_autorizacao=data.numero_autorizacao,
        paciente_nome=data.paciente_nome,
        paciente_carteira=data.paciente_carteira,
        data_atendimento=data.data_atendimento,
        tipo_atendimento=data.tipo_atendimento,
        cid_principal=data.cid_principal,
        dias_internacao=data.dias_internacao,
        valor_total=data.valor_total,
        origem=OrigemGuia.MANUAL,
    )
    db.add(guia)
    await db.flush()

    for p in data.procedimentos:
        db.add(Procedimento(
            guia_id=guia.id,
            codigo=p.codigo,
            descricao=p.descricao,
            valor=p.valor,
            quantidade=p.quantidade,
        ))

    await db.commit()
    await db.refresh(guia)
    return guia


# ── Excel Upload ────────────────────────────────────────────────────────────────
EXCEL_COLUMNS = [
    "paciente_nome", "numero_guia", "convenio", "data_atendimento",
    "tipo_atendimento", "cid_principal", "valor_total",
    "numero_autorizacao", "procedimento_codigo", "procedimento_descricao",
    "procedimento_valor", "procedimento_quantidade",
]

TIPO_MAP_EXCEL = {
    "consulta":      "CONSULTA",
    "ambulatorial":  "AMBULATORIAL",
    "internação":    "INTERNACAO",
    "internacao":    "INTERNACAO",
    "urgência":      "URGENCIA",
    "urgencia":      "URGENCIA",
    "eletivo":       "AMBULATORIAL",
}


class ExcelUploadResult(BaseModel):
    guias_extraidas: int
    guias_salvas: int
    logs: list[dict]
    guia_ids: list[uuid.UUID]


@router.get("/template-excel")
async def download_template(
    current_user: User = Depends(get_current_user),
):
    """Retorna o template Excel para preenchimento de guias."""
    import io
    try:
        import openpyxl
        from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
    except ImportError:
        raise HTTPException(status_code=500, detail="openpyxl não instalado no servidor.")

    from fastapi.responses import StreamingResponse

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Guias"

    headers = [
        ("paciente_nome",            "Nome do Paciente *"),
        ("numero_guia",              "Nº da Guia *"),
        ("convenio",                 "Convênio *"),
        ("data_atendimento",         "Data Atendimento * (DD/MM/AAAA)"),
        ("tipo_atendimento",         "Tipo * (Consulta/Ambulatorial/Internação/Urgência)"),
        ("cid_principal",            "CID Principal *"),
        ("valor_total",              "Valor Total R$ *"),
        ("numero_autorizacao",       "Nº Autorização"),
        ("procedimento_codigo",      "Código Procedimento"),
        ("procedimento_descricao",   "Descrição Procedimento"),
        ("procedimento_valor",       "Valor Procedimento"),
        ("procedimento_quantidade",  "Qtd Procedimento"),
    ]

    header_fill   = PatternFill("solid", fgColor="1E293B")
    header_font   = Font(bold=True, color="F59E0B", size=11)
    example_fill  = PatternFill("solid", fgColor="F0FDF4")
    thin_border   = Border(
        left=Side(style="thin", color="E2E8F0"),
        right=Side(style="thin", color="E2E8F0"),
        top=Side(style="thin", color="E2E8F0"),
        bottom=Side(style="thin", color="E2E8F0"),
    )
    col_widths = [25, 18, 20, 28, 38, 14, 16, 18, 22, 30, 20, 20]

    for col_idx, (_, label) in enumerate(headers, 1):
        cell = ws.cell(row=1, column=col_idx, value=label)
        cell.font = header_font
        cell.fill = header_fill
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        cell.border = thin_border
        ws.column_dimensions[cell.column_letter].width = col_widths[col_idx - 1]

    ws.row_dimensions[1].height = 36

    # Example rows
    examples = [
        ["MARIA SILVA", "GUIA-001", "Bradesco Saúde", "14/03/2026", "Consulta",
         "J18.9", 350.00, "AUTH-12345", "10101012", "Consulta médica", 350.00, 1],
        ["JOÃO SANTOS", "GUIA-002", "Unimed", "14/03/2026", "Ambulatorial",
         "M54.5", 780.00, "", "40304361", "Fisioterapia", 390.00, 2],
        ["ANA OLIVEIRA", "GUIA-003", "Amil", "14/03/2026", "Internação",
         "K35.2", 4500.00, "AUTH-67890", "", "", 0, 0],
    ]
    for row_idx, row_data in enumerate(examples, 2):
        for col_idx, value in enumerate(row_data, 1):
            cell = ws.cell(row=row_idx, column=col_idx, value=value)
            cell.fill = example_fill
            cell.alignment = Alignment(vertical="center")
            cell.border = thin_border

    # Instructions sheet
    ws2 = wb.create_sheet("Instruções")
    instructions = [
        ("INSTRUÇÕES DE PREENCHIMENTO", True),
        ("", False),
        ("• Campos com * são obrigatórios", False),
        ("• Não altere os nomes das colunas na linha 1", False),
        ("• Data: formato DD/MM/AAAA (ex: 14/03/2026)", False),
        ("• Tipo de Atendimento: Consulta, Ambulatorial, Internação ou Urgência", False),
        ("• Valor Total: use ponto ou vírgula como decimal (ex: 1500.00 ou 1500,00)", False),
        ("• Convênio: deve corresponder a um convênio cadastrado no GlosaGuard", False),
        ("• Procedimentos: preencha apenas se houver. Uma linha por procedimento.", False),
        ("• Se a guia tiver múltiplos procedimentos, repita os dados da guia em cada linha", False),
        ("• Linhas de exemplo podem ser apagadas", False),
    ]
    for row_idx, (text, bold) in enumerate(instructions, 1):
        cell = ws2.cell(row=row_idx, column=1, value=text)
        cell.font = Font(bold=bold, size=11 if bold else 10)
    ws2.column_dimensions["A"].width = 70

    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)

    from fastapi.responses import Response
    return Response(
        content=buf.getvalue(),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={
            "Content-Disposition": 'attachment; filename="GlosaGuard_Template.xlsx"',
            "Content-Length": str(len(buf.getvalue())),
        },
    )


@router.post("/upload-excel", response_model=ExcelUploadResult)
async def upload_excel(
    file: UploadFile = File(...),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Recebe planilha Excel e importa guias."""
    try:
        import openpyxl
    except ImportError:
        raise HTTPException(status_code=500, detail="openpyxl não instalado no servidor.")

    import io, re
    from datetime import datetime

    if not file.filename.lower().endswith((".xlsx", ".xls")):
        raise HTTPException(status_code=400, detail="Arquivo deve ser .xlsx ou .xls")

    content_bytes = await file.read()
    if len(content_bytes) > 10 * 1024 * 1024:
        raise HTTPException(status_code=413, detail="Arquivo maior que 10MB")

    try:
        wb = openpyxl.load_workbook(io.BytesIO(content_bytes), read_only=True, data_only=True)
        ws = wb.active
    except Exception as e:
        raise HTTPException(status_code=422, detail=f"Não foi possível ler o arquivo: {e}")

    logs = []
    guias_salvas = []

    # Read header row
    rows = list(ws.iter_rows(values_only=True))
    if not rows:
        raise HTTPException(status_code=422, detail="Planilha vazia.")

    # Normalize header names
    raw_headers = [str(h).strip().lower().replace(" ", "_").replace("*", "").strip("_") if h else "" for h in rows[0]]
    
    COL_ALIASES = {
        "paciente_nome": ["paciente_nome", "nome_do_paciente", "paciente", "nome"],
        "numero_guia":   ["numero_guia", "nº_da_guia", "n_da_guia", "numero", "guia"],
        "convenio":      ["convenio", "convênio", "plano"],
        "data_atendimento": ["data_atendimento", "data_atendimento_*(dd/mm/aaaa)", "data"],
        "tipo_atendimento": ["tipo_atendimento", "tipo_*(consulta/ambulatorial/internação/urgência)", "tipo"],
        "cid_principal": ["cid_principal", "cid"],
        "valor_total":   ["valor_total", "valor_total_r$", "valor"],
        "numero_autorizacao": ["numero_autorizacao", "nº_autorização", "autorizacao", "autorizacao"],
        "procedimento_codigo":    ["procedimento_codigo", "código_procedimento", "codigo_procedimento"],
        "procedimento_descricao": ["procedimento_descricao", "descrição_procedimento", "descricao_procedimento"],
        "procedimento_valor":     ["procedimento_valor", "valor_procedimento"],
        "procedimento_quantidade":["procedimento_quantidade", "qtd_procedimento", "quantidade"],
    }

    def _find_col(field):
        aliases = COL_ALIASES.get(field, [field])
        for alias in aliases:
            for i, h in enumerate(raw_headers):
                if alias in h or h in alias:
                    return i
        return None

    col_map = {field: _find_col(field) for field in COL_ALIASES}
    
    required = ["paciente_nome", "numero_guia", "data_atendimento", "tipo_atendimento", "cid_principal", "valor_total"]
    missing = [f for f in required if col_map[f] is None]
    if missing:
        raise HTTPException(status_code=422, detail=f"Colunas obrigatórias não encontradas: {missing}. Verifique se está usando o template correto.")

    # Load convenios
    conv_result = await db.execute(select(Convenio).where(Convenio.tenant_id == current_user.tenant_id))
    convenios = conv_result.scalars().all()

    def _match_conv_name(name: str):
        if not name:
            return convenios[0].id if convenios else None
        name_l = name.lower().strip()
        for cv in convenios:
            if cv.nome.lower() in name_l or name_l in cv.nome.lower():
                return cv.id
        return convenios[0].id if convenios else None

    def _parse_date(val):
        if not val:
            return date.today()
        # openpyxl retorna datetime quando celula tem formato de data
        if hasattr(val, 'date') and callable(val.date):
            return val.date()
        if isinstance(val, date):
            return val
        s = str(val).strip()
        # Remover hora se vier junto (ex: "2026-01-14 00:00:00")
        if ' ' in s:
            s = s.split(' ')[0]
        for fmt in ("%d/%m/%Y", "%Y-%m-%d", "%d-%m-%Y", "%d/%m/%y",
                    "%Y-%m-%dT%H:%M:%S", "%d/%m/%Y %H:%M:%S"):
            try:
                return datetime.strptime(s, fmt).date()
            except:
                pass
        return date.today()

    def _parse_decimal(val):
        if val is None:
            return Decimal("0")
        try:
            return Decimal(str(val).replace(",", ".").replace("R$", "").strip() or "0")
        except:
            return Decimal("0")

    def _get(row, field):
        idx = col_map.get(field)
        if idx is None or idx >= len(row):
            return None
        v = row[idx]
        return str(v).strip() if v is not None else None

    # Group rows by numero_guia (multiple rows = multiple procedures)
    guias_dict = {}
    for row_idx, row in enumerate(rows[1:], 2):
        if all(v is None or str(v).strip() == "" for v in row):
            continue  # skip empty rows
        num = _get(row, "numero_guia")
        if not num:
            logs.append({"tipo": "warn", "msg": f"Linha {row_idx}: sem número de guia, ignorada."})
            continue

        if num not in guias_dict:
            guias_dict[num] = {"row": row, "procs": []}

        # Add procedure if present
        proc_cod = _get(row, "procedimento_codigo")
        proc_val = _parse_decimal(_get(row, "procedimento_valor"))
        proc_qty_raw = _get(row, "procedimento_quantidade")
        try:
            proc_qty = int(float(proc_qty_raw)) if proc_qty_raw else 0
        except:
            proc_qty = 0

        if proc_cod and proc_qty > 0:
            guias_dict[num]["procs"].append({
                "codigo": proc_cod,
                "descricao": _get(row, "procedimento_descricao") or proc_cod,
                "valor": proc_val,
                "quantidade": proc_qty,
            })

    logs.append({"tipo": "info", "msg": f"{len(guias_dict)} guia(s) identificada(s) na planilha."})

    for num_guia, data in guias_dict.items():
        row = data["row"]
        try:
            paciente = _get(row, "paciente_nome") or "Beneficiário"
            convenio_nome = _get(row, "convenio") or ""
            cv_id = _match_conv_name(convenio_nome)
            if not cv_id:
                logs.append({"tipo": "warn", "msg": f"Guia {num_guia}: convênio '{convenio_nome}' não encontrado, ignorada."})
                continue

            data_atend = _parse_date(_get(row, "data_atendimento") or row[col_map["data_atendimento"]])
            tipo_raw = (_get(row, "tipo_atendimento") or "AMBULATORIAL").lower().strip()
            tipo = TIPO_MAP_EXCEL.get(tipo_raw, "AMBULATORIAL")
            cid = _get(row, "cid_principal") or "Z99.9"
            valor = _parse_decimal(_get(row, "valor_total"))
            autorizacao = _get(row, "numero_autorizacao") or None

            # Check duplicate
            existing = (await db.execute(
                select(Guia.id).where(
                    Guia.tenant_id == current_user.tenant_id,
                    Guia.numero_guia == num_guia,
                )
            )).scalar_one_or_none()

            if existing:
                logs.append({"tipo": "warn", "msg": f"Guia {num_guia}: já existe no sistema, ignorada."})
                continue

            guia = Guia(
                tenant_id=current_user.tenant_id,
                convenio_id=cv_id,
                numero_guia=num_guia,
                numero_autorizacao=autorizacao,
                paciente_nome=paciente,
                data_atendimento=data_atend,
                tipo_atendimento=_map_tipo(tipo),
                cid_principal=cid,
                valor_total=valor,
                origem=OrigemGuia.MANUAL,
                numero_lote_tiss=f"EXCEL-{file.filename[:20]}",
            )
            db.add(guia)
            await db.flush()

            for p in data["procs"]:
                db.add(Procedimento(
                    guia_id=guia.id,
                    codigo=p["codigo"],
                    descricao=p["descricao"],
                    valor=p["valor"],
                    quantidade=p["quantidade"],
                ))

            guias_salvas.append(guia.id)
            logs.append({"tipo": "ok", "msg": f"Guia {num_guia} — {paciente} importada com sucesso."})

        except Exception as e:
            logs.append({"tipo": "warn", "msg": f"Guia {num_guia}: erro ao processar — {e}"})

    await db.commit()
    logs.append({"tipo": "info", "msg": f"Total: {len(guias_salvas)}/{len(guias_dict)} guia(s) importada(s)."})

    return ExcelUploadResult(
        guias_extraidas=len(guias_dict),
        guias_salvas=len(guias_salvas),
        logs=logs,
        guia_ids=guias_salvas,
    )

@router.get("/{guia_id}", response_model=GuiaDetalhada)
async def obter_guia(
    guia_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return await _get_guia_ou_404(guia_id, current_user.tenant_id, db)



class StatusUpdate(BaseModel):
    status: str


@router.patch("/{guia_id}/status", response_model=GuiaOut)
async def atualizar_status(
    guia_id: uuid.UUID,
    body: StatusUpdate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Atualiza o status de uma guia."""
    # Aceita tanto o valor interno (PENDENTE) quanto o label legível (Pendente / Em revisão)
    _LABEL_MAP = {
        "Pendente":   "PENDENTE",
        "Em revisão": "EM_REVISAO",
        "Em Revisão": "EM_REVISAO",
        "Aprovada":   "APROVADA",
        "Glosada":    "GLOSADA",
        "Recurso":    "RECURSO",
    }
    raw = _LABEL_MAP.get(body.status, body.status)
    guia = await _get_guia_ou_404(guia_id, current_user.tenant_id, db)
    try:
        guia.status = StatusGuia(raw)
    except ValueError:
        raise HTTPException(status_code=400, detail=f"Status inválido: {body.status}")
    await db.commit()
    await db.refresh(guia)
    return guia


class LimparRequest(BaseModel):
    guia_ids: list[uuid.UUID] | None = None  # None = todas


@router.delete("/limpar", status_code=200)
async def limpar_guias(
    body: LimparRequest = LimparRequest(),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Remove guias do tenant. Se guia_ids informado, deleta apenas as selecionadas."""
    tid = current_user.tenant_id

    if body.guia_ids:
        # Apenas as selecionadas (verificando que pertencem ao tenant)
        guia_ids_sub = select(Guia.id).where(
            Guia.tenant_id == tid,
            Guia.id.in_(body.guia_ids),
        )
    else:
        # Todas do tenant
        guia_ids_sub = select(Guia.id).where(Guia.tenant_id == tid)

    analise_ids_sub = select(Analise.id).where(Analise.guia_id.in_(guia_ids_sub))

    # 1. Riscos → 2. Análises → 3. Procedimentos → 4. Guias
    await db.execute(sql_delete(Risco).where(Risco.analise_id.in_(analise_ids_sub)))
    await db.execute(sql_delete(Analise).where(Analise.guia_id.in_(guia_ids_sub)))
    await db.execute(sql_delete(Procedimento).where(Procedimento.guia_id.in_(guia_ids_sub)))
    result = await db.execute(sql_delete(Guia).where(Guia.id.in_(guia_ids_sub)))
    await db.commit()
    return {"ok": True, "deletadas": result.rowcount}


@router.delete("/{guia_id}", status_code=204)
async def deletar_guia(
    guia_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    guia = await _get_guia_ou_404(guia_id, current_user.tenant_id, db)
    await db.delete(guia)
    await db.commit()


@router.post("/upload-tiss", response_model=TissUploadResult)
async def upload_tiss(
    file: UploadFile = File(...),
    convenio_id: uuid.UUID | None = None,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Recebe um arquivo XML TISS, parseia e salva as guias no banco.
    """
    if not file.filename.endswith(".xml"):
        raise HTTPException(status_code=400, detail="Arquivo deve ser .xml")

    content = await file.read()
    if len(content) > MAX_UPLOAD_SIZE:
        raise HTTPException(status_code=413, detail="Arquivo maior que 10MB")

    resultado = parse_tiss(content)

    if not resultado.sucesso or not resultado.guias:
        raise HTTPException(
            status_code=422,
            detail={
                "msg": "Falha ao parsear XML TISS",
                "logs": resultado.logs,
            },
        )

    # Mapear registro_ANS → convenio_id (se não veio na request)
    # Buscar todos os convênios do tenant para fazer o mapeamento
    conv_result = await db.execute(
        select(Convenio).where(Convenio.tenant_id == current_user.tenant_id)
    )
    convenios = conv_result.scalars().all()
    ans_map = {c.registro_ans: c.id for c in convenios if c.registro_ans}

    def _normalizar(s: str) -> str:
        """Remove acentos, pontuação e espaços extras para comparação."""
        import unicodedata, re
        s = unicodedata.normalize("NFD", s)
        s = "".join(c for c in s if unicodedata.category(c) != "Mn")  # remove acentos
        s = re.sub(r"[^a-z0-9 ]", " ", s.lower())
        return re.sub(r"\s+", " ", s).strip()

    # Palavras-chave de cada convênio para match robusto
    KEYWORDS = {
        "bradesco":   ["bradesco"],
        "unimed":     ["unimed"],
        "amil":       ["amil"],
        "sulamerica": ["sulamerica", "sul america", "sulamérica"],
    }

    def _match_convenio(g_registro_ans: str, g_nome_plano: str):
        """Tenta casar a guia com um convênio por registroANS ou nome do plano."""
        # 1. Match exato por registroANS
        if g_registro_ans and g_registro_ans in ans_map:
            return ans_map[g_registro_ans]
        # 2. Match por palavras-chave no nome do plano (sem acento)
        if g_nome_plano:
            nome_norm = _normalizar(g_nome_plano)
            for c in convenios:
                # Tenta keywords fixas do slug
                for kw in KEYWORDS.get(c.slug, [_normalizar(c.nome)]):
                    if kw in nome_norm:
                        return c.id
                # Fallback: nome normalizado do convênio dentro do nome do plano
                if _normalizar(c.nome) in nome_norm:
                    return c.id
        return None

    # ── Auto-criar convênio "Geral" se o tenant não tiver nenhum ──────────────
    convenio_geral_id = None
    if not convenios:
        convenio_geral = Convenio(
            tenant_id=current_user.tenant_id,
            nome="Geral",
            slug="geral",
            registro_ans=None,
            cor="#94a3b8",
            ativo=True,
        )
        db.add(convenio_geral)
        await db.flush()
        convenio_geral_id = convenio_geral.id
        convenios = [convenio_geral]
        resultado.logs.append({"tipo": "info", "msg": "Convênio 'Geral' criado automaticamente (nenhum convênio cadastrado)."})

    lote_num = resultado.lote_info.numero_lote if resultado.lote_info else "IMPORT"
    guias_salvas = []

    for g in resultado.guias:
        # Resolver convênio
        cv_id = convenio_id  # prioridade: parâmetro da request
        if not cv_id:
            cv_id = _match_convenio(g.registro_ans or "", getattr(g, "nome_plano", "") or "")
        if not cv_id:
            # fallback: primeiro convênio do tenant (ou o recém-criado Geral)
            cv_id = convenios[0].id if convenios else None
        if not cv_id:
            resultado.logs.append({"tipo": "warn", "msg": f"Guia {g.numero_guia}: convênio não identificado, ignorada"})
            continue

        # Calcular valor total
        vt = g.valor_total or sum(p.valor * p.quantidade for p in g.procedimentos)

        guia = Guia(
            tenant_id=current_user.tenant_id,
            convenio_id=cv_id,
            numero_guia=g.numero_guia,
            numero_autorizacao=g.numero_autorizacao,
            paciente_nome=g.paciente_nome,
            paciente_carteira=g.paciente_carteira,
            data_atendimento=date.fromisoformat(g.data_atendimento) if g.data_atendimento else date.today(),
            tipo_atendimento=_map_tipo(g.tipo_atendimento),
            cid_principal=g.cid_principal,
            dias_internacao=g.dias_internacao,
            valor_total=vt,
            origem=OrigemGuia.TISS,
            numero_lote_tiss=lote_num,
            registro_ans=g.registro_ans,
        )
        db.add(guia)
        await db.flush()

        for p in g.procedimentos:
            db.add(Procedimento(
                guia_id=guia.id,
                codigo=p.codigo,
                descricao=p.descricao,
                valor=p.valor,
                quantidade=p.quantidade,
            ))

        guias_salvas.append(guia.id)

    await db.commit()

    lote_dict = {}
    if resultado.lote_info:
        lote_dict = {
            "versao": resultado.lote_info.versao,
            "numero_lote": resultado.lote_info.numero_lote,
            "nome_prestador": resultado.lote_info.nome_prestador,
            "data_transacao": resultado.lote_info.data_transacao,
        }

    return TissUploadResult(
        guias_extraidas=len(resultado.guias),
        guias_salvas=len(guias_salvas),
        lote_info=lote_dict,
        logs=resultado.logs,
        guia_ids=guias_salvas,
    )



# ── Helpers ─────────────────────────────────────────────────────────────────────
def _map_tipo(tipo_str: str) -> TipoAtendimento:
    mapping = {
        "INTERNACAO": TipoAtendimento.INTERNACAO,
        "AMBULATORIAL": TipoAtendimento.AMBULATORIAL,
        "URGENCIA": TipoAtendimento.URGENCIA,
        "CONSULTA": TipoAtendimento.CONSULTA,
        # legacy mixed-case
        "Internação": TipoAtendimento.INTERNACAO,
        "Ambulatorial": TipoAtendimento.AMBULATORIAL,
        "Urgência": TipoAtendimento.URGENCIA,
        "Consulta": TipoAtendimento.CONSULTA,
    }
    return mapping.get(tipo_str, TipoAtendimento.AMBULATORIAL)


async def _get_guia_ou_404(
    guia_id: uuid.UUID, tenant_id: uuid.UUID, db: AsyncSession
) -> Guia:
    result = await db.execute(
        select(Guia).where(Guia.id == guia_id, Guia.tenant_id == tenant_id).options(selectinload(Guia.procedimentos))
    )
    g = result.scalar_one_or_none()
    if not g:
        raise HTTPException(status_code=404, detail="Guia não encontrada")
    return g


async def _verificar_convenio(
    convenio_id: uuid.UUID, tenant_id: uuid.UUID, db: AsyncSession
) -> Convenio:
    result = await db.execute(
        select(Convenio).where(
            Convenio.id == convenio_id,
            Convenio.tenant_id == tenant_id,
        )
    )
    c = result.scalar_one_or_none()
    if not c:
        raise HTTPException(status_code=404, detail="Convênio não encontrado")
    return c
