"""
POST /seed/banco-regras  — popula convênios + banco de regras para o tenant autenticado.
Idempotente: pode ser chamado múltiplas vezes sem duplicar dados (upsert por código).
"""
from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.database import get_db
from app.models.user import User
from app.models.convenio import Convenio
from app.models.regra import Regra, NivelRisco
from app.routers.auth import get_current_user

router = APIRouter(prefix="/seed", tags=["seed"])

# ─── CONVÊNIOS ────────────────────────────────────────────────────────────────

CONVENIOS = [
    {"nome": "Bradesco Saúde",   "slug": "bradesco",   "registro_ans": "005711", "cor": "#ef4444"},
    {"nome": "Unimed",           "slug": "unimed",     "registro_ans": "339679", "cor": "#22c55e"},
    {"nome": "Amil",             "slug": "amil",       "registro_ans": "326305", "cor": "#a855f7"},
    {"nome": "SulAmérica Saúde", "slug": "sulamerica", "registro_ans": "006246", "cor": "#3b82f6"},
]

# ─── REGRAS GLOBAIS ───────────────────────────────────────────────────────────
# Aplicam a todos os convênios em cascata.

REGRAS_GLOBAIS = [
    ("GL-001", "Autorização ausente em procedimento eletivo",
     "Autorização", NivelRisco.CRITICO, 40,
     "Procedimento eletivo sem número de autorização da operadora. Solicite a autorização prévia antes do faturamento.",
     "Qualquer guia eletiva sem autorização registrada é passível de glosa automática.",
     {"campo": "autorizacao", "operador": "vazio"},
     {"campo": "tipoAtendimento", "operador": "diferente", "valor": "Urgência"}),

    ("GL-002", "Valor total acima de R$15.000 sem autorização",
     "Autorização", NivelRisco.CRITICO, 40,
     "Guia de alto valor sem autorização. Operadoras auditam guias acima de R$15.000 com rigor elevado.",
     None,
     {"campo": "valorTotal", "operador": "maiorQue", "valor": "15000"},
     {"campo": "autorizacao", "operador": "vazio"}),

    ("GL-003", "Internação acima de 30 dias sem reavaliação",
     "Limite de Cobertura", NivelRisco.ALTO, 30,
     "Internação superior a 30 dias requer nova autorização ou relatório médico justificando a permanência.",
     None,
     {"campo": "diasInternacao", "operador": "maiorQue", "valor": "30"},
     None),

    ("GL-004", "CID genérico Z99.9 — diagnóstico não preenchido",
     "Documentação", NivelRisco.ALTO, 25,
     "Código CID ausente ou genérico (Z99.9). Preencha o diagnóstico principal para evitar glosa por inconsistência.",
     "CID é campo obrigatório em SP/SADT e Internação. Para guias de consulta, o CID é recomendado mas não obrigatório.",
     {"campo": "cid", "operador": "igual", "valor": "Z99.9"},
     {"campo": "tipoAtendimento", "operador": "diferente", "valor": "Consulta"}),

    ("GL-005", "UTI acima de 15 dias consecutivos",
     "Limite de Cobertura", NivelRisco.ALTO, 30,
     "Internação em UTI acima de 15 dias exige relatório médico detalhado e nova autorização da operadora.",
     None,
     {"campo": "diasInternacao", "operador": "maiorQue", "valor": "15"},
     {"campo": "tipoAtendimento", "operador": "igual", "valor": "Internação"}),

    ("GL-006", "Ressonância magnética sem autorização",
     "Autorização", NivelRisco.ALTO, 30,
     "Ressonância magnética (prefixo 408) requer autorização prévia em todas as operadoras. Solicite antes do agendamento.",
     None,
     {"campo": "procedimentos.codigo", "operador": "prefixo", "valor": "408"},
     {"campo": "autorizacao", "operador": "vazio"}),

    ("GL-007", "Tomografia computadorizada sem autorização",
     "Autorização", NivelRisco.ALTO, 28,
     "TC (prefixo 403) requer autorização prévia. Solicite antes do agendamento.",
     None,
     {"campo": "procedimentos.codigo", "operador": "prefixo", "valor": "403"},
     {"campo": "autorizacao", "operador": "vazio"}),

    ("GL-008", "Cateterismo cardíaco sem autorização",
     "Autorização", NivelRisco.CRITICO, 40,
     "Cateterismo (prefixo 413) sem autorização prévia será glosado integralmente. Solicite autorização antes.",
     None,
     {"campo": "procedimentos.codigo", "operador": "prefixo", "valor": "413"},
     {"campo": "autorizacao", "operador": "vazio"}),

    ("GL-009", "OPME de alto custo sem autorização",
     "OPME", NivelRisco.CRITICO, 40,
     "Materiais e próteses (OPME) acima de R$2.000 exigem aprovação prévia com orçamento de três fornecedores.",
     "Resolução ANS exige processo formal de autorização de OPME.",
     {"campo": "valorTotal", "operador": "maiorQue", "valor": "2000"},
     {"campo": "autorizacao", "operador": "vazio"}),

    ("GL-010", "Cirurgia eletiva sem autorização",
     "Autorização", NivelRisco.CRITICO, 40,
     "Procedimento cirúrgico (prefixo 3) sem autorização. Cirurgias eletivas exigem autorização prévia obrigatória.",
     None,
     {"campo": "procedimentos.codigo", "operador": "prefixo", "valor": "3"},
     {"campo": "autorizacao", "operador": "vazio"}),

    ("GL-011", "Urgência/emergência — comunicar operadora em 24h",
     "Prazo", NivelRisco.MEDIO, 20,
     "Atendimento de urgência deve ser comunicado à operadora em até 24h. Verifique o registro da comunicação.",
     None,
     {"campo": "tipoAtendimento", "operador": "igual", "valor": "Urgência"},
     None),

    ("GL-012", "Quimioterapia sem protocolo aprovado",
     "Autorização", NivelRisco.CRITICO, 45,
     "Sessões de quimioterapia (prefixo 307) exigem protocolo oncológico aprovado antes do início do tratamento.",
     None,
     {"campo": "procedimentos.codigo", "operador": "prefixo", "valor": "307"},
     {"campo": "autorizacao", "operador": "vazio"}),
]

# ─── BRADESCO SAÚDE ───────────────────────────────────────────────────────────

REGRAS_BRADESCO = [
    ("BR-001", "TC de tórax em pneumonia sem laudo radiológico",
     "Compatibilidade CID", NivelRisco.CRITICO, 35,
     "Bradesco não remunera TC de tórax (40302078) para CID J18.9 sem laudo radiológico justificando indicação.",
     None,
     {"campo": "cid", "operador": "igual", "valor": "J18.9"},
     {"campo": "procedimentos.codigo", "operador": "contem", "valor": "40302078"}),

    ("BR-002", "Limite de diárias de UTI — acima de 30 dias",
     "Limite de Cobertura", NivelRisco.ALTO, 30,
     "Bradesco limita a 30 diárias consecutivas de UTI sem nova autorização. Solicite reautorização antes do 31º dia.",
     None,
     {"campo": "diasInternacao", "operador": "maiorQue", "valor": "30"},
     None),

    ("BR-003", "Honorário médico acima do teto por especialidade",
     "Limite de Valor", NivelRisco.MEDIO, 20,
     "Valor da guia acima do teto de honorário Bradesco para esta especialidade. Verifique a tabela vigente.",
     None,
     {"campo": "valorTotal", "operador": "maiorQue", "valor": "5000"},
     None),

    ("BR-004", "Parto eletivo sem comunicação 48h antes",
     "Autorização", NivelRisco.CRITICO, 40,
     "Bradesco exige comunicação 48h antes do parto eletivo (prefixo 310). Partos sem pré-aviso serão auditados.",
     None,
     {"campo": "procedimentos.codigo", "operador": "prefixo", "valor": "310"},
     {"campo": "autorizacao", "operador": "vazio"}),

    ("BR-005", "Cirurgia bariátrica sem aprovação multidisciplinar",
     "Autorização", NivelRisco.CRITICO, 45,
     "Bariátrica (31309) exige comitê multidisciplinar Bradesco: IMC, psicológico e nutricional aprovados.",
     None,
     {"campo": "procedimentos.codigo", "operador": "contem", "valor": "31309"},
     {"campo": "autorizacao", "operador": "vazio"}),

    ("BR-006", "Fisioterapia acima de 20 sessões sem reavaliação",
     "Limite de Cobertura", NivelRisco.MEDIO, 20,
     "Bradesco limita fisioterapia (prefixo 209) a 20 sessões por período sem nova avaliação médica.",
     None,
     {"campo": "procedimentos.codigo", "operador": "prefixo", "valor": "209"},
     None),

    ("BR-007", "Urgência com CID de patologia crônica",
     "Compatibilidade CID", NivelRisco.MEDIO, 18,
     "Bradesco audita urgências com CID crônico (hipertensão I10, diabetes E11). Sugere atendimento eletivo disfarçado.",
     None,
     {"campo": "tipoAtendimento", "operador": "igual", "valor": "Urgência"},
     {"campo": "cid", "operador": "prefixo", "valor": "I10"}),

    ("BR-008", "Endoscopia/colonoscopia sem indicação documentada",
     "Documentação", NivelRisco.MEDIO, 18,
     "Endoscopia (prefixo 401) exige hipótese diagnóstica documentada no pedido médico.",
     None,
     {"campo": "procedimentos.codigo", "operador": "prefixo", "valor": "401"},
     None),

    ("BR-009", "Psicoterapia acima do limite anual de 40 sessões",
     "Limite de Cobertura", NivelRisco.BAIXO, 10,
     "Bradesco cobre até 40 sessões anuais de psicoterapia (prefixo 208). Sessões excedentes exigem justificativa.",
     None,
     {"campo": "procedimentos.codigo", "operador": "prefixo", "valor": "208"},
     None),

    ("BR-010", "Radioterapia sem protocolo oncológico Bradesco",
     "Autorização", NivelRisco.CRITICO, 45,
     "Radioterapia (prefixo 309) exige protocolo oncológico aprovado previamente com laudo do radio-oncologista.",
     None,
     {"campo": "procedimentos.codigo", "operador": "prefixo", "valor": "309"},
     {"campo": "autorizacao", "operador": "vazio"}),
]

# ─── UNIMED ───────────────────────────────────────────────────────────────────

REGRAS_UNIMED = [
    ("UN-001", "Apendicectomia em regime não-internação",
     "Regime de Atendimento", NivelRisco.CRITICO, 40,
     "Unimed exige regime de internação para apendicectomia (31601030). Faturamento ambulatorial será glosado.",
     None,
     {"campo": "procedimentos.codigo", "operador": "contem", "valor": "31601030"},
     {"campo": "tipoAtendimento", "operador": "diferente", "valor": "Internação"}),

    ("UN-002", "Cirurgia eletiva sem comprovação de carência cumprida",
     "Carência", NivelRisco.ALTO, 30,
     "Unimed exige carência cumprida (180 dias) para cirurgias eletivas (prefixo 316). Verifique com o beneficiário.",
     None,
     {"campo": "procedimentos.codigo", "operador": "prefixo", "valor": "316"},
     {"campo": "autorizacao", "operador": "vazio"}),

    ("UN-003", "OPME acima de R$1.000 sem aprovação Unimed",
     "OPME", NivelRisco.CRITICO, 40,
     "Materiais/próteses acima de R$1.000 exigem aprovação prévia Unimed com três orçamentos. Glosado automaticamente.",
     None,
     {"campo": "valorTotal", "operador": "maiorQue", "valor": "1000"},
     {"campo": "autorizacao", "operador": "vazio"}),

    ("UN-004", "Parto normal sem comprovação de pré-natal",
     "Documentação", NivelRisco.ALTO, 28,
     "Unimed exige comprovação de pré-natal (mínimo 6 consultas) para cobertura integral do parto normal.",
     None,
     {"campo": "procedimentos.codigo", "operador": "contem", "valor": "31005137"},
     None),

    ("UN-005", "Transplante sem cadastro e autorização especial",
     "Autorização", NivelRisco.CRITICO, 50,
     "Transplantes (prefixo 336) exigem cadastro prévio e autorização especial da diretoria médica Unimed.",
     None,
     {"campo": "procedimentos.codigo", "operador": "prefixo", "valor": "336"},
     {"campo": "autorizacao", "operador": "vazio"}),

    ("UN-006", "Hemodiálise sem cadastro no programa renal Unimed",
     "Autorização", NivelRisco.CRITICO, 45,
     "Hemodiálise (prefixo 307) exige cadastro no Programa de Atenção Renal Unimed com relatório de nefrologista.",
     None,
     {"campo": "procedimentos.codigo", "operador": "prefixo", "valor": "307"},
     {"campo": "autorizacao", "operador": "vazio"}),

    ("UN-007", "Internação psiquiátrica acima de 30 dias sem reavaliação",
     "Limite de Cobertura", NivelRisco.ALTO, 28,
     "Internação psiquiátrica (CID F) acima de 30 dias exige reavaliação do plano terapêutico pela Unimed.",
     None,
     {"campo": "diasInternacao", "operador": "maiorQue", "valor": "30"},
     {"campo": "cid", "operador": "prefixo", "valor": "F"}),

    ("UN-008", "Radioterapia sem protocolo oncológico Unimed",
     "Autorização", NivelRisco.CRITICO, 45,
     "Radioterapia (prefixo 309) exige protocolo aprovado previamente com laudo do radio-oncologista.",
     None,
     {"campo": "procedimentos.codigo", "operador": "prefixo", "valor": "309"},
     {"campo": "autorizacao", "operador": "vazio"}),

    ("UN-009", "Consulta especializada de alto valor sem referenciamento",
     "Referenciamento", NivelRisco.MEDIO, 18,
     "Unimed Cooperativa pode exigir referenciamento do clínico geral para consultas especializadas acima de R$300.",
     None,
     {"campo": "tipoAtendimento", "operador": "igual", "valor": "Ambulatorial"},
     {"campo": "valorTotal", "operador": "maiorQue", "valor": "300"}),

    ("UN-010", "Internação eletiva sem autorização Unimed",
     "Autorização", NivelRisco.CRITICO, 40,
     "Toda internação eletiva na Unimed exige autorização prévia com código de autorização registrado na guia.",
     None,
     {"campo": "tipoAtendimento", "operador": "igual", "valor": "Internação"},
     {"campo": "autorizacao", "operador": "vazio"}),
]

# ─── AMIL ─────────────────────────────────────────────────────────────────────

REGRAS_AMIL = [
    ("AM-001", "Internação eletiva sem guia de internação Amil",
     "Documentação", NivelRisco.CRITICO, 40,
     "Amil exige emissão de guia de internação eletiva com autorização impressa antes da admissão do paciente.",
     None,
     {"campo": "tipoAtendimento", "operador": "igual", "valor": "Internação"},
     {"campo": "autorizacao", "operador": "vazio"}),

    ("AM-002", "Urgência não comunicada em 24h — Amil",
     "Prazo", NivelRisco.MEDIO, 20,
     "Amil exige comunicação de internação por urgência em até 24h do início. Verifique o protocolo de comunicação.",
     None,
     {"campo": "tipoAtendimento", "operador": "igual", "valor": "Urgência"},
     None),

    ("AM-003", "Cirurgia de alto custo sem aprovação especial Amil",
     "Autorização", NivelRisco.CRITICO, 45,
     "Cirurgias acima de R$20.000 (ex: robótica) não estão no rol ANS e exigem aprovação especial Amil.",
     None,
     {"campo": "valorTotal", "operador": "maiorQue", "valor": "20000"},
     {"campo": "autorizacao", "operador": "vazio"}),

    ("AM-004", "Oncologia sem registro no programa Amil Oncologia",
     "Autorização", NivelRisco.CRITICO, 50,
     "Quimioterapia e radioterapia exigem inscrição no programa Amil Oncologia com plano terapêutico aprovado.",
     None,
     {"campo": "procedimentos.codigo", "operador": "prefixo", "valor": "307"},
     {"campo": "autorizacao", "operador": "vazio"}),

    ("AM-005", "Prótese ortopédica acima do valor referencial Amil",
     "OPME", NivelRisco.ALTO, 30,
     "Amil aplica glosa parcial em próteses ortopédicas (prefixo 400) acima do preço referencial da tabela própria.",
     None,
     {"campo": "procedimentos.codigo", "operador": "prefixo", "valor": "400"},
     {"campo": "valorTotal", "operador": "maiorQue", "valor": "5000"}),

    ("AM-006", "Psicoterapia acima de 30 sessões anuais — Amil",
     "Limite de Cobertura", NivelRisco.MEDIO, 18,
     "Amil cobre até 30 sessões anuais de psicoterapia (prefixo 208). Excedente exige justificativa clínica formal.",
     None,
     {"campo": "procedimentos.codigo", "operador": "prefixo", "valor": "208"},
     None),

    ("AM-007", "Exame de genética sem aprovação do comitê Amil",
     "Autorização", NivelRisco.ALTO, 28,
     "Diagnóstico genético e molecular (prefixo 405) exige aprovação do Comitê de Tecnologias Amil.",
     None,
     {"campo": "procedimentos.codigo", "operador": "prefixo", "valor": "405"},
     {"campo": "autorizacao", "operador": "vazio"}),

    ("AM-008", "Home care sem plano de cuidados aprovado — Amil",
     "Autorização", NivelRisco.ALTO, 30,
     "Home care exige plano de cuidados aprovado pela gestão de casos Amil com revisão mensal obrigatória.",
     None,
     {"campo": "tipoAtendimento", "operador": "igual", "valor": "Internação"},
     {"campo": "diasInternacao", "operador": "maiorQue", "valor": "20"}),

    ("AM-009", "Fertilização in vitro sem laudo de infertilidade",
     "Documentação", NivelRisco.ALTO, 28,
     "Reprodução assistida exige laudo de infertilidade (investigação mínima 12 meses) e aprovação Amil.",
     None,
     {"campo": "valorTotal", "operador": "maiorQue", "valor": "8000"},
     {"campo": "autorizacao", "operador": "vazio"}),

    ("AM-010", "Ressonância magnética sem autorização — Amil",
     "Autorização", NivelRisco.ALTO, 30,
     "Amil exige autorização prévia para RM (prefixo 408) em até 72h pelo sistema online. Solicite antes do agendamento.",
     None,
     {"campo": "procedimentos.codigo", "operador": "prefixo", "valor": "408"},
     {"campo": "autorizacao", "operador": "vazio"}),
]

# ─── SULAMERICA SAÚDE ─────────────────────────────────────────────────────────

REGRAS_SULAMERICA = [
    ("SA-001", "Cateterismo cardíaco sem autorização SulAmérica",
     "Autorização", NivelRisco.CRITICO, 40,
     "SulAmérica exige autorização prévia para cateterismo (prefixo 413). Será glosado integralmente sem autorização.",
     None,
     {"campo": "procedimentos.codigo", "operador": "prefixo", "valor": "413"},
     {"campo": "autorizacao", "operador": "vazio"}),

    ("SA-002", "Internação acima de 10 dias sem relatório médico",
     "Documentação", NivelRisco.ALTO, 28,
     "SulAmérica exige relatório médico justificando a internação a cada 10 dias. Sem relatório, diárias podem ser glosadas.",
     None,
     {"campo": "diasInternacao", "operador": "maiorQue", "valor": "10"},
     None),

    ("SA-003", "Cirurgia cardíaca sem parecer cardiológico",
     "Documentação", NivelRisco.CRITICO, 45,
     "Cirurgias cardíacas (prefixo 335) exigem parecer cardiológico pré-operatório e autorização especial SulAmérica.",
     None,
     {"campo": "procedimentos.codigo", "operador": "prefixo", "valor": "335"},
     {"campo": "autorizacao", "operador": "vazio"}),

    ("SA-004", "PET-CT sem autorização especial SulAmérica",
     "Autorização", NivelRisco.CRITICO, 40,
     "PET-CT e cintilografia (prefixo 406) exigem autorização especial SulAmérica com laudo oncológico ou cardiológico.",
     None,
     {"campo": "procedimentos.codigo", "operador": "prefixo", "valor": "406"},
     {"campo": "autorizacao", "operador": "vazio"}),

    ("SA-005", "Órteses e próteses acima do valor referencial SulAmérica",
     "OPME", NivelRisco.ALTO, 28,
     "SulAmérica aplica glosa parcial em órteses/próteses acima do preço referencial da tabela própria (atualizada trimestralmente).",
     None,
     {"campo": "valorTotal", "operador": "maiorQue", "valor": "3000"},
     {"campo": "autorizacao", "operador": "vazio"}),

    ("SA-006", "Dieta parenteral sem protocolo nutricional",
     "Autorização", NivelRisco.ALTO, 28,
     "Nutrição parenteral (prefixo 040) exige protocolo nutricional assinado por nutrólogo e aprovação SulAmérica semanal.",
     None,
     {"campo": "procedimentos.codigo", "operador": "prefixo", "valor": "040"},
     {"campo": "autorizacao", "operador": "vazio"}),

    ("SA-007", "Reabilitação acima de 40 sessões sem reavaliação",
     "Limite de Cobertura", NivelRisco.MEDIO, 20,
     "SulAmérica limita fisio/fono/TO (prefixo 209) a 40 sessões/ano sem reavaliação médica. Solicite relatório de evolução.",
     None,
     {"campo": "procedimentos.codigo", "operador": "prefixo", "valor": "209"},
     None),

    ("SA-008", "Parto cesáreo sem indicação clínica documentada",
     "Documentação", NivelRisco.ALTO, 25,
     "SulAmérica exige indicação clínica formal para cesariana eletiva (31309188). Sem documentação, diferença pode ser glosada.",
     None,
     {"campo": "procedimentos.codigo", "operador": "contem", "valor": "31309188"},
     None),

    ("SA-009", "Internação especializada sem autorização SulAmérica",
     "Autorização", NivelRisco.CRITICO, 40,
     "Internações em clínicas de reabilitação, psiquiatria e longa permanência exigem autorização prévia específica SulAmérica.",
     None,
     {"campo": "tipoAtendimento", "operador": "igual", "valor": "Internação"},
     {"campo": "diasInternacao", "operador": "maiorQue", "valor": "5"}),

    ("SA-010", "Cirurgia oncológica sem autorização SulAmérica",
     "Autorização", NivelRisco.CRITICO, 45,
     "Cirurgias oncológicas (prefixo 316 com CID C) exigem aprovação prévia do programa oncológico SulAmérica.",
     None,
     {"campo": "procedimentos.codigo", "operador": "prefixo", "valor": "316"},
     {"campo": "autorizacao", "operador": "vazio"}),
]

BANCO = {
    None:         REGRAS_GLOBAIS,
    "bradesco":   REGRAS_BRADESCO,
    "unimed":     REGRAS_UNIMED,
    "amil":       REGRAS_AMIL,
    "sulamerica": REGRAS_SULAMERICA,
}


# ─── ENDPOINT ─────────────────────────────────────────────────────────────────

@router.post("/banco-regras", summary="Popula convênios + banco de regras completo")
async def seed_banco_regras(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Cria os 4 convênios principais (Bradesco, Unimed, Amil, SulAmérica) e
    insere 52 regras de glosa (12 globais + 10 por convênio).
    **Idempotente** — pode ser chamado várias vezes sem duplicar dados.
    """
    tid = current_user.tenant_id
    criados = {"convenios": [], "regras_novas": 0, "regras_atualizadas": 0}

    # 1. Upsert convênios
    convenio_map: dict[str, object] = {}
    for cv in CONVENIOS:
        res = await db.execute(
            select(Convenio).where(Convenio.tenant_id == tid, Convenio.slug == cv["slug"])
        )
        obj = res.scalar_one_or_none()
        if not obj:
            obj = Convenio(tenant_id=tid, nome=cv["nome"], slug=cv["slug"],
                           registro_ans=cv["registro_ans"], cor=cv["cor"], ativo=True)
            db.add(obj)
            await db.flush()
            criados["convenios"].append(cv["nome"])
        else:
            obj.nome = cv["nome"]
            obj.registro_ans = cv["registro_ans"]
            obj.cor = cv["cor"]
        convenio_map[cv["slug"]] = obj.id

    await db.flush()

    # 2. Upsert regras
    for slug, regras in BANCO.items():
        cv_id = convenio_map.get(slug) if slug else None
        for (codigo, nome, categoria, nivel, peso, mensagem, descricao,
             condicao, condicao_extra) in regras:
            res = await db.execute(
                select(Regra).where(Regra.tenant_id == tid, Regra.codigo == codigo)
            )
            obj = res.scalar_one_or_none()
            if not obj:
                obj = Regra(tenant_id=tid, convenio_id=cv_id, codigo=codigo,
                            nome=nome, descricao=descricao, categoria=categoria,
                            nivel=nivel, mensagem=mensagem, peso=peso, ativo=True,
                            condicao=condicao, condicao_extra=condicao_extra)
                db.add(obj)
                criados["regras_novas"] += 1
            else:
                obj.nome = nome; obj.descricao = descricao; obj.categoria = categoria
                obj.nivel = nivel; obj.mensagem = mensagem; obj.peso = peso
                obj.condicao = condicao; obj.condicao_extra = condicao_extra
                criados["regras_atualizadas"] += 1

    await db.commit()

    total = sum(len(v) for v in BANCO.values())
    return {
        "ok": True,
        "convenios_criados": criados["convenios"],
        "regras_novas": criados["regras_novas"],
        "regras_atualizadas": criados["regras_atualizadas"],
        "total_regras": total,
        "detalhe": {
            "globais": len(REGRAS_GLOBAIS),
            "bradesco": len(REGRAS_BRADESCO),
            "unimed": len(REGRAS_UNIMED),
            "amil": len(REGRAS_AMIL),
            "sulamerica": len(REGRAS_SULAMERICA),
        }
    }
