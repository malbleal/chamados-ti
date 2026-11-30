"""adiciona perfil prevencao e tabela prevencao_mensagens

Revision ID: b8e4f1a2c3d4
Revises: c991fa303ad3
Create Date: 2026-11-30 10:00:00.000000
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = "b8e4f1a2c3d4"
down_revision: Union[str, Sequence[str], None] = "c991fa303ad3"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    # 1) Novo perfil: is_prevencao em usuarios (falso para quem já existe).
    op.add_column(
        "usuarios",
        sa.Column(
            "is_prevencao",
            sa.Boolean(),
            server_default=sa.text("false"),
            nullable=False,
        ),
    )
    # 2) Tabela do chat de Prevenção.
    op.create_table(
        "prevencao_mensagens",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("usuario_id", sa.Integer(), nullable=False),
        sa.Column("descricao", sa.Text(), nullable=False),
        sa.Column("foto_arquivo", sa.String(length=255), nullable=False),
        sa.Column("foto_nome_original", sa.String(length=255), nullable=True),
        sa.Column(
            "criado_em",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.ForeignKeyConstraint(
            ["usuario_id"], ["usuarios.id"], name="fk_prevencao_mensagens_usuario_id"
        ),
    )
    op.create_index(
        "ix_prevencao_mensagens_usuario_id",
        "prevencao_mensagens",
        ["usuario_id"],
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index("ix_prevencao_mensagens_usuario_id", table_name="prevencao_mensagens")
    op.drop_table("prevencao_mensagens")
    op.drop_column("usuarios", "is_prevencao")