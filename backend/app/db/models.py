from datetime import datetime, timezone
from enum import StrEnum

from sqlalchemy import (
    JSON,
    Boolean,
    Column,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Table,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

# JSONB no Postgres, JSON genérico em outros bancos (testes usam SQLite)
JsonType = JSON().with_variant(JSONB(), "postgresql")


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Base(DeclarativeBase):
    pass


class ScheduleType(StrEnum):
    NONE = "none"
    INTERVAL = "interval"
    CRON = "cron"


class RunTrigger(StrEnum):
    MANUAL = "manual"
    SCHEDULED = "scheduled"


class User(Base):
    """V1 é single-user (um registro default), mas todo o modelo já referencia user_id
    para suportar múltiplos usuários sem migração estrutural."""

    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    email: Mapped[str | None] = mapped_column(String(255), unique=True, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    searches: Mapped[list["SavedSearch"]] = relationship(back_populates="user")
    settings: Mapped["UserSettings | None"] = relationship(back_populates="user", uselist=False)


class SavedSearch(Base):
    __tablename__ = "saved_searches"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(200))
    query: Mapped[str] = mapped_column(String(500))
    keywords: Mapped[list] = mapped_column(JsonType, default=list)
    exclude_keywords: Mapped[list] = mapped_column(JsonType, default=list)
    # Estrutura extensível: {"work_models": [...], "location": "...", "seniorities": [...], ...}
    filters: Mapped[dict] = mapped_column(JsonType, default=dict)

    schedule_type: Mapped[str] = mapped_column(String(20), default=ScheduleType.NONE)
    # interval: minutos (ex.: "60"); cron: expressão de 5 campos (ex.: "0 9 * * 1-5")
    schedule_value: Mapped[str | None] = mapped_column(String(100), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    notify_when_empty: Mapped[bool] = mapped_column(Boolean, default=False)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)
    last_run_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    user: Mapped["User"] = relationship(back_populates="searches")
    runs: Mapped[list["SearchRun"]] = relationship(back_populates="search", cascade="all, delete-orphan")


# Vaga ↔ buscas que a encontraram. A dedup é por usuário (a vaga é salva e
# notificada uma vez só), mas várias buscas podem achá-la — sem esta tabela o
# filtro "por busca" do histórico só mostrava a vaga na primeira busca.
job_searches = Table(
    "job_searches",
    Base.metadata,
    Column("job_id", ForeignKey("jobs.id", ondelete="CASCADE"), primary_key=True),
    Column("search_id", ForeignKey("saved_searches.id", ondelete="CASCADE"), primary_key=True, index=True),
    Column("found_at", DateTime(timezone=True), default=utcnow),
)


class Job(Base):
    """Toda vaga já vista/enviada. O dedup_hash UNIQUE é a garantia final de que
    a mesma vaga nunca é salva (nem notificada) duas vezes."""

    __tablename__ = "jobs"
    __table_args__ = (
        UniqueConstraint("user_id", "dedup_hash", name="uq_jobs_user_dedup"),
        # Dedup secundária: mesma vaga em fontes diferentes (URLs diferentes)
        # tem a mesma chave empresa+título. NULL = empresa desconhecida
        # (NULLs não colidem entre si em Postgres nem SQLite).
        UniqueConstraint("user_id", "company_title_key", name="uq_jobs_user_company_title"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    search_id: Mapped[int | None] = mapped_column(
        ForeignKey("saved_searches.id", ondelete="SET NULL"), nullable=True, index=True
    )
    dedup_hash: Mapped[str] = mapped_column(String(64), index=True)
    company_title_key: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)

    # Match com o perfil do usuário: True quando as hard skills da vaga
    # coincidem fortemente com as do usuário (user_settings.hard_skills)
    profile_match: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    matched_skills: Mapped[list | None] = mapped_column(JsonType, nullable=True, default=list)

    title: Mapped[str] = mapped_column(String(300))
    company: Mapped[str] = mapped_column(String(200))
    url: Mapped[str] = mapped_column(Text)
    description_summary: Mapped[str] = mapped_column(Text, default="")
    # Descrição completa (sem HTML), usada para recalcular o match de perfil
    # quando o usuário muda as hard skills. NULL em vagas anteriores à 0006.
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    source: Mapped[str] = mapped_column(String(50))
    location: Mapped[str | None] = mapped_column(String(200), nullable=True)

    found_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)
    notified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # Quando o usuário abriu a vaga (pelo histórico ou pelo link da
    # notificação); NULL = ainda não clicada
    clicked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # True quando havia canal configurado mas TODOS falharam no envio: a vaga
    # já conta como "vista" para a dedup, então sem esta marca ela nunca mais
    # seria notificada. As próximas execuções reenviam as pendentes.
    notify_pending: Mapped[bool] = mapped_column(Boolean, default=False, index=True)


class SearchRun(Base):
    __tablename__ = "search_runs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    search_id: Mapped[int] = mapped_column(ForeignKey("saved_searches.id", ondelete="CASCADE"), index=True)
    trigger: Mapped[str] = mapped_column(String(20))
    status: Mapped[str] = mapped_column(String(20), default="running")  # running|success|partial|error
    total_found: Mapped[int] = mapped_column(Integer, default=0)
    new_jobs: Mapped[int] = mapped_column(Integer, default=0)
    errors: Mapped[list] = mapped_column(JsonType, default=list)
    # Requisições feitas à SerpAPI nesta execução (1 requisição = 1 crédito);
    # a soma do mês controla o orçamento SERPAPI_MONTHLY_BUDGET
    serpapi_credits: Mapped[int] = mapped_column(Integer, default=0)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    search: Mapped["SavedSearch"] = relationship(back_populates="runs")


class UserSettings(Base):
    __tablename__ = "user_settings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), unique=True)

    telegram_bot_token: Mapped[str | None] = mapped_column(String(200), nullable=True)
    telegram_chat_id: Mapped[str | None] = mapped_column(String(100), nullable=True)
    telegram_enabled: Mapped[bool] = mapped_column(Boolean, default=False)

    discord_webhook_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    discord_enabled: Mapped[bool] = mapped_column(Boolean, default=False)

    # Hard skills do perfil (ex.: ["python", "spark", "bigquery"]) — usadas
    # para marcar vagas que combinam com o perfil do usuário
    hard_skills: Mapped[list | None] = mapped_column(JsonType, nullable=True, default=list)

    user: Mapped["User"] = relationship(back_populates="settings")
