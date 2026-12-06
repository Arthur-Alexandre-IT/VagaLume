import httpx
import respx

from app.db.models import Job
from app.notifiers.discord import DiscordNotifier
from app.notifiers.telegram import TelegramNotifier


def make_job(i: int) -> Job:
    return Job(
        id=i,
        title=f"Vaga {i}",
        company="Acme",
        url=f"https://acme.com/jobs/{i}",
        description_summary="Resumo curto.",
        source="test",
        dedup_hash=f"hash{i}",
        user_id=1,
    )


def test_telegram_pagination_by_count():
    jobs = [make_job(i) for i in range(20)]
    batches = TelegramNotifier("token", "chat")._paginate(jobs)
    assert len(batches) == 3  # 8 + 8 + 4
    assert sum(len(b) for b in batches) == 20


def test_link_goes_through_click_tracker_when_base_url_set():
    notifier = TelegramNotifier("token", "chat", link_base="http://localhost:8000")
    message = notifier._format_job(make_job(7))
    assert "http://localhost:8000/api/jobs/7/go" in message
    assert "acme.com" not in message


def test_link_is_direct_without_base_url():
    notifier = TelegramNotifier("token", "chat")
    assert "https://acme.com/jobs/7" in notifier._format_job(make_job(7))


def test_discord_embed_uses_click_tracker():
    notifier = DiscordNotifier("https://discord.test/webhook", link_base="http://localhost:8000/")
    embed = notifier._job_embed(make_job(3))
    assert embed["url"] == "http://localhost:8000/api/jobs/3/go"


@respx.mock
async def test_telegram_sends_multiple_messages():
    route = respx.post(url__regex=r"https://api\.telegram\.org/.*").mock(
        return_value=httpx.Response(200, json={"ok": True})
    )
    notifier = TelegramNotifier("token", "chat")
    ok = await notifier.send_jobs("Minha busca", [make_job(i) for i in range(20)])
    assert ok is True
    assert route.call_count == 3


@respx.mock
async def test_telegram_failure_returns_false_without_raising():
    respx.post(url__regex=r"https://api\.telegram\.org/.*").mock(return_value=httpx.Response(500))
    notifier = TelegramNotifier("token", "chat")
    ok = await notifier.send_jobs("Busca", [make_job(1)])
    assert ok is False


@respx.mock
async def test_telegram_retries_on_error_then_succeeds():
    route = respx.post(url__regex=r"https://api\.telegram\.org/.*")
    route.side_effect = [httpx.Response(500), httpx.Response(200, json={"ok": True})]
    notifier = TelegramNotifier("token", "chat")
    ok = await notifier.send_jobs("Busca", [make_job(1)])
    assert ok is True
    assert route.call_count == 2


@respx.mock
async def test_discord_batches_ten_embeds_per_message():
    route = respx.post("https://discord.test/webhook").mock(return_value=httpx.Response(204))
    notifier = DiscordNotifier("https://discord.test/webhook")
    ok = await notifier.send_jobs("Busca", [make_job(i) for i in range(15)])
    assert ok is True
    assert route.call_count == 2
    first_payload = route.calls[0].request.content
    import json

    assert len(json.loads(first_payload)["embeds"]) == 10
