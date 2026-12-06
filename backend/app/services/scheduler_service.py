"""Agendamento de buscas recorrentes com APScheduler.

Persistência: a configuração (schedule_type/schedule_value/is_active) mora na
tabela saved_searches; no startup, `load_jobs()` reconstrói todos os jobs a
partir do banco — assim o agendamento sobrevive a reinícios sem depender de
serialização de jobs (o SQLAlchemyJobStore usa pickle de callables, que quebra
em qualquer refactor; reconstruir do banco é mais robusto).
"""

import logging
from collections.abc import Awaitable, Callable

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger
from apscheduler.triggers.interval import IntervalTrigger

from app.db import repositories
from app.db.models import SavedSearch, ScheduleType

logger = logging.getLogger(__name__)

MIN_INTERVAL_MINUTES = 5  # protege as cotas das APIs de fonte

RunCallable = Callable[[int], Awaitable[None]]


def validate_schedule(schedule_type: str, schedule_value: str | None) -> None:
    """Levanta ValueError se o agendamento for inválido. Usada pela API na
    criação/edição, para o erro chegar ao usuário e não ao agendador."""
    if schedule_type == ScheduleType.NONE:
        return
    if not schedule_value:
        raise ValueError("Agendamento requer um valor (minutos ou expressão cron)")
    if schedule_type == ScheduleType.INTERVAL:
        try:
            minutes = int(schedule_value)
        except ValueError:
            raise ValueError(f"Intervalo inválido: {schedule_value!r} (esperado: minutos, ex.: 60)") from None
        if minutes < MIN_INTERVAL_MINUTES:
            raise ValueError(f"Intervalo mínimo é {MIN_INTERVAL_MINUTES} minutos")
    elif schedule_type == ScheduleType.CRON:
        try:
            CronTrigger.from_crontab(schedule_value)
        except ValueError as exc:
            raise ValueError(f"Expressão cron inválida: {schedule_value!r} ({exc})") from None
    else:
        raise ValueError(f"Tipo de agendamento desconhecido: {schedule_type!r}")


def _build_trigger(search: SavedSearch) -> IntervalTrigger | CronTrigger:
    if search.schedule_type == ScheduleType.INTERVAL:
        return IntervalTrigger(minutes=int(search.schedule_value))
    return CronTrigger.from_crontab(search.schedule_value)


class SchedulerService:
    def __init__(self, run_callable: RunCallable) -> None:
        self._run = run_callable
        self.scheduler = AsyncIOScheduler(timezone="UTC")

    def start(self) -> None:
        self.scheduler.start()

    def shutdown(self) -> None:
        if self.scheduler.running:
            self.scheduler.shutdown(wait=False)

    @staticmethod
    def _job_id(search_id: int) -> str:
        return f"search-{search_id}"

    def sync_search(self, search: SavedSearch) -> None:
        """Cria/atualiza/remove o job conforme o estado atual da busca.
        Chamada após criar, editar, pausar ou reativar uma busca."""
        job_id = self._job_id(search.id)
        existing = self.scheduler.get_job(job_id)
        if existing is not None:
            existing.remove()
        if search.is_active and search.schedule_type != ScheduleType.NONE and search.schedule_value:
            self.scheduler.add_job(
                self._run,
                trigger=_build_trigger(search),
                args=[search.id],
                id=job_id,
                name=search.name,
                replace_existing=True,
                misfire_grace_time=300,
                coalesce=True,  # execuções perdidas (app parado) viram uma só
                max_instances=1,  # nunca duas execuções simultâneas da mesma busca
            )
            logger.info("Agendada busca #%d (%s: %s)", search.id, search.schedule_type, search.schedule_value)
        else:
            logger.info("Busca #%d sem agendamento ativo", search.id)

    def unschedule(self, search_id: int) -> None:
        job = self.scheduler.get_job(self._job_id(search_id))
        if job is not None:
            job.remove()

    async def load_jobs(self, session) -> int:
        """Reconstrói os jobs a partir do banco (chamada no startup)."""
        searches = await repositories.list_active_scheduled_searches(session)
        for search in searches:
            try:
                self.sync_search(search)
            except (ValueError, TypeError) as exc:
                # Valor inválido persistido não pode impedir o startup
                logger.error("Ignorando agendamento inválido da busca #%d: %s", search.id, exc)
        count = len(self.scheduler.get_jobs())
        logger.info("%d agendamento(s) carregado(s) do banco", count)
        return count
