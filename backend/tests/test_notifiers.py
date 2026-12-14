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


@respx.mock
async def test_telegram_does_not_retry_client_errors():
    """4xx (token errado, HTML inválido) falharia igual de novo: sem retry."""
    route = respx.post(url__regex=r"https://api\.telegram\.org/.*").mock(return_value=httpx.Response(400))
    ok = await TelegramNotifier("token", "chat").send_jobs("Busca", [make_job(1)])
    assert ok is False
    assert route.call_count == 1


@respx.mock
async def test_telegram_retries_after_rate_limit():
    route = respx.post(url__regex=r"https://api\.telegram\.org/.*")
    route.side_effect = [
        httpx.Response(429, json={"ok": False, "parameters": {"retry_after": 0}}),
        httpx.Response(200, json={"ok": True}),
    ]
    ok = await TelegramNotifier("token", "chat").send_jobs("Busca", [make_job(1)])
    assert ok is True
    assert route.call_count == 2


@respx.mock
async def test_discord_retries_after_rate_limit():
    route = respx.post("https://discord.test/webhook")
    route.side_effect = [httpx.Response(429, json={"retry_after": 0}), httpx.Response(204)]
    ok = await DiscordNotifier("https://discord.test/webhook").send_text("oi")
    assert ok is True
    assert route.call_count == 2


def _status_error(code: int, **kwargs) -> httpx.HTTPStatusError:
    request = httpx.Request("POST", "https://x.test")
    return httpx.HTTPStatusError("erro", request=request, response=httpx.Response(code, request=request, **kwargs))


def test_retry_after_parsing():
    from app.notifiers.base import MAX_RETRY_AFTER_SECONDS, is_retryable, retry_after_seconds

    assert retry_after_seconds(_status_error(429, json={"parameters": {"retry_after": 7}})) == 7
    assert retry_after_seconds(_status_error(429, json={"retry_after": 1.5})) == 1.5
    assert retry_after_seconds(_status_error(429, headers={"Retry-After": "3"})) == 3
    assert retry_after_seconds(_status_error(429, json={"retry_after": 9999})) == MAX_RETRY_AFTER_SECONDS
    assert retry_after_seconds(_status_error(500)) is None
    assert is_retryable(_status_error(503)) and is_retryable(_status_error(429))
    assert not is_retryable(_status_error(400)) and not is_retryable(_status_error(404))
    assert is_retryable(httpx.ConnectError("sem rede"))
