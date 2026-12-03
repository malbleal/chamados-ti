"""Cria a tabela ips_autorizados (controle de acesso por IP).

Revision ID: a7c3e9b1d450
Revises: f2b8d4c6a9e0
Create Date: 2026-12-03
"""
import sqlalchemy as sa
from alembic import op

revision = "a7c3e9b1d450"
down_revision = "f2b8d4c6a9e0"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "ips_autorizados",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("valor", sa.String(length=64), nullable=False),
        sa.Column("descricao", sa.String(length=200), nullable=False),
        sa.Column(
            "ativo", sa.Boolean(), nullable=False, server_default=sa.true()
        ),
        sa.Column(
            "criado_em",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "criado_por",
            sa.Integer(),
            sa.ForeignKey("usuarios.id"),
            nullable=True,
        ),
        sa.UniqueConstraint("valor", name="uq_ips_autorizados_valor"),
    )


def downgrade() -> None:
    op.drop_table("ips_autorizados")