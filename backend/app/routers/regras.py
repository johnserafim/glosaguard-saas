from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from pydantic import BaseModel
from typing import Any
import uuid

from app.database import get_db
from app.models.regra import Regra, NivelRisco
from app.models.user import User
from app.routers.auth import get_current_user

router = APIRouter(prefix="/regras", tags=["regras"])


# ── Schemas ────────────────────────────────────────────────────────────────────
class CondicaoSchema(BaseModel):
    campo: str
    operador: str
    valor: Any = None


class RegraCreate(BaseModel):
    codigo: str
    nome: str
    descricao: str | None = None
    categoria: str
    nivel: NivelRisco
    mensagem: str
    peso: int = 15
    ativo: bool = True
    condicao: CondicaoSchema
    condicao_extra: CondicaoSchema | None = None
    convenio_id: uuid.UUID | None = None   # None = global


class RegraUpdate(RegraCreate):
    pass


class RegraOut(BaseModel):
    id: uuid.UUID
    codigo: str
    nome: str
    descricao: str | None
    categoria: str
    nivel: str
    mensagem: str
    peso: int
    ativo: bool
    condicao: dict
    condicao_extra: dict | None
    convenio_id: uuid.UUID | None

    class Config:
        from_attributes = True


# ── Endpoints ──────────────────────────────────────────────────────────────────
@router.get("/", response_model=list[RegraOut])
async def listar_regras(
    convenio_id: uuid.UUID | None = None,
    apenas_ativas: bool = False,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Lista regras do tenant.
    - convenio_id=None → retorna globais + todas os convênios
    - convenio_id=<id> → retorna globais + específicas do convênio
    """
    q = select(Regra).where(Regra.tenant_id == current_user.tenant_id)

    if convenio_id is not None:
        q = q.where((Regra.convenio_id == convenio_id) | (Regra.convenio_id == None))
    if apenas_ativas:
        q = q.where(Regra.ativo == True)

    q = q.order_by(Regra.convenio_id.nullsfirst(), Regra.codigo)
    result = await db.execute(q)
    return result.scalars().all()


@router.post("/", response_model=RegraOut, status_code=201)
async def criar_regra(
    data: RegraCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    # Verificar código único no tenant
    existing = await db.execute(
        select(Regra).where(
            Regra.tenant_id == current_user.tenant_id,
            Regra.codigo == data.codigo,
        )
    )
    if existing.scalar_one_or_none():
        raise HTTPException(status_code=400, detail=f"Código '{data.codigo}' já existe")

    regra = Regra(
        tenant_id=current_user.tenant_id,
        **data.model_dump(exclude_none=False),
        condicao=data.condicao.model_dump(),
        condicao_extra=data.condicao_extra.model_dump() if data.condicao_extra else None,
    )
    # fix: re-assign depois do dump
    regra.condicao = data.condicao.model_dump()
    regra.condicao_extra = data.condicao_extra.model_dump() if data.condicao_extra else None
    db.add(regra)
    await db.commit()
    await db.refresh(regra)
    return regra


@router.get("/{regra_id}", response_model=RegraOut)
async def obter_regra(
    regra_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    r = await _get_regra_ou_404(regra_id, current_user.tenant_id, db)
    return r


@router.put("/{regra_id}", response_model=RegraOut)
async def atualizar_regra(
    regra_id: uuid.UUID,
    data: RegraUpdate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    r = await _get_regra_ou_404(regra_id, current_user.tenant_id, db)
    for k, v in data.model_dump(exclude={"condicao", "condicao_extra"}).items():
        setattr(r, k, v)
    r.condicao = data.condicao.model_dump()
    r.condicao_extra = data.condicao_extra.model_dump() if data.condicao_extra else None
    await db.commit()
    await db.refresh(r)
    return r


@router.patch("/{regra_id}/toggle", response_model=RegraOut)
async def toggle_regra(
    regra_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    r = await _get_regra_ou_404(regra_id, current_user.tenant_id, db)
    r.ativo = not r.ativo
    await db.commit()
    await db.refresh(r)
    return r


@router.delete("/{regra_id}", status_code=204)
async def deletar_regra(
    regra_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    r = await _get_regra_ou_404(regra_id, current_user.tenant_id, db)
    await db.delete(r)
    await db.commit()


# ── Helper ─────────────────────────────────────────────────────────────────────
async def _get_regra_ou_404(
    regra_id: uuid.UUID,
    tenant_id: uuid.UUID,
    db: AsyncSession,
) -> Regra:
    result = await db.execute(
        select(Regra).where(Regra.id == regra_id, Regra.tenant_id == tenant_id)
    )
    r = result.scalar_one_or_none()
    if not r:
        raise HTTPException(status_code=404, detail="Regra não encontrada")
    return r
