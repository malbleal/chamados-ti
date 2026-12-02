"""Cria a tabela notificacoes (sino em-app, Fase 3).

Revision ID: f2b8d4c6a9e0
Revises: d8f4a1c6e902
Create Date: 2026-12-02
"""
import sqlalchemy as sa
from alembic import op

# Identificação da revisão, conforme usado pelo Alembic.
revision = "f2b8d4c6a9e0"
down_revision = "d8f4a1c6e902"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "notificacoes",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "usuario_id",
            sa.Integer(),
            sa.ForeignKey("usuarios.id"),
            nullable=False,
        ),
        sa.Column("tipo", sa.String(length=50), nullable=False),
        sa.Column("titulo", sa.String(length=200), nullable=False),
        sa.Column("conteudo", sa.Text(), nullable=True),
        sa.Column(
            "destino", sa.String(length=30), nullable=False,
            server_default="chamado",
        ),
        sa.Column("referencia_id", sa.Integer(), nullable=True),
        sa.Column(
            "lida", sa.Boolean(), nullable=False, server_default=sa.false()
        ),
        sa.Column(
            "criado_em",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
    )
    op.create_index(
        "ix_notificacoes_usuario_id", "notificacoes", ["usuario_id"]
    )
    op.create_index("ix_notificacoes_lida", "notificacoes", ["lida"])


def downgrade() -> None:
    op.drop_index("ix_notificacoes_lida", table_name="notificacoes")
    op.drop_index("ix_notificacoes_usuario_id", table_name="notificacoes")
    op.drop_table("notificacoes")