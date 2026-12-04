# app/core/perfis.py
"""Regras de perfil compartilhadas entre os routers (Gerente de Loja)."""

from fastapi import HTTPException, status

from app.models.modelos import Usuario


def eh_gerente(usuario: Usuario) -> bool:
    """Gerente de Loja de verdade: admin sempre prevalece sobre o perfil."""
    return bool(usuario.is_gerente) and not usuario.is_admin


def exigir_vinculo_da_loja(usuario: Usuario) -> None:
    """Gerente sem loja vinculada não enxerga nada (evita filtro vazio/nulo)."""
    if eh_gerente(usuario) and usuario.unidade_id is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=(
                "Seu perfil de Gerente de Loja não está vinculado a uma loja. "
                "Peça ao admin de TI para vincular."
            ),
        )