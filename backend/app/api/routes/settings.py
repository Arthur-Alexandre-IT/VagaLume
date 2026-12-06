from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.schemas import SettingsIn, SettingsOut, TestNotificationResult
from app.db import repositories
from app.db.session import get_db
from app.notifiers.discord import DiscordNotifier
from app.notifiers.telegram import TelegramNotifier

router = APIRouter(prefix="/settings", tags=["settings"])


@router.get("", response_model=SettingsOut)
async def get_settings(session: AsyncSession = Depends(get_db)):
    return await repositories.get_settings_row(session)


@router.put("", response_model=SettingsOut)
async def update_settings(payload: SettingsIn, session: AsyncSession = Depends(get_db)):
    row = await repositories.get_settings_row(session)
    for field, value in payload.model_dump().items():
        setattr(row, field, value)
    await session.commit()
    await session.refresh(row)
    return row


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
