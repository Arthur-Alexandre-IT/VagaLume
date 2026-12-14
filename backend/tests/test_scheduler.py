import pytest

from app.db.models import SavedSearch
from app.services.scheduler_service import SchedulerService, validate_schedule


async def noop_run(search_id: int) -> None:
    pass


def make_search(i: int, **kwargs) -> SavedSearch:
    defaults = dict(
        id=i, user_id=1, name=f"Busca {i}", query="dev", keywords=[], exclude_keywords=[], filters={},
        schedule_type="interval", schedule_value="60", is_active=True,
    )
    defaults.update(kwargs)
    return SavedSearch(**defaults)


async def seed(session_factory, searches: list[SavedSearch]) -> None:
    async with session_factory() as session:
        session.add_all(searches)
        await session.commit()


class TestValidateSchedule:
    def test_accepts_interval_minutes(self):
        validate_schedule("interval", "60")

    def test_accepts_cron_expression(self):
        validate_schedule("cron", "0 9 * * 1-5")

    def test_accepts_none_without_value(self):
        validate_schedule("none", None)

    def test_rejects_non_numeric_interval(self):
        with pytest.raises(ValueError, match="Intervalo inválido"):
            validate_schedule("interval", "abc")

    def test_rejects_too_short_interval(self):
        with pytest.raises(ValueError, match="mínimo"):
            validate_schedule("interval", "1")

    def test_rejects_bad_cron(self):
        with pytest.raises(ValueError, match="cron inválida"):
            validate_schedule("cron", "99 99 * *")

    def test_rejects_missing_value(self):
        with pytest.raises(ValueError, match="requer um valor"):
            validate_schedule("interval", None)


class TestSchedulerService:
    def test_sync_creates_interval_job(self):
        service = SchedulerService(noop_run)
        service.sync_search(make_search(1))
        job = service.scheduler.get_job("search-1")
        assert job is not None

    def test_sync_creates_cron_job(self):
        service = SchedulerService(noop_run)
        service.sync_search(make_search(2, schedule_type="cron", schedule_value="0 9 * * *"))
        assert service.scheduler.get_job("search-2") is not None

    def test_pausing_search_removes_job(self):
        service = SchedulerService(noop_run)
        search = make_search(1)
        service.sync_search(search)
        search.is_active = False
        service.sync_search(search)
        assert service.scheduler.get_job("search-1") is None

    def test_unschedule_removes_job(self):
        service = SchedulerService(noop_run)
        service.sync_search(make_search(1))
        service.unschedule(1)
        assert service.scheduler.get_job("search-1") is None

    async def test_load_jobs_restores_from_database(self, session_factory):
        """Simula um reinício: um serviço novo em folha recarrega os
        agendamentos persistidos no banco."""
        await seed(
            session_factory,
            [
                make_search(1),
                make_search(2, schedule_type="cron", schedule_value="0 9 * * 1-5"),
                make_search(3, is_active=False),          # pausada: não carrega
                make_search(4, schedule_type="none"),      # sem agendamento: não carrega
            ],
        )
        service = SchedulerService(noop_run)  # instância nova = processo reiniciado
        async with session_factory() as session:
            count = await service.load_jobs(session)
        assert count == 2
        assert service.scheduler.get_job("search-1") is not None
        assert service.scheduler.get_job("search-2") is not None
        assert service.scheduler.get_job("search-3") is None
        assert service.scheduler.get_job("search-4") is None

    async def test_load_jobs_skips_corrupt_schedule(self, session_factory):
        await seed(session_factory, [make_search(1, schedule_value="not-a-number"), make_search(2)])
        service = SchedulerService(noop_run)
        async with session_factory() as session:
            count = await service.load_jobs(session)
        assert count == 1
        assert service.scheduler.get_job("search-2") is not None


class TestTimezoneAndReconcile:
    def test_cron_uses_configured_timezone(self):
        service = SchedulerService(noop_run)
        service.sync_search(make_search(1, schedule_type="cron", schedule_value="0 9 * * *"))
        trigger = service.scheduler.get_job("search-1").trigger
        assert str(trigger.timezone) == "America/Sao_Paulo"

    async def test_reconcile_picks_up_changes_from_other_process(self, session_factory):
        await seed(session_factory, [make_search(1), make_search(2)])
        service = SchedulerService(noop_run)
        async with session_factory() as session:
            await service.load_jobs(session)
        job_1 = service.scheduler.get_job("search-1")

        # Outro processo pausou a 2, mudou o intervalo da 1... e criou a 3
        async with session_factory() as session:
            s1 = await session.get(SavedSearch, 1)
            s2 = await session.get(SavedSearch, 2)
            s1.schedule_value = "120"
            s2.is_active = False
            session.add(make_search(3))
            await session.commit()

        async with session_factory() as session:
            stats = await service.reconcile(session)
        assert stats == {"added": 1, "updated": 1, "removed": 1}
        assert service.scheduler.get_job("search-2") is None
        assert service.scheduler.get_job("search-3") is not None
        assert service.scheduler.get_job("search-1") is not job_1

    async def test_reconcile_keeps_unchanged_jobs(self, session_factory):
        await seed(session_factory, [make_search(1)])
        service = SchedulerService(noop_run)
        async with session_factory() as session:
            await service.load_jobs(session)
        job = service.scheduler.get_job("search-1")
        async with session_factory() as session:
            stats = await service.reconcile(session)
        assert stats == {"added": 0, "updated": 0, "removed": 0}
        assert service.scheduler.get_job("search-1") is job  # contagem do intervalo preservada


async def test_leader_lock_is_always_held_outside_postgres(session_factory):
    from sqlalchemy.ext.asyncio import create_async_engine

    from app.services.leader import SchedulerLeaderLock

    engine = create_async_engine("sqlite+aiosqlite://")
    lock = SchedulerLeaderLock(engine)
    assert await lock.try_acquire() is True
    assert lock.held
    await lock.release()
    await engine.dispose()
