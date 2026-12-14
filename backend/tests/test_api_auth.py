"""Autenticação por API_TOKEN e mascaramento dos segredos em /api/settings."""

import httpx
import pytest

from app.core.config import get_settings
from app.db import repositories
from app.db.models import Job
from app.db.session import get_db
from app.main import app


@pytest.fixture
async def client(session_factory):
    async def override_get_db():
        async with session_factory() as session:
            yield session

    app.dependency_overrides[get_db] = override_get_db
    # Sem lifespan: o agendador não sobe (rotas testadas aqui não o usam)
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as c:
        yield c
    app.dependency_overrides.clear()


@pytest.fixture
def token(monkeypatch):
    monkeypatch.setattr(get_settings(), "api_token", "s3gredo")
    return {"Authorization": "Bearer s3gredo"}


async def test_api_open_without_token_configured(client):
    response = await client.get("/api/settings")
    assert response.status_code == 200
    assert (await client.get("/api/health")).json()["auth_required"] is False


async def test_protected_routes_require_token(client, token):
    for path in ("/api/settings", "/api/jobs", "/api/searches", "/api/settings/usage", "/api/auth/check"):
        response = await client.get(path)
        assert response.status_code == 401, path
    wrong = await client.get("/api/settings", headers={"Authorization": "Bearer errado"})
    assert wrong.status_code == 401
    assert (await client.get("/api/settings", headers=token)).status_code == 200
    assert (await client.get("/api/auth/check", headers=token)).json() == {"ok": True}


async def test_public_routes_stay_open(client, token, session_factory):
    health = await client.get("/api/health")
    assert health.status_code == 200 and health.json()["auth_required"] is True

    async with session_factory() as session:
        job = Job(user_id=1, dedup_hash="h", title="Dev", company="Acme",
                  url="https://acme.com/vaga", source="fake")
        session.add(job)
        await session.commit()
        job_id = job.id
    redirect = await client.get(f"/api/jobs/{job_id}/go")
    assert redirect.status_code == 302
    assert redirect.headers["location"] == "https://acme.com/vaga"


async def test_settings_never_return_secrets(client):
    saved = await client.put("/api/settings", json={
        "telegram_bot_token": "123456:ABCDEFGHIJ-tok9",
        "telegram_chat_id": "42",
        "telegram_enabled": True,
        "discord_webhook_url": "https://discord.com/api/webhooks/1/xyzW",
        "discord_enabled": True,
    })
    assert saved.status_code == 200
    for body in (saved.json(), (await client.get("/api/settings")).json()):
        assert body["telegram_bot_token"] == "••••tok9"
        assert body["telegram_bot_token_set"] is True
        assert body["discord_webhook_url"] == "••••xyzW"
        assert "ABCDEF" not in str(body) and "webhooks" not in str(body)
        assert body["telegram_chat_id"] == "42"


async def test_settings_update_keeps_or_clears_secrets(client, session_factory):
    await client.put("/api/settings", json={
        "telegram_bot_token": "123456:ABCDEFGHIJ-tok9",
        "discord_webhook_url": "https://discord.com/api/webhooks/1/xyzW",
    })
    # Campo omitido/null = mantém; "" = remove
    await client.put("/api/settings", json={
        "telegram_bot_token": None, "discord_webhook_url": "", "hard_skills": ["python"],
    })
    async with session_factory() as session:
        row = await repositories.get_settings_row(session)
        assert row.telegram_bot_token == "123456:ABCDEFGHIJ-tok9"
        assert row.discord_webhook_url is None
        assert row.hard_skills == ["python"]


async def test_usage_endpoint(client):
    body = (await client.get("/api/settings/usage")).json()
    assert body["credits_used"] == 0
    assert body["monthly_budget"] == get_settings().serpapi_monthly_budget
