"""Orquestra o envio de notificações pelos canais habilitados do usuário."""

import logging

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.db import repositories
from app.db.models import Job, UserSettings, utcnow
from app.notifiers.base import Notifier
from app.notifiers.discord import DiscordNotifier
from app.notifiers.telegram import TelegramNotifier

logger = logging.getLogger(__name__)


def build_notifiers(settings_row: UserSettings) -> list[Notifier]:
    # Com PUBLIC_BASE_URL definida, os links das notificações passam pelo
    # redirecionador /api/jobs/{id}/go — clicar no Telegram/Discord marca a
    # vaga como vista, igual ao clique no histórico
    link_base = get_settings().public_base_url.strip() or None
    notifiers: list[Notifier] = []
    if settings_row.telegram_enabled and settings_row.telegram_bot_token and settings_row.telegram_chat_id:
        notifiers.append(
            TelegramNotifier(settings_row.telegram_bot_token, settings_row.telegram_chat_id, link_base)
        )
    if settings_row.discord_enabled and settings_row.discord_webhook_url:
        notifiers.append(DiscordNotifier(settings_row.discord_webhook_url, link_base))
    return notifiers


async def notify_new_jobs(
    session: AsyncSession,
    user_id: int,
    search_name: str,
    new_jobs: list[Job],
    *,
    trigger: str,
    notify_when_empty: bool = False,
    pending_jobs: list[Job] | None = None,
) -> list[str]:
    """Envia as vagas novas (e as pendentes de execuções anteriores, cujo
    envio falhou) pelos canais ativos. Retorna a lista de erros (vazia se
    tudo foi entregue). Nunca levanta exceção.

    Se havia canal configurado e TODOS falharam, as vagas ficam com
    notify_pending=True e são reenviadas na próxima execução — sem isso a
    vaga já contaria como "vista" pela dedup e nunca chegaria ao usuário.
    """
    settings_row = await repositories.get_settings_row(session, user_id)
    notifiers = build_notifiers(settings_row)
    errors: list[str] = []

    pending_jobs = pending_jobs or []
    to_send = [*new_jobs, *pending_jobs]
    if pending_jobs and notifiers:
        logger.info("Reenviando %d vaga(s) cujo envio falhou antes", len(pending_jobs))

    if not to_send:
        # No modo agendado, silêncio por padrão quando não há nada novo
        if trigger == "scheduled" and notify_when_empty and notifiers:
            for notifier in notifiers:
                if not await notifier.send_text(f"🔎 {search_name}: nenhuma vaga nova nesta execução."):
                    errors.append(f"{notifier.name}: falha no resumo silencioso")
        return errors

    if not notifiers:
        logger.info("Nenhum canal de notificação configurado; %d vagas salvas sem envio.", len(new_jobs))
        return errors

    delivered_any = False
    for notifier in notifiers:
        if await notifier.send_jobs(search_name, to_send):
            delivered_any = True
        else:
            errors.append(f"{notifier.name}: falha no envio")

    now = utcnow()
    for job in to_send:
        if delivered_any:
            job.notified_at = now
            job.notify_pending = False
        else:
            job.notify_pending = True
    await session.commit()
    if not delivered_any:
        logger.warning("Nenhum canal entregou; %d vaga(s) ficam pendentes para reenvio", len(to_send))

    return errors
