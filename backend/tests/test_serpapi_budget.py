"""Controle de consumo da SerpAPI: orçamento mensal, páginas reduzidas nas
execuções agendadas e registro dos créditos gastos por execução."""

from datetime import timedelta

import httpx
import respx

from app.core.config import get_settings
from app.db import repositories
from app.db.models import SearchRun
from app.services.search_service import month_start, run_search
from app.sources.base import JobSource, RawJob, SearchParams
from app.sources.serpapi_source import SerpApiGoogleJobsSource, SerpApiLinkedInSource
from tests.test_search_service import create_search, make_raw
from tests.test_sources import _gjobs_page, limiter


class CreditSource(JobSource):
    """Fonte falsa que gasta `cost` créditos SerpAPI por execução."""

    name = "google_jobs"

    def __init__(self, cost: int) -> None:
        self.cost = cost

    async def search(self, params: SearchParams) -> list[RawJob]:
        jobs = []
        for i in range(self.cost):
            if not params.take_serpapi_credit():
                break
            jobs.append(make_raw(i))
        return jobs


def test_take_credit_respects_budget():
    params = SearchParams(query="x", serpapi_budget=2)
    assert params.take_serpapi_credit() and params.take_serpapi_credit()
    assert params.take_serpapi_credit() is False
    assert params.serpapi_used == 2
    assert params.serpapi_budget_hit is True


def test_take_credit_unlimited():
    params = SearchParams(query="x")
    assert all(params.take_serpapi_credit() for _ in range(500))
    assert params.serpapi_budget_hit is False


@respx.mock
async def test_google_jobs_stops_at_budget():
    route = respx.get("https://serpapi.com/search").mock(
        return_value=httpx.Response(200, json=_gjobs_page(["Vaga"], next_token="mais"))
    )
    source = SerpApiGoogleJobsSource("fake-key", limiter(), max_pages=3)
    params = SearchParams(query="dev python", location="brazil", serpapi_budget=1)
    jobs = await source.search(params)
    assert route.call_count == 1
    assert len(jobs) == 1
    assert params.serpapi_budget_hit is True


@respx.mock
async def test_google_jobs_page_override_for_scheduled():
    route = respx.get("https://serpapi.com/search").mock(
        return_value=httpx.Response(200, json=_gjobs_page(["Vaga"], next_token="mais"))
    )
    source = SerpApiGoogleJobsSource("fake-key", limiter(), max_pages=3)
    params = SearchParams(query="dev python", location="brazil", serpapi_max_pages=1)
    await source.search(params)
    assert route.call_count == 1
    assert params.serpapi_used == 1


@respx.mock
async def test_linkedin_skips_when_budget_exhausted():
    route = respx.get("https://serpapi.com/search")
    source = SerpApiLinkedInSource("fake-key", limiter())
    params = SearchParams(query="dev python", serpapi_budget=0)
    assert await source.search(params) == []
    assert route.call_count == 0


async def test_run_records_credits_and_enforces_monthly_budget(session_factory, monkeypatch):
    monkeypatch.setattr(get_settings(), "serpapi_monthly_budget", 5)
    search_id = await create_search(session_factory)

    first = await run_search(search_id, "manual", session_factory, sources=[CreditSource(4)])
    assert first.status == "success"

    # Restam 1 crédito: a execução gasta 1 e registra o aviso de orçamento
    second = await run_search(search_id, "manual", session_factory, sources=[CreditSource(4)])
    assert second.status == "partial"
    assert any("orçamento mensal" in e for e in second.errors)

    async with session_factory() as session:
        assert await repositories.serpapi_credits_since(session, month_start()) == 5
        runs = await repositories.list_runs(session, search_id)
        assert sorted(r.serpapi_credits for r in runs) == [1, 4]


async def test_previous_month_does_not_count(session_factory, monkeypatch):
    monkeypatch.setattr(get_settings(), "serpapi_monthly_budget", 5)
    search_id = await create_search(session_factory)
    async with session_factory() as session:
        session.add(SearchRun(
            search_id=search_id, trigger="scheduled", status="success",
            serpapi_credits=100, started_at=month_start() - timedelta(days=1),
        ))
        await session.commit()

    result = await run_search(search_id, "manual", session_factory, sources=[CreditSource(3)])
    assert result.status == "success"


async def test_scheduled_run_uses_scheduled_pages(session_factory, monkeypatch):
    seen: list[int | None] = []

    class SpySource(JobSource):
        name = "spy"

        async def search(self, params: SearchParams) -> list[RawJob]:
            seen.append(params.serpapi_max_pages)
            return []

    monkeypatch.setattr(get_settings(), "serpapi_scheduled_max_pages", 1)
    search_id = await create_search(session_factory)
    await run_search(search_id, "scheduled", session_factory, sources=[SpySource()])
    await run_search(search_id, "manual", session_factory, sources=[SpySource()])
    assert seen == [1, None]  # manual mantém SERPAPI_MAX_PAGES


async def test_budget_zero_means_unlimited(session_factory, monkeypatch):
    monkeypatch.setattr(get_settings(), "serpapi_monthly_budget", 0)
    search_id = await create_search(session_factory)
    result = await run_search(search_id, "manual", session_factory, sources=[CreditSource(50)])
    assert result.status == "success"
