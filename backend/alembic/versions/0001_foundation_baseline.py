"""Foundation baseline revision.

Revision ID: 0001_foundation_baseline
Revises:
Create Date: 2026-12-17 15:40:00

"""
from collections.abc import Sequence

# revision identifiers, used by Alembic.
revision: str = "0001_foundation_baseline"
down_revision: str | Sequence[str] | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Empty baseline migration; domain tables will be added in Phase 2."""


def downgrade() -> None:
    """Revert empty baseline migration."""
