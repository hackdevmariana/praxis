"""global design templates for design tools

Revision ID: 0005
Revises: 0004
Create Date: 2026-11-24
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0005"
down_revision: str | None = "0004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "design_templates",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("source_name", sa.Text(), nullable=False),
        sa.Column("content_hash", sa.Text(), nullable=False),
        sa.Column("mood", sa.String(40), nullable=True),
        sa.Column("page_type", sa.String(40), nullable=True),
        sa.Column("mode", sa.String(20), nullable=True),
        sa.Column("palette", postgresql.JSONB(), nullable=False),
        sa.Column("typography", postgresql.JSONB(), nullable=False),
        sa.Column("structure", postgresql.JSONB(), nullable=False),
        sa.Column("extracted_by", sa.Text(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.UniqueConstraint("content_hash", name="uq_design_templates_content_hash"),
    )
    op.create_index("ix_design_templates_mood", "design_templates", ["mood"])
    op.create_index("ix_design_templates_page_type", "design_templates", ["page_type"])
    op.create_index("ix_design_templates_mode", "design_templates", ["mode"])
    op.execute("GRANT SELECT, INSERT, UPDATE, DELETE ON design_templates TO praxis_app")


def downgrade() -> None:
    op.drop_index("ix_design_templates_mode", table_name="design_templates")
    op.drop_index("ix_design_templates_page_type", table_name="design_templates")
    op.drop_index("ix_design_templates_mood", table_name="design_templates")
    op.drop_table("design_templates")
