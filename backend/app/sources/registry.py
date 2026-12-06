"""Registro de fontes: cada fonte só entra se a chave correspondente existir
no ambiente. Para adicionar uma fonte nova, implemente JobSource e inclua um
bloco aqui — nada mais muda no sistema."""

import logging

from app.core.config import Settings, get_settings
from app.core.rate_limit import RateLimiter
from app.sources.adzuna_source import AdzunaSource
from app.sources.base import JobSource
from app.sources.jooble_source import JoobleSource
from app.sources.rss_source import RssSource
from app.sources.serpapi_source import SerpApiGoogleJobsSource, SerpApiLinkedInSource

logger = logging.getLogger(__name__)

_sources: list[JobSource] | None = None


def build_sources(settings: Settings) -> list[JobSource]:
    sources: list[JobSource] = []
    rpm = settings.source_rate_limit_per_minute

    if settings.serpapi_key:
        serpapi_limiter = RateLimiter(rpm)  # compartilhado: mesma conta SerpAPI
        sources.append(
            SerpApiGoogleJobsSource(settings.serpapi_key, serpapi_limiter, max_pages=settings.serpapi_max_pages)
        )
        sources.append(SerpApiLinkedInSource(settings.serpapi_key, serpapi_limiter))

    if settings.adzuna_app_id and settings.adzuna_app_key:
        sources.append(AdzunaSource(settings.adzuna_app_id, settings.adzuna_app_key, RateLimiter(rpm)))

    if settings.jooble_key:
        sources.append(JoobleSource(settings.jooble_key, RateLimiter(rpm)))

    if settings.rss_feed_list:
        sources.append(RssSource(settings.rss_feed_list, RateLimiter(rpm)))

    if not sources:
        logger.warning(
            "Nenhuma fonte ativa! Configure ao menos uma chave de API "
            "(SERPAPI_KEY, ADZUNA_APP_ID/ADZUNA_APP_KEY, JOOBLE_KEY ou RSS_FEEDS)."
        )
    else:
        logger.info("Fontes ativas: %s", ", ".join(s.name for s in sources))
    return sources


def get_sources() -> list[JobSource]:
    global _sources
    if _sources is None:
        _sources = build_sources(get_settings())
    return _sources
