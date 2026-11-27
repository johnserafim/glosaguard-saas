import uuid
from datetime import datetime
from sqlalchemy import String, DateTime, Boolean, Integer, ForeignKey, Enum as SAEnum, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.dialects.postgresql import UUID, JSONB
from app.database import Base
import enum


class NivelRisco(str, enum.Enum):
    CRITICO = "CRITICO"
    ALTO    = "ALTO"
    MEDIO   = "MEDIO"
    BAIXO   = "BAIXO"


class Regra(Base):
    """
    Regra de análise de glosa. Pode ser global (convenio_id=NULL)
    ou específica de um convênio.

    condicao e condicao_extra são JSONB no formato:
      { "campo": "tipoAtendimento", "operador": "igual", "valor": "Internação" }
    """
    __tablename__ = "regras"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("tenants.id"), nullable=False)
    convenio_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("convenios.id"), nullable=True)

    codigo: Mapped[str] = mapped_column(String(20), nullable=False)   # ex: GL-001, BR-002
    nome: Mapped[str] = mapped_column(String(200), nullable=False)
    descricao: Mapped[str | None] = mapped_column(Text, nullable=True)
    categoria: Mapped[str] = mapped_column(String(80), nullable=False)
    nivel: Mapped[NivelRisco] = mapped_column(SAEnum(NivelRisco, native_enum=False, values_callable=lambda x: [e.value for e in x]), nullable=False)
    mensagem: Mapped[str] = mapped_column(Text, nullable=False)
    peso: Mapped[int] = mapped_column(Integer, default=15)           # contribuição ao score
    ativo: Mapped[bool] = mapped_column(Boolean, default=True)

    # Condições em JSONB — flexível sem migrações para novos campos
    condicao: Mapped[dict] = mapped_column(JSONB, nullable=False)
    condicao_extra: Mapped[dict | None] = mapped_column(JSONB, nullable=True)

    criado_em: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    atualizado_em: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    # ── Relationships ──────────────────────────────────────────────────────────
    convenio: Mapped["Convenio | None"] = relationship("Convenio", back_populates="regras")  # noqa

    @property
    def is_global(self) -> bool:
        return self.convenio_id is None

    def __repr__(self) -> str:
        return f"<Regra {self.codigo} [{self.nivel}]>"
