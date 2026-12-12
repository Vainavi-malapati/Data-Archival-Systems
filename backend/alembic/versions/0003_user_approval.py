"""User approval flag for self-service registration.

Existing users (created by administrators) are marked approved; new self-registered users
start unapproved and cannot read organization data until an administrator approves them.

Revision ID: 0003_user_approval
Revises: 0002_domain
Create Date: 2026-12-12
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0003_user_approval"
down_revision: str | None = "0002_domain"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("users", sa.Column("approved", sa.Boolean(), server_default=sa.text("false"), nullable=False))
    op.execute("UPDATE users SET approved = true")


def downgrade() -> None:
    op.drop_column("users", "approved")
