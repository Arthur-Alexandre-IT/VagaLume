"""Fontes via SerpAPI.

- SerpApiGoogleJobsSource: engine google_jobs — agrega Google Jobs, que indexa
  LinkedIn, Gupy, Greenhouse, Lever etc. É a fonte mais rica.
- SerpApiLinkedInSource: melhor esforço para o LinkedIn especificamente, via
  busca no Google com site:linkedin.com/jobs. Scraping direto do LinkedIn é
  instável e viola os Termos de Serviço; buscar pelo índice do Google via
  SerpAPI é o caminho estável e permitido. Como o LinkedIn é a fonte
  principal do usuário, mantemos as duas rotas (google_jobs também retorna
  vagas do LinkedIn com `via: LinkedIn`).
"""

import logging
import re

import httpx

from app.core.rate_limit import RateLimiter
from app.sources.base import JobSource, RawJob, SearchParams
from app.sources.query import ROLE_SYNONYMS, build_text_query, english_query, split_role

logger = logging.getLogger(__name__)

SERPAPI_URL = "https://serpapi.com/search"


class SerpApiGoogleJobsSource(JobSource):
    name = "google_jobs"

    def __init__(self, api_key: str, rate_limiter: RateLimiter, max_pages: int = 3) -> None:
        self.api_key = api_key
        self.rate_limiter = rate_limiter
        self.max_pages = max(1, max_pages)

    async def search(self, params: SearchParams) -> list[RawJob]:
        # (query textual, nº de páginas): a query principal ganha paginação
        # completa; as expansões de cargo ("Engenheiro de Software Python"…)
        # rodam com 1 página cada, para não estourar a cota da SerpAPI.
        requests_params: list[tuple[dict, int]] = []
        for index, q in enumerate(params.all_queries):
            query = build_text_query(params, query=q)
            main_pages = max(1, params.serpapi_max_pages or self.max_pages)
            pages = main_pages if index == 0 else 1
            if params.location in ("brazil", "both"):
                # Com filtro de cidade ativo, ancora a busca na cidade — o
                # Google Jobs já considera a vizinhança; o raio exato é
                # garantido pelo pós-filtro com a lista de municípios.
                location = f"{params.city}, Brazil" if params.city_filter_active else "Brazil"
                requests_params.append(({"q": query, "location": location, "hl": "pt-br", "gl": "br"}, pages))
            if params.location in ("global", "both") and index == 0:
                base = {"hl": "en"}
                # ltype=1 = "work from home"; para busca global só faz sentido vaga remota
                if not params.work_models or "remote" in params.work_models:
                    base["ltype"] = "1"
                requests_params.append(({"q": query, **base}, pages))
                # Busca global também em inglês: "Engenheiro de Dados" nunca
                # encontraria uma vaga anunciada como "Data Engineer"
                translated = english_query(query)
                if translated:
                    requests_params.append(({"q": translated, **base}, pages))

        jobs: list[RawJob] = []
        async with httpx.AsyncClient(timeout=30) as client:
            for extra, pages in requests_params:
                jobs.extend(await self._fetch_pages(client, extra, pages, params))
        return jobs

    async def _fetch_pages(
        self, client: httpx.AsyncClient, extra: dict, max_pages: int, params: SearchParams
    ) -> list[RawJob]:
        """Busca até `max_pages` páginas (~10 vagas cada). A paginação do
        engine google_jobs é por `next_page_token` (o parâmetro `start` foi
        descontinuado pelo Google). Falha em página seguinte não descarta as
        páginas já coletadas."""
        jobs: list[RawJob] = []
        token: str | None = None
        for page in range(max_pages):
            request_params = {"engine": "google_jobs", "api_key": self.api_key, **extra}
            if token:
                request_params["next_page_token"] = token
            if not params.take_serpapi_credit():
                logger.warning("google_jobs: orçamento mensal da SerpAPI atingido; parando requisições")
                break
            try:
                await self.rate_limiter.acquire()
                response = await client.get(SERPAPI_URL, params=request_params)
                response.raise_for_status()
                data = response.json()
            except httpx.HTTPError:
                if page == 0:
                    raise  # primeira página falhou: a fonte de fato falhou
                logger.warning("google_jobs: página %d falhou; mantendo %d vagas já coletadas", page + 1, len(jobs))
                break
            jobs.extend(self._parse_items(data.get("jobs_results", [])))
            token = (data.get("serpapi_pagination") or {}).get("next_page_token")
            if not token:
                break
        return jobs

    def _parse_items(self, items: list[dict]) -> list[RawJob]:
        jobs: list[RawJob] = []
        for item in items:
            url = _pick_apply_link(item)
            if not url:
                continue
            jobs.append(
                RawJob(
                    title=item.get("title", "").strip(),
                    company=item.get("company_name", "").strip() or "Não informado",
                    url=url,
                    source=self.name,
                    description=item.get("description", ""),
                    location=item.get("location"),
                    work_model="remote" if _is_remote(item) else None,
                )
            )
        return jobs


def _pick_apply_link(item: dict) -> str | None:
    # Prefere o link do LinkedIn quando existir (fonte principal do usuário)
    options = item.get("apply_options") or []
    for option in options:
        if "linkedin.com" in (option.get("link") or ""):
            return option["link"]
    if options and options[0].get("link"):
        return options[0]["link"]
    return item.get("share_link")


def _is_remote(item: dict) -> bool:
    ext = item.get("detected_extensions") or {}
    return bool(ext.get("work_from_home"))


class SerpApiLinkedInSource(JobSource):
    name = "linkedin"

    def __init__(self, api_key: str, rate_limiter: RateLimiter) -> None:
        self.api_key = api_key
        self.rate_limiter = rate_limiter

    async def search(self, params: SearchParams) -> list[RawJob]:
        # Expansão de cargo em UMA requisição: o Google aceita grupos OR,
        # então "(\"desenvolvedor\" OR \"engenheiro de software\") python"
        # cobre os títulos alternativos sem custo extra de créditos
        text = build_text_query(params, query=self._role_group(params))
        query = f"site:linkedin.com/jobs {text}"
        if params.city_filter_active:
            # Cidade central + vizinhas mais próximas como alternativas na
            # query (limitado para não diluir a relevância da busca)
            cities = (params.allowed_cities or [params.city])[:6]
            query += " (" + " OR ".join(f'"{c}"' for c in cities) + ")"
        elif params.location == "brazil":
            query += " Brasil"

        if not params.take_serpapi_credit():
            logger.warning("linkedin: orçamento mensal da SerpAPI atingido; pulando busca")
            return []
        await self.rate_limiter.acquire()
        async with httpx.AsyncClient(timeout=30) as client:
            response = await client.get(
                SERPAPI_URL,
                params={
                    "engine": "google",
                    "api_key": self.api_key,
                    "q": query,
                    "num": 30,
                    **({"hl": "pt-br", "gl": "br"} if params.location != "global" else {}),
                },
            )
            response.raise_for_status()
            data = response.json()

        jobs: list[RawJob] = []
        for item in data.get("organic_results", []):
            link = item.get("link", "")
            # Só páginas de vaga individual (/jobs/view/); resultados como
            # linkedin.com/jobs/engenheiro-vagas ou /jobs/search são páginas
            # de LISTAGEM ("1.000+ vagas de...") e viravam lixo no histórico.
            if "linkedin.com/jobs/view/" not in link:
                continue
            title, company, location = _parse_linkedin_result_title(item.get("title", ""))
            if not title:
                continue
            jobs.append(
                RawJob(
                    title=title,
                    company=company or "Não informado",
                    url=link,
                    source=self.name,
                    description=item.get("snippet", ""),
                    location=location,
                )
            )
        return jobs

    @staticmethod
    def _role_group(params: SearchParams) -> str:
        """Query com o cargo trocado por um grupo OR de sinônimos, quando a
        expansão está ativa. Sem cargo reconhecido, retorna a query original."""
        if not params.expanded_queries:
            return params.query
        role, rest = split_role(params.query)
        if role is None:
            return params.query
        alternatives = [role, *ROLE_SYNONYMS[role][: len(params.expanded_queries)]]
        group = "(" + " OR ".join(f'"{r}"' for r in alternatives) + ")"
        return f"{group} {rest}".strip()


def _parse_linkedin_result_title(raw: str) -> tuple[str, str | None, str | None]:
    """Resultados do Google para páginas de vaga do LinkedIn costumam vir como
    'Título - Empresa - Localização | LinkedIn' (ordem título/empresa varia)."""
    raw = re.sub(r"\s*\|\s*LinkedIn\s*$", "", raw).strip()
    raw = re.sub(r"\s+vagas?\s*$", "", raw, flags=re.I)
    parts = [p.strip() for p in re.split(r"\s[-–—]\s", raw) if p.strip()]
    if not parts:
        return "", None, None
    if len(parts) == 1:
        return parts[0], None, None
    if len(parts) == 2:
        return parts[0], parts[1], None
    return parts[0], parts[1], parts[2]
