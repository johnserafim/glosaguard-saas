import uuid
from datetime import datetime, date
from decimal import Decimal
from sqlalchemy import String, DateTime, Date, Boolean, Integer, Numeric, ForeignKey, Text, Enum as SAEnum
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.dialects.postgresql import UUID, JSONB
from app.database import Base
import enum

class TipoAtendimento(str, enum.Enum):
    AMBULATORIAL  = "Ambulatorial"
    INTERNACAO    = "Internação"
    URGENCIA      = "Urgência"
    CONSULTA      = "Consulta"
    ELETIVO       = "Eletivo"


class OrigemGuia(str, enum.Enum):
    MANUAL = "manual"
    TISS   = "tiss"


class StatusGuia(str, enum.Enum):
    PENDENTE   = "PENDENTE"
    EM_REVISAO = "EM_REVISAO"
    APROVADA   = "APROVADA"
    GLOSADA    = "GLOSADA"
    RECURSO    = "RECURSO"


class Guia(Base):
    __tablename__ = "guias"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("tenants.id"), nullable=False, index=True)
    convenio_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("convenios.id"), nullable=False)

    # ── Dados principais ───────────────────────────────────────────────────────
    numero_guia: Mapped[str] = mapped_column(String(60), nullable=False, index=True)
    numero_autorizacao: Mapped[str | None] = mapped_column(String(60), nullable=True)
    paciente_nome: Mapped[str] = mapped_column(String(200), nullable=False)
    paciente_carteira: Mapped[str | None] = mapped_column(String(60), nullable=True)
    data_atendimento: Mapped[date] = mapped_column(Date, nullable=False)
    tipo_atendimento: Mapped[TipoAtendimento] = mapped_column(SAEnum(TipoAtendimento, native_enum=False), nullable=False)
    cid_principal: Mapped[str] = mapped_column(String(10), nullable=False)
    dias_internacao: Mapped[int] = mapped_column(Integer, default=0)
    valor_total: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)

    # ── Origem / rastreabilidade ───────────────────────────────────────────────
    origem: Mapped[OrigemGuia] = mapped_column(SAEnum(OrigemGuia, native_enum=False), default=OrigemGuia.MANUAL)
    status: Mapped[StatusGuia] = mapped_column(SAEnum(StatusGuia, native_enum=False), default=StatusGuia.PENDENTE, nullable=True)
    numero_lote_tiss: Mapped[str | None] = mapped_column(String(60), nullable=True)
    registro_ans: Mapped[str | None] = mapped_column(String(20), nullable=True)
    xml_original_path: Mapped[str | None] = mapped_column(String(500), nullable=True)  # path no storage

    criado_em: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    atualizado_em: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    # ── Relationships ──────────────────────────────────────────────────────────
    tenant: Mapped["Tenant"] = relationship("Tenant", back_populates="guias")  # noqa
    convenio: Mapped["Convenio"] = relationship("Convenio")  # noqa
    procedimentos: Mapped[list["Procedimento"]] = relationship(
        "Procedimento", back_populates="guia",
        cascade="all, delete-orphan", lazy="selectin"
    )
    analises: Mapped[list["Analise"]] = relationship("Analise", back_populates="guia")  # noqa
    anotacoes: Mapped[list["Anotacao"]] = relationship(
        "Anotacao", back_populates="guia",
        cascade="all, delete-orphan", lazy="noload"
    )

    def __repr__(self) -> str:
        return f"<Guia {self.numero_guia} – {self.paciente_nome}>"


class Procedimento(Base):
    __tablename__ = "procedimentos"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    guia_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("guias.id", ondelete="CASCADE"), nullable=False)
    codigo: Mapped[str] = mapped_column(String(30), nullable=False)
    descricao: Mapped[str] = mapped_column(String(300), nullable=False)
    valor: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    quantidade: Mapped[int] = mapped_column(Integer, default=1)

    guia: Mapped["Guia"] = relationship("Guia", back_populates="procedimentos")

    def __repr__(self) -> str:
        return f"<Procedimento {self.codigo} R${self.valor}>"
