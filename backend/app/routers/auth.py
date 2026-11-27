from datetime import datetime, timedelta
from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.security import OAuth2PasswordBearer, OAuth2PasswordRequestForm
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from jose import JWTError, jwt
import bcrypt
from pydantic import BaseModel, EmailStr
import uuid

from app.database import get_db
from app.models.user import User
from app.models.tenant import Tenant
from app.config import settings
from app.services.email_service import enviar_confirmacao_cadastro, enviar_reset_senha
from app.rate_limiter import check_rate_limit

router = APIRouter(prefix="/auth", tags=["auth"])

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/auth/login")


# ── Schemas ────────────────────────────────────────────────────────────────────
class TokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int


class UserCreate(BaseModel):
    email: EmailStr
    nome: str
    password: str
    tenant_nome: str    # cria tenant junto com o primeiro usuário
    tenant_cnpj: str | None = None


class UserOut(BaseModel):
    id: uuid.UUID
    email: str
    nome: str
    role: str
    tenant_id: uuid.UUID

    class Config:
        from_attributes = True


# ── Helpers ────────────────────────────────────────────────────────────────────
def _hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def _verify_password(plain: str, hashed: str) -> bool:
    return bcrypt.checkpw(plain.encode("utf-8"), hashed.encode("utf-8"))


def _create_token(data: dict, expires_delta: timedelta) -> str:
    payload = data.copy()
    payload["exp"] = datetime.utcnow() + expires_delta
    return jwt.encode(payload, settings.SECRET_KEY, algorithm=settings.ALGORITHM)


def _make_slug(nome: str) -> str:
    import re
    return re.sub(r"[^a-z0-9]+", "-", nome.lower()).strip("-")


# ── Dependency: current user ───────────────────────────────────────────────────
async def get_current_user(
    token: str = Depends(oauth2_scheme),
    db: AsyncSession = Depends(get_db),
) -> User:
    credentials_exc = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Token inválido ou expirado",
        headers={"WWW-Authenticate": "Bearer"},
    )
    try:
        payload = jwt.decode(token, settings.SECRET_KEY, algorithms=[settings.ALGORITHM])
        user_id: str = payload.get("sub")
        if not user_id:
            raise credentials_exc
    except JWTError:
        raise credentials_exc

    result = await db.execute(select(User).where(User.id == uuid.UUID(user_id)))
    user = result.scalar_one_or_none()
    if not user or not user.ativo:
        raise credentials_exc
    return user


# ── Endpoints ──────────────────────────────────────────────────────────────────
@router.post("/register", response_model=UserOut, status_code=201)
async def register(request: Request, data: UserCreate, db: AsyncSession = Depends(get_db)):
    check_rate_limit(request, limite=10, janela_segundos=60, endpoint="register")
    """Cria tenant + primeiro usuário admin."""
    # Verificar e-mail único
    existing = await db.execute(select(User).where(User.email == data.email))
    if existing.scalar_one_or_none():
        raise HTTPException(status_code=400, detail="E-mail já cadastrado")

    # Criar tenant
    slug = _make_slug(data.tenant_nome)
    # Garantir slug único
    check = await db.execute(select(Tenant).where(Tenant.slug == slug))
    if check.scalar_one_or_none():
        slug = f"{slug}-{uuid.uuid4().hex[:6]}"

    tenant = Tenant(
        nome=data.tenant_nome,
        cnpj=data.tenant_cnpj or None,  # string vazia → NULL
        slug=slug,
        plano="free",
    )
    db.add(tenant)
    await db.flush()  # pega o id

    # Criar usuário admin
    user = User(
        tenant_id=tenant.id,
        email=data.email,
        nome=data.nome,
        hashed_password=_hash_password(data.password),
        role="admin",
    )
    # Usuário começa inativo até confirmar e-mail
    user.ativo = False
    db.add(user)
    await db.commit()
    await db.refresh(user)

    # Gerar token de confirmação (24h)
    confirm_token = _create_token(
        {"sub": str(user.id), "type": "confirm_email"},
        timedelta(hours=24),
    )
    # Enviar e-mail de confirmação
    await enviar_confirmacao_cadastro(user.email, user.nome, confirm_token)

    return user


@router.post("/login", response_model=TokenResponse)
async def login(
    request: Request,
    form: OAuth2PasswordRequestForm = Depends(),
    db: AsyncSession = Depends(get_db),
):
    check_rate_limit(request, limite=5, janela_segundos=60, endpoint="login")
    result = await db.execute(select(User).where(User.email == form.username))
    user = result.scalar_one_or_none()
    if not user or not _verify_password(form.password, user.hashed_password):
        raise HTTPException(status_code=401, detail="Credenciais inválidas")
    if not user.ativo:
        raise HTTPException(status_code=403, detail="Conta não confirmada. Verifique seu e-mail e clique no link de confirmação.")

    # Atualizar último login
    user.ultimo_login = datetime.utcnow()
    await db.commit()

    access_token = _create_token(
        {"sub": str(user.id), "tenant": str(user.tenant_id), "role": user.role},
        timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES),
    )
    refresh_token = _create_token(
        {"sub": str(user.id), "type": "refresh"},
        timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS),
    )
    return TokenResponse(
        access_token=access_token,
        refresh_token=refresh_token,
        expires_in=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
    )


@router.get("/me", response_model=UserOut)
async def me(current_user: User = Depends(get_current_user)):
    return current_user


@router.post("/refresh", response_model=TokenResponse)
async def refresh(refresh_token: str, db: AsyncSession = Depends(get_db)):
    try:
        payload = jwt.decode(refresh_token, settings.SECRET_KEY, algorithms=[settings.ALGORITHM])
        if payload.get("type") != "refresh":
            raise HTTPException(status_code=401, detail="Token inválido")
        user_id = payload.get("sub")
    except JWTError:
        raise HTTPException(status_code=401, detail="Refresh token expirado")

    result = await db.execute(select(User).where(User.id == uuid.UUID(user_id)))
    user = result.scalar_one_or_none()
    if not user:
        raise HTTPException(status_code=401, detail="Usuário não encontrado")

    access_token = _create_token(
        {"sub": str(user.id), "tenant": str(user.tenant_id), "role": user.role},
        timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES),
    )
    new_refresh = _create_token(
        {"sub": str(user.id), "type": "refresh"},
        timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS),
    )
    return TokenResponse(
        access_token=access_token,
        refresh_token=new_refresh,
        expires_in=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
    )


class ResetRequest(BaseModel):
    email: str


class NewPasswordRequest(BaseModel):
    token: str
    new_password: str


@router.post("/confirm-email", status_code=200)
async def confirm_email(token: str, db: AsyncSession = Depends(get_db)):
    """Confirma o e-mail do usuário via token."""
    try:
        payload = jwt.decode(token, settings.SECRET_KEY, algorithms=[settings.ALGORITHM])
        if payload.get("type") != "confirm_email":
            raise HTTPException(status_code=400, detail="Token inválido")
        user_id = payload.get("sub")
    except JWTError:
        raise HTTPException(status_code=400, detail="Token expirado ou inválido")

    result = await db.execute(select(User).where(User.id == uuid.UUID(user_id)))
    user = result.scalar_one_or_none()
    if not user:
        raise HTTPException(status_code=404, detail="Usuário não encontrado")

    user.ativo = True
    await db.commit()
    return {"ok": True, "msg": "E-mail confirmado com sucesso! Você já pode fazer login."}


@router.post("/resend-confirmation", status_code=200)
async def resend_confirmation(
    request: Request,
    req: ResetRequest,          # reutiliza o schema {email}
    db: AsyncSession = Depends(get_db),
):
    """Reenvia o e-mail de confirmação — sempre retorna 200 por segurança."""
    check_rate_limit(request, limite=3, janela_segundos=300, endpoint="resend-confirmation")
    result = await db.execute(select(User).where(User.email == req.email))
    user = result.scalar_one_or_none()
    if user and not user.ativo:
        confirm_token = _create_token(
            {"sub": str(user.id), "type": "confirm_email"},
            timedelta(hours=24),
        )
        await enviar_confirmacao_cadastro(user.email, user.nome, confirm_token)
    return {"ok": True, "msg": "Se o e-mail estiver pendente de confirmação, as instruções foram reenviadas."}


@router.post("/reset-password", status_code=200)
async def reset_password(
    request: Request,
    req: ResetRequest,
    db: AsyncSession = Depends(get_db),
):
    """Solicita redefinição de senha — sempre retorna 200 por segurança."""
    check_rate_limit(request, limite=3, janela_segundos=60, endpoint="reset-password")
    result = await db.execute(select(User).where(User.email == req.email))
    user = result.scalar_one_or_none()

    if user:
        reset_token = _create_token(
            {"sub": str(user.id), "type": "reset"},
            timedelta(hours=1),
        )
        await enviar_reset_senha(user.email, user.nome, reset_token)

    return {"ok": True, "msg": "Se o e-mail estiver cadastrado, as instruções foram enviadas."}


@router.post("/new-password", status_code=200)
async def new_password(req: NewPasswordRequest, db: AsyncSession = Depends(get_db)):
    """Define nova senha via token de reset."""
    try:
        payload = jwt.decode(req.token, settings.SECRET_KEY, algorithms=[settings.ALGORITHM])
        if payload.get("type") != "reset":
            raise HTTPException(status_code=400, detail="Token inválido")
        user_id = payload.get("sub")
    except JWTError:
        raise HTTPException(status_code=400, detail="Token expirado ou inválido")

    result = await db.execute(select(User).where(User.id == uuid.UUID(user_id)))
    user = result.scalar_one_or_none()
    if not user:
        raise HTTPException(status_code=404, detail="Usuário não encontrado")

    user.hashed_password = _hash_password(req.new_password)
    await db.commit()
    return {"ok": True, "msg": "Senha redefinida com sucesso!"}
