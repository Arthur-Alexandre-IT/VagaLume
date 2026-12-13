from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import RedirectResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.schemas import JobOut, JobsPage
from app.db import repositories
from app.db.models import utcnow
from app.db.session import get_db

router = APIRouter(prefix="/jobs", tags=["jobs"])

# Rotas PÚBLICAS (sem token): o link da notificação é aberto direto no
# celular/navegador, sem header de autenticação. Só registra o clique e
# redireciona — não expõe dados além da URL da própria vaga.
public_router = APIRouter(prefix="/jobs", tags=["jobs"])


@router.get("", response_model=JobsPage)
async def list_jobs(
    session: AsyncSession = Depends(get_db),
    search_id: int | None = None,
    source: str | None = None,
    q: str | None = Query(None, description="Busca textual em título/empresa/descrição"),
    days: int | None = Query(None, ge=1, description="Somente vagas dos últimos N dias"),
    profile: bool = Query(False, description="Somente vagas que combinam com o perfil"),
    clicked: bool | None = Query(None, description="true = só vistas; false = só não vistas"),
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
):
    since = utcnow() - timedelta(days=days) if days else None
    items, total = await repositories.list_jobs(
        session, search_id=search_id, source=source, text=q, since=since,
        profile_only=profile, clicked=clicked, limit=limit, offset=offset,
    )
    return JobsPage(items=items, total=total)


@router.post("/{job_id}/click", response_model=JobOut)
async def mark_clicked(job_id: int, session: AsyncSession = Depends(get_db)):
    """Marca a vaga como clicada (chamado pelo frontend ao abrir o link)."""
    job = await repositories.mark_job_clicked(session, job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Vaga não encontrada")
    return job


@public_router.get("/{job_id}/go")
async def click_and_redirect(job_id: int, session: AsyncSession = Depends(get_db)):
    """Link usado nas NOTIFICAÇÕES: registra o clique e redireciona para a
    vaga real. Assim, abrir a vaga pelo Telegram/Discord também conta."""
    job = await repositories.mark_job_clicked(session, job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Vaga não encontrada")
    return RedirectResponse(job.url, status_code=302)


@router.get("/sources", response_model=list[str])
async def list_sources(session: AsyncSession = Depends(get_db)):
    """Fontes distintas presentes no histórico (para o filtro da UI)."""
    return await repositories.list_job_sources(session)
