import asyncio
import contextlib
import logging
from contextlib import asynccontextmanager
from importlib.metadata import PackageNotFoundError, version

from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes import jobs, searches, settings as settings_routes
from app.core.auth import auth_enabled, require_token
from app.core.config import get_settings
from app.core.logging import setup_logging
from app.db import repositories
from app.db.models import utcnow
from app.db.session import get_engine, get_session_factory
from app.services import search_service
from app.services.leader import SchedulerLeaderLock
from app.services.scheduler_service import SchedulerService

LEADER_RETRY_SECONDS = 60

logger = logging.getLogger(__name__)


async def _scheduled_run(search_id: int) -> None:
    """Callable dos jobs agendados — mesmo fluxo da execução manual."""
    try:
        await search_service.run_search(search_id, "scheduled", get_session_factory())
    except Exception:  # noqa: BLE001 — job agendado não pode derrubar o loop
        logger.exception("Execução agendada da busca #%d falhou", search_id)


@asynccontextmanager
async def lifespan(app: FastAPI):
    setup_logging()
    if not auth_enabled():
        logger.warning(
            "API_TOKEN não definido: a API está ABERTA. Defina API_TOKEN no .env "
            "antes de expor o backend fora de localhost (túnel/domínio)."
        )
    factory = get_session_factory()
    async with factory() as session:
        await repositories.ensure_default_user(session)

        # Execuções que ficaram "running" (reinício no meio de uma busca).
        # Só as antigas: com vários processos, outra pode estar rodando agora.
        await repositories.fail_stale_runs(session, before=utcnow() - search_service.RUN_STALE_AFTER)

    scheduler = SchedulerService(_scheduled_run)
    app.state.scheduler = scheduler
    lock = SchedulerLeaderLock(get_engine())

    async def become_leader() -> None:
        async with factory() as session:
            await scheduler.load_jobs(session)  # agendamentos sobrevivem a reinícios
        scheduler.start(session_factory=factory)
        logger.info("Este processo é o líder do agendador")

    async def wait_for_leadership() -> None:
        while True:
            await asyncio.sleep(LEADER_RETRY_SECONDS)
            try:
                if await lock.try_acquire():
                    await become_leader()
                    return
            except Exception:  # noqa: BLE001 — tenta de novo no próximo ciclo
                logger.exception("Falha ao tentar assumir o agendador")

    follower_task = None
    if await lock.try_acquire():
        await become_leader()
    else:
        logger.info("Outro processo já roda o agendador; este atende só a API")
        follower_task = asyncio.create_task(wait_for_leadership())
    logger.info("Vagalume backend no ar 🪲")

    yield

    if follower_task is not None:
        follower_task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await follower_task
    scheduler.shutdown()
    await lock.release()


def _app_version() -> str:
    try:
        return version("vagalume-backend")
    except PackageNotFoundError:
        return "0.0.0-dev"


app = FastAPI(title="Vagalume API", version=_app_version(), lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=get_settings().cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

prefix = get_settings().api_prefix
protected = [Depends(require_token)]
app.include_router(searches.router, prefix=prefix, dependencies=protected)
app.include_router(jobs.router, prefix=prefix, dependencies=protected)
app.include_router(settings_routes.router, prefix=prefix, dependencies=protected)
app.include_router(jobs.public_router, prefix=prefix)  # /jobs/{id}/go (links das notificações)


@app.get("/api/health")
async def health():
    """Público. `auth_required` diz à interface se ela deve pedir o token."""
    return {"status": "ok", "auth_required": auth_enabled()}


@app.get("/api/auth/check", dependencies=protected)
async def auth_check():
    """A interface chama para validar o token digitado."""
    return {"ok": True}
