from app.db import repositories
from app.db.models import SavedSearch
from app.services.search_service import run_search
from app.sources.base import JobSource, RawJob, SearchParams


class FakeSource(JobSource):
    name = "fake"

    def __init__(self, jobs: list[RawJob]) -> None:
        self.jobs = jobs

    async def search(self, params: SearchParams) -> list[RawJob]:
        return self.jobs


class BrokenSource(JobSource):
    name = "broken"

    async def search(self, params: SearchParams) -> list[RawJob]:
        raise RuntimeError("API fora do ar")


def make_raw(i: int, **kwargs) -> RawJob:
    defaults = dict(
        title=f"Dev Python {i}",
        company="Acme",
        url=f"https://acme.com/jobs/{i}",
        source="fake",
        description="Vaga de desenvolvedor Python. Trabalho remoto.",
    )
    defaults.update(kwargs)
    return RawJob(**defaults)


async def create_search(session_factory, **kwargs) -> int:
    defaults = dict(user_id=1, name="Python", query="dev python", keywords=[], exclude_keywords=[], filters={})
    defaults.update(kwargs)
    async with session_factory() as session:
        search = SavedSearch(**defaults)
        session.add(search)
        await session.commit()
        return search.id


async def test_first_run_saves_all_jobs(session_factory):
    search_id = await create_search(session_factory)
    source = FakeSource([make_raw(1), make_raw(2)])
    result = await run_search(search_id, "manual", session_factory, sources=[source])
    assert result.status == "success"
    assert result.new_jobs == 2


async def test_second_run_never_duplicates(session_factory):
    """Requisito crítico: a mesma vaga NUNCA é salva/notificada duas vezes."""
    search_id = await create_search(session_factory)
    source = FakeSource([make_raw(1), make_raw(2)])

    first = await run_search(search_id, "scheduled", session_factory, sources=[source])
    assert first.new_jobs == 2

    second = await run_search(search_id, "scheduled", session_factory, sources=[source])
    assert second.new_jobs == 0
    assert second.total_found == 2  # encontrou, mas reconheceu como já vistas

    async with session_factory() as session:
        jobs, total = await repositories.list_jobs(session)
        assert total == 2


async def test_url_tracking_variations_do_not_duplicate(session_factory):
    search_id = await create_search(session_factory)
    await run_search(
        search_id, "manual", session_factory,
        sources=[FakeSource([make_raw(1, url="https://acme.com/jobs/1?utm_source=linkedin")])],
    )
    result = await run_search(
        search_id, "manual", session_factory,
        sources=[FakeSource([make_raw(1, url="https://www.acme.com/jobs/1/")])],
    )
    assert result.new_jobs == 0


async def test_same_job_from_two_sources_saved_once(session_factory):
    search_id = await create_search(session_factory)
    a = FakeSource([make_raw(1)])
    b = FakeSource([make_raw(1)])
    result = await run_search(search_id, "manual", session_factory, sources=[a, b])
    assert result.new_jobs == 1


async def test_same_job_different_urls_saved_once(session_factory):
    """Dedup secundária: mesma vaga (empresa+título) publicada com URLs
    diferentes em fontes diferentes só é salva/notificada uma vez."""
    search_id = await create_search(session_factory)
    linkedin = FakeSource([make_raw(1, url="https://linkedin.com/jobs/view/999")])
    site = FakeSource([make_raw(1, url="https://acme.gupy.io/jobs/dev-python")])
    result = await run_search(search_id, "manual", session_factory, sources=[linkedin, site])
    assert result.new_jobs == 1


async def test_same_job_different_url_across_runs_not_duplicated(session_factory):
    search_id = await create_search(session_factory)
    await run_search(
        search_id, "scheduled", session_factory,
        sources=[FakeSource([make_raw(1, url="https://linkedin.com/jobs/view/999")])],
    )
    second = await run_search(
        search_id, "scheduled", session_factory,
        sources=[FakeSource([make_raw(1, url="https://acme.gupy.io/jobs/dev-python")])],
    )
    assert second.new_jobs == 0


async def test_unknown_company_jobs_are_not_collapsed(session_factory):
    """Vagas de empresas desconhecidas não entram na dedup secundária."""
    search_id = await create_search(session_factory)
    a = make_raw(1, company="Não informado", url="https://board.com/1")
    b = make_raw(2, company="Não informado", title="Dev Python 1", url="https://board.com/2")
    result = await run_search(search_id, "manual", session_factory, sources=[FakeSource([a, b])])
    assert result.new_jobs == 2


async def test_irrelevant_domain_filtered_in_flow(session_factory):
    """Pós-filtro de relevância integrado: busca de dados não salva
    Engenheiro Civil nem Engenheiro de Software genérico."""
    search_id = await create_search(session_factory, query="Engenheiro de Dados")
    source = FakeSource(
        [
            make_raw(1, title="Engenheiro de Dados Pleno"),
            make_raw(2, title="Engenheiro Civil Pleno"),
            make_raw(3, title="Engenheiro de Software"),
        ]
    )
    result = await run_search(search_id, "manual", session_factory, sources=[source])
    assert result.new_jobs == 1
    async with session_factory() as session:
        jobs, _ = await repositories.list_jobs(session)
        assert jobs[0].title == "Engenheiro de Dados Pleno"


async def test_broken_source_does_not_stop_others(session_factory):
    search_id = await create_search(session_factory)
    result = await run_search(
        search_id, "manual", session_factory, sources=[BrokenSource(), FakeSource([make_raw(1)])]
    )
    assert result.status == "partial"
    assert result.new_jobs == 1
    assert any("broken" in e for e in result.errors)


async def test_filters_applied_in_flow(session_factory):
    search_id = await create_search(
        session_factory,
        exclude_keywords=["php"],
        filters={"seniorities": ["senior"], "work_models": [], "location": "both"},
    )
    source = FakeSource(
        [
            make_raw(1, title="Dev Python Sênior"),
            make_raw(2, title="Dev Python Júnior"),
            make_raw(3, title="Dev PHP Sênior", description="Vaga de PHP"),
        ]
    )
    result = await run_search(search_id, "manual", session_factory, sources=[source])
    assert result.new_jobs == 1
    async with session_factory() as session:
        jobs, _ = await repositories.list_jobs(session)
        assert jobs[0].title == "Dev Python Sênior"


async def test_profile_match_marked_in_flow(session_factory):
    """Vagas cujas hard skills batem com o perfil são marcadas."""
    from app.db.models import UserSettings
    from sqlalchemy import select

    async with session_factory() as session:
        row = (await session.scalars(select(UserSettings).where(UserSettings.user_id == 1))).one()
        row.hard_skills = ["python", "aws", "docker"]
        await session.commit()

    search_id = await create_search(session_factory)
    source = FakeSource(
        [
            make_raw(1, description="Vaga com Python, AWS e Docker no dia a dia"),
            make_raw(2, description="Vaga de desenvolvedor Python genérica"),
        ]
    )
    await run_search(search_id, "manual", session_factory, sources=[source])
    async with session_factory() as session:
        jobs, _ = await repositories.list_jobs(session)
        by_url = {j.url: j for j in jobs}
        assert by_url["https://acme.com/jobs/1"].profile_match is True
        assert set(by_url["https://acme.com/jobs/1"].matched_skills) == {"python", "aws", "docker"}
        assert by_url["https://acme.com/jobs/2"].profile_match is False

        only_profile, total = await repositories.list_jobs(session, profile_only=True)
        assert total == 1 and only_profile[0].url == "https://acme.com/jobs/1"


async def test_click_tracking_flow(session_factory):
    """Marcar clique é idempotente e o filtro vistas/não vistas funciona."""
    search_id = await create_search(session_factory)
    await run_search(
        search_id, "manual", session_factory, sources=[FakeSource([make_raw(1), make_raw(2)])]
    )
    async with session_factory() as session:
        jobs, _ = await repositories.list_jobs(session)
        assert all(j.clicked_at is None for j in jobs)

        clicked = await repositories.mark_job_clicked(session, jobs[0].id)
        first_click = clicked.clicked_at
        assert first_click is not None
        again = await repositories.mark_job_clicked(session, jobs[0].id)
        assert again.clicked_at == first_click  # idempotente

        unseen, total_unseen = await repositories.list_jobs(session, clicked=False)
        seen, total_seen = await repositories.list_jobs(session, clicked=True)
        assert total_unseen == 1 and total_seen == 1
        assert seen[0].id == jobs[0].id

        assert await repositories.mark_job_clicked(session, 99999) is None


async def test_run_history_is_recorded(session_factory):
    search_id = await create_search(session_factory)
    await run_search(search_id, "manual", session_factory, sources=[FakeSource([make_raw(1)])])
    async with session_factory() as session:
        runs = await repositories.list_runs(session, search_id)
        assert len(runs) == 1
        assert runs[0].trigger == "manual"
        assert runs[0].status == "success"
        assert runs[0].new_jobs == 1
        assert runs[0].finished_at is not None
