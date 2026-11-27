from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func, and_
from datetime import date
import uuid

from app.database import get_db
from app.models.analise import Analise, Risco
from app.models.guia import Guia
from app.models.convenio import Convenio
from app.models.user import User
from app.routers.auth import get_current_user

router = APIRouter(prefix="/dashboard", tags=["dashboard"])

MESES_PT = ["Jan","Fev","Mar","Abr","Mai","Jun","Jul","Ago","Set","Out","Nov","Dez"]
NIVEL_CORES = {"CRITICO": "#dc2626", "ALTO": "#ea580c", "MEDIO": "#ca8a04", "BAIXO": "#16a34a"}
STATUS_CORES = {"APROVADA": "#16a34a", "GLOSADA": "#dc2626", "PENDENTE": "#64748b", "EM_REVISAO": "#ca8a04", "RECURSO": "#2563eb"}


def _meses_range(n: int = 6):
    """Retorna lista de (ano, mes, inicio, fim) para os últimos n meses."""
    hoje = date.today()
    resultado = []
    for i in range(n - 1, -1, -1):
        total = hoje.year * 12 + (hoje.month - 1) - i
        y, m = total // 12, total % 12 + 1
        inicio = date(y, m, 1)
        fim = date(y + 1, 1, 1) if m == 12 else date(y, m + 1, 1)
        resultado.append((y, m, inicio, fim))
    return resultado


def _norm_enum(v) -> str:
    return v.value if hasattr(v, "value") else str(v or "")


@router.get("/resumo")
async def resumo(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    tid = current_user.tenant_id

    total_guias = (await db.execute(
        select(func.count(Guia.id)).where(Guia.tenant_id == tid)
    )).scalar_one() or 0

    total_valor = (await db.execute(
        select(func.coalesce(func.sum(Guia.valor_total), 0)).where(Guia.tenant_id == tid)
    )).scalar_one() or 0

    total_analises = (await db.execute(
        select(func.count(Analise.id)).where(Analise.tenant_id == tid)
    )).scalar_one() or 0

    total_riscos = (await db.execute(
        select(func.count(Risco.id))
        .join(Analise, Risco.analise_id == Analise.id)
        .where(Analise.tenant_id == tid)
    )).scalar_one() or 0

    guias_com_risco = (await db.execute(
        select(func.count(func.distinct(Analise.guia_id)))
        .join(Risco, Risco.analise_id == Analise.id)
        .where(Analise.tenant_id == tid)
    )).scalar_one() or 0

    guias_risco_sub = (
        select(func.distinct(Analise.guia_id))
        .join(Risco, Risco.analise_id == Analise.id)
        .where(Analise.tenant_id == tid)
        .scalar_subquery()
    )
    valor_em_risco = (await db.execute(
        select(func.coalesce(func.sum(Guia.valor_total), 0))
        .where(Guia.tenant_id == tid, Guia.id.in_(guias_risco_sub))
    )).scalar_one() or 0

    score_medio = (await db.execute(
        select(func.avg(Analise.score)).where(Analise.tenant_id == tid)
    )).scalar_one() or 0

    criticos = (await db.execute(
        select(func.count(Analise.id))
        .where(Analise.tenant_id == tid, Analise.nivel == "CRITICO")
    )).scalar_one() or 0

    return {
        "total_guias": total_guias,
        "total_valor": float(total_valor),
        "total_analises": total_analises,
        "total_riscos": total_riscos,
        "guias_com_risco": guias_com_risco,
        "valor_em_risco": float(valor_em_risco),
        "score_medio": round(float(score_medio), 1),
        "criticos": criticos,
        "taxa_glosa": round(guias_com_risco / total_guias * 100, 1) if total_guias > 0 else 0.0,
    }


@router.get("/por-convenio")
async def por_convenio(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Métricas por convênio — uma query por convênio (N+1 controlado)."""
    tid = current_user.tenant_id

    convenios = (await db.execute(
        select(Convenio).where(Convenio.tenant_id == tid, Convenio.ativo == True)
    )).scalars().all()

    resultado = []
    for cv in convenios:
        total_g = (await db.execute(
            select(func.count(Guia.id))
            .where(Guia.tenant_id == tid, Guia.convenio_id == cv.id)
        )).scalar_one() or 0

        if total_g == 0:
            continue

        row = (await db.execute(
            select(
                func.coalesce(func.sum(Guia.valor_total), 0),
                func.avg(
                    select(Analise.score)
                    .where(Analise.guia_id == Guia.id)
                    .order_by(Analise.criado_em.desc())
                    .limit(1)
                    .scalar_subquery()
                )
            ).where(Guia.tenant_id == tid, Guia.convenio_id == cv.id)
        )).one()
        valor_g = float(row[0] or 0)
        score_m = float(row[1] or 0)

        riscos_g = (await db.execute(
            select(func.count(Risco.id))
            .join(Analise, Risco.analise_id == Analise.id)
            .join(Guia, Analise.guia_id == Guia.id)
            .where(Guia.tenant_id == tid, Guia.convenio_id == cv.id)
        )).scalar_one() or 0

        guias_risco = (await db.execute(
            select(func.count(func.distinct(Analise.guia_id)))
            .join(Risco, Risco.analise_id == Analise.id)
            .join(Guia, Analise.guia_id == Guia.id)
            .where(Guia.tenant_id == tid, Guia.convenio_id == cv.id)
        )).scalar_one() or 0

        resultado.append({
            "id": str(cv.id),
            "nome": cv.nome,
            "cor": cv.cor or "#94a3b8",
            "total_guias": total_g,
            "valor_total": valor_g,
            "total_riscos": riscos_g,
            "guias_com_risco": guias_risco,
            "taxa_glosa": round(guias_risco / total_g * 100, 1) if total_g > 0 else 0,
            "score_medio": round(score_m, 1),
        })

    return sorted(resultado, key=lambda x: x["total_riscos"], reverse=True)


@router.get("/por-nivel")
async def por_nivel(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    tid = current_user.tenant_id

    rows = (await db.execute(
        select(Risco.nivel, func.count(Risco.id))
        .join(Analise, Risco.analise_id == Analise.id)
        .where(Analise.tenant_id == tid)
        .group_by(Risco.nivel)
    )).all()

    data = {k: 0 for k in NIVEL_CORES}
    for nivel, count in rows:
        raw = _norm_enum(nivel)
        if raw in data:
            data[raw] = count

    return [{"nivel": k, "total": v, "cor": NIVEL_CORES[k]} for k, v in data.items() if v > 0]


@router.get("/top-regras")
async def top_regras(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    tid = current_user.tenant_id

    rows = (await db.execute(
        select(Risco.codigo_regra, Risco.nome_regra, Risco.categoria, Risco.nivel,
               func.count(Risco.id).label("total"))
        .join(Analise, Risco.analise_id == Analise.id)
        .where(Analise.tenant_id == tid)
        .group_by(Risco.codigo_regra, Risco.nome_regra, Risco.categoria, Risco.nivel)
        .order_by(func.count(Risco.id).desc())
        .limit(10)
    )).all()

    return [
        {
            "codigo": r.codigo_regra,
            "nome": r.nome_regra,
            "categoria": r.categoria,
            "nivel": _norm_enum(r.nivel),
            "total": r.total,
            "cor": NIVEL_CORES.get(_norm_enum(r.nivel), "#94a3b8"),
        }
        for r in rows
    ]


@router.get("/por-tipo")
async def por_tipo(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    tid = current_user.tenant_id

    rows = (await db.execute(
        select(Guia.tipo_atendimento, func.count(Guia.id),
               func.coalesce(func.sum(Guia.valor_total), 0))
        .where(Guia.tenant_id == tid)
        .group_by(Guia.tipo_atendimento)
    )).all()

    cores_tipo = {
        "AMBULATORIAL": "#38bdf8", "Ambulatorial": "#38bdf8",
        "INTERNACAO": "#818cf8",   "Internação": "#818cf8",
        "URGENCIA": "#f87171",     "Urgência": "#f87171",
        "CONSULTA": "#34d399",     "Consulta": "#34d399",
        "ELETIVO": "#a78bfa",      "Eletivo": "#a78bfa",
    }

    return [
        {"tipo": _norm_enum(t), "total": c, "valor": float(v),
         "cor": cores_tipo.get(_norm_enum(t), cores_tipo.get(_norm_enum(t).upper(), "#94a3b8"))}
        for t, c, v in rows
    ]


@router.get("/evolucao-mensal")
async def evolucao_mensal(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    tid = current_user.tenant_id
    resultado = []

    for y, m, inicio, fim in _meses_range(6):
        total_a = (await db.execute(
            select(func.count(Analise.id))
            .join(Guia, Analise.guia_id == Guia.id)
            .where(Analise.tenant_id == tid,
                   Guia.data_atendimento >= inicio, Guia.data_atendimento < fim)
        )).scalar_one() or 0

        score_m = (await db.execute(
            select(func.avg(Analise.score))
            .join(Guia, Analise.guia_id == Guia.id)
            .where(Analise.tenant_id == tid,
                   Guia.data_atendimento >= inicio, Guia.data_atendimento < fim)
        )).scalar_one() or 0

        riscos_m = (await db.execute(
            select(func.count(Risco.id))
            .join(Analise, Risco.analise_id == Analise.id)
            .join(Guia, Analise.guia_id == Guia.id)
            .where(Analise.tenant_id == tid,
                   Guia.data_atendimento >= inicio, Guia.data_atendimento < fim)
        )).scalar_one() or 0

        guias_risco_sub = (
            select(func.distinct(Analise.guia_id))
            .join(Risco, Risco.analise_id == Analise.id)
            .join(Guia, Analise.guia_id == Guia.id)
            .where(Analise.tenant_id == tid,
                   Guia.data_atendimento >= inicio, Guia.data_atendimento < fim)
            .scalar_subquery()
        )
        valor_risco_m = (await db.execute(
            select(func.coalesce(func.sum(Guia.valor_total), 0))
            .where(Guia.tenant_id == tid, Guia.id.in_(guias_risco_sub))
        )).scalar_one() or 0

        resultado.append({
            "mes": MESES_PT[m - 1],
            "ano": y,
            "label": f"{MESES_PT[m-1]}/{str(y)[2:]}",
            "analises": total_a,
            "score_medio": round(float(score_m), 1),
            "riscos": riscos_m,
            "valor_em_risco": float(valor_risco_m),
        })

    return resultado


@router.get("/convenio/{convenio_id}")
async def detalhe_convenio(
    convenio_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Painel detalhado por convênio: métricas, evolução mensal, top regras, guias recentes."""
    tid = current_user.tenant_id

    try:
        cid = uuid.UUID(convenio_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="ID de convênio inválido")

    # ── Métricas gerais ────────────────────────────────────────────────────────
    total_g = (await db.execute(
        select(func.count(Guia.id))
        .where(Guia.tenant_id == tid, Guia.convenio_id == cid)
    )).scalar_one() or 0

    valor_total = float((await db.execute(
        select(func.coalesce(func.sum(Guia.valor_total), 0))
        .where(Guia.tenant_id == tid, Guia.convenio_id == cid)
    )).scalar_one() or 0)

    # Todos os riscos das guias deste convênio
    total_riscos = (await db.execute(
        select(func.count(Risco.id))
        .join(Analise, Risco.analise_id == Analise.id)
        .join(Guia, Analise.guia_id == Guia.id)
        .where(Guia.tenant_id == tid, Guia.convenio_id == cid)
    )).scalar_one() or 0

    # Guias com risco → valor em risco
    guias_risco_sub = (
        select(func.distinct(Analise.guia_id))
        .join(Risco, Risco.analise_id == Analise.id)
        .join(Guia, Analise.guia_id == Guia.id)
        .where(Guia.tenant_id == tid, Guia.convenio_id == cid)
        .scalar_subquery()
    )
    valor_risco = float((await db.execute(
        select(func.coalesce(func.sum(Guia.valor_total), 0))
        .where(Guia.tenant_id == tid, Guia.convenio_id == cid, Guia.id.in_(guias_risco_sub))
    )).scalar_one() or 0)

    score_medio = float((await db.execute(
        select(func.avg(Analise.score))
        .join(Guia, Analise.guia_id == Guia.id)
        .where(Guia.tenant_id == tid, Guia.convenio_id == cid)
    )).scalar_one() or 0)

    # ── Top regras ────────────────────────────────────────────────────────────
    top_rows = (await db.execute(
        select(Risco.codigo_regra, Risco.nome_regra, Risco.nivel,
               func.count(Risco.id).label("total"))
        .join(Analise, Risco.analise_id == Analise.id)
        .join(Guia, Analise.guia_id == Guia.id)
        .where(Guia.tenant_id == tid, Guia.convenio_id == cid)
        .group_by(Risco.codigo_regra, Risco.nome_regra, Risco.nivel)
        .order_by(func.count(Risco.id).desc())
        .limit(8)
    )).all()

    top_regras = [
        {
            "codigo": r.codigo_regra,
            "nome": r.nome_regra,
            "nivel": _norm_enum(r.nivel),
            "total": r.total,
            "cor": NIVEL_CORES.get(_norm_enum(r.nivel), "#94a3b8"),
        }
        for r in top_rows
    ]

    # ── Evolução mensal (6 meses) ─────────────────────────────────────────────
    evolucao = []
    for y, m, inicio, fim in _meses_range(6):
        guias_mes = (await db.execute(
            select(func.count(Guia.id))
            .where(Guia.tenant_id == tid, Guia.convenio_id == cid,
                   Guia.data_atendimento >= inicio, Guia.data_atendimento < fim)
        )).scalar_one() or 0

        valor_mes = float((await db.execute(
            select(func.coalesce(func.sum(Guia.valor_total), 0))
            .where(Guia.tenant_id == tid, Guia.convenio_id == cid,
                   Guia.data_atendimento >= inicio, Guia.data_atendimento < fim)
        )).scalar_one() or 0)

        riscos_mes = (await db.execute(
            select(func.count(Risco.id))
            .join(Analise, Risco.analise_id == Analise.id)
            .join(Guia, Analise.guia_id == Guia.id)
            .where(Guia.tenant_id == tid, Guia.convenio_id == cid,
                   Guia.data_atendimento >= inicio, Guia.data_atendimento < fim)
        )).scalar_one() or 0

        guias_risco_mes_sub = (
            select(func.distinct(Analise.guia_id))
            .join(Risco, Risco.analise_id == Analise.id)
            .join(Guia, Analise.guia_id == Guia.id)
            .where(Guia.tenant_id == tid, Guia.convenio_id == cid,
                   Guia.data_atendimento >= inicio, Guia.data_atendimento < fim)
            .scalar_subquery()
        )
        valor_risco_mes = float((await db.execute(
            select(func.coalesce(func.sum(Guia.valor_total), 0))
            .where(Guia.tenant_id == tid, Guia.convenio_id == cid,
                   Guia.id.in_(guias_risco_mes_sub))
        )).scalar_one() or 0)

        evolucao.append({
            "label": f"{MESES_PT[m-1]}/{str(y)[2:]}",
            "guias": guias_mes,
            "valor_faturado": valor_mes,
            "valor_risco": valor_risco_mes,
            "riscos": riscos_mes,
        })

    # ── Guias recentes ────────────────────────────────────────────────────────
    guias_rows = (await db.execute(
        select(Guia)
        .where(Guia.tenant_id == tid, Guia.convenio_id == cid)
        .order_by(Guia.criado_em.desc())
        .limit(20)
    )).scalars().all()

    guias_list = [
        {
            "id": str(g.id),
            "numero_guia": g.numero_guia,
            "paciente_nome": g.paciente_nome,
            "valor_total": float(g.valor_total or 0),
            "status": _norm_enum(g.status),
            "data_atendimento": g.data_atendimento.isoformat() if g.data_atendimento else None,
            "tipo_atendimento": _norm_enum(g.tipo_atendimento),
            "cid_principal": g.cid_principal,
        }
        for g in guias_rows
    ]

    return {
        "metricas": {
            "total_guias": total_g,
            "valor_total": valor_total,
            "valor_risco": valor_risco,
            "total_riscos": total_riscos,
            "score_medio": round(score_medio, 1),
            "taxa_glosa": round(valor_risco / valor_total * 100, 1) if valor_total > 0 else 0,
        },
        "evolucao": evolucao,
        "top_regras": top_regras,
        "guias": guias_list,
    }
