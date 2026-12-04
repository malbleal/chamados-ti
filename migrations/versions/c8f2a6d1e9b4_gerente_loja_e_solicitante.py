"""Gerente de Loja (usuarios.is_gerente) e campo Seu Nome (solicitante_nome)

Revision ID: c8f2a6d1e9b4
Revises: b5d1f7a3c820
"""
from alembic import op
import sqlalchemy as sa

revision = "c8f2a6d1e9b4"
down_revision = "b5d1f7a3c820"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Usuários já cadastrados continuam como estão (is_gerente = false).
    op.add_column(
        "usuarios",
        sa.Column(
            "is_gerente",
            sa.Boolean(),
            nullable=False,
            server_default=sa.false(),
        ),
    )
    # Nulo apenas nos registros antigos; o backend exige o campo nos novos.
    op.add_column(
        "chamados",
        sa.Column("solicitante_nome", sa.String(length=150), nullable=True),
    )
    op.add_column(
        "prevencao_mensagens",
        sa.Column("solicitante_nome", sa.String(length=150), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("prevencao_mensagens", "solicitante_nome")
    op.drop_column("chamados", "solicitante_nome")
    op.drop_column("usuarios", "is_gerente")