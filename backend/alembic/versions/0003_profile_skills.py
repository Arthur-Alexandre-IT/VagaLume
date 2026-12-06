"""Perfil do usuário: user_settings.hard_skills + marcação de match nas vagas

Revision ID: 0003
Revises: 0002
Create Date: 2026-07-12

"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None

JsonType = sa.JSON().with_variant(JSONB(), "postgresql")


def upgrade() -> None:
    op.add_column("user_settings", sa.Column("hard_skills", JsonType, nullable=True))
    op.add_column(
        "jobs",
        sa.Column("profile_match", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.add_column("jobs", sa.Column("matched_skills", JsonType, nullable=True))
    op.create_index("ix_jobs_profile_match", "jobs", ["profile_match"])


def downgrade() -> None:
    op.drop_index("ix_jobs_profile_match", table_name="jobs")
    op.drop_column("jobs", "matched_skills")
    op.drop_column("jobs", "profile_match")
    op.drop_column("user_settings", "hard_skills")
