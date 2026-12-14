from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.schemas import (
    SECRET_SETTINGS_FIELDS,
    SerpApiUsageOut,
    SettingsIn,
    SettingsOut,
    TestNotificationResult,
)
from app.core.config import get_settings as get_app_settings
from app.db import repositories
from app.db.session import get_db
from app.notifiers.discord import DiscordNotifier
from app.notifiers.telegram import TelegramNotifier
from app.services import profile
from app.services.search_service import month_start

router = APIRouter(prefix="/settings", tags=["settings"])


@router.get("", response_model=SettingsOut)
async def get_settings(session: AsyncSession = Depends(get_db)):
    """Segredos saem mascarados (••••últimos4) — nunca em texto puro."""
    return SettingsOut.from_row(await repositories.get_settings_row(session))


@router.put("", response_model=SettingsOut)
async def update_settings(payload: SettingsIn, session: AsyncSession = Depends(get_db)):
    row = await repositories.get_settings_row(session)
    old_skills = list(row.hard_skills or [])
    for field, value in payload.model_dump().items():
        if field in SECRET_SETTINGS_FIELDS:
            if value is None:
                continue  # não enviado = mantém o segredo salvo
            value = value.strip() or None  # "" = remover
        setattr(row, field, value)
    if list(row.hard_skills or []) != old_skills:
        # Hard skills mudaram: recalcula o ⭐ de todo o histórico
        jobs = await repositories.list_jobs_for_profile(session, row.user_id)
        profile.recompute_jobs(jobs, list(row.hard_skills or []))
    await session.commit()
    await session.refresh(row)
    return SettingsOut.from_row(row)


@router.get("/usage", response_model=SerpApiUsageOut)
async def serpapi_usage(session: AsyncSession = Depends(get_db)):
    """Consumo de créditos da SerpAPI no mês corrente (UTC)."""
    cfg = get_app_settings()
    start = month_start()
    return SerpApiUsageOut(
        month_start=start,
        credits_used=await repositories.serpapi_credits_since(session, start),
        monthly_budget=max(cfg.serpapi_monthly_budget, 0),
        scheduled_max_pages=cfg.serpapi_scheduled_max_pages,
        manual_max_pages=cfg.serpapi_max_pages,
    )


@router.post("/test", response_model=TestNotificationResult)
async def test_notifications(session: AsyncSession = Depends(get_db)):
    """Envia uma mensagem de teste pelos canais configurados."""
    row = await repositories.get_settings_row(session)
    result = TestNotificationResult()
    message = "🪲 Vagalume: notificações configuradas com sucesso!"
    if row.telegram_bot_token and row.telegram_chat_id:
        result.telegram = await TelegramNotifier(row.telegram_bot_token, row.telegram_chat_id).send_text(message)
    if row.discord_webhook_url:
        result.discord = await DiscordNotifier(row.discord_webhook_url).send_text(message)
    return result
