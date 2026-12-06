"""Dedup secundária: jobs.company_title_key + UNIQUE (user_id, company_title_key)

Backfill: calcula a chave para as vagas existentes (mesma lógica de
app/services/dedup.secondary_key, replicada aqui para a migration ser
autossuficiente), remove duplicatas já existentes (mantendo a mais antiga)
e só então cria a constraint.

Revision ID: 0002
Revises: 0001
Create Date: 2026-07-12

"""
import hashlib
import re
import unicodedata

from alembic import op
import sqlalchemy as sa

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None

_UNKNOWN_COMPANIES = {"", "naoinformado", "confidencial", "confidential", "unknown"}


def _slug(value: str) -> str:
    value = unicodedata.normalize("NFD", value or "")
    value = "".join(c for c in value if unicodedata.category(c) != "Mn")
    return re.sub(r"[^a-z0-9]+", "", value.casefold())


def _secondary_key(company: str, title: str) -> str | None:
    company_slug = _slug(company)
    if company_slug in _UNKNOWN_COMPANIES:
        return None
    title_slug = _slug(title)
    if not title_slug:
        return None
    return hashlib.sha256(f"{company_slug}|{title_slug}".encode("utf-8")).hexdigest()


def upgrade() -> None:
    op.add_column("jobs", sa.Column("company_title_key", sa.String(64), nullable=True))
    op.create_index("ix_jobs_company_title_key", "jobs", ["company_title_key"])

    conn = op.get_bind()

    # Backfill da chave para as vagas já salvas
    rows = conn.execute(sa.text("SELECT id, company, title FROM jobs")).fetchall()
    for row_id, company, title in rows:
        key = _secondary_key(company, title)
        if key is not None:
            conn.execute(
                sa.text("UPDATE jobs SET company_title_key = :key WHERE id = :id"),
                {"key": key, "id": row_id},
            )

    # Remove duplicatas pré-existentes (mesma empresa+título, URLs diferentes),
    # mantendo a mais antiga — senão a constraint UNIQUE não pode ser criada
    conn.execute(
        sa.text(
            """
            DELETE FROM jobs WHERE id IN (
                SELECT id FROM (
                    SELECT id, ROW_NUMBER() OVER (
                        PARTITION BY user_id, company_title_key
                        ORDER BY found_at, id
                    ) AS rn
                    FROM jobs
                    WHERE company_title_key IS NOT NULL
                ) ranked
                WHERE rn > 1
            )
            """
        )
    )

    # batch_alter_table: ALTER normal no Postgres; no SQLite (dev/testes)
    # recria a tabela, único jeito de adicionar constraint lá
    with op.batch_alter_table("jobs") as batch_op:
        batch_op.create_unique_constraint("uq_jobs_user_company_title", ["user_id", "company_title_key"])


def downgrade() -> None:
    with op.batch_alter_table("jobs") as batch_op:
        batch_op.drop_constraint("uq_jobs_user_company_title", type_="unique")
    op.drop_index("ix_jobs_company_title_key", table_name="jobs")
    op.drop_column("jobs", "company_title_key")
