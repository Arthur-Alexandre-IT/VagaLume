"""Notificações via Telegram Bot API (sendMessage com HTML)."""

import html
import logging

import httpx
from tenacity import retry, retry_if_exception_type, stop_after_attempt, wait_exponential

from app.db.models import Job
from app.notifiers.base import Notifier

logger = logging.getLogger(__name__)

TELEGRAM_API = "https://api.telegram.org/bot{token}/sendMessage"
MAX_MESSAGE_CHARS = 3800  # limite real é 4096; margem para o cabeçalho
JOBS_PER_MESSAGE = 8


class TelegramNotifier(Notifier):
    name = "telegram"

    def __init__(self, bot_token: str, chat_id: str, link_base: str | None = None) -> None:
        self.bot_token = bot_token
        self.chat_id = chat_id
        self.link_base = link_base

    async def send_jobs(self, search_name: str, jobs: list[Job]) -> bool:
        batches = self._paginate(jobs)
        ok = True
        for index, batch in enumerate(batches, start=1):
            page = f" ({index}/{len(batches)})" if len(batches) > 1 else ""
            header = (
                f"🔎 <b>{html.escape(search_name)}</b>{page}\n"
                f"✨ {len(jobs)} vaga{'s' if len(jobs) != 1 else ''} nova{'s' if len(jobs) != 1 else ''}\n\n"
            )
            body = "\n\n".join(self._format_job(job) for job in batch)
            if not await self.send_text(header + body):
                ok = False
        return ok

    async def send_text(self, text: str) -> bool:
        try:
            await self._post(text)
            return True
        except Exception as exc:  # noqa: BLE001 — nunca propagar falha de notificação
            logger.error("Telegram: falha ao enviar mensagem após retries: %s", exc)
            return False

    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=1, max=10),
        retry=retry_if_exception_type(httpx.HTTPError),
        reraise=True,
    )
    async def _post(self, text: str) -> None:
        async with httpx.AsyncClient(timeout=15) as client:
            response = await client.post(
                TELEGRAM_API.format(token=self.bot_token),
                json={
                    "chat_id": self.chat_id,
                    "text": text,
                    "parse_mode": "HTML",
                    "disable_web_page_preview": True,
                },
            )
            response.raise_for_status()


    def _format_job(self, job: Job) -> str:
        star = "⭐ " if job.profile_match else ""
        link = html.escape(self.job_link(job), quote=True)
        parts = [f"{star}💼 <a href=\"{link}\">{html.escape(job.title)}</a>"]
        line2 = f"🏢 {html.escape(job.company)}"
        if job.location:
            line2 += f" · 📍 {html.escape(job.location)}"
        parts.append(line2)
        if job.profile_match:
            skills = ", ".join(job.matched_skills or [])
            parts.append(f"🎯 <b>Combina com seu perfil</b>{f': {html.escape(skills)}' if skills else ''}")
        if job.description_summary:
            parts.append(f"<i>{html.escape(job.description_summary)}</i>")
        return "\n".join(parts)

    def _paginate(self, jobs: list[Job]) -> list[list[Job]]:
        """Agrupa por quantidade e por tamanho estimado da mensagem."""
        batches: list[list[Job]] = []
        current: list[Job] = []
        current_size = 0
        for job in jobs:
            size = len(self._format_job(job)) + 2
            if current and (len(current) >= JOBS_PER_MESSAGE or current_size + size > MAX_MESSAGE_CHARS):
                batches.append(current)
                current, current_size = [], 0
            current.append(job)
            current_size += size
        if current:
            batches.append(current)
        return batches
