# app/routers/notificacoes.py
"""Sino de notificações em-app: lista, contador e marcação de lidas.

Cada usuário só vê e manipula as PRÓPRIAS notificações — o filtro é
no servidor, não na tela. Sem sons; o PWA atualiza por polling.
"""
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.crud.notificacoes import (
    buscar_do_usuario,
    contar_nao_lidas,
    listar_do_usuario,
    marcar_todas_lidas,
)
from app.db.sessao import obter_sessao
from app.models.modelos import Notificacao, Usuario
from app.routers.autenticacao import usuario_atual
from app.schemas.notificacoes import ContagemSaida, NotificacaoSaida

router = APIRouter(prefix="/notificacoes", tags=["Notificações"])


@router.get("", response_model=list[NotificacaoSaida])
def listar_notificacoes(
    usuario: Usuario = Depends(usuario_atual),
    sessao: Session = Depends(obter_sessao),
) -> list[Notificacao]:
    """Painel do sino: as 50 notificações mais recentes do usuário."""
    return listar_do_usuario(sessao, usuario.id)


@router.get("/contagem", response_model=ContagemSaida)
def contagem_nao_lidas(
    usuario: Usuario = Depends(usuario_atual),
    sessao: Session = Depends(obter_sessao),
) -> ContagemSaida:
    """Alimenta o badge do sino (polling do frontend)."""
    return ContagemSaida(nao_lidas=contar_nao_lidas(sessao, usuario.id))


@router.post("/lidas", response_model=ContagemSaida)
def marcar_todas_como_lidas(
    usuario: Usuario = Depends(usuario_atual),
    sessao: Session = Depends(obter_sessao),
) -> ContagemSaida:
    """Botão 'marcar todas como lidas' do painel."""
    marcar_todas_lidas(sessao, usuario.id)
    return ContagemSaida(nao_lidas=0)


@router.post("/{notificacao_id}/lida", response_model=NotificacaoSaida)
def marcar_como_lida(
    notificacao_id: int,
    usuario: Usuario = Depends(usuario_atual),
    sessao: Session = Depends(obter_sessao),
) -> Notificacao:
    """Marca UMA notificação do próprio usuário como lida."""
    notificacao = buscar_do_usuario(sessao, notificacao_id, usuario.id)
    if notificacao is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Notificação não encontrada.",
        )
    if not notificacao.lida:
        notificacao.lida = True
        sessao.commit()
        sessao.refresh(notificacao)
    return notificacao