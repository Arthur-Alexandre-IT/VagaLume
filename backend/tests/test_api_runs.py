"""API: "Rodar agora" em segundo plano, recálculo do ⭐ ao salvar skills, CORS."""

import asyncio

import httpx
import pytest

from app.core.config import Settings
from app.db import repositories
from app.db.session import get_db, get_factory
from app.main import app
from app.services import search_service
from tests.test_search_service import FakeSource, create_search, make_raw


@pytest.fixture
async def client(session_factory):
    async def override_get_db():
        async with session_factory() as session:
            yield session

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_factory] = lambda: session_factory
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as c:
        yield c
    app.dependency_overrides.clear()


async def test_run_now_is_async_and_pollable(client, session_factory, monkeypatch):
    monkeypatch.setattr(search_service, "get_sources", lambda: [FakeSource([make_raw(1), make_raw(2)])])
    search_id = await create_search(session_factory)

    response = await client.post(f"/api/searches/{search_id}/run")
    assert response.status_code == 202
    run = response.json()
    assert run["status"] in ("running", "success")

    for _ in range(100):
        body = (await client.get(f"/api/searches/{search_id}/runs/{run['id']}")).json()
        if body["status"] != "running":
            break
        await asyncio.sleep(0.02)
    assert body["status"] == "success"
    assert body["new_jobs"] == 2
    assert body["serpapi_credits"] == 0


async def test_get_run_of_other_search_is_404(client, session_factory):
    a = await create_search(session_factory)
    b = await create_search(session_factory)
    async with session_factory() as session:
        run = await repositories.create_run(session, a, "manual")
    assert (await client.get(f"/api/searches/{b}/runs/{run.id}")).status_code == 404


async def test_changing_skills_recomputes_history(client, session_factory):
    search_id = await create_search(session_factory)
    await search_service.run_search(
        search_id, "manual", session_factory,
        sources=[FakeSource([make_raw(1, description="Python, Spark e Airflow.")])],
    )
    async with session_factory() as session:
        _, total = await repositories.list_jobs(session, profile_only=True)
    assert total == 0

    await client.put("/api/settings", json={"hard_skills": ["spark", "airflow"]})
    async with session_factory() as session:
        jobs, total = await repositories.list_jobs(session, profile_only=True)
    assert total == 1
    assert jobs[0].matched_skills == ["spark", "airflow"]


def test_cors_origins_from_env():
    settings = Settings(cors_origins="https://vagas.exemplo.com/, http://localhost:5173")
    assert settings.cors_origin_list == [
        "http://localhost:5173", "http://127.0.0.1:5173", "https://vagas.exemplo.com",
    ]
