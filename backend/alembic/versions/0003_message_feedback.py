"""message feedback

Revision ID: 0003
Revises: 0002
"""

import sqlalchemy as sa

from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("messages", sa.Column("feedback", sa.String(length=10), nullable=True))
    op.create_check_constraint(
        op.f("ck_messages_feedback"), "messages", "feedback IN ('helpful', 'unhelpful')"
    )


def downgrade() -> None:
    op.drop_constraint(op.f("ck_messages_feedback"), "messages", type_="check")
    op.drop_column("messages", "feedback")
