"""Feeds RSS de job boards (ex.: WeWorkRemotely, RemoteOK).

Feeds RSS são publicados justamente para consumo programático, então não há
questão de robots.txt aqui — ainda assim aplicamos rate limiting e um
User-Agent identificável, por educação com os servidores.
"""

import asyncio
import logging
import re

import feedparser
import httpx

from app.core.rate_limit import RateLimiter
from app.sources.base import JobSource, RawJob, SearchParams

logger = logging.getLogger(__name__)

USER_AGENT = "Vagalume/1.0 (job search aggregator)"

# Título comum em feeds: "Empresa: Título da vaga"
_COMPANY_TITLE_RE = re.compile(r"^(?P<company>[^:]{2,60}):\s*(?P<title>.+)$")


class RssSource(JobSource):
    name = "rss"

    def __init__(self, feed_urls: list[str], rate_limiter: RateLimiter) -> None:
        self.feed_urls = feed_urls
        self.rate_limiter = rate_limiter

    async def search(self, params: SearchParams) -> list[RawJob]:
        results = await asyncio.gather(*(self._fetch_feed(url) for url in self.feed_urls))
        jobs = [job for feed_jobs in results for job in feed_jobs]
        return [job for job in jobs if self._matches_query(job, params)]

    async def _fetch_feed(self, url: str) -> list[RawJob]:
        try:
            await self.rate_limiter.acquire()
            async with httpx.AsyncClient(timeout=30, headers={"User-Agent": USER_AGENT}) as client:
                response = await client.get(url, follow_redirects=True)
                response.raise_for_status()
        except httpx.HTTPError as exc:
            # Feed fora do ar não derruba a busca: loga e segue com os demais
            logger.warning("Falha ao buscar feed RSS %s: %s", url, exc)
            return []

        parsed = feedparser.parse(response.text)
        jobs: list[RawJob] = []
        for entry in parsed.entries:
            link = entry.get("link")
            raw_title = (entry.get("title") or "").strip()
            if not link or not raw_title:
                continue
            match = _COMPANY_TITLE_RE.match(raw_title)
            if match:
                company, title = match.group("company").strip(), match.group("title").strip()
            else:
                company, title = "Não informado", raw_title
            jobs.append(
                RawJob(
                    title=title,
                    company=company,
                    url=link,
                    source=self.name,
                    description=entry.get("summary", ""),
                    location=None,
                )
            )
        return jobs

    @staticmethod
    def _matches_query(job: RawJob, params: SearchParams) -> bool:
        """Feeds não aceitam query — filtramos localmente: TODOS os termos
        significativos de ALGUMA das queries (original ou expandida) precisam
        aparecer no título ou descrição. Exigir todos os termos de uma query
        mantém a busca específica; aceitar qualquer uma das variantes
        preserva o ganho da expansão de cargo."""
        text = f"{job.title} {job.description}".casefold()
        for query in params.all_queries:
            terms = [t for t in re.split(r"\W+", query.casefold()) if len(t) >= 3]
            if terms and all(term in text for term in terms):
                return True
            if not terms:
                return True
        return False
