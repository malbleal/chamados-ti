"""adiciona tabela chamado_fotos

Revision ID: c9d1e5a7b3f2
Revises: f7d3b9e2c4a6
Create Date: 2026-12-01 09:00:00.000000
"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = 'c9d1e5a7b3f2'
down_revision: Union[str, Sequence[str], None] = 'f7d3b9e2c4a6'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    # Fotos capturadas na abertura do chamado. Os arquivos ficam em
    # uploads/chamados; a tabela guarda quem enviou e quando.
    op.create_table(
        "chamado_fotos",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("chamado_id", sa.Integer(), nullable=False),
        sa.Column("nome_arquivo", sa.String(length=255), nullable=False),
        sa.Column("nome_original", sa.String(length=255), nullable=True),
        sa.Column("enviada_por", sa.Integer(), nullable=False),
        sa.Column(
            "criado_em",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["chamado_id"], ["chamados.id"], name="fk_chamado_fotos_chamado_id"
        ),
        sa.ForeignKeyConstraint(
            ["enviada_por"], ["usuarios.id"], name="fk_chamado_fotos_enviada_por"
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("nome_arquivo", name="uq_chamado_fotos_nome_arquivo"),
    )
    op.create_index("ix_chamado_fotos_chamado_id", "chamado_fotos", ["chamado_id"])


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index("ix_chamado_fotos_chamado_id", table_name="chamado_fotos")
    op.drop_table("chamado_fotos")