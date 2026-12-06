"""Jooble — API pública de vagas (https://jooble.org/api/about)."""

import logging

import httpx

from app.core.rate_limit import RateLimiter
from app.sources.base import JobSource, RawJob, SearchParams
from app.sources.query import build_text_query, english_query

logger = logging.getLogger(__name__)

JOOBLE_URL = "https://jooble.org/api/{key}"


class JoobleSource(JobSource):
    name = "jooble"

    def __init__(self, api_key: str, rate_limiter: RateLimiter) -> None:
        self.api_key = api_key
        self.rate_limiter = rate_limiter

    async def search(self, params: SearchParams) -> list[RawJob]:
        payloads: list[dict] = []
        base = {"keywords": build_text_query(params, include_hints=False)}
        if params.location in ("brazil", "both"):
            # Uma requisição por query expandida (cargos sinônimos)
            for q in params.all_queries:
                keywords = build_text_query(params, include_hints=False, query=q)
                if params.city_filter_active:
                    # Jooble aceita cidade + raio em km diretamente
                    payload = {"keywords": keywords, "location": params.city}
                    if params.radius_km:
                        payload["radius"] = str(params.radius_km)
                    payloads.append(payload)
                else:
                    payloads.append({"keywords": keywords, "location": "Brasil"})
        if params.location in ("global", "both"):
            payloads.append(dict(base))
            # Também em inglês, para achar vagas anunciadas como "Data Engineer"
            translated = english_query(base["keywords"])
            if translated:
                payloads.append({"keywords": translated})

        jobs: list[RawJob] = []
        async with httpx.AsyncClient(timeout=30) as client:
            for payload in payloads:
                await self.rate_limiter.acquire()
                response = await client.post(JOOBLE_URL.format(key=self.api_key), json=payload)
                response.raise_for_status()
                data = response.json()
                for item in data.get("jobs", []):
                    url = item.get("link")
                    title = (item.get("title") or "").strip()
                    if not url or not title:
                        continue
                    jobs.append(
                        RawJob(
                            title=title,
                            company=(item.get("company") or "").strip() or "Não informado",
                            url=url,
                            source=self.name,
                            description=item.get("snippet", ""),
                            location=item.get("location"),
                        )
                    )
        return jobs
