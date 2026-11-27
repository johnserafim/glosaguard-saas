# app/services/contrato_service.py
"""
Analisa contratos de convênios (PDF) usando a API da Anthropic
e retorna regras no formato GlosaGuard prontas para salvar.
"""
from __future__ import annotations
import json
import re
import httpx
from app.config import settings

ANTHROPIC_URL = "https://api.anthropic.com/v1/messages"
MODEL = "claude-opus-4-6"

SYSTEM_PROMPT = """Você é um especialista em faturamento hospitalar e análise de contratos de planos de saúde no Brasil.
Sua tarefa é analisar contratos/documentos de convênios médicos e extrair regras de glosa específicas.

Retorne APENAS um JSON válido, sem texto antes ou depois, sem markdown, sem blocos de código.
O JSON deve ter exatamente esta estrutura:
{
  "regras": [
    {
      "nome": "Nome curto da regra",
      "descricao": "Descrição técnica da cláusula contratual",
      "categoria": "Categoria (Autorização|Documentação|Prazo|Procedimento|Valor|CID|Internação|Recurso)",
      "nivel": "CRITICO|ALTO|MEDIO|BAIXO",
      "mensagem": "Mensagem clara para o faturista sobre o que verificar/corrigir",
      "peso": 10,
      "condicao": {
        "campo": "nome_do_campo",
        "operador": "==|!=|>|<|>=|<=|contains|not_contains|is_null|is_not_null",
        "valor": "valor_ou_null"
      },
      "condicao_extra": null
    }
  ],
  "resumo": "Resumo em 2-3 frases do que foi encontrado no contrato"
}

Campos disponíveis para condicao.campo:
- numero_autorizacao (número de autorização da guia)
- cid_principal (código CID do diagnóstico)
- valor_total (valor total da guia em reais)
- tipo_atendimento (CONSULTA|AMBULATORIAL|INTERNACAO|URGENCIA|ELETIVO)
- dias_internacao (número de dias de internação)
- procedimentos (lista de procedimentos)

Regras importantes:
- Extraia APENAS regras específicas do contrato, não regras genéricas
- Foco em: prazos, autorizações obrigatórias, limites de valor, documentos exigidos
- Nivel CRITICO = glosa certa se não corrigido
- Nivel ALTO = alto risco de glosa
- Nivel MEDIO = risco moderado
- Nivel BAIXO = atenção recomendada
- peso entre 5 e 30 (CRITICO=25-30, ALTO=15-20, MEDIO=8-12, BAIXO=5-7)
- Gere entre 5 e 20 regras por contrato
"""


def _extrair_texto_pdf(pdf_bytes: bytes) -> str:
    """Extrai texto do PDF usando pypdf."""
    import io
    try:
        from pypdf import PdfReader
        reader = PdfReader(io.BytesIO(pdf_bytes))
        texto = ""
        for page in reader.pages:
            texto += page.extract_text() or ""
        return texto.strip()
    except Exception:
        # Fallback: tentar pdfplumber
        try:
            import pdfplumber
            import io as _io
            with pdfplumber.open(_io.BytesIO(pdf_bytes)) as pdf:
                return "\n".join(p.extract_text() or "" for p in pdf.pages).strip()
        except Exception as e:
            raise ValueError(f"Não foi possível extrair texto do PDF: {e}")


async def analisar_contrato_pdf(
    pdf_bytes: bytes,
    convenio_nome: str,
    convenio_slug: str,
) -> dict:
    """
    Extrai texto do PDF e envia para a API Anthropic.
    Retorna: { "regras": [...], "resumo": "...", "total": N }
    """
    if not settings.ANTHROPIC_API_KEY:
        raise ValueError("ANTHROPIC_API_KEY não configurada")

    texto_contrato = _extrair_texto_pdf(pdf_bytes)
    if not texto_contrato:
        raise ValueError("Não foi possível extrair texto do PDF. Verifique se o arquivo não está protegido.")

    # Limitar a 12000 chars para não estourar o contexto
    if len(texto_contrato) > 12000:
        texto_contrato = texto_contrato[:12000] + "\n\n[... documento truncado ...]"

    payload = {
        "model": MODEL,
        "max_tokens": 4096,
        "system": SYSTEM_PROMPT,
        "messages": [
            {
                "role": "user",
                "content": (
                    f"Analise o contrato do convênio '{convenio_nome}' abaixo e extraia as regras de glosa específicas.\n"
                    f"Use o prefixo '{convenio_slug.upper()[:3]}-IA-' nos códigos das regras.\n"
                    f"Retorne APENAS o JSON, sem texto adicional.\n\n"
                    f"CONTRATO:\n{texto_contrato}"
                ),
            }
        ],
    }

    async with httpx.AsyncClient(timeout=120.0) as client:
        response = await client.post(
            ANTHROPIC_URL,
            headers={
                "x-api-key": settings.ANTHROPIC_API_KEY,
                "anthropic-version": "2023-06-01",
                "content-type": "application/json",
            },
            json=payload,
        )
        if not response.is_success:
            error_body = response.text
            print(f"[CONTRATO] Anthropic API error {response.status_code}: {error_body}")
            raise ValueError(f"Anthropic API {response.status_code}: {error_body}")

    data = response.json()
    raw_text = data["content"][0]["text"].strip()

    # Limpar possível markdown
    raw_text = re.sub(r"^```json\s*", "", raw_text)
    raw_text = re.sub(r"\s*```$", "", raw_text)

    resultado = json.loads(raw_text)

    # Garantir estrutura mínima
    regras = resultado.get("regras", [])
    resumo = resultado.get("resumo", "Análise concluída.")

    # Adicionar código único a cada regra se não tiver
    slug_prefix = convenio_slug.upper()[:3]
    for i, r in enumerate(regras, 1):
        if not r.get("codigo"):
            r["codigo"] = f"{slug_prefix}-IA-{i:03d}"
        # Garantir peso numérico
        r["peso"] = int(r.get("peso", 15))
        # Garantir condicao_extra
        if "condicao_extra" not in r:
            r["condicao_extra"] = None

    return {
        "regras": regras,
        "resumo": resumo,
        "total": len(regras),
    }
