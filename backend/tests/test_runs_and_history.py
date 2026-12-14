"""Execução em segundo plano, vínculo vaga↔buscas, descrição completa,
recálculo do match de perfil e execuções travadas."""

import asyncio
from datetime import timedelta

from app.db import repositories
from app.db.models import SearchRun, utcnow
from app.services import profile, search_service
from app.services.search_service import run_search, start_search_run
from tests.test_search_service import FakeSource, create_search, make_raw


async def wait_run(session_factory, run_id: int, timeout: float = 5.0) -> SearchRun:
    deadline = asyncio.get_running_loop().time() + timeout
    while True:
        async with session_factory() as session:
            run = await repositories.get_run(session, run_id)
            if run.status != "running":
                return run
        assert asyncio.get_running_loop().time() < deadline, "execução não terminou"
        await asyncio.sleep(0.02)


async def test_background_run_returns_immediately_and_finishes(session_factory, monkeypatch):
    gate = asyncio.Event()

    class SlowSource(FakeSource):
        async def search(self, params):
            await gate.wait()
            return self.jobs

    monkeypatch.setattr(search_service, "get_sources", lambda: [SlowSource([make_raw(1)])])
    search_id = await create_search(session_factory)

    run_id, already = await start_search_run(search_id, "manual", session_factory)
    assert already is False
    async with session_factory() as session:
        assert (await repositories.get_run(session, run_id)).status == "running"

    # Segundo clique enquanto roda: devolve a mesma execução, não dispara outra
    again_id, already = await start_search_run(search_id, "manual", session_factory)
    assert (again_id, already) == (run_id, True)

    gate.set()
    run = await wait_run(session_factory, run_id)
    assert run.status == "success" and run.new_jobs == 1
    async with session_factory() as session:
        assert len(await repositories.list_runs(session, search_id)) == 1


async def test_unexpected_error_does_not_leave_run_running(session_factory, monkeypatch):
    search_id = await create_search(session_factory)

    def boom(*args, **kwargs):
        raise RuntimeError("bug")

    monkeypatch.setattr(search_service.relevance, "filter_relevant", boom)
    try:
        await run_search(search_id, "manual", session_factory, sources=[FakeSource([make_raw(1)])])
    except Exception:  # noqa: BLE001
        pass
    async with session_factory() as session:
        run = (await repositories.list_runs(session, search_id))[0]
        assert run.status == "error"
        assert "bug" in run.errors[0]


async def test_stale_running_runs_are_failed(session_factory):
    search_id = await create_search(session_factory)
    async with session_factory() as session:
        session.add(SearchRun(search_id=search_id, trigger="manual", status="running",
                              started_at=utcnow() - timedelta(hours=1)))
        session.add(SearchRun(search_id=search_id, trigger="manual", status="running"))
        await session.commit()
        failed = await repositories.fail_stale_runs(session, before=utcnow() - timedelta(minutes=10))
    assert failed == 1


async def test_job_found_by_two_searches_shows_in_both(session_factory):
    search_a = await create_search(session_factory, name="A")
    search_b = await create_search(session_factory, name="B")
    source = FakeSource([make_raw(1)])

    await run_search(search_a, "manual", session_factory, sources=[source])
    result_b = await run_search(search_b, "manual", session_factory, sources=[source])
    assert result_b.new_jobs == 0  # dedup por usuário continua valendo

    async with session_factory() as session:
        _, total_a = await repositories.list_jobs(session, search_id=search_a)
        _, total_b = await repositories.list_jobs(session, search_id=search_b)
        _, total = await repositories.list_jobs(session)
    assert (total_a, total_b, total) == (1, 1, 1)


async def test_relinking_is_idempotent(session_factory):
    search_id = await create_search(session_factory)
    source = FakeSource([make_raw(1)])
    for _ in range(3):
        await run_search(search_id, "manual", session_factory, sources=[source])
    async with session_factory() as session:
        _, total = await repositories.list_jobs(session, search_id=search_id)
    assert total == 1


async def test_full_description_is_stored(session_factory):
    search_id = await create_search(session_factory)
    long_desc = "<p>Vaga Python.</p> " + "Requisitos: Spark e Airflow. " * 50
    await run_search(search_id, "manual", session_factory,
                     sources=[FakeSource([make_raw(1, description=long_desc)])])
    async with session_factory() as session:
        jobs, _ = await repositories.list_jobs(session)
    assert "<p>" not in jobs[0].description
    assert len(jobs[0].description) > len(jobs[0].description_summary)


async def test_recompute_profile_uses_full_description(session_factory):
    search_id = await create_search(session_factory)
    desc = "Vaga Python. " * 60 + "Também usamos Spark e Airflow."  # skills só no fim
    await run_search(search_id, "manual", session_factory,
                     sources=[FakeSource([make_raw(1, description=desc)])])
    async with session_factory() as session:
        jobs = await repositories.list_jobs_for_profile(session)
        assert jobs[0].profile_match is False
        changed = profile.recompute_jobs(jobs, ["spark", "airflow"])
        await session.commit()
    assert changed == 1
    async with session_factory() as session:
        jobs, _ = await repositories.list_jobs(session, profile_only=True)
    assert jobs[0].matched_skills == ["spark", "airflow"]
