"""
app/routers/anotacoes.py
CRUD de anotações por guia — GlosaGuard
"""
import uuid
from datetime import datetime
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from pydantic import BaseModel, Field
from typing import Optional

from app.database import get_db
from app.models.anotacao import Anotacao, TipoAnotacao
from app.models.guia import Guia
from app.models.user import User
from app.routers.auth import get_current_user

router = APIRouter(prefix="/anotacoes", tags=["anotacoes"])


# ── Schemas ────────────────────────────────────────────────────────────────────

class AnotacaoCreate(BaseModel):
    guia_id: uuid.UUID
    tipo: TipoAnotacao = TipoAnotacao.OBSERVACAO
    texto: str = Field(..., min_length=1, max_length=2000)


class AnotacaoUpdate(BaseModel):
    tipo: Optional[TipoAnotacao] = None
    texto: Optional[str] = Field(None, min_length=1, max_length=2000)


def _serialize(a: Anotacao) -> dict:
    return {
        "id":           str(a.id),
        "guia_id":      str(a.guia_id),
        "tipo":         a.tipo.value if hasattr(a.tipo, "value") else str(a.tipo),
        "texto":        a.texto,
        "autor_nome":   a.autor_nome or "Usuário",
        "criado_em":    a.criado_em.isoformat() if a.criado_em else None,
        "atualizado_em":a.atualizado_em.isoformat() if a.atualizado_em else None,
    }


# ── Endpoints ──────────────────────────────────────────────────────────────────

@router.get("/todas")
async def listar_todas(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Retorna todas as anotações do tenant, agrupadas por guia_id."""
    result = await db.execute(
        select(Anotacao)
        .where(Anotacao.tenant_id == current_user.tenant_id)
        .order_by(Anotacao.criado_em.desc())
    )
    anotacoes = result.scalars().all()

    # Agrupar por guia_id
    grupos = {}
    for a in anotacoes:
        gid = str(a.guia_id)
        if gid not in grupos:
            grupos[gid] = []
        grupos[gid].append({
            "id": str(a.id),
            "guia_id": str(a.guia_id),
            "tipo": a.tipo.value if hasattr(a.tipo, "value") else str(a.tipo),
            "texto": a.texto,
            "autor_nome": a.autor_nome,
            "criado_em": a.criado_em.isoformat() if a.criado_em else None,
            "atualizado_em": a.atualizado_em.isoformat() if a.atualizado_em else None,
        })
    return grupos


@router.get("/guia/{guia_id}")
async def listar_por_guia(
    guia_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Lista todas as anotações de uma guia, ordenadas da mais recente para a mais antiga."""
    # Valida que a guia pertence ao tenant
    guia = (await db.execute(
        select(Guia).where(Guia.id == guia_id, Guia.tenant_id == current_user.tenant_id)
    )).scalar_one_or_none()
    if not guia:
        raise HTTPException(status_code=404, detail="Guia não encontrada")

    rows = (await db.execute(
        select(Anotacao)
        .where(Anotacao.guia_id == guia_id, Anotacao.tenant_id == current_user.tenant_id)
        .order_by(Anotacao.criado_em.desc())
    )).scalars().all()

    return [_serialize(a) for a in rows]


@router.post("", status_code=201)
async def criar(
    body: AnotacaoCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Cria uma nova anotação para a guia informada."""
    guia = (await db.execute(
        select(Guia).where(Guia.id == body.guia_id, Guia.tenant_id == current_user.tenant_id)
    )).scalar_one_or_none()
    if not guia:
        raise HTTPException(status_code=404, detail="Guia não encontrada")

    anotacao = Anotacao(
        tenant_id  = current_user.tenant_id,
        guia_id    = body.guia_id,
        user_id    = current_user.id,
        tipo       = body.tipo,
        texto      = body.texto.strip(),
        autor_nome = getattr(current_user, "nome", None) or current_user.email,
        criado_em  = datetime.utcnow(),
        atualizado_em = datetime.utcnow(),
    )
    db.add(anotacao)
    await db.commit()
    await db.refresh(anotacao)
    return _serialize(anotacao)


@router.put("/{anotacao_id}")
async def atualizar(
    anotacao_id: uuid.UUID,
    body: AnotacaoUpdate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Edita texto e/ou tipo de uma anotação. Só o autor ou admin podem editar."""
    anotacao = (await db.execute(
        select(Anotacao).where(
            Anotacao.id == anotacao_id,
            Anotacao.tenant_id == current_user.tenant_id,
        )
    )).scalar_one_or_none()
    if not anotacao:
        raise HTTPException(status_code=404, detail="Anotação não encontrada")

    # Somente o autor pode editar
    if anotacao.user_id != current_user.id:
        raise HTTPException(status_code=403, detail="Sem permissão para editar esta anotação")

    if body.texto is not None:
        anotacao.texto = body.texto.strip()
    if body.tipo is not None:
        anotacao.tipo = body.tipo
    anotacao.atualizado_em = datetime.utcnow()

    await db.commit()
    await db.refresh(anotacao)
    return _serialize(anotacao)


@router.delete("/{anotacao_id}", status_code=204)
async def deletar(
    anotacao_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Remove uma anotação. Só o autor pode deletar."""
    anotacao = (await db.execute(
        select(Anotacao).where(
            Anotacao.id == anotacao_id,
            Anotacao.tenant_id == current_user.tenant_id,
        )
    )).scalar_one_or_none()
    if not anotacao:
        raise HTTPException(status_code=404, detail="Anotação não encontrada")

    if anotacao.user_id != current_user.id:
        raise HTTPException(status_code=403, detail="Sem permissão para excluir esta anotação")

    await db.delete(anotacao)
    await db.commit()
    return None
