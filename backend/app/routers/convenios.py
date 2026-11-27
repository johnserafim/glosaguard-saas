from fastapi import APIRouter, Depends, HTTPException, UploadFile, File
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from pydantic import BaseModel
import uuid

from app.database import get_db
from app.models.convenio import Convenio
from app.models.user import User
from app.routers.auth import get_current_user

router = APIRouter(prefix="/convenios", tags=["convenios"])


class ConvenioOut(BaseModel):
    id: uuid.UUID
    nome: str
    slug: str
    registro_ans: str | None
    cor: str
    ativo: bool

    class Config:
        from_attributes = True


class ConvenioCreate(BaseModel):
    nome: str
    slug: str
    registro_ans: str | None = None
    cor: str = "#94a3b8"


@router.get("/", response_model=list[ConvenioOut])
async def listar_convenios(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    result = await db.execute(
        select(Convenio)
        .where(Convenio.tenant_id == current_user.tenant_id, Convenio.ativo == True)
        .order_by(Convenio.nome)
    )
    return result.scalars().all()


@router.post("/", response_model=ConvenioOut, status_code=201)
async def criar_convenio(
    data: ConvenioCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    convenio = Convenio(
        tenant_id=current_user.tenant_id,
        nome=data.nome,
        slug=data.slug,
        registro_ans=data.registro_ans,
        cor=data.cor,
        ativo=True,
    )
    db.add(convenio)
    await db.commit()
    await db.refresh(convenio)
    return convenio


@router.post("/{convenio_id}/analisar-contrato")
async def analisar_contrato(
    convenio_id: uuid.UUID,
    file: UploadFile = File(...),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Analisa um contrato PDF usando IA e retorna regras sugeridas.
    As regras NÃO são salvas automaticamente — o usuário revisa e confirma.
    """
    from app.services.contrato_service import analisar_contrato_pdf

    # Verificar convênio
    result = await db.execute(
        select(Convenio).where(
            Convenio.id == convenio_id,
            Convenio.tenant_id == current_user.tenant_id,
        )
    )
    convenio = result.scalar_one_or_none()
    if not convenio:
        raise HTTPException(status_code=404, detail="Convênio não encontrado")

    # Validar tipo do arquivo
    if not file.filename.lower().endswith(".pdf"):
        raise HTTPException(status_code=422, detail="Apenas arquivos PDF são aceitos")

    # Limite de tamanho: 20MB
    pdf_bytes = await file.read()
    if len(pdf_bytes) > 20 * 1024 * 1024:
        raise HTTPException(status_code=422, detail="Arquivo muito grande. Máximo 20MB.")

    try:
        resultado = await analisar_contrato_pdf(
            pdf_bytes=pdf_bytes,
            convenio_nome=convenio.nome,
            convenio_slug=convenio.slug,
        )
    except ValueError as e:
        raise HTTPException(status_code=500, detail=str(e))
    except Exception as e:
        import traceback
        traceback.print_exc()
        raise HTTPException(status_code=500, detail=f"Erro na análise: {str(e)}")

    return {
        "convenio_id": str(convenio_id),
        "convenio_nome": convenio.nome,
        **resultado,
    }


@router.delete("/{convenio_id}", status_code=204)
async def deletar_convenio(
    convenio_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    result = await db.execute(
        select(Convenio).where(
            Convenio.id == convenio_id,
            Convenio.tenant_id == current_user.tenant_id,
        )
    )
    obj = result.scalar_one_or_none()
    if not obj:
        raise HTTPException(status_code=404, detail="Convênio não encontrado")
    obj.ativo = False
    await db.commit()
