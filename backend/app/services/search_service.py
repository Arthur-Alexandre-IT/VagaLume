"""Fluxo único de execução de busca: buscar → filtrar → deduplicar → salvar → notificar.

Este é o ÚNICO caminho de execução — a API ("rodar agora") e o agendador
chamam exatamente a mesma função, garantindo comportamento idêntico nos dois
modos.
"""

import asyncio
import logging
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.db import repositories
from app.db.models import Job, SavedSearch, utcnow
from app.services import geo, notification_service, profile, relevance
from app.services.dedup import job_hash, secondary_key
from app.services.filters import apply_filters
from app.services.summarizer import clean_html, summarize
from app.core.config import get_settings
from app.sources.base import JobSource, RawJob, SearchParams
from app.sources.query import expand_queries
from app.sources.registry import get_sources

logger = logging.getLogger(__name__)


@dataclass
class RunResult:
    run_id: int
    status: str  # success | partial | error
    total_found: int
    new_jobs: int
    errors: list[str]


# Descrição completa guardada por vaga (para recalcular o match de perfil)
MAX_DESCRIPTION_CHARS = 20_000

# Uma execução "running" mais antiga que isto é considerada travada
# (processo reiniciado no meio): não bloqueia um novo "Rodar agora" e é
# marcada como erro no startup
RUN_STALE_AFTER = timedelta(minutes=10)

# Referências às execuções em segundo plano (evita coleta pelo GC)
_background_runs: set[asyncio.Task] = set()

# Vagas cujo envio falhou são reenviadas nas execuções seguintes, desde que
# não sejam mais antigas que isto (vaga velha deixa de ser notícia)
PENDING_NOTIFICATION_MAX_AGE = timedelta(days=3)


def month_start(now: datetime | None = None) -> datetime:
    now = now or datetime.now(timezone.utc)
    return now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)


async def _serpapi_budget_remaining(session: AsyncSession, user_id: int) -> int | None:
    """Créditos da SerpAPI ainda disponíveis no mês (None = sem orçamento)."""
    budget = get_settings().serpapi_monthly_budget
    if budget <= 0:
        return None
    used = await repositories.serpapi_credits_since(session, month_start(), user_id)
    return max(budget - used, 0)


def _params_from_search(search: SavedSearch, trigger: str = "manual") -> SearchParams:
    filters = search.filters or {}
    params = SearchParams(
        query=search.query,
        keywords=list(search.keywords or []),
        exclude_keywords=list(search.exclude_keywords or []),
        work_models=list(filters.get("work_models") or []),
        location=filters.get("location") or "both",
        seniorities=list(filters.get("seniorities") or []),
        city=(filters.get("city") or "").strip() or None,
        radius_km=filters.get("radius_km") or None,
    )
    if trigger == "scheduled":
        params.serpapi_max_pages = get_settings().serpapi_scheduled_max_pages
    params.expanded_queries = expand_queries(
        search.query, limit=get_settings().query_expansion_limit
    )[1:]
    if params.expanded_queries:
        logger.info("Query expandida: %s + %s", search.query, params.expanded_queries)
    if params.city_filter_active:
        params.allowed_cities = _resolve_allowed_cities(params.city, params.radius_km)
    return params


def _resolve_allowed_cities(city: str, radius_km: int | None) -> list[str]:
    """Cidade central + vizinhas dentro do raio. Se a cidade não está na base
    (ex.: cidade fora do Brasil ou erro de digitação), o filtro degrada para a
    própria cidade digitada — melhor restringir ao que se sabe do que ignorar."""
    if not radius_km:
        return [city.split(",")[0].strip()]
    allowed = geo.cities_within_radius(city, radius_km)
    if allowed is None:
        logger.warning("Cidade %r não encontrada na base geográfica; filtrando só por ela", city)
        return [city.split(",")[0].strip()]
    logger.info("Raio de %dkm ao redor de %s cobre %d municípios", radius_km, city, len(allowed))
    return allowed


async def _collect_from_sources(
    sources: list[JobSource], params: SearchParams
) -> tuple[list[RawJob], list[str]]:
    """Consulta todas as fontes em paralelo; erro em uma fonte não derruba as demais."""
    results = await asyncio.gather(*(source.search(params) for source in sources), return_exceptions=True)
    jobs: list[RawJob] = []
    errors: list[str] = []
    for source, result in zip(sources, results):
        if isinstance(result, BaseException):
            logger.error("Fonte %s falhou: %s", source.name, result)
            errors.append(f"{source.name}: {result}")
        else:
            logger.info("Fonte %s retornou %d vagas", source.name, len(result))
            jobs.extend(result)
    return jobs, errors


async def run_search(
    search_id: int,
    trigger: str,
    session_factory: async_sessionmaker[AsyncSession],
    sources: list[JobSource] | None = None,
    run_id: int | None = None,
) -> RunResult:
    """Executa uma busca salva. `trigger` é "manual" ou "scheduled".
    `run_id`: registro de execução já criado (execução em segundo plano)."""
    if sources is None:
        sources = get_sources()

    async with session_factory() as session:
        search = await repositories.get_search(session, search_id)
        if search is None:
            raise ValueError(f"Busca {search_id} não existe")

        run = await repositories.get_run(session, run_id) if run_id else None
        if run is None:
            run = await repositories.create_run(session, search_id, trigger)
        current_run_id = run.id  # rollback expira os objetos: guarda o id antes
        try:
            return await _execute(session, search, run, trigger, sources)
        except Exception as exc:
            # Nunca deixa a execução presa em "running"
            logger.exception("Busca #%d falhou inesperadamente", search_id)
            await session.rollback()
            run = await repositories.get_run(session, current_run_id)
            await repositories.finish_run(session, run, "error", 0, 0, [f"Erro inesperado: {exc}"])
            raise


async def start_search_run(
    search_id: int, trigger: str, session_factory: async_sessionmaker[AsyncSession]
) -> tuple[int, bool]:
    """Dispara a execução em SEGUNDO PLANO e devolve (run_id, já_estava_rodando).
    A API responde na hora e a interface acompanha o status do run — buscas
    com várias fontes/páginas passam fácil do timeout de uma requisição HTTP.
    Se a busca já está rodando, devolve a execução em andamento."""
    async with session_factory() as session:
        running = await repositories.latest_running_run(session, search_id, utcnow() - RUN_STALE_AFTER)
        if running is not None:
            return running.id, True
        run = await repositories.create_run(session, search_id, trigger)
        run_id = run.id

    async def _go() -> None:
        try:
            await run_search(search_id, trigger, session_factory, run_id=run_id)
        except Exception:  # noqa: BLE001 — já registrado no run
            pass

    task = asyncio.create_task(_go())
    _background_runs.add(task)
    task.add_done_callback(_background_runs.discard)
    return run_id, False


async def _execute(
    session: AsyncSession, search: SavedSearch, run, trigger: str, sources: list[JobSource]
) -> RunResult:
    search_id = search.id
    params = _params_from_search(search, trigger)
    params.serpapi_budget = await _serpapi_budget_remaining(session, search.user_id)
    logger.info("Executando busca '%s' (#%d, %s)", search.name, search_id, trigger)

    raw_jobs, errors = await _collect_from_sources(sources, params)
    total_found = len(raw_jobs)
    if params.serpapi_budget_hit:
        errors.append(
            f"SerpAPI: orçamento mensal de {get_settings().serpapi_monthly_budget} créditos atingido "
            "(SERPAPI_MONTHLY_BUDGET); Google Jobs/LinkedIn pausados até o próximo mês"
        )

    # Pós-filtro de relevância: barra vagas fora do domínio pedido
    # (ex.: "Engenheiro Civil" numa busca de Engenharia de Dados)
    relevant = relevance.filter_relevant(raw_jobs, search.query)

    filtered = apply_filters(
        relevant,
        exclude_keywords=params.exclude_keywords,
        work_models=params.work_models,
        location=params.location,
        seniorities=params.seniorities,
        allowed_cities=params.allowed_cities if params.city_filter_active else [],
    )

    # Dedup intra-execução, em duas camadas:
    # 1) hash primário (empresa+título+URL normalizada)
    # 2) chave secundária (empresa+título) — captura a MESMA vaga vinda de
    #    fontes diferentes com URLs diferentes (LinkedIn vs site da empresa)
    by_hash: dict[str, RawJob] = {}
    secondary_seen: set[str] = set()
    for raw in filtered:
        dedup_hash = job_hash(raw.company, raw.title, raw.url)
        skey = secondary_key(raw.company, raw.title)
        if dedup_hash in by_hash or (skey is not None and skey in secondary_seen):
            continue
        by_hash[dedup_hash] = raw
        if skey is not None:
            secondary_seen.add(skey)

    # Dedup contra o histórico: nunca salvar/notificar o que já foi visto
    seen = await repositories.existing_hashes(session, list(by_hash), search.user_id)
    seen_secondary = await repositories.existing_secondary_keys(
        session, list(secondary_seen), search.user_id
    )
    # Hard skills do perfil, para marcar vagas que combinam com o usuário
    settings_row = await repositories.get_settings_row(session, search.user_id)
    user_skills = [s for s in (settings_row.hard_skills or []) if str(s).strip()]

    new_jobs: list[Job] = []
    for dedup_hash, raw in by_hash.items():
        skey = secondary_key(raw.company, raw.title)
        if dedup_hash in seen or (skey is not None and skey in seen_secondary):
            continue
        skills_found, is_match = profile.evaluate(raw.title, raw.description, user_skills)
        full_description = clean_html(raw.description or "")[:MAX_DESCRIPTION_CHARS]
        new_jobs.append(Job(
            user_id=search.user_id,
            search_id=search.id,
            dedup_hash=dedup_hash,
            company_title_key=skey,
            title=raw.title[:300],
            company=raw.company[:200],
            url=raw.url,
            description_summary=summarize(raw.description),
            source=raw.source,
            location=(raw.location or None),
            profile_match=is_match,
            matched_skills=skills_found,
            description=full_description or None,
        ))
    # Um commit por execução; UNIQUE + savepoint descartam corridas
    new_jobs = await repositories.save_jobs_if_new(session, new_jobs, search.id)
    # Vagas já conhecidas que esta busca reencontrou também passam a
    # aparecer no filtro desta busca no histórico
    await repositories.link_jobs_to_search(
        session, search.user_id, search.id, list(by_hash), list(secondary_seen)
    )

    # Vagas de execuções anteriores cujo envio falhou em todos os canais
    pending = await repositories.list_pending_notification_jobs(
        session, search.user_id, search.id, since=utcnow() - PENDING_NOTIFICATION_MAX_AGE
    )
    notify_errors = await notification_service.notify_new_jobs(
        session,
        search.user_id,
        search.name,
        new_jobs,
        trigger=trigger,
        notify_when_empty=search.notify_when_empty,
        pending_jobs=pending,
    )
    errors.extend(notify_errors)

    if errors and not raw_jobs and not new_jobs:
        status = "error"
    elif errors:
        status = "partial"
    else:
        status = "success"

    search.last_run_at = utcnow()
    await repositories.finish_run(
        session, run, status, total_found, len(new_jobs), errors, serpapi_credits=params.serpapi_used
    )
    logger.info(
        "Busca '%s' finalizada: %d encontradas, %d novas, status=%s",
        search.name, total_found, len(new_jobs), status,
    )
    return RunResult(run.id, status, total_found, len(new_jobs), errors)
