"""adiciona unidade_id em usuarios
Revision ID: f7d3b9e2c4a6
Revises: b8e4f1a2c3d4
Create Date: 2026-11-30 10:00:00.000000
"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = 'f7d3b9e2c4a6'
down_revision: Union[str, Sequence[str], None] = 'b8e4f1a2c3d4'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    # Cada usuário passa a ficar vinculado a uma das unidades já existentes.
    # Fica nulo para os usuários antigos; a exigência vale para novos cadastros
    # e o admin pode preencher depois ao editar o usuário.
    op.add_column("usuarios", sa.Column("unidade_id", sa.Integer(), nullable=True))
    op.create_foreign_key(
        "fk_usuarios_unidade_id", "usuarios", "unidades",
        ["unidade_id"], ["id"],
    )
    op.create_index("ix_usuarios_unidade_id", "usuarios", ["unidade_id"])


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index("ix_usuarios_unidade_id", table_name="usuarios")
    op.drop_constraint("fk_usuarios_unidade_id", "usuarios", type_="foreignkey")
    op.drop_column("usuarios", "unidade_id")