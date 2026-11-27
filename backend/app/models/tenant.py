import uuid
from datetime import datetime
from sqlalchemy import String, DateTime, Boolean, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.dialects.postgresql import UUID
from app.database import Base


class Tenant(Base):
    """
    Representa um hospital, clínica ou grupo médico.
    Toda entidade do sistema possui tenant_id para isolamento total.
    """
    __tablename__ = "tenants"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    nome: Mapped[str] = mapped_column(String(200), nullable=False)
    cnpj: Mapped[str | None] = mapped_column(String(18), unique=True, nullable=True)
    slug: Mapped[str] = mapped_column(String(100), unique=True, nullable=False)
    plano: Mapped[str] = mapped_column(String(30), default="free")  # free|pro|enterprise
    ativo: Mapped[bool] = mapped_column(Boolean, default=True)
    criado_em: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    atualizado_em: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.utcnow, onupdate=datetime.utcnow
    )

    # ── Relationships ──────────────────────────────────────────────────────────
    usuarios: Mapped[list["User"]] = relationship("User", back_populates="tenant", lazy="selectin")  # noqa
    convenios: Mapped[list["Convenio"]] = relationship("Convenio", back_populates="tenant", lazy="selectin")  # noqa
    guias: Mapped[list["Guia"]] = relationship("Guia", back_populates="tenant")  # noqa

    def __repr__(self) -> str:
        return f"<Tenant {self.slug}>"
