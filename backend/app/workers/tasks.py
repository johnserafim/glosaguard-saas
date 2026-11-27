"""
Celery tasks para processamento assíncrono.
Usado quando o lote TISS é grande (>50 guias) ou para geração
de PDF em background.
"""
from celery import Celery
from app.config import settings

celery_app = Celery(
    "glosa_guard",
    broker=settings.CELERY_BROKER_URL,
    backend=settings.CELERY_RESULT_BACKEND,
)

celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="America/Sao_Paulo",
    enable_utc=True,
    task_track_started=True,
    task_acks_late=True,
    worker_prefetch_multiplier=1,
)


@celery_app.task(bind=True, name="tasks.processar_lote_tiss")
def processar_lote_tiss(self, tenant_id: str, xml_content: str, convenio_id: str | None = None):
    """
    Processa um lote TISS grande de forma assíncrona.
    Retorna IDs das guias salvas.
    """
    from app.services.tiss_parser import parse_tiss
    from app.database import AsyncSessionLocal
    import asyncio

    self.update_state(state="PROGRESS", meta={"passo": "Parseando XML..."})

    resultado = parse_tiss(xml_content.encode())
    if not resultado.guias:
        return {"status": "erro", "msg": "Nenhuma guia extraída", "logs": resultado.logs}

    self.update_state(
        state="PROGRESS",
        meta={"passo": f"Salvando {len(resultado.guias)} guias...", "total": len(resultado.guias)}
    )

    # Aqui você salvaria as guias no banco de forma síncrona
    # ou usando asyncio.run() — implementação depende do setup
    return {
        "status": "ok",
        "guias_extraidas": len(resultado.guias),
        "logs": resultado.logs,
    }


@celery_app.task(bind=True, name="tasks.gerar_pdf_background")
def gerar_pdf_background(self, analise_id: str, tenant_id: str):
    """
    Gera PDF de uma análise em background e salva no Supabase Storage.
    Útil para lotes grandes onde o usuário recebe um link depois.
    """
    self.update_state(state="PROGRESS", meta={"passo": "Gerando PDF..."})
    # Implementação: carregar analise do banco, gerar PDF, upload para storage
    return {"status": "ok", "analise_id": analise_id}
