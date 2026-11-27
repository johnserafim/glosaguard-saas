"""
Rules Engine — port fiel do frontend React para Python.
Aplica regras globais + específicas do convênio em cascata.
"""
from __future__ import annotations
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any


# ── Estruturas de dados ────────────────────────────────────────────────────────

@dataclass
class ProcedimentoDTO:
    codigo: str
    descricao: str
    valor: Decimal


@dataclass
class GuiaDTO:
    """Representação normalizada de uma guia para o engine."""
    id: str
    paciente_nome: str
    tipo_atendimento: str    # "INTERNACAO" | "AMBULATORIAL" | "URGENCIA" etc.
    cid_principal: str
    autorizacao: str | None
    dias_internacao: int
    valor_total: Decimal
    procedimentos: list[ProcedimentoDTO]
    convenio_id: str | None = None
    tipo_guia: str = ""          # "CONSULTA" | "SP/SADT" | "INTERNACAO" etc.


@dataclass
class CondicaoDTO:
    campo: str
    operador: str
    valor: Any = None

    @classmethod
    def from_dict(cls, d: dict) -> "CondicaoDTO":
        return cls(
            campo=d["campo"],
            operador=d["operador"],
            valor=d.get("valor"),
        )


@dataclass
class RegraDTO:
    id: str
    codigo: str
    nome: str
    categoria: str
    nivel: str       # CRITICO | ALTO | MEDIO | BAIXO
    mensagem: str
    peso: int
    ativo: bool
    condicao: CondicaoDTO
    condicao_extra: CondicaoDTO | None
    origem: str      # "Global" ou nome do convênio
    origem_id: str   # "global" ou slug do convênio


@dataclass
class RiscoDetectado:
    codigo_regra: str
    nome: str
    categoria: str
    nivel: str
    mensagem: str
    peso: int
    origem: str
    origem_id: str


@dataclass
class ResultadoAnalise:
    riscos: list[RiscoDetectado] = field(default_factory=list)
    score: int = 0
    nivel: str = "BAIXO"
    total_regras_aplicadas: int = 0


# ── Avaliador de condições ─────────────────────────────────────────────────────

def _get_valor_campo(guia: GuiaDTO, campo: str) -> Any:
    """Extrai o valor de um campo da guia (incluindo campos aninhados)."""
    match campo:
        case "tipoAtendimento":
            return guia.tipo_atendimento
        case "tipoGuia":
            return guia.tipo_guia
        case "autorizacao":
            return guia.autorizacao
        case "cid":
            return guia.cid_principal
        case "valorTotal":
            return float(guia.valor_total)
        case "diasInternacao":
            return guia.dias_internacao
        case "procedimentos.codigo":
            return [p.codigo for p in guia.procedimentos]
        case "procedimentos.valor":
            return [float(p.valor) for p in guia.procedimentos]
        case _:
            return None


def _avaliar_condicao(guia: GuiaDTO, cond: CondicaoDTO) -> bool:
    v = _get_valor_campo(guia, cond.campo)

    match cond.operador:
        case "igual":
            # Case-insensitive comparison for strings
            if isinstance(v, str) and isinstance(cond.valor, str):
                return v.upper() == cond.valor.upper()
            return v == cond.valor

        case "diferente":
            # Case-insensitive comparison for strings
            if isinstance(v, str) and isinstance(cond.valor, str):
                return v.upper() != cond.valor.upper()
            return v != cond.valor

        case "vazio":
            return v is None or v == "" or v == []

        case "preenchido":
            return bool(v) and v != ""

        case "prefixo":
            if isinstance(v, list):
                return any(str(x).startswith(str(cond.valor)) for x in v)
            return str(v or "").startswith(str(cond.valor))

        case "contem":
            if isinstance(v, list):
                return any(str(cond.valor) in str(x) for x in v)
            return str(cond.valor) in str(v or "")

        case "maiorQue":
            target = float(cond.valor)
            if isinstance(v, list):
                return any(float(x) > target for x in v)
            return float(v or 0) > target

        case "menorQue":
            target = float(cond.valor)
            if isinstance(v, list):
                return any(float(x) < target for x in v)
            return float(v or 0) < target

        case _:
            return False


# ── Engine principal ───────────────────────────────────────────────────────────

NIVEL_PESO_SCORE = {
    "CRITICO": 40,
    "ALTO":    25,
    "MEDIO":   15,
    "BAIXO":    8,
}


def analisar_guia(guia: GuiaDTO, regras: list[RegraDTO]) -> ResultadoAnalise:
    """
    Aplica todas as regras (globais + do convênio) à guia.
    Retorna os riscos detectados, score e nível.
    """
    riscos: list[RiscoDetectado] = []
    aplicadas = 0

    for regra in regras:
        if not regra.ativo:
            continue

        # A regra se aplica se: é global OU é do mesmo convênio da guia
        if regra.origem_id != "global" and regra.origem_id != guia.convenio_id:
            continue

        aplicadas += 1

        c1 = _avaliar_condicao(guia, regra.condicao)
        c2 = _avaliar_condicao(guia, regra.condicao_extra) if regra.condicao_extra else True

        if c1 and c2:
            riscos.append(RiscoDetectado(
                codigo_regra=regra.codigo,
                nome=regra.nome,
                categoria=regra.categoria,
                nivel=regra.nivel,
                mensagem=regra.mensagem,
                peso=regra.peso,
                origem=regra.origem,
                origem_id=regra.origem_id,
            ))

    # Score: soma dos pesos, cap em 100
    score = min(100, sum(NIVEL_PESO_SCORE.get(r.nivel, 0) for r in riscos))

    # Nível geral
    if score >= 60:
        nivel = "CRITICO"
    elif score >= 35:
        nivel = "ALTO"
    elif score >= 15:
        nivel = "MEDIO"
    else:
        nivel = "BAIXO"

    return ResultadoAnalise(
        riscos=riscos,
        score=score,
        nivel=nivel,
        total_regras_aplicadas=aplicadas,
    )


# ── Conversores ORM → DTO ──────────────────────────────────────────────────────

def guia_orm_to_dto(guia_orm) -> GuiaDTO:
    """Converte model SQLAlchemy Guia → GuiaDTO."""
    from app.models.guia import Guia  # import local para evitar circular
    return GuiaDTO(
        id=str(guia_orm.id),
        paciente_nome=guia_orm.paciente_nome,
        tipo_atendimento=guia_orm.tipo_atendimento.value,
        cid_principal=guia_orm.cid_principal,
        autorizacao=guia_orm.numero_autorizacao,
        dias_internacao=guia_orm.dias_internacao,
        valor_total=guia_orm.valor_total,
        convenio_id=str(guia_orm.convenio_id) if guia_orm.convenio_id else None,
        tipo_guia=guia_orm.tipo_atendimento.value if hasattr(guia_orm, "tipo_guia") else (guia_orm.tipo_guia if hasattr(guia_orm, "tipo_guia") else ""),
        procedimentos=[
            ProcedimentoDTO(
                codigo=p.codigo,
                descricao=p.descricao,
                valor=p.valor,
            )
            for p in guia_orm.procedimentos
        ],
    )


def regras_orm_to_dto(regras_orm, convenios_map: dict) -> list[RegraDTO]:
    """Converte lista de model Regra → lista de RegraDTO."""
    result = []
    for r in regras_orm:
        if not r.ativo:
            continue
        try:
            cond = CondicaoDTO.from_dict(r.condicao)
            cond_extra = CondicaoDTO.from_dict(r.condicao_extra) if r.condicao_extra else None
            origem_id = str(r.convenio_id) if r.convenio_id else "global"
            origem_nome = convenios_map.get(origem_id, "Global") if r.convenio_id else "Global"
            result.append(RegraDTO(
                id=str(r.id),
                codigo=r.codigo,
                nome=r.nome,
                categoria=r.categoria,
                nivel=r.nivel,
                mensagem=r.mensagem,
                peso=r.peso,
                ativo=r.ativo,
                condicao=cond,
                condicao_extra=cond_extra,
                origem=origem_nome,
                origem_id=origem_id,
            ))
        except Exception:
            continue
    return result
