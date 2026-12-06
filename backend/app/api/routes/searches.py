from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.schemas import RunOut, RunResultOut, SearchCreate, SearchOut, SearchUpdate
from app.db import repositories
from app.db.models import SavedSearch, utcnow
from app.db.repositories import DEFAULT_USER_ID
from app.db.session import get_db, get_session_factory
from app.services import search_service
from app.services.scheduler_service import SchedulerService, validate_schedule

router = APIRouter(prefix="/searches", tags=["searches"])


def get_scheduler(request: Request) -> SchedulerService:
    return request.app.state.scheduler


def _validate(payload: SearchCreate | SearchUpdate) -> None:
    try:
        validate_schedule(payload.schedule_type, payload.schedule_value)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from None


async def _get_or_404(session: AsyncSession, search_id: int) -> SavedSearch:
    search = await repositories.get_search(session, search_id)
    if search is None:
        raise HTTPException(status_code=404, detail="Busca não encontrada")
    return search


@router.get("", response_model=list[SearchOut])
async def list_searches(session: AsyncSession = Depends(get_db)):
    return await repositories.list_searches(session)


@router.post("", response_model=SearchOut, status_code=201)
async def create_search(
    payload: SearchCreate,
    session: AsyncSession = Depends(get_db),
    scheduler: SchedulerService = Depends(get_scheduler),
):
    _validate(payload)
    search = SavedSearch(user_id=DEFAULT_USER_ID, **payload.model_dump(exclude={"filters"}),
                         filters=payload.filters.model_dump())
    session.add(search)
    await session.commit()
    await session.refresh(search)
    scheduler.sync_search(search)
    return search


@router.get("/{search_id}", response_model=SearchOut)
async def get_search(search_id: int, session: AsyncSession = Depends(get_db)):
    return await _get_or_404(session, search_id)


@router.put("/{search_id}", response_model=SearchOut)
async def update_search(
    search_id: int,
    payload: SearchUpdate,
    session: AsyncSession = Depends(get_db),
    scheduler: SchedulerService = Depends(get_scheduler),
):
    _validate(payload)
    search = await _get_or_404(session, search_id)
    for field, value in payload.model_dump(exclude={"filters"}).items():
        setattr(search, field, value)
    search.filters = payload.filters.model_dump()
    search.updated_at = utcnow()
    await session.commit()
    await session.refresh(search)
    scheduler.sync_search(search)
    return search


@router.delete("/{search_id}", status_code=204)
async def delete_search(
    search_id: int,
    session: AsyncSession = Depends(get_db),
    scheduler: SchedulerService = Depends(get_scheduler),
):
    search = await _get_or_404(session, search_id)
    scheduler.unschedule(search_id)
    await session.delete(search)
    await session.commit()


@router.post("/{search_id}/toggle", response_model=SearchOut)
async def toggle_search(
    search_id: int,
    session: AsyncSession = Depends(get_db),
    scheduler: SchedulerService = Depends(get_scheduler),
):
    """Pausa/reativa o agendamento da busca."""
    search = await _get_or_404(session, search_id)
    search.is_active = not search.is_active
    search.updated_at = utcnow()
    await session.commit()
    await session.refresh(search)
    scheduler.sync_search(search)
    return search


@router.post("/{search_id}/run", response_model=RunResultOut)
async def run_now(search_id: int, session: AsyncSession = Depends(get_db)):
    """Execução manual — usa exatamente o mesmo fluxo do agendador."""
    await _get_or_404(session, search_id)
    result = await search_service.run_search(search_id, "manual", get_session_factory())
    return RunResultOut(
        run_id=result.run_id,
        status=result.status,
        total_found=result.total_found,
        new_jobs=result.new_jobs,
        errors=result.errors,
    )


@router.get("/{search_id}/runs", response_model=list[RunOut])
async def list_runs(search_id: int, session: AsyncSession = Depends(get_db)):
    await _get_or_404(session, search_id)
    return await repositories.list_runs(session, search_id)
