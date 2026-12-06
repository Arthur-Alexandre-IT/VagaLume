"""Notificações via Discord Webhook (embeds, até 10 por mensagem)."""

import logging

import httpx
from tenacity import retry, retry_if_exception_type, stop_after_attempt, wait_exponential

from app.db.models import Job
from app.notifiers.base import Notifier

logger = logging.getLogger(__name__)

EMBEDS_PER_MESSAGE = 10
EMBED_COLOR = 0xF5A623  # âmbar vagalume
PROFILE_MATCH_COLOR = 0x4CAF50  # verde: vaga que combina com o perfil


class DiscordNotifier(Notifier):
    name = "discord"

    def __init__(self, webhook_url: str, link_base: str | None = None) -> None:
        self.webhook_url = webhook_url
        self.link_base = link_base

    async def send_jobs(self, search_name: str, jobs: list[Job]) -> bool:
        batches = [jobs[i : i + EMBEDS_PER_MESSAGE] for i in range(0, len(jobs), EMBEDS_PER_MESSAGE)]
        ok = True
        for index, batch in enumerate(batches, start=1):
            page = f" ({index}/{len(batches)})" if len(batches) > 1 else ""
            payload = {
                "content": f"🔎 **{search_name}**{page} — {len(jobs)} vaga(s) nova(s)",
                "embeds": [self._job_embed(job) for job in batch],
            }
            if not await self._safe_post(payload):
                ok = False
        return ok

    async def send_text(self, text: str) -> bool:
        return await self._safe_post({"content": text})

    async def _safe_post(self, payload: dict) -> bool:
        try:
            await self._post(payload)
            return True
        except Exception as exc:  # noqa: BLE001 — nunca propagar falha de notificação
            logger.error("Discord: falha ao enviar mensagem após retries: %s", exc)
            return False

    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=1, max=10),
        retry=retry_if_exception_type(httpx.HTTPError),
        reraise=True,
    )
    async def _post(self, payload: dict) -> None:
        async with httpx.AsyncClient(timeout=15) as client:
            response = await client.post(self.webhook_url, json=payload)
            response.raise_for_status()


    def _job_embed(self, job: Job) -> dict:
        description = job.description_summary or ""
        if job.profile_match:
            skills = ", ".join(job.matched_skills or [])
            tag = f"🎯 **Combina com seu perfil**{f': {skills}' if skills else ''}"
            description = f"{tag}\n{description}" if description else tag
        footer = f"🏢 {job.company}" + (f" · 📍 {job.location}" if job.location else "")
        title = f"⭐ {job.title}" if job.profile_match else job.title
        return {
            "title": title[:256],
            "url": self.job_link(job),
            "description": description[:2000],
            "color": PROFILE_MATCH_COLOR if job.profile_match else EMBED_COLOR,
            "footer": {"text": footer[:2048]},
        }
