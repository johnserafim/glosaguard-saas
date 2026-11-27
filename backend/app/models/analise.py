import uuid
from datetime import datetime
from sqlalchemy import String, DateTime, Integer, ForeignKey, Text, Enum as SAEnum
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.dialects.postgresql import UUID
from app.database import Base
import enum


class NivelAnalise(str, enum.Enum):
    CRITICO = "CRITICO"
    ALTO    = "ALTO"
    MEDIO   = "MEDIO"
    BAIXO   = "BAIXO"


class StatusAnalise(str, enum.Enum):
    PENDENTE    = "pendente"
    PROCESSANDO = "processando"
    CONCLUIDA   = "concluida"
    ERRO        = "erro"


class Analise(Base):
    """
    Resultado da execução do rules engine para uma guia.
    Uma guia pode ter múltiplas análises ao longo do tempo (re-análise).
    """
    __tablename__ = "analises"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("tenants.id"), nullable=False, index=True)
    guia_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("guias.id"), nullable=False, index=True)
    executado_por_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=True)

    score: Mapped[int] = mapped_column(Integer, default=0)              # 0–100
    nivel: Mapped[NivelAnalise] = mapped_column(SAEnum(NivelAnalise, native_enum=False, values_callable=lambda x: [e.value for e in x]), nullable=False, default=NivelAnalise.BAIXO)
    status: Mapped[StatusAnalise] = mapped_column(SAEnum(StatusAnalise, native_enum=False, values_callable=lambda x: [e.value for e in x]), default=StatusAnalise.PENDENTE)
    total_regras_aplicadas: Mapped[int] = mapped_column(Integer, default=0)
    pdf_path: Mapped[str | None] = mapped_column(String(500), nullable=True)  # path no storage
    erro_msg: Mapped[str | None] = mapped_column(Text, nullable=True)

    executado_em: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    criado_em: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    # ── Relationships ──────────────────────────────────────────────────────────
    guia: Mapped["Guia"] = relationship("Guia", back_populates="analises")  # noqa
    riscos: Mapped[list["Risco"]] = relationship(
        "Risco", back_populates="analise",
        cascade="all, delete-orphan", lazy="selectin",
        order_by="Risco.peso.desc()"
    )

    def __repr__(self) -> str:
        return f"<Analise {self.id} score={self.score} [{self.nivel}]>"


class Risco(Base):
    """
    Cada risco individual detectado em uma análise.
    """
    __tablename__ = "riscos"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    analise_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("analises.id", ondelete="CASCADE"), nullable=False)
    regra_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("regras.id"), nullable=False)

    # Snapshot da regra no momento da análise (para histórico imutável)
    codigo_regra: Mapped[str] = mapped_column(String(20), nullable=False)
    nome_regra: Mapped[str] = mapped_column(String(200), nullable=False)
    categoria: Mapped[str] = mapped_column(String(80), nullable=False)
    nivel: Mapped[NivelAnalise] = mapped_column(SAEnum(NivelAnalise, native_enum=False, values_callable=lambda x: [e.value for e in x]), nullable=False)
    mensagem: Mapped[str] = mapped_column(Text, nullable=False)
    peso: Mapped[int] = mapped_column(Integer, default=15)
    origem: Mapped[str] = mapped_column(String(100), nullable=False)  # "Global" ou nome do convênio

    analise: Mapped["Analise"] = relationship("Analise", back_populates="riscos")

    def __repr__(self) -> str:
        return f"<Risco {self.codigo_regra} [{self.nivel}]>"
