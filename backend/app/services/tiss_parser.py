"""
Parser TISS/ANS — lxml.
Suporta: guiaSP-SADT, guiaInternacao, guiaHonorario, guiaConsulta
Padrão TISS 3.05.00 (namespace ans:) — tolerante a variações de estrutura
"""
from __future__ import annotations
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from lxml import etree
import re

NS = "http://www.ans.gov.br/padroes/tiss/schemas"
NSMAP = {"ans": NS}

TIPO_ATENDIMENTO_MAP = {
    "01": "CONSULTA",
    "02": "Ambulatorial",
    "03": "Ambulatorial",
    "04": "Ambulatorial",
    "05": "Urgência",
    "06": "Ambulatorial",
    "07": "Internação",
    "08": "Internação",
    "09": "Internação",
    "10": "Internação",
    "11": "Internação",
    "12": "Internação",
}

# Tags canônicas + aliases encontrados na prática
TIPOS_GUIA = [
    "guiaSP-SADT",
    "guiaSADT",
    "guiaSpSadt",
    "guiaInternacao",
    "guiaResumoInternacao",
    "guiaSolicInternacao",
    "guiaHonorario",
    "guiaConsulta",
]

# Mapa de alias → label de exibição
TIPO_GUIA_LABEL = {
    "guiaSP-SADT":          "SP/SADT",
    "guiaSADT":             "SP/SADT",
    "guiaSpSadt":           "SP/SADT",
    "guiaInternacao":       "Internação",
    "guiaResumoInternacao": "Internação",
    "guiaSolicInternacao":  "Internação",
    "guiaHonorario":        "Honorário",
    "guiaConsulta":         "CONSULTA",
}


@dataclass
class ProcedimentoTISS:
    codigo: str
    descricao: str
    valor: Decimal
    quantidade: int = 1


@dataclass
class GuiaTISS:
    numero_guia: str
    numero_autorizacao: str | None
    paciente_nome: str
    paciente_carteira: str | None
    data_atendimento: str
    tipo_atendimento: str
    cid_principal: str
    dias_internacao: int
    valor_total: Decimal
    registro_ans: str
    tipo_guia: str
    nome_plano: str = ""
    procedimentos: list[ProcedimentoTISS] = field(default_factory=list)


@dataclass
class LoteInfo:
    versao: str
    numero_lote: str
    nome_prestador: str
    data_transacao: str
    tipo_transacao: str
    registro_ans: str = ""   # registroANS da operadora (cabecalho/destino)


@dataclass
class ResultadoParser:
    guias: list[GuiaTISS] = field(default_factory=list)
    lote_info: LoteInfo | None = None
    logs: list[dict] = field(default_factory=list)
    sucesso: bool = True

    def log(self, tipo: str, msg: str):
        self.logs.append({"tipo": tipo, "msg": msg})


def _tag(local: str) -> str:
    return f"{{{NS}}}{local}"


def _localname(tag) -> str:
    return etree.QName(tag).localname


def _find(node, path: str) -> etree._Element | None:
    """Busca com namespace, tolerante a prefixos."""
    parts = path.split("/")
    current = node
    for part in parts:
        found = current.find(f"{{{NS}}}{part}")
        if found is None:
            found = next(
                (c for c in current if _localname(c.tag) == part),
                None,
            )
        if found is None:
            return None
        current = found
    return current


def _find_any(node, *paths: str) -> etree._Element | None:
    """Tenta múltiplos caminhos, retorna o primeiro que encontrar."""
    for path in paths:
        el = _find(node, path)
        if el is not None:
            return el
    return None


def _text(node, path: str, default: str = "") -> str:
    el = _find(node, path)
    return (el.text or "").strip() if el is not None else default


def _text_any(node, *paths: str, default: str = "") -> str:
    """Tenta múltiplos caminhos, retorna o primeiro texto não-vazio."""
    for path in paths:
        val = _text(node, path)
        if val:
            return val
    return default


def _decimal(node, path: str, default: Decimal = Decimal("0")) -> Decimal:
    raw = _text(node, path)
    if not raw:
        return default
    try:
        return Decimal(raw.replace(",", "."))
    except InvalidOperation:
        return default


def _decimal_any(node, *paths: str, default: Decimal = Decimal("0")) -> Decimal:
    for path in paths:
        raw = _text(node, path)
        if raw:
            try:
                return Decimal(raw.replace(",", "."))
            except InvalidOperation:
                pass
    return default


def _parse_tipo_atendimento(codigo: str) -> str:
    return TIPO_ATENDIMENTO_MAP.get(codigo.strip(), "AMBULATORIAL")


def _parse_procedimentos(guia_node) -> tuple[list[ProcedimentoTISS], Decimal]:
    """
    Aceita duas estruturas:
    1. <procedimentosExecutados><procedimento>...  (guiaSP-SADT / guiaInternacao)
    2. <procedimento>...  diretamente na guia      (guiaConsulta / guiaHonorario)
    """
    procs = []
    total = Decimal("0")

    # Tentar container padrão primeiro
    container = _find(guia_node, "procedimentosExecutados")
    if container is not None:
        # Tenta filhos diretos "procedimento"
        proc_nodes = [c for c in container if _localname(c.tag) == "procedimento"]
        # Fallback: "procedimentoExecutado" (variação comum)
        if not proc_nodes:
            exec_nodes = [c for c in container if _localname(c.tag) == "procedimentoExecutado"]
            # Dentro de cada procedimentoExecutado pode ter <procedimento> ou os campos diretos
            unwrapped = []
            for en in exec_nodes:
                inner = _find(en, "procedimento")
                if inner is not None:
                    # copiar campos de valor do pai para o inner se não existirem
                    for field_name in ("valorExecutado", "valorProcedimento"):
                        if _find(inner, field_name) is None:
                            val_node = _find(en, field_name)
                            if val_node is not None:
                                inner.append(val_node)
                    unwrapped.append(inner)
                else:
                    # o próprio nó é o procedimento
                    unwrapped.append(en)
            proc_nodes = unwrapped
    else:
        # Fallback: procedimento(s) diretamente na guia
        proc_nodes = [c for c in guia_node if _localname(c.tag) == "procedimento"]

    for proc_node in proc_nodes:
        # codigoProcedimento (padrão) ou itemProcedimento/codigoProcedimento
        codigo = _text_any(
            proc_node,
            "codigoProcedimento",
            "itemProcedimento/codigoProcedimento",
        )
        descricao = _text_any(
            proc_node,
            "descricaoProcedimento",
            "itemProcedimento/descricaoProcedimento",
        ) or codigo
        valor = _decimal_any(
            proc_node,
            "valorProcedimento",
            "valorUnitario",
            "valorExecutado",
            "itemProcedimento/valorUnitario",
        )
        qty_raw = _text_any(proc_node, "quantidadeExecutada", "quantidade") or "1"
        try:
            quantidade = int(qty_raw)
        except ValueError:
            quantidade = 1

        if codigo:
            procs.append(ProcedimentoTISS(
                codigo=codigo,
                descricao=descricao,
                valor=valor,
                quantidade=quantidade,
            ))
            total += valor * quantidade

    return procs, total


def parse_tiss(xml_bytes: bytes | str) -> ResultadoParser:
    result = ResultadoParser()

    # ── Parse XML ──────────────────────────────────────────────────────────────
    try:
        if isinstance(xml_bytes, str):
            xml_bytes = xml_bytes.encode("utf-8")

        # Injetar namespace ans: se o XML usar o prefixo sem declará-lo
        xml_str = xml_bytes.decode("utf-8", errors="replace")
        if "ans:" in xml_str and "xmlns:ans" not in xml_str:
            # Adiciona declaração de namespace na primeira tag que usa ans:
            xml_str = xml_str.replace(
                "ans:", "", 1  # remove prefixo temporariamente para injetar
            )
            # Abordagem mais robusta: substituir primeira tag raiz
            import re as _re
            def _inject_ns(m):
                tag = m.group(0)
                ns_decl = f' xmlns:ans="{NS}"'
                # inserir antes do > ou />
                return _re.sub(r'(\s*/?>)', ns_decl + r'\1', tag, count=1)
            # Restaurar e injetar namespace na tag raiz
            xml_str = xml_bytes.decode("utf-8", errors="replace")
            first_tag_match = _re.search(r'<ans:\w+', xml_str)
            if first_tag_match:
                root_tag = first_tag_match.group(0)[1:]  # remove <
                xml_str = xml_str.replace(
                    first_tag_match.group(0),
                    first_tag_match.group(0) + f' xmlns:ans="{NS}"',
                    1
                )
            xml_bytes = xml_str.encode("utf-8")

        root = etree.fromstring(xml_bytes)
    except etree.XMLSyntaxError as e:
        result.sucesso = False
        result.log("error", f"XML inválido: {e}")
        return result

    # ── Cabeçalho do lote ──────────────────────────────────────────────────────
    try:
        cab = _find(root, "cabecalho")
        if cab is not None:
            # numeroLote pode estar em dois lugares
            numero_lote = _text_any(
                root,
                "prestadorParaOperadora/loteGuias/numeroLote",
                "prestadorParaOperadora/loteGuias/guiasTISS/../numeroLote",
            )
            if not numero_lote:
                lote_node = _find(root, "prestadorParaOperadora/loteGuias")
                if lote_node is not None:
                    numero_lote = _text(lote_node, "numeroLote") or ""
            # Fallback: usar sequencialTransacao do cabeçalho como número do lote
            if not numero_lote and cab is not None:
                numero_lote = _text(cab, "identificacaoTransacao/sequencialTransacao") or "?"

            # nome prestador — várias possíveis localizações
            nome_prestador = _text_any(
                cab,
                "origem/identificacaoContratado/nomeContratado",
                "origem/identificacaoPrestador/nomeContratado",
                "origem/identificacaoPrestador/codigoPrestadorNaOperadora",
            ) or "?"

            # registroANS da operadora — fica no destino do cabeçalho
            reg_ans_header = _text_any(
                cab,
                "destino/registroANS",
                "destino/identificacaoOperadora/registroANS",
                "registroANS",
            ) or ""

            result.lote_info = LoteInfo(
                versao=_text(cab, "versaoPadrao") or "?",
                numero_lote=numero_lote or "?",
                nome_prestador=nome_prestador,
                data_transacao=_text(cab, "identificacaoTransacao/dataRegistroTransacao") or "?",
                tipo_transacao=_text(cab, "identificacaoTransacao/tipoTransacao") or "?",
                registro_ans=reg_ans_header,
            )
            result.log("info", (
                f"Versão TISS: {result.lote_info.versao} | "
                f"Prestador: {result.lote_info.nome_prestador} | "
                f"Lote: {result.lote_info.numero_lote}"
            ))
    except Exception as e:
        result.log("warn", f"Cabeçalho parcialmente lido: {e}")

    # ── Guias ──────────────────────────────────────────────────────────────────
    # Suporte a fragmentos: se o root element em si É uma guia (sem envelope mensagemTISS)
    root_local = _localname(root.tag)
    if root_local in TIPOS_GUIA:
        result.log("info", f"XML fragmento detectado: root element é <{root_local}>")
        if result.lote_info is None:
            result.lote_info = LoteInfo(
                versao="3.05.00", numero_lote="FRAG-001",
                nome_prestador="Importação direta", data_transacao="", tipo_transacao="ENVIO_LOTE_GUIAS",
            )

    total_encontradas = 0
    for tipo_guia in TIPOS_GUIA:
        # Verifica root primeiro (fragmento), depois itera descendentes
        nodes_to_check = []
        if root_local == tipo_guia:
            nodes_to_check = [root]
        nodes_to_check += [n for n in root.iter(_tag(tipo_guia)) if n is not root]
        for guia_node in nodes_to_check:
            total_encontradas += 1
            try:
                # numeroGuiaPrestador — localizado em cabecalhoGuia ou dadosGeraisGuia
                numero_guia = _text_any(
                    guia_node,
                    "cabecalhoGuia/numeroGuiaPrestador",
                    "dadosGeraisGuia/numeroGuiaPrestador",
                    "dadosGuia/numeroGuiaPrestador",
                )
                if not numero_guia:
                    numero_guia = f"TISS-AUTO-{total_encontradas:04d}"

                # autorização
                autorizacao_raw = _text_any(
                    guia_node,
                    "cabecalhoGuia/numeroGuiaOperadora",
                    "dadosGeraisGuia/numeroGuiaOperadora",
                    "dadosGuia/numeroGuiaAutorizacao",
                )
                autorizacao = autorizacao_raw if autorizacao_raw else None

                # dados do beneficiário
                paciente_nome = _text_any(
                    guia_node,
                    "dadosBeneficiario/nomeBeneficiario",
                    "dadosPaciente/nomePaciente",
                ) or "Beneficiário"
                paciente_carteira = _text_any(
                    guia_node,
                    "dadosBeneficiario/numeroCarteira",
                    "dadosPaciente/numeroCarteira",
                ) or None

                # data de atendimento
                data_atendimento = _text_any(
                    guia_node,
                    "dadosAtendimento/dataAtendimento",
                    "dadosInternacao/dataInicioFaturamento",
                    "dadosInternacao/dataInternacao",
                    "dadosGeraisGuia/dataEmissaoGuia",
                    "dadosGuia/dataSolicitacao",
                    "dadosGeraisGuia/dataAutorizacao",
                )

                # tipo de atendimento
                tipo_atend_cod = _text_any(
                    guia_node,
                    "dadosAtendimento/tipoAtendimento",
                    "dadosGeraisGuia/tipoAtendimento",
                ) or "02"
                # guiaConsulta é sempre consulta
                if tipo_guia == "guiaConsulta":
                    tipo_atendimento = "CONSULTA"
                elif tipo_guia in ("guiaInternacao", "guiaResumoInternacao", "guiaSolicInternacao"):
                    tipo_atendimento = "INTERNACAO"
                else:
                    tipo_atendimento = _parse_tipo_atendimento(tipo_atend_cod)

                # CID
                cid = _text_any(
                    guia_node,
                    "dadosDiagnostico/diagnosticoPrincipal/codigoDiagnostico",
                    "diagnostico/codigoDiagnostico",
                    "dadosAtendimento/codigoCID",
                    "dadosAtendimento/cid",
                    "cid",
                ) or "Z99.9"

                # dias de internação
                dias_raw = _text_any(
                    guia_node,
                    "dadosAtendimento/diasInternacao",
                    "dadosInternacao/quantidadeDiarias",
                )
                if dias_raw:
                    try:
                        dias_internacao = int(dias_raw)
                    except ValueError:
                        dias_internacao = 1
                elif tipo_atendimento == "INTERNACAO":
                    # Calcular dias pela diferença de datas se disponível
                    from datetime import date as _date
                    dt_ini = _text(guia_node, "dadosInternacao/dataInicioFaturamento")
                    dt_fim = _text(guia_node, "dadosInternacao/dataFimFaturamento")
                    if dt_ini and dt_fim:
                        try:
                            dias_internacao = (_date.fromisoformat(dt_fim) - _date.fromisoformat(dt_ini)).days or 1
                        except Exception:
                            dias_internacao = 1
                    else:
                        dias_internacao = 1
                else:
                    dias_internacao = 0

                # registro ANS (operadora)
                nome_plano = _text_any(
                    guia_node,
                    "dadosGeraisGuia/nomePlano",
                    "nomePlano",
                    "cabecalhoGuia/nomePlano",
                ) or ""

                registro_ans = _text_any(
                    guia_node,
                    "cabecalhoGuia/registroANS",
                    "dadosGeraisGuia/registroANS",
                ) or (result.lote_info.registro_ans if result.lote_info else "") or ""

                # procedimentos
                procs, valor_calculado = _parse_procedimentos(guia_node)

                # valor total
                valor_total_raw = _decimal_any(
                    guia_node,
                    "valorTotal/valorTotalGeral",
                    "dadosGeraisGuia/valorTotal",
                    "dadosInternacao/valorTotal",
                    "valorTotalGeral",
                )
                valor_total = valor_total_raw if valor_total_raw > 0 else valor_calculado

                tipo_guia_label = TIPO_GUIA_LABEL.get(tipo_guia, tipo_guia)

                g = GuiaTISS(
                    numero_guia=numero_guia,
                    numero_autorizacao=autorizacao,
                    paciente_nome=paciente_nome,
                    paciente_carteira=paciente_carteira,
                    data_atendimento=data_atendimento,
                    tipo_atendimento=tipo_atendimento,
                    cid_principal=cid,
                    dias_internacao=dias_internacao,
                    valor_total=valor_total,
                    registro_ans=registro_ans,
                    tipo_guia=tipo_guia_label,
                    nome_plano=nome_plano,
                    procedimentos=procs,
                )
                result.guias.append(g)
                result.log("ok", f"Guia {numero_guia} — {paciente_nome} ({tipo_guia_label}) extraída com sucesso")

            except Exception as e:
                result.log("warn", f"Guia #{total_encontradas} ({tipo_guia}): {e}")

    if not result.guias:
        result.sucesso = False
        result.log("warn", "Nenhuma guia encontrada. Verifique a estrutura do XML.")
    else:
        result.log("info", f"Total: {len(result.guias)} guia(s) extraída(s) de {total_encontradas} encontrada(s).")

    return result
