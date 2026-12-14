"""Vaga ligada a todas as buscas que a encontraram (job_searches) e descrição
completa da vaga (jobs.description) para recalcular o match de perfil

Revision ID: 0006
Revises: 0005
Create Date: 2026-12-14

"""
from alembic import op
import sqlalchemy as sa

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("jobs", sa.Column("description", sa.Text(), nullable=True))
    op.create_table(
        "job_searches",
        sa.Column("job_id", sa.Integer(), sa.ForeignKey("jobs.id", ondelete="CASCADE"), primary_key=True),
        sa.Column(
            "search_id", sa.Integer(), sa.ForeignKey("saved_searches.id", ondelete="CASCADE"), primary_key=True
        ),
        sa.Column("found_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_job_searches_search_id", "job_searches", ["search_id"])
    # Backfill: cada vaga existente fica ligada à busca que a encontrou
    op.execute(
        "INSERT INTO job_searches (job_id, search_id, found_at) "
        "SELECT id, search_id, found_at FROM jobs WHERE search_id IS NOT NULL"
    )


def downgrade() -> None:
    op.drop_index("ix_job_searches_search_id", table_name="job_searches")
    op.drop_table("job_searches")
    op.drop_column("jobs", "description")
