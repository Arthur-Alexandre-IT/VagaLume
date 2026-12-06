"""Adzuna — API pública de vagas (https://developer.adzuna.com/)."""

import logging

import httpx

from app.core.rate_limit import RateLimiter
from app.sources.base import JobSource, RawJob, SearchParams
from app.sources.query import build_text_query, english_query

logger = logging.getLogger(__name__)

ADZUNA_URL = "https://api.adzuna.com/v1/api/jobs/{country}/search/1"

_COUNTRIES_BY_LOCATION = {
    "brazil": ["br"],
    "global": ["us", "gb"],
    "both": ["br", "us", "gb"],
}


class AdzunaSource(JobSource):
    name = "adzuna"

    def __init__(self, app_id: str, app_key: str, rate_limiter: RateLimiter) -> None:
        self.app_id = app_id
        self.app_key = app_key
        self.rate_limiter = rate_limiter

    async def search(self, params: SearchParams) -> list[RawJob]:
        countries = _COUNTRIES_BY_LOCATION.get(params.location, ["br"])
        jobs: list[RawJob] = []
        async with httpx.AsyncClient(timeout=30) as client:
            query = build_text_query(params, include_hints=False)
            translated = english_query(query)
            for country in countries:
                # No Brasil, roda também as queries expandidas (cargos
                # sinônimos); nos países de língua inglesa, só a tradução da
                # principal ("Engenheiro de Dados" → "Data Engineer")
                if country == "br":
                    whats = [build_text_query(params, include_hints=False, query=q) for q in params.all_queries]
                else:
                    whats = [translated or query]
                for what in whats:
                    request_params = {
                        "app_id": self.app_id,
                        "app_key": self.app_key,
                        "what": what,
                        "results_per_page": 50,
                        "content-type": "application/json",
                    }
                    # Adzuna tem suporte nativo a raio: `where` + `distance` (km)
                    if params.city_filter_active:
                        request_params["where"] = params.city
                        if params.radius_km:
                            request_params["distance"] = params.radius_km
                    await self.rate_limiter.acquire()
                    response = await client.get(ADZUNA_URL.format(country=country), params=request_params)
                    response.raise_for_status()
                    data = response.json()
                    for item in data.get("results", []):
                        url = item.get("redirect_url")
                        title = (item.get("title") or "").strip()
                        if not url or not title:
                            continue
                        jobs.append(
                            RawJob(
                                title=title,
                                company=(item.get("company") or {}).get("display_name", "Não informado"),
                                url=url,
                                source=self.name,
                                description=item.get("description", ""),
                                location=(item.get("location") or {}).get("display_name"),
                            )
                        )
        return jobs
