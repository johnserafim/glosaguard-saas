import uuid
from datetime import datetime
from sqlalchemy import String, DateTime, Boolean, ForeignKey
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.dialects.postgresql import UUID
from app.database import Base


class Convenio(Base):
    __tablename__ = "convenios"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("tenants.id"), nullable=False)
    nome: Mapped[str] = mapped_column(String(200), nullable=False)
    slug: Mapped[str] = mapped_column(String(60), nullable=False)   # ex: "bradesco", "unimed"
    registro_ans: Mapped[str | None] = mapped_column(String(20), nullable=True)
    cor: Mapped[str] = mapped_column(String(10), default="#94a3b8")  # hex para UI
    ativo: Mapped[bool] = mapped_column(Boolean, default=True)
    criado_em: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    # ── Relationships ──────────────────────────────────────────────────────────
    tenant: Mapped["Tenant"] = relationship("Tenant", back_populates="convenios")  # noqa
    regras: Mapped[list["Regra"]] = relationship("Regra", back_populates="convenio", lazy="selectin")  # noqa

    def __repr__(self) -> str:
        return f"<Convenio {self.nome}>"
