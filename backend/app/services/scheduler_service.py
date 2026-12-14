"""Agendamento de buscas recorrentes com APScheduler.

Persistência: a configuração (schedule_type/schedule_value/is_active) mora na
tabela saved_searches; no startup, `load_jobs()` reconstrói todos os jobs a
partir do banco — assim o agendamento sobrevive a reinícios sem depender de
serialização de jobs (o SQLAlchemyJobStore usa pickle de callables, que quebra
em qualquer refactor; reconstruir do banco é mais robusto).

Fuso: expressões cron são interpretadas no fuso TIMEZONE (padrão
America/Sao_Paulo) — "0 9 * * 1-5" = 9h no horário de Brasília.

Vários processos (workers do uvicorn, réplicas): só UM deve agendar, senão
cada busca roda em dobro. `main.py` elege um líder com advisory lock do
Postgres; os demais só atendem a API. Como uma edição pode cair num processo
que não é o líder, o líder reconcilia os jobs com o banco periodicamente
(`reconcile`), além do `sync_search` imediato no próprio processo.
"""

import logging
from collections.abc import Awaitable, Callable
from zoneinfo import ZoneInfo

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger
from apscheduler.triggers.interval import IntervalTrigger

from app.core.config import get_settings
from app.db import repositories
from app.db.models import SavedSearch, ScheduleType

logger = logging.getLogger(__name__)

MIN_INTERVAL_MINUTES = 5  # protege as cotas das APIs de fonte

RunCallable = Callable[[int], Awaitable[None]]

RECONCILE_JOB_ID = "reconcile-schedules"


def scheduler_timezone() -> ZoneInfo:
    return ZoneInfo(get_settings().timezone)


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
            CronTrigger.from_crontab(schedule_value, timezone=scheduler_timezone())
        except ValueError as exc:
            raise ValueError(f"Expressão cron inválida: {schedule_value!r} ({exc})") from None
    else:
        raise ValueError(f"Tipo de agendamento desconhecido: {schedule_type!r}")


def _build_trigger(search: SavedSearch) -> IntervalTrigger | CronTrigger:
    tz = scheduler_timezone()
    if search.schedule_type == ScheduleType.INTERVAL:
        return IntervalTrigger(minutes=int(search.schedule_value), timezone=tz)
    return CronTrigger.from_crontab(search.schedule_value, timezone=tz)


def _signature(search: SavedSearch) -> tuple | None:
    """O que define o job de uma busca; None = não deve haver job."""
    if search.is_active and search.schedule_type != ScheduleType.NONE and search.schedule_value:
        return (search.schedule_type, search.schedule_value, search.name)
    return None


class SchedulerService:
    def __init__(self, run_callable: RunCallable) -> None:
        self._run = run_callable
        self.scheduler = AsyncIOScheduler(timezone=scheduler_timezone())
        # search_id → assinatura do job agendado (para a reconciliação não
        # recriar jobs inalterados, o que reiniciaria a contagem do intervalo)
        self._signatures: dict[int, tuple] = {}

    def start(self, session_factory=None, reconcile_seconds: int = 60) -> None:
        """Inicia o agendador. Com `session_factory`, reconcilia os jobs com o
        banco a cada `reconcile_seconds` (edições feitas em outro processo)."""
        if session_factory is not None:
            async def _reconcile_job() -> None:
                try:
                    async with session_factory() as session:
                        await self.reconcile(session)
                except Exception:  # noqa: BLE001 — reconciliação não derruba o agendador
                    logger.exception("Falha ao reconciliar agendamentos com o banco")

            self.scheduler.add_job(
                _reconcile_job, IntervalTrigger(seconds=reconcile_seconds),
                id=RECONCILE_JOB_ID, replace_existing=True, coalesce=True, max_instances=1,
            )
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
        self._signatures.pop(search.id, None)
        signature = _signature(search)
        if signature is not None:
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
            self._signatures[search.id] = signature
            logger.info("Agendada busca #%d (%s: %s)", search.id, search.schedule_type, search.schedule_value)
        else:
            logger.info("Busca #%d sem agendamento ativo", search.id)

    def unschedule(self, search_id: int) -> None:
        self._signatures.pop(search_id, None)
        job = self.scheduler.get_job(self._job_id(search_id))
        if job is not None:
            job.remove()

    def search_job_count(self) -> int:
        return len(self._signatures)

    async def reconcile(self, session) -> dict[str, int]:
        """Alinha os jobs com o banco: cria os que faltam, recria os que
        mudaram e remove os de buscas apagadas/pausadas. Jobs inalterados
        ficam como estão."""
        wanted = {s.id: s for s in await repositories.list_active_scheduled_searches(session)}
        stats = {"added": 0, "updated": 0, "removed": 0}
        for search_id in list(self._signatures):
            if search_id not in wanted:
                self.unschedule(search_id)
                stats["removed"] += 1
        for search_id, search in wanted.items():
            current = self._signatures.get(search_id)
            if current == _signature(search):
                continue
            try:
                self.sync_search(search)
            except (ValueError, TypeError) as exc:
                logger.error("Ignorando agendamento inválido da busca #%d: %s", search_id, exc)
                continue
            stats["updated" if current else "added"] += 1
        if any(stats.values()):
            logger.info("Agendamentos reconciliados com o banco: %s", stats)
        return stats

    async def load_jobs(self, session) -> int:
        """Reconstrói os jobs a partir do banco (chamada no startup)."""
        searches = await repositories.list_active_scheduled_searches(session)
        for search in searches:
            try:
                self.sync_search(search)
            except (ValueError, TypeError) as exc:
                # Valor inválido persistido não pode impedir o startup
                logger.error("Ignorando agendamento inválido da busca #%d: %s", search.id, exc)
        count = self.search_job_count()
        logger.info("%d agendamento(s) carregado(s) do banco", count)
        return count
