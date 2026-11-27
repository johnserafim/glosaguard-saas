"""
app/models/anotacao.py
"""
import uuid
import enum
from datetime import datetime
from sqlalchemy import Column, String, Text, DateTime, ForeignKey, Enum as SAEnum
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship
from app.database import Base


class TipoAnotacao(str, enum.Enum):
    OBSERVACAO  = "OBSERVACAO"
    JUSTIFICATIVA = "JUSTIFICATIVA"
    RECURSO     = "RECURSO"
    PENDENCIA   = "PENDENCIA"
    RESOLUCAO   = "RESOLUCAO"


class Anotacao(Base):
    __tablename__ = "anotacoes"

    id         = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id  = Column(UUID(as_uuid=True), nullable=False, index=True)
    guia_id    = Column(UUID(as_uuid=True), ForeignKey("guias.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id    = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)

    tipo       = Column(
        SAEnum(TipoAnotacao, native_enum=False, values_callable=lambda x: [e.value for e in x]),
        nullable=False,
        default=TipoAnotacao.OBSERVACAO,
    )
    texto      = Column(Text, nullable=False)
    autor_nome = Column(String(120), nullable=True)   # cache do nome no momento da criação

    criado_em     = Column(DateTime, default=datetime.utcnow, nullable=False)
    atualizado_em = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)

    # Relacionamentos
    guia   = relationship("Guia",  back_populates="anotacoes", lazy="noload")
    autor  = relationship("User",  lazy="noload")
