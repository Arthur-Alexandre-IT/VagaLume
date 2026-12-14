"""Reenvio de notificações falhas (jobs.notify_pending) e consumo da SerpAPI
por execução (search_runs.serpapi_credits)

Revision ID: 0005
Revises: 0004
Create Date: 2026-12-13

"""
from alembic import op
import sqlalchemy as sa

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "jobs",
        sa.Column("notify_pending", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.create_index("ix_jobs_notify_pending", "jobs", ["notify_pending"])
    op.add_column(
        "search_runs",
        sa.Column("serpapi_credits", sa.Integer(), nullable=False, server_default="0"),
    )


def downgrade() -> None:
    op.drop_column("search_runs", "serpapi_credits")
    op.drop_index("ix_jobs_notify_pending", table_name="jobs")
    op.drop_column("jobs", "notify_pending")
