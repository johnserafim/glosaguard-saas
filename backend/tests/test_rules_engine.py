"""
Testes unitários do Rules Engine.
Execute com: pytest tests/ -v
"""
import pytest
from decimal import Decimal
from app.services.rules_engine import (
    GuiaDTO, ProcedimentoDTO, RegraDTO, CondicaoDTO,
    analisar_guia, NIVEL_PESO_SCORE,
)


def make_guia(**kwargs) -> GuiaDTO:
    defaults = dict(
        id="test-001",
        paciente_nome="Paciente Teste",
        tipo_atendimento="Ambulatorial",
        cid_principal="J18.9",
        autorizacao=None,
        dias_internacao=0,
        valor_total=Decimal("500.00"),
        procedimentos=[],
        convenio_id="bradesco",
    )
    defaults.update(kwargs)
    return GuiaDTO(**defaults)


def make_regra(
    codigo="T-001",
    nivel="ALTO",
    campo="tipoAtendimento",
    operador="igual",
    valor="Internação",
    campo_extra=None,
    op_extra=None,
    val_extra=None,
    origem_id="global",
) -> RegraDTO:
    cond_extra = None
    if campo_extra:
        cond_extra = CondicaoDTO(campo=campo_extra, operador=op_extra or "vazio", valor=val_extra)
    return RegraDTO(
        id="uuid-test",
        codigo=codigo,
        nome=f"Regra {codigo}",
        categoria="Teste",
        nivel=nivel,
        mensagem="Mensagem teste",
        peso=NIVEL_PESO_SCORE[nivel],
        ativo=True,
        condicao=CondicaoDTO(campo=campo, operador=operador, valor=valor),
        condicao_extra=cond_extra,
        origem="Global" if origem_id == "global" else "Convênio",
        origem_id=origem_id,
    )


# ── Testes básicos ─────────────────────────────────────────────────────────────
class TestAvaliacaoCondicoes:
    def test_sem_riscos(self):
        guia = make_guia(tipo_atendimento="Ambulatorial")
        regra = make_regra(campo="tipoAtendimento", operador="igual", valor="Internação")
        r = analisar_guia(guia, [regra])
        assert len(r.riscos) == 0
        assert r.score == 0
        assert r.nivel == "BAIXO"

    def test_risco_detectado_igual(self):
        guia = make_guia(tipo_atendimento="Internação")
        regra = make_regra(campo="tipoAtendimento", operador="igual", valor="Internação")
        r = analisar_guia(guia, [regra])
        assert len(r.riscos) == 1
        assert r.riscos[0].codigo_regra == "T-001"

    def test_operador_vazio(self):
        guia = make_guia(autorizacao=None)
        regra = make_regra(campo="autorizacao", operador="vazio", valor=None)
        r = analisar_guia(guia, [regra])
        assert len(r.riscos) == 1

    def test_operador_preenchido(self):
        guia = make_guia(autorizacao="AUT-123")
        regra = make_regra(campo="autorizacao", operador="preenchido", valor=None)
        r = analisar_guia(guia, [regra])
        assert len(r.riscos) == 1

    def test_operador_prefixo_cid(self):
        guia = make_guia(cid_principal="I21.0")
        regra = make_regra(campo="cid", operador="prefixo", valor="I")
        r = analisar_guia(guia, [regra])
        assert len(r.riscos) == 1

    def test_operador_maior_que_valor_total(self):
        guia = make_guia(valor_total=Decimal("600.00"))
        regra = make_regra(campo="valorTotal", operador="maiorQue", valor="500")
        r = analisar_guia(guia, [regra])
        assert len(r.riscos) == 1

    def test_operador_menor_que_dias(self):
        guia = make_guia(dias_internacao=1)
        regra = make_regra(campo="diasInternacao", operador="menorQue", valor="2")
        r = analisar_guia(guia, [regra])
        assert len(r.riscos) == 1

    def test_operador_contem_procedimento(self):
        guia = make_guia(procedimentos=[
            ProcedimentoDTO(codigo="40302078", descricao="TC tórax", valor=Decimal("780"))
        ])
        regra = make_regra(campo="procedimentos.codigo", operador="contem", valor="40302078")
        r = analisar_guia(guia, [regra])
        assert len(r.riscos) == 1

    def test_operador_prefixo_procedimento_lista(self):
        guia = make_guia(procedimentos=[
            ProcedimentoDTO(codigo="31601030", descricao="Apendicectomia", valor=Decimal("1850"))
        ])
        regra = make_regra(campo="procedimentos.codigo", operador="prefixo", valor="316")
        r = analisar_guia(guia, [regra])
        assert len(r.riscos) == 1


class TestCondicaoDupla:
    def test_ambas_condicoes_verdadeiras(self):
        guia = make_guia(tipo_atendimento="Internação", autorizacao=None)
        regra = make_regra(
            campo="tipoAtendimento", operador="igual", valor="Internação",
            campo_extra="autorizacao", op_extra="vazio",
        )
        r = analisar_guia(guia, [regra])
        assert len(r.riscos) == 1

    def test_segunda_condicao_falsa(self):
        guia = make_guia(tipo_atendimento="Internação", autorizacao="AUT-123")
        regra = make_regra(
            campo="tipoAtendimento", operador="igual", valor="Internação",
            campo_extra="autorizacao", op_extra="vazio",
        )
        r = analisar_guia(guia, [regra])
        assert len(r.riscos) == 0


class TestScore:
    def test_score_critico(self):
        guia = make_guia(tipo_atendimento="Internação")
        regras = [make_regra(nivel="CRÍTICO", codigo=f"C-{i:03d}") for i in range(2)]
        r = analisar_guia(guia, regras)
        assert r.score == min(100, 40 * 2)
        assert r.nivel == "CRÍTICO"

    def test_score_cap_100(self):
        guia = make_guia(tipo_atendimento="Internação")
        regras = [make_regra(nivel="CRÍTICO", codigo=f"C-{i:03d}") for i in range(10)]
        r = analisar_guia(guia, regras)
        assert r.score == 100

    def test_nivel_baixo(self):
        guia = make_guia(tipo_atendimento="Internação")
        regra = make_regra(nivel="BAIXO")
        r = analisar_guia(guia, [regra])
        assert r.nivel == "BAIXO"
        assert r.score == 8


class TestIsolamentoConvenio:
    def test_regra_outro_convenio_ignorada(self):
        guia = make_guia(tipo_atendimento="Internação", convenio_id="unimed")
        regra = make_regra(
            campo="tipoAtendimento", operador="igual", valor="Internação",
            origem_id="bradesco",  # regra de outro convênio
        )
        r = analisar_guia(guia, [regra])
        assert len(r.riscos) == 0

    def test_regra_global_aplicada_a_qualquer_convenio(self):
        guia = make_guia(tipo_atendimento="Internação", convenio_id="unimed")
        regra = make_regra(
            campo="tipoAtendimento", operador="igual", valor="Internação",
            origem_id="global",
        )
        r = analisar_guia(guia, [regra])
        assert len(r.riscos) == 1

    def test_regra_inativa_ignorada(self):
        guia = make_guia(tipo_atendimento="Internação")
        regra = make_regra(campo="tipoAtendimento", operador="igual", valor="Internação")
        regra.ativo = False
        r = analisar_guia(guia, [regra])
        assert len(r.riscos) == 0


class TestTissParser:
    def test_parse_xml_valido(self):
        from app.services.tiss_parser import parse_tiss
        xml = b"""<?xml version="1.0" encoding="UTF-8"?>
<ans:mensagemTISS xmlns:ans="http://www.ans.gov.br/padroes/tiss/schemas">
  <ans:cabecalho>
    <ans:identificacaoTransacao>
      <ans:tipoTransacao>ENVIO_LOTE_GUIAS</ans:tipoTransacao>
      <ans:dataRegistroTransacao>2024-11-15</ans:dataRegistroTransacao>
    </ans:identificacaoTransacao>
    <ans:origem>
      <ans:identificacaoContratado>
        <ans:nomeContratado>Hospital Teste</ans:nomeContratado>
      </ans:identificacaoContratado>
    </ans:origem>
    <ans:versaoPadrao>3.05.00</ans:versaoPadrao>
  </ans:cabecalho>
  <ans:prestadorParaOperadora>
    <ans:loteGuias>
      <ans:numeroLote>001</ans:numeroLote>
      <ans:guiasTISS>
        <ans:guiaSP-SADT>
          <ans:cabecalhoGuia>
            <ans:registroANS>123456</ans:registroANS>
            <ans:numeroGuiaPrestador>G-001</ans:numeroGuiaPrestador>
          </ans:cabecalhoGuia>
          <ans:dadosBeneficiario>
            <ans:nomeBeneficiario>Maria Silva</ans:nomeBeneficiario>
          </ans:dadosBeneficiario>
          <ans:dadosAtendimento>
            <ans:tipoAtendimento>02</ans:tipoAtendimento>
            <ans:dataAtendimento>2024-11-10</ans:dataAtendimento>
          </ans:dadosAtendimento>
          <ans:procedimentosExecutados>
            <ans:procedimento>
              <ans:codigoProcedimento>31005039</ans:codigoProcedimento>
              <ans:descricaoProcedimento>Consulta</ans:descricaoProcedimento>
              <ans:valorProcedimento>42.50</ans:valorProcedimento>
            </ans:procedimento>
          </ans:procedimentosExecutados>
          <ans:valorTotal>
            <ans:valorTotalGeral>42.50</ans:valorTotalGeral>
          </ans:valorTotal>
          <ans:diagnostico>
            <ans:codigoDiagnostico>J18.9</ans:codigoDiagnostico>
          </ans:diagnostico>
        </ans:guiaSP-SADT>
      </ans:guiasTISS>
    </ans:loteGuias>
  </ans:prestadorParaOperadora>
</ans:mensagemTISS>"""
        r = parse_tiss(xml)
        assert r.sucesso is True
        assert len(r.guias) == 1
        assert r.guias[0].numero_guia == "G-001"
        assert r.guias[0].paciente_nome == "Maria Silva"
        assert r.guias[0].cid_principal == "J18.9"
        assert r.lote_info is not None
        assert r.lote_info.numero_lote == "001"

    def test_parse_xml_invalido(self):
        from app.services.tiss_parser import parse_tiss
        r = parse_tiss(b"isto nao e xml")
        assert r.sucesso is False
        assert any(l["tipo"] == "error" for l in r.logs)
