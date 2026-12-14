"""Eleição do processo que roda o agendador.

Com mais de um processo (uvicorn --workers N, réplicas), cada um subiria o
seu APScheduler e toda busca agendada rodaria N vezes (gastando N vezes a
cota da SerpAPI). Aqui só o processo que obtém um advisory lock do Postgres
agenda; os demais atendem só a API e tentam assumir periodicamente, caso o
líder caia. Fora do Postgres (SQLite em dev/testes) o processo é sempre líder.
"""

import logging

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine

logger = logging.getLogger(__name__)

# Chave arbitrária e fixa do advisory lock do agendador do Vagalume
SCHEDULER_LOCK_KEY = 72_820_251


class SchedulerLeaderLock:
    def __init__(self, engine: AsyncEngine) -> None:
        self._engine = engine
        self._conn: AsyncConnection | None = None

    @property
    def held(self) -> bool:
        return self._conn is not None or self._engine.dialect.name != "postgresql"

    async def try_acquire(self) -> bool:
        if self._engine.dialect.name != "postgresql":
            return True
        if self._conn is not None:
            return True
        conn = await self._engine.connect()
        try:
            got = await conn.scalar(text("SELECT pg_try_advisory_lock(:key)"), {"key": SCHEDULER_LOCK_KEY})
            await conn.commit()  # o lock é de SESSÃO: sobrevive ao fim da transação
        except Exception:
            await conn.close()
            raise
        if not got:
            await conn.close()
            return False
        # A conexão fica aberta enquanto o processo for o líder
        self._conn = conn
        return True

    async def release(self) -> None:
        if self._conn is None:
            return
        try:
            await self._conn.execute(text("SELECT pg_advisory_unlock(:key)"), {"key": SCHEDULER_LOCK_KEY})
            await self._conn.commit()
        except Exception:  # noqa: BLE001 — encerrar a conexão já libera o lock
            logger.warning("Falha ao liberar o lock do agendador; a conexão será fechada")
        finally:
            await self._conn.close()
            self._conn = None
