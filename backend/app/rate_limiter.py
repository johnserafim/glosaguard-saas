# app/rate_limiter.py
# Rate limiting manual em memória — sem dependências externas.
# Usa sliding window simples por chave (IP + endpoint).

from collections import defaultdict
from datetime import datetime, timedelta
from fastapi import HTTPException, Request


# { "chave": [timestamp1, timestamp2, ...] }
_hits: dict[str, list[datetime]] = defaultdict(list)


def check_rate_limit(request: Request, limite: int, janela_segundos: int, endpoint: str):
    """
    Lança HTTP 429 se o IP excedeu `limite` requisições em `janela_segundos`.
    Limpa automaticamente timestamps antigos.
    """
    ip = request.client.host if request.client else "unknown"
    chave = f"{ip}:{endpoint}"
    agora = datetime.utcnow()
    janela = timedelta(seconds=janela_segundos)

    # Remover hits fora da janela
    _hits[chave] = [t for t in _hits[chave] if agora - t < janela]

    if len(_hits[chave]) >= limite:
        raise HTTPException(
            status_code=429,
            detail=f"Muitas tentativas. Aguarde {janela_segundos} segundos e tente novamente.",
        )

    _hits[chave].append(agora)
