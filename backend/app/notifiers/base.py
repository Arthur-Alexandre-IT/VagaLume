from abc import ABC, abstractmethod

import httpx
from tenacity import RetryCallState, wait_exponential

from app.db.models import Job

MAX_RETRY_AFTER_SECONDS = 60.0
_backoff = wait_exponential(multiplier=1, min=1, max=10)


def is_retryable(exc: BaseException) -> bool:
    """Vale tentar de novo: falha de rede, 429 (rate limit) e 5xx. Um 4xx
    (token errado, HTML inválido, webhook apagado) falharia igual de novo."""
    if isinstance(exc, httpx.HTTPStatusError):
        code = exc.response.status_code
        return code == 429 or code >= 500
    return isinstance(exc, httpx.TransportError)


def retry_after_seconds(exc: BaseException | None) -> float | None:
    """Tempo pedido pelo servidor num 429: header Retry-After ou o campo
    `retry_after` do JSON (Discord: `retry_after`; Telegram:
    `parameters.retry_after`)."""
    if not isinstance(exc, httpx.HTTPStatusError) or exc.response.status_code != 429:
        return None
    response = exc.response
    try:
        body = response.json()
    except ValueError:
        body = {}
    candidates = [
        (body.get("parameters") or {}).get("retry_after") if isinstance(body, dict) else None,
        body.get("retry_after") if isinstance(body, dict) else None,
        response.headers.get("Retry-After"),
    ]
    for value in candidates:
        try:
            if value is not None:
                return min(max(float(value), 0.0), MAX_RETRY_AFTER_SECONDS)
        except (TypeError, ValueError):
            continue
    return None


def wait_for_retry(retry_state: RetryCallState) -> float:
    """Espera o que o servidor pediu (429) ou backoff exponencial."""
    outcome = retry_state.outcome
    exc = outcome.exception() if outcome is not None else None
    requested = retry_after_seconds(exc)
    return requested if requested is not None else _backoff(retry_state)


class Notifier(ABC):
    """Canal de notificação. Implementações fazem a própria formatação,
    agrupamento/paginação e retry. `send_jobs` NUNCA deve levantar exceção —
    falha de envio retorna False e é logada, sem travar o fluxo da busca."""

    name: str = "base"

    # Base pública do backend; quando definida, os links das notificações
    # passam por /api/jobs/{id}/go, que marca a vaga como clicada e
    # redireciona para a URL real
    link_base: str | None = None

    def job_link(self, job: Job) -> str:
        if self.link_base:
            return f"{self.link_base.rstrip('/')}/api/jobs/{job.id}/go"
        return job.url

    @abstractmethod
    async def send_jobs(self, search_name: str, jobs: list[Job]) -> bool:
        """Envia as vagas novas. Retorna True se todos os lotes foram entregues."""

    @abstractmethod
    async def send_text(self, text: str) -> bool:
        """Envia um texto avulso (ex.: resumo silencioso de 'nada novo')."""
