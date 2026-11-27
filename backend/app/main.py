from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from uvicorn.middleware.proxy_headers import ProxyHeadersMiddleware
from contextlib import asynccontextmanager

from app.config import settings
from app.database import engine, Base
from app.routers import auth, regras, guias, analise, relatorio, seed, convenios, dashboard, anotacoes


# ── Lifespan (startup / shutdown) ─────────────────────────────────────────────
@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup: criar tabelas se não existirem
    # Em produção, use Alembic para migrations
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield
    # Shutdown
    await engine.dispose()


# ── App ────────────────────────────────────────────────────────────────────────
app = FastAPI(
    title=settings.APP_NAME,
    version=settings.APP_VERSION,
    description="""
## GlosaGuard API

Sistema de análise de risco de glosa para faturamento hospitalar.

### Funcionalidades
- **Multi-tenant** — isolamento total por hospital/clínica
- **Rules Engine** — regras globais + específicas por convênio em cascata
- **Upload TISS** — parser XML padrão ANS 3.05.00
- **PDF** — relatórios de análise por guia e em lote (ZIP)
- **JWT Auth** — tokens de acesso + refresh

### Fluxo típico
1. `POST /auth/register` → criar tenant + admin
2. `POST /auth/login` → obter token
3. `POST /guias/upload-tiss` → importar XML
4. `POST /analises/executar` → rodar rules engine
5. `GET /relatorio/{analise_id}` → baixar PDF
""",
    docs_url="/docs",
    redoc_url="/redoc",
    lifespan=lifespan,
)

# ── CORS ──────────────────────────────────────────────────────────────────────
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Garante que o FastAPI respeita HTTPS quando atrás do proxy do Railway
app.add_middleware(ProxyHeadersMiddleware, trusted_hosts="*")

# ── Routers ────────────────────────────────────────────────────────────────────
app.include_router(auth.router)
app.include_router(regras.router)
app.include_router(guias.router)
app.include_router(analise.router)
app.include_router(relatorio.router)
app.include_router(seed.router)
app.include_router(dashboard.router)
app.include_router(convenios.router)
app.include_router(anotacoes.router)


# ── Health check ──────────────────────────────────────────────────────────────
@app.get("/health", tags=["infra"])
async def health():
    return {
        "status": "ok",
        "app": settings.APP_NAME,
        "version": settings.APP_VERSION,
        "env": settings.ENVIRONMENT,
    }


@app.get("/", tags=["infra"])
async def root():
    return {"msg": "GlosaGuard API — /docs para documentação"}
