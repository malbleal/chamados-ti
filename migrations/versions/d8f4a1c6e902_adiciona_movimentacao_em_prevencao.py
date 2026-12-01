"""Adiciona movimentação entre unidades em prevencao_mensagens

Revision ID: d8f4a1c6e902
Revises: c9d1e5a7b3f2
Create Date: 2026-12-01
"""
from alembic import op
import sqlalchemy as sa

revision = "d8f4a1c6e902"
down_revision = "c9d1e5a7b3f2"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "prevencao_mensagens",
        sa.Column("unidade_origem_id", sa.Integer(), nullable=True),
    )
    op.add_column(
        "prevencao_mensagens",
        sa.Column("unidade_destino_id", sa.Integer(), nullable=True),
    )
    op.add_column(
        "prevencao_mensagens",
        sa.Column("recebida", sa.Boolean(), server_default=sa.false(), nullable=False),
    )
    op.add_column(
        "prevencao_mensagens",
        sa.Column("recebida_em", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "prevencao_mensagens",
        sa.Column("recebida_por_id", sa.Integer(), nullable=True),
    )
    op.create_foreign_key(
        "fk_prevencao_mensagens_unidade_origem",
        "prevencao_mensagens",
        "unidades",
        ["unidade_origem_id"],
        ["id"],
    )
    op.create_foreign_key(
        "fk_prevencao_mensagens_unidade_destino",
        "prevencao_mensagens",
        "unidades",
        ["unidade_destino_id"],
        ["id"],
    )
    op.create_foreign_key(
        "fk_prevencao_mensagens_recebida_por",
        "prevencao_mensagens",
        "usuarios",
        ["recebida_por_id"],
        ["id"],
    )
    op.create_index(
        "ix_prevencao_mensagens_unidade_origem_id",
        "prevencao_mensagens",
        ["unidade_origem_id"],
    )
    op.create_index(
        "ix_prevencao_mensagens_unidade_destino_id",
        "prevencao_mensagens",
        ["unidade_destino_id"],
    )


def downgrade() -> None:
    op.drop_index(
        "ix_prevencao_mensagens_unidade_destino_id", table_name="prevencao_mensagens"
    )
    op.drop_index(
        "ix_prevencao_mensagens_unidade_origem_id", table_name="prevencao_mensagens"
    )
    op.drop_constraint(
        "fk_prevencao_mensagens_recebida_por", "prevencao_mensagens", type_="foreignkey"
    )
    op.drop_constraint(
        "fk_prevencao_mensagens_unidade_destino", "prevencao_mensagens", type_="foreignkey"
    )
    op.drop_constraint(
        "fk_prevencao_mensagens_unidade_origem", "prevencao_mensagens", type_="foreignkey"
    )
    op.drop_column("prevencao_mensagens", "recebida_por_id")
    op.drop_column("prevencao_mensagens", "recebida_em")
    op.drop_column("prevencao_mensagens", "recebida")
    op.drop_column("prevencao_mensagens", "unidade_destino_id")
    op.drop_column("prevencao_mensagens", "unidade_origem_id")