"""adiciona observacao de recebimento em prevencao_mensagens

Revision ID: b5d1f7a3c820
Revises: a7c3e9b1d450
Create Date: 2026-12-03
"""
from alembic import op
import sqlalchemy as sa

revision = "b5d1f7a3c820"
down_revision = "a7c3e9b1d450"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "prevencao_mensagens",
        sa.Column("recebimento_observacao", sa.Text(), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("prevencao_mensagens", "recebimento_observacao")