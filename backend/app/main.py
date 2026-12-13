import logging
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes import jobs, searches, settings as settings_routes
from app.core.auth import auth_enabled, require_token
from app.core.config import get_settings
from app.core.logging import setup_logging
from app.db import repositories
from app.db.session import get_session_factory
from app.services import search_service
from app.services.scheduler_service import SchedulerService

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

    scheduler = SchedulerService(_scheduled_run)
    app.state.scheduler = scheduler
    async with factory() as session:
        await scheduler.load_jobs(session)  # agendamentos sobrevivem a reinícios
    scheduler.start()
    logger.info("Vagalume backend no ar 🪲")

    yield

    scheduler.shutdown()


app = FastAPI(title="Vagalume API", version="0.1.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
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
