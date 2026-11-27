from pydantic_settings import BaseSettings
from functools import lru_cache


class Settings(BaseSettings):
    # ── App ───────────────────────────────────────────────────────────────────
    APP_NAME: str = "GlosaGuard API"
    APP_VERSION: str = "4.0.0"
    ENVIRONMENT: str = "development"
    DEBUG: bool = False

    # ── Database ──────────────────────────────────────────────────────────────
    DATABASE_URL: str = "postgresql+asyncpg://postgres:postgres@localhost:5432/glosaguard"

    # ── Supabase (opcionais — só necessários em produção) ─────────────────────
    SUPABASE_URL: str = ""
    SUPABASE_KEY: str = ""
    SUPABASE_SERVICE_KEY: str = ""

    # ── JWT ───────────────────────────────────────────────────────────────────
    SECRET_KEY: str = "dev-secret-key-mude-em-producao-32chars-min"
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60
    REFRESH_TOKEN_EXPIRE_DAYS: int = 7

    # ── Redis / Celery (opcionais — workers async) ────────────────────────────
    REDIS_URL: str = "redis://localhost:6379/0"
    CELERY_BROKER_URL: str = "redis://localhost:6379/0"
    CELERY_RESULT_BACKEND: str = "redis://localhost:6379/1"

    # ── Storage ───────────────────────────────────────────────────────────────
    STORAGE_BUCKET_TISS: str = "tiss-uploads"
    STORAGE_BUCKET_PDF: str = "relatorios-pdf"

    # ── IA (Anthropic) ──────────────────────────────────────────────────────────
    ANTHROPIC_API_KEY: str = ""

    # ── E-mail (Resend) ──────────────────────────────────────────────────────
    RESEND_API_KEY: str = ""
    FROM_EMAIL: str = "noreply@example.com"
    FRONTEND_URL: str = "http://localhost:5173"

    # ── CORS ──────────────────────────────────────────────────────────────────
    CORS_ORIGINS: list[str] = ["http://localhost:3000", "http://localhost:5173"]

    class Config:
        env_file = ".env"
        case_sensitive = True
        extra = "ignore"  # ignora variáveis desconhecidas no .env


@lru_cache()
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
