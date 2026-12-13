"""Vaga cujo envio falhou em todos os canais deve ser reenviada depois —
a dedup já a considera "vista", então sem reenvio ela se perderia."""

from app.db import repositories
from app.db.models import Job
from app.notifiers.telegram import TelegramNotifier
from app.services.search_service import run_search
from tests.test_search_service import FakeSource, create_search, make_raw


async def enable_telegram(session_factory) -> None:
    async with session_factory() as session:
        row = await repositories.get_settings_row(session)
        row.telegram_bot_token = "123:abc"
        row.telegram_chat_id = "42"
        row.telegram_enabled = True
        await session.commit()


def fake_telegram(monkeypatch, outcomes: list[bool]) -> list[list[str]]:
    """Substitui o envio do Telegram; cada chamada consome um resultado e
    registra os títulos enviados."""
    sent: list[list[str]] = []

    async def send_jobs(self, search_name: str, jobs: list[Job]) -> bool:
        sent.append([j.title for j in jobs])
        return outcomes.pop(0)

    monkeypatch.setattr(TelegramNotifier, "send_jobs", send_jobs)
    return sent


async def all_jobs(session_factory) -> list[Job]:
    async with session_factory() as session:
        jobs, _ = await repositories.list_jobs(session)
        return jobs


async def test_failed_notification_is_resent_on_next_run(session_factory, monkeypatch):
    await enable_telegram(session_factory)
    sent = fake_telegram(monkeypatch, [False, True])
    search_id = await create_search(session_factory)

    first = await run_search(search_id, "scheduled", session_factory, sources=[FakeSource([make_raw(1)])])
    assert first.new_jobs == 1
    assert first.status == "partial"  # falha de envio aparece no status
    jobs = await all_jobs(session_factory)
    assert jobs[0].notify_pending is True
    assert jobs[0].notified_at is None

    # Próxima execução: nenhuma vaga nova, mas a pendente é reenviada
    second = await run_search(search_id, "scheduled", session_factory, sources=[FakeSource([make_raw(1)])])
    assert second.new_jobs == 0
    assert sent == [["Dev Python 1"], ["Dev Python 1"]]
    jobs = await all_jobs(session_factory)
    assert jobs[0].notify_pending is False
    assert jobs[0].notified_at is not None


async def test_pending_sent_together_with_new_jobs(session_factory, monkeypatch):
    await enable_telegram(session_factory)
    sent = fake_telegram(monkeypatch, [False, True])
    search_id = await create_search(session_factory)

    await run_search(search_id, "manual", session_factory, sources=[FakeSource([make_raw(1)])])
    await run_search(search_id, "manual", session_factory, sources=[FakeSource([make_raw(1), make_raw(2)])])
    assert sorted(sent[1]) == ["Dev Python 1", "Dev Python 2"]
    assert all(j.notify_pending is False and j.notified_at for j in await all_jobs(session_factory))


async def test_delivered_jobs_are_not_resent(session_factory, monkeypatch):
    await enable_telegram(session_factory)
    sent = fake_telegram(monkeypatch, [True, True])
    search_id = await create_search(session_factory)

    await run_search(search_id, "scheduled", session_factory, sources=[FakeSource([make_raw(1)])])
    await run_search(search_id, "scheduled", session_factory, sources=[FakeSource([make_raw(1)])])
    assert sent == [["Dev Python 1"]]  # segunda execução: nada novo, nada pendente


async def test_no_channel_configured_does_not_mark_pending(session_factory):
    """Sem canal configurado não houve falha de envio: nada fica pendente
    (senão, ao configurar o Telegram, chegaria o histórico inteiro)."""
    search_id = await create_search(session_factory)
    await run_search(search_id, "manual", session_factory, sources=[FakeSource([make_raw(1)])])
    jobs = await all_jobs(session_factory)
    assert jobs[0].notify_pending is False


async def test_pending_is_scoped_to_its_search(session_factory, monkeypatch):
    await enable_telegram(session_factory)
    sent = fake_telegram(monkeypatch, [False, True])
    search_a = await create_search(session_factory, name="A")
    search_b = await create_search(session_factory, name="B")

    await run_search(search_a, "manual", session_factory, sources=[FakeSource([make_raw(1)])])
    await run_search(search_b, "manual", session_factory, sources=[FakeSource([make_raw(2)])])
    assert sent[1] == ["Dev Python 2"]  # a pendente da busca A espera a busca A
