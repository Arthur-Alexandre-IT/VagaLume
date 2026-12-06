from abc import ABC, abstractmethod

from app.db.models import Job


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
