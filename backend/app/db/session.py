from collections.abc import AsyncIterator

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.core.config import get_settings

_engine = None
_session_factory: async_sessionmaker[AsyncSession] | None = None


def get_engine():
    global _engine
    if _engine is None:
        settings = get_settings()
        kwargs: dict = {"pool_pre_ping": True}
        if settings.async_database_url.startswith("postgresql"):
            # Pool modesto: o Session Pooler do Supabase limita conexões simultâneas.
            kwargs.update(pool_size=5, max_overflow=5, pool_recycle=1800)
        _engine = create_async_engine(settings.async_database_url, **kwargs)
    return _engine


def get_session_factory() -> async_sessionmaker[AsyncSession]:
    global _session_factory
    if _session_factory is None:
        _session_factory = async_sessionmaker(get_engine(), expire_on_commit=False)
    return _session_factory


async def get_db() -> AsyncIterator[AsyncSession]:
    """Dependency do FastAPI."""
    async with get_session_factory()() as session:
        yield session


def get_factory() -> async_sessionmaker[AsyncSession]:
    """Dependency do FastAPI para rotas que abrem sessões próprias (ex.:
    execução em segundo plano). Sobrescrevível nos testes."""
    return get_session_factory()
