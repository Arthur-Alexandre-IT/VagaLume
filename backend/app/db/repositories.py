"""Acesso a dados isolado: os serviços nunca montam queries diretamente."""

from datetime import datetime

from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Job, SavedSearch, SearchRun, User, UserSettings, utcnow

DEFAULT_USER_ID = 1


async def ensure_default_user(session: AsyncSession) -> User:
    user = await session.get(User, DEFAULT_USER_ID)
    if user is None:
        user = User(id=DEFAULT_USER_ID)
        session.add(user)
        session.add(UserSettings(user_id=DEFAULT_USER_ID))
        await session.commit()
    return user


# ---------- SavedSearch ----------

async def list_searches(session: AsyncSession, user_id: int = DEFAULT_USER_ID) -> list[SavedSearch]:
    result = await session.scalars(
        select(SavedSearch).where(SavedSearch.user_id == user_id).order_by(SavedSearch.created_at.desc())
    )
    return list(result)


async def get_search(session: AsyncSession, search_id: int) -> SavedSearch | None:
    return await session.get(SavedSearch, search_id)


async def list_active_scheduled_searches(session: AsyncSession) -> list[SavedSearch]:
    result = await session.scalars(
        select(SavedSearch).where(SavedSearch.is_active.is_(True), SavedSearch.schedule_type != "none")
    )
    return list(result)


# ---------- Job / deduplicação ----------

async def existing_hashes(session: AsyncSession, hashes: list[str], user_id: int = DEFAULT_USER_ID) -> set[str]:
    """Retorna quais dos hashes informados já existem no banco (vagas já vistas)."""
    if not hashes:
        return set()
    result = await session.scalars(
        select(Job.dedup_hash).where(Job.user_id == user_id, Job.dedup_hash.in_(hashes))
    )
    return set(result)


async def existing_secondary_keys(
    session: AsyncSession, keys: list[str], user_id: int = DEFAULT_USER_ID
) -> set[str]:
    """Quais chaves empresa+título já existem no banco (dedup secundária)."""
    if not keys:
        return set()
    result = await session.scalars(
        select(Job.company_title_key).where(Job.user_id == user_id, Job.company_title_key.in_(keys))
    )
    return set(result)


async def save_job_if_new(session: AsyncSession, job: Job) -> Job | None:
    """Insere a vaga; se o hash já existir (corrida entre execuções), descarta.

    A constraint UNIQUE (user_id, dedup_hash) é a última linha de defesa —
    mesmo que duas execuções simultâneas passem pelo check de `existing_hashes`,
    só uma consegue inserir.
    """
    session.add(job)
    try:
        await session.commit()
        return job
    except IntegrityError:
        await session.rollback()
        return None


async def list_jobs(
    session: AsyncSession,
    user_id: int = DEFAULT_USER_ID,
    search_id: int | None = None,
    source: str | None = None,
    text: str | None = None,
    since: datetime | None = None,
    profile_only: bool = False,
    clicked: bool | None = None,
    limit: int = 50,
    offset: int = 0,
) -> tuple[list[Job], int]:
    query = select(Job).where(Job.user_id == user_id)
    if search_id is not None:
        query = query.where(Job.search_id == search_id)
    if source:
        query = query.where(Job.source == source)
    if profile_only:
        query = query.where(Job.profile_match.is_(True))
    if clicked is True:
        query = query.where(Job.clicked_at.is_not(None))
    elif clicked is False:
        query = query.where(Job.clicked_at.is_(None))
    if since:
        query = query.where(Job.found_at >= since)
    if text:
        pattern = f"%{text}%"
        query = query.where(
            or_(Job.title.ilike(pattern), Job.company.ilike(pattern), Job.description_summary.ilike(pattern))
        )
    total = await session.scalar(select(func.count()).select_from(query.subquery())) or 0
    result = await session.scalars(query.order_by(Job.found_at.desc()).limit(limit).offset(offset))
    return list(result), total


async def list_pending_notification_jobs(
    session: AsyncSession,
    user_id: int,
    search_id: int,
    since: datetime,
    limit: int = 50,
) -> list[Job]:
    """Vagas desta busca cujo envio falhou em execuções anteriores
    (notify_pending), mais recentes primeiro, limitadas por idade e quantidade."""
    result = await session.scalars(
        select(Job)
        .where(
            Job.user_id == user_id,
            Job.search_id == search_id,
            Job.notify_pending.is_(True),
            Job.found_at >= since,
        )
        .order_by(Job.found_at.desc())
        .limit(limit)
    )
    return list(result)


async def mark_job_clicked(session: AsyncSession, job_id: int) -> Job | None:
    """Marca a vaga como clicada (idempotente: o primeiro clique fixa a data)."""
    job = await session.get(Job, job_id)
    if job is None:
        return None
    if job.clicked_at is None:
        job.clicked_at = utcnow()
        await session.commit()
    return job


async def list_job_sources(session: AsyncSession, user_id: int = DEFAULT_USER_ID) -> list[str]:
    result = await session.scalars(select(Job.source).where(Job.user_id == user_id).distinct())
    return sorted(result)


# ---------- SearchRun ----------

async def create_run(session: AsyncSession, search_id: int, trigger: str) -> SearchRun:
    run = SearchRun(search_id=search_id, trigger=trigger)
    session.add(run)
    await session.commit()
    return run


async def finish_run(
    session: AsyncSession,
    run: SearchRun,
    status: str,
    total_found: int,
    new_jobs: int,
    errors: list[str],
    serpapi_credits: int = 0,
) -> SearchRun:
    run.status = status
    run.serpapi_credits = serpapi_credits
    run.total_found = total_found
    run.new_jobs = new_jobs
    run.errors = errors
    run.finished_at = utcnow()
    await session.commit()
    return run


async def serpapi_credits_since(session: AsyncSession, since: datetime, user_id: int = DEFAULT_USER_ID) -> int:
    """Créditos da SerpAPI gastos desde `since` (soma das execuções)."""
    total = await session.scalar(
        select(func.coalesce(func.sum(SearchRun.serpapi_credits), 0))
        .join(SavedSearch, SavedSearch.id == SearchRun.search_id)
        .where(SavedSearch.user_id == user_id, SearchRun.started_at >= since)
    )
    return int(total or 0)


async def list_runs(session: AsyncSession, search_id: int, limit: int = 20) -> list[SearchRun]:
    result = await session.scalars(
        select(SearchRun).where(SearchRun.search_id == search_id).order_by(SearchRun.started_at.desc()).limit(limit)
    )
    return list(result)


# ---------- UserSettings ----------

async def get_settings_row(session: AsyncSession, user_id: int = DEFAULT_USER_ID) -> UserSettings:
    result = await session.scalar(select(UserSettings).where(UserSettings.user_id == user_id))
    if result is None:
        result = UserSettings(user_id=user_id)
        session.add(result)
        await session.commit()
    return result
