from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from pydantic import BaseModel
from datetime import datetime
import uuid

from app.database import get_db
from app.models.guia import Guia
from app.models.regra import Regra
from app.models.analise import Analise, Risco, StatusAnalise, NivelAnalise
from app.models.convenio import Convenio
from app.models.user import User
from app.routers.auth import get_current_user
from app.services.rules_engine import (
    analisar_guia, guia_orm_to_dto, regras_orm_to_dto
)

router = APIRouter(prefix="/analises", tags=["analises"])


# ── Schemas ────────────────────────────────────────────────────────────────────
class ExecutarAnaliseRequest(BaseModel):
    guia_ids: list[uuid.UUID]


class RiscoOut(BaseModel):
    id: uuid.UUID
    codigo_regra: str
    nome_regra: str
    categoria: str
    nivel: str
    mensagem: str
    peso: int
    origem: str

    class Config:
        from_attributes = True


class AnaliseOut(BaseModel):
    id: uuid.UUID
    guia_id: uuid.UUID
    score: int
    nivel: str
    status: str
    total_regras_aplicadas: int
    executado_em: datetime | None
    riscos: list[RiscoOut]

    class Config:
        from_attributes = True
        use_enum_values = True


class AnaliseResumo(BaseModel):
    total_guias: int
    total_riscos: int
    guias_com_risco: int
    criticos: int
    valor_em_risco: float
    analises: list[AnaliseOut]


# ── Endpoints ──────────────────────────────────────────────────────────────────
@router.post("/executar", response_model=AnaliseResumo)
async def executar_analise(
    req: ExecutarAnaliseRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Executa o rules engine nas guias informadas.
    Cria ou atualiza o registro de Analise para cada guia.
    Retorna o resumo completo com todos os riscos detectados.
    """
    if not req.guia_ids:
        raise HTTPException(status_code=400, detail="Informe pelo menos uma guia")
    if len(req.guia_ids) > 200:
        raise HTTPException(status_code=400, detail="Máximo 200 guias por análise")

    # ── Carregar guias ─────────────────────────────────────────────────────────
    guias_result = await db.execute(
        select(Guia).where(
            Guia.id.in_(req.guia_ids),
            Guia.tenant_id == current_user.tenant_id,
        )
    )
    guias = guias_result.scalars().all()
    if not guias:
        raise HTTPException(status_code=404, detail="Nenhuma guia encontrada")

    # ── Carregar regras do tenant ──────────────────────────────────────────────
    regras_result = await db.execute(
        select(Regra).where(
            Regra.tenant_id == current_user.tenant_id,
            Regra.ativo == True,
        )
    )
    regras_orm = regras_result.scalars().all()

    # Mapa convenio_id → nome (para o engine saber a origem das regras)
    convs_result = await db.execute(
        select(Convenio).where(Convenio.tenant_id == current_user.tenant_id)
    )
    convenios_map = {str(c.id): c.nome for c in convs_result.scalars().all()}

    regras_dto = regras_orm_to_dto(regras_orm, convenios_map)

    # ── Executar engine para cada guia ────────────────────────────────────────
    analises_out = []
    total_riscos = 0
    guias_com_risco = 0
    criticos = 0
    valor_em_risco = 0.0

    for guia in guias:
        guia_dto = guia_orm_to_dto(guia)
        resultado = analisar_guia(guia_dto, regras_dto)

        # Criar ou atualizar Analise
        analise_result = await db.execute(
            select(Analise).where(Analise.guia_id == guia.id)
            .order_by(Analise.criado_em.desc())
            .limit(1)
        )
        analise = analise_result.scalar_one_or_none()

        if analise:
            # Limpar riscos anteriores
            for r in list(analise.riscos):
                await db.delete(r)
            await db.flush()
        else:
            analise = Analise(
                tenant_id=current_user.tenant_id,
                guia_id=guia.id,
                executado_por_id=current_user.id,
            )
            db.add(analise)
            await db.flush()

        analise.score = resultado.score
        analise.nivel = NivelAnalise(resultado.nivel)
        analise.status = StatusAnalise.CONCLUIDA
        analise.total_regras_aplicadas = resultado.total_regras_aplicadas
        analise.executado_em = datetime.utcnow()

        # Buscar IDs das regras para o snapshot
        regra_codigo_map = {r.codigo: r.id for r in regras_orm}

        for risco_dto in resultado.riscos:
            regra_id = regra_codigo_map.get(risco_dto.codigo_regra)
            if not regra_id:
                continue
            risco = Risco(
                analise_id=analise.id,
                regra_id=regra_id,
                codigo_regra=risco_dto.codigo_regra,
                nome_regra=risco_dto.nome,
                categoria=risco_dto.categoria,
                nivel=NivelAnalise(risco_dto.nivel),
                mensagem=risco_dto.mensagem,
                peso=risco_dto.peso,
                origem=risco_dto.origem,
            )
            db.add(risco)

        await db.flush()
        await db.refresh(analise)

        # Acumular estatísticas
        n_riscos = len(resultado.riscos)
        total_riscos += n_riscos
        if n_riscos > 0:
            guias_com_risco += 1
            valor_em_risco += float(guia.valor_total)
        if resultado.nivel == "CRITICO":
            criticos += 1

        analises_out.append(analise)

    await db.commit()

    return AnaliseResumo(
        total_guias=len(guias),
        total_riscos=total_riscos,
        guias_com_risco=guias_com_risco,
        criticos=criticos,
        valor_em_risco=valor_em_risco,
        analises=[AnaliseOut.model_validate(a) for a in analises_out],
    )


@router.get("/recentes", response_model=list[AnaliseOut])
async def analises_recentes(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Retorna a análise mais recente de cada guia do tenant."""
    from sqlalchemy import func

    # Subquery: última análise por guia
    ultima_por_guia = (
        select(
            Analise.guia_id,
            func.max(Analise.criado_em).label("max_criado"),
        )
        .where(Analise.tenant_id == current_user.tenant_id)
        .group_by(Analise.guia_id)
        .subquery()
    )

    from sqlalchemy.orm import selectinload
    result = await db.execute(
        select(Analise)
        .options(selectinload(Analise.riscos))
        .join(
            ultima_por_guia,
            (Analise.guia_id == ultima_por_guia.c.guia_id) &
            (Analise.criado_em == ultima_por_guia.c.max_criado),
        )
        .where(Analise.tenant_id == current_user.tenant_id)
        .order_by(Analise.criado_em.desc())
    )
    return result.scalars().all()


@router.get("/{analise_id}", response_model=AnaliseOut)
async def obter_analise(
    analise_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    result = await db.execute(
        select(Analise).where(
            Analise.id == analise_id,
            Analise.tenant_id == current_user.tenant_id,
        )
    )
    analise = result.scalar_one_or_none()
    if not analise:
        raise HTTPException(status_code=404, detail="Análise não encontrada")
    return analise


@router.get("/guia/{guia_id}", response_model=list[AnaliseOut])
async def historico_analises_guia(
    guia_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Histórico de todas as análises de uma guia (mais recente primeiro)."""
    result = await db.execute(
        select(Analise).where(
            Analise.guia_id == guia_id,
            Analise.tenant_id == current_user.tenant_id,
        ).order_by(Analise.criado_em.desc())
    )
    return result.scalars().all()
