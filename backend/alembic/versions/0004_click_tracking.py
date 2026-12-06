"""Rastreamento de cliques: jobs.clicked_at

Revision ID: 0004
Revises: 0003
Create Date: 2026-07-12

"""
from alembic import op
import sqlalchemy as sa

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("jobs", sa.Column("clicked_at", sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    op.drop_column("jobs", "clicked_at")
