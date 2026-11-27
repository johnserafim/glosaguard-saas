import io
import zipfile
import asyncio
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from zoneinfo import ZoneInfo
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse, Response
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from sqlalchemy.orm import selectinload
from pydantic import BaseModel
import uuid

from app.database import get_db
from app.models.analise import Analise
from app.models.guia import Guia
from app.models.convenio import Convenio
from app.models.user import User
from app.routers.auth import get_current_user
from app.services.pdf_service import gerar_pdf_guia
from app.services.excel_service import gerar_excel

router = APIRouter(prefix="/relatorio", tags=["relatorio"])

# Thread pool dedicado para geração de PDF (CPU-bound)
_PDF_EXECUTOR = ThreadPoolExecutor(max_workers=4, thread_name_prefix="pdf_worker")


async def _gerar_pdf_async(guia, analise, riscos, score, nivel, convenio_nome) -> bytes:
    """Roda gerar_pdf_guia em thread pool para não bloquear o event loop."""
    loop = asyncio.get_event_loop()
    return await loop.run_in_executor(
        _PDF_EXECUTOR,
        gerar_pdf_guia,
        guia, analise, riscos, score, nivel, convenio_nome,
    )


class LoteRequest(BaseModel):
    analise_ids: list[uuid.UUID]


@router.post("/lote")
async def download_lote_pdf(
    req: LoteRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Gera um ZIP com os PDFs de múltiplas análises.
    Limite: 50 análises por request.
    """
    if not req.analise_ids:
        raise HTTPException(status_code=400, detail="Informe pelo menos uma análise")
    if len(req.analise_ids) > 50:
        raise HTTPException(status_code=400, detail="Máximo 50 PDFs por lote")

    # Carregar todas as análises do banco primeiro (sequencial, I/O)
    itens = []
    for analise_id in req.analise_ids:
        try:
            analise, guia, convenio_nome = await _load_analise(analise_id, current_user, db)
            itens.append((analise, guia, convenio_nome))
        except Exception as ex:
            print(f"[LOTE] Erro ao carregar análise {analise_id}: {ex}")
            continue

    if not itens:
        raise HTTPException(status_code=404, detail="Nenhuma análise encontrada")

    # Gerar PDFs em paralelo (CPU-bound, thread pool)
    async def _gerar_item(analise, guia, convenio_nome):
        try:
            pdf_bytes = await _gerar_pdf_async(
                guia=guia,
                analise=analise,
                riscos=analise.riscos,
                score=analise.score,
                nivel=analise.nivel.value,
                convenio_nome=convenio_nome,
            )
            filename = f"GlosaGuard_{guia.numero_guia}_{guia.paciente_nome.replace(' ', '_')[:25]}.pdf"
            return filename, pdf_bytes
        except Exception as ex:
            print(f"[LOTE] Erro ao gerar PDF {guia.numero_guia}: {ex}")
            return None, None

    resultados = await asyncio.gather(*[_gerar_item(a, g, c) for a, g, c in itens])

    zip_buf = io.BytesIO()
    gerados = 0

    with zipfile.ZipFile(zip_buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for filename, pdf_bytes in resultados:
            if filename and pdf_bytes:
                zf.writestr(filename, pdf_bytes)
                gerados += 1

    zip_buf.seek(0)

    if gerados == 0:
        raise HTTPException(status_code=404, detail="Nenhum PDF pôde ser gerado")

    return StreamingResponse(
        zip_buf,
        media_type="application/zip",
        headers={
            "Content-Disposition": f'attachment; filename="GlosaGuard_Lote_{gerados}relatorios.zip"',
        },
    )


@router.get("/excel")
async def exportar_excel(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Exporta todas as guias do tenant em .xlsx com 4 abas:
    Capa | Guias | Análises de Risco | Resumo por Convênio
    """
    tenant_id = current_user.tenant_id

    result = await db.execute(
        select(Guia)
        .where(Guia.tenant_id == tenant_id)
        .order_by(Guia.criado_em.desc())
    )
    guias_orm = result.scalars().all()

    # Carregar nomes dos convênios de uma vez
    conv_result = await db.execute(
        select(Convenio).where(Convenio.tenant_id == tenant_id)
    )
    convenios_map = {c.id: c.nome for c in conv_result.scalars().all()}

    guias_data = [
        {
            "numero_guia":      g.numero_guia,
            "nome_paciente":    g.paciente_nome,
            "convenio_nome":    convenios_map.get(g.convenio_id, "Sem convênio"),
            "tipo_atendimento": g.tipo_atendimento.value if hasattr(g.tipo_atendimento, "value") else str(g.tipo_atendimento or ""),
            "valor_total":      float(g.valor_total or 0),
            "status":           g.status.value if hasattr(g.status, "value") else str(g.status or ""),
            "criado_em":        g.criado_em.isoformat() if g.criado_em else None,
            "atualizado_em":    g.atualizado_em.isoformat() if g.atualizado_em else None,
        }
        for g in guias_orm
    ]

    guia_ids = [g.id for g in guias_orm]
    analises_data = []

    if guia_ids:
        result_a = await db.execute(
            select(Analise)
            .options(selectinload(Analise.riscos))
            .where(Analise.tenant_id == tenant_id)
        )
        analises_orm = result_a.scalars().all()
        guia_map = {g.id: g for g in guias_orm}

        for a in analises_orm:
            guia = guia_map.get(a.guia_id)
            alertas = [
                {
                    "regra_nome": r.regra_nome if hasattr(r, "regra_nome") else getattr(r, "nome", ""),
                    "descricao":  r.descricao if hasattr(r, "descricao") else getattr(r, "mensagem", ""),
                }
                for r in (a.riscos or [])
            ]
            analises_data.append({
                "numero_guia":   guia.numero_guia if guia else "",
                "nome_paciente": guia.paciente_nome if guia else "",
                "nivel_risco":   a.nivel.value if hasattr(a, "nivel") and hasattr(a.nivel, "value") else str(getattr(a, "nivel", "") or ""),
                "status":        a.status.value if hasattr(a.status, "value") else str(a.status or ""),
                "alertas":       alertas,
            })

    # Guias que têm riscos nas análises → valor em risco
    guias_com_risco_ids = set()
    for a in (analises_orm if guia_ids else []):
        if a.riscos:
            guias_com_risco_ids.add(a.guia_id)

    conv_map: dict = {}
    for g in guias_orm:
        nome = convenios_map.get(g.convenio_id, "Sem convênio")
        status = (g.status.value if hasattr(g.status, "value") else str(g.status or "")).upper()
        if nome not in conv_map:
            conv_map[nome] = {"convenio_nome": nome, "total": 0, "aprovadas": 0,
                              "glosadas": 0, "pendentes": 0, "valor_total": 0.0, "valor_risco": 0.0}
        e = conv_map[nome]
        e["total"] += 1
        e["valor_total"] += float(g.valor_total or 0)
        if status == "APROVADA":
            e["aprovadas"] += 1
        elif status == "GLOSADA":
            e["glosadas"] += 1
        else:
            e["pendentes"] += 1
        # Valor em risco = guias que têm ao menos 1 risco na análise
        if g.id in guias_com_risco_ids:
            e["valor_risco"] += float(g.valor_total or 0)

    resumo_convenios = sorted(conv_map.values(), key=lambda x: x["total"], reverse=True)

    tenant_nome = getattr(current_user, "nome_hospital", None) or getattr(current_user, "email", "Hospital")
    user_nome   = getattr(current_user, "nome", None) or tenant_nome
    valor_total_geral = sum(g["valor_total"] for g in guias_data)
    valor_risco_geral = sum(r.get("valor_risco", 0) for r in resumo_convenios)
    xlsx_bytes = gerar_excel(
        guias=guias_data,
        analises=analises_data,
        resumo_convenios=resumo_convenios,
        tenant_nome=tenant_nome,
        user_nome=user_nome,
        valor_total=valor_total_geral,
        valor_risco=valor_risco_geral,
    )

    filename = f"GlosaGuard_{datetime.now(ZoneInfo('America/Sao_Paulo')).strftime('%Y%m%d_%H%M')}.xlsx"
    return Response(
        content=xlsx_bytes,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/{analise_id}")
async def download_pdf_analise(
    analise_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Gera e retorna o PDF de uma análise.
    O PDF é gerado on-demand (não armazenado) — ideal para começar.
    Para produção: considere gerar assíncrono e armazenar no Supabase Storage.
    """
    analise, guia, convenio_nome = await _load_analise(analise_id, current_user, db)

    pdf_bytes = await _gerar_pdf_async(
        guia=guia,
        analise=analise,
        riscos=analise.riscos,
        score=analise.score,
        nivel=analise.nivel.value,
        convenio_nome=convenio_nome,
    )

    filename = f"GlosaGuard_{guia.numero_guia}_{guia.paciente_nome.replace(' ', '_')[:30]}.pdf"
    return StreamingResponse(
        io.BytesIO(pdf_bytes),
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "Content-Length": str(len(pdf_bytes)),
        },
    )




# ── Helper ─────────────────────────────────────────────────────────────────────
async def _load_analise(
    analise_id: uuid.UUID,
    current_user: User,
    db: AsyncSession,
) -> tuple[Analise, Guia, str]:
    result = await db.execute(
        select(Analise)
        .options(selectinload(Analise.riscos))
        .where(
            Analise.id == analise_id,
            Analise.tenant_id == current_user.tenant_id,
        )
    )
    analise = result.scalar_one_or_none()
    if not analise:
        raise HTTPException(status_code=404, detail=f"Análise {analise_id} não encontrada")

    guia_result = await db.execute(select(Guia).options(selectinload(Guia.procedimentos)).where(Guia.id == analise.guia_id))
    guia = guia_result.scalar_one_or_none()
    if not guia:
        raise HTTPException(status_code=404, detail="Guia não encontrada")

    conv_result = await db.execute(select(Convenio).where(Convenio.id == guia.convenio_id))
    convenio = conv_result.scalar_one_or_none()
    convenio_nome = convenio.nome if convenio else "Convênio"

    return analise, guia, convenio_nome
