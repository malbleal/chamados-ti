# app/crud/notificacoes.py
"""Operações de banco do sino de notificações (sistema em-app).

Distinto do serviço SMTP/webhook (app/servicos/notificacoes.py):
aqui cada linha é uma notificação dirigida a UM usuário, exibida no
painel do sino do PWA.
"""
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.models.modelos import Notificacao, Usuario

LIMITE_LISTA = 50


def criar_notificacoes(
    sessao: Session,
    *,
    destinatarios: list[Usuario],
    tipo: str,
    titulo: str,
    conteudo: str | None = None,
    destino: str = "chamado",
    referencia_id: int | None = None,
    excluir_usuario_id: int | None = None,
) -> list[Notificacao]:
    """Cria uma notificação por destinatário, sem duplicar e sem
    notificar o próprio autor da ação."""
    vistas: set[int] = set()
    criadas: list[Notificacao] = []
    for destinatario in destinatarios:
        if destinatario.id in vistas:
            continue
        if excluir_usuario_id is not None and destinatario.id == excluir_usuario_id:
            continue
        vistas.add(destinatario.id)
        criadas.append(
            Notificacao(
                usuario_id=destinatario.id,
                tipo=tipo,
                titulo=titulo[:200],
                conteudo=conteudo,
                destino=destino,
                referencia_id=referencia_id,
            )
        )
    if criadas:
        sessao.add_all(criadas)
        sessao.commit()
    return criadas


def listar_do_usuario(sessao: Session, usuario_id: int) -> list[Notificacao]:
    """As notificações mais recentes do usuário, para o painel."""
    stmt = (
        select(Notificacao)
        .where(Notificacao.usuario_id == usuario_id)
        .order_by(Notificacao.criado_em.desc(), Notificacao.id.desc())
        .limit(LIMITE_LISTA)
    )
    return list(sessao.scalars(stmt))


def contar_nao_lidas(sessao: Session, usuario_id: int) -> int:
    """Total de não lidas — alimenta o badge do sino."""
    stmt = (
        select(func.count())
        .select_from(Notificacao)
        .where(Notificacao.usuario_id == usuario_id, Notificacao.lida.is_(False))
    )
    return int(sessao.scalar(stmt) or 0)


def marcar_todas_lidas(sessao: Session, usuario_id: int) -> int:
    """Marca tudo como lida e devolve quantas linhas mudaram."""
    resultado = sessao.execute(
        update(Notificacao)
        .where(Notificacao.usuario_id == usuario_id, Notificacao.lida.is_(False))
        .values(lida=True)
    )
    sessao.commit()
    return int(resultado.rowcount or 0)


def buscar_do_usuario(
    sessao: Session, notificacao_id: int, usuario_id: int
) -> Notificacao | None:
    """Só o dono enxerga a própria notificação (perfis/permissões)."""
    return sessao.scalar(
        select(Notificacao).where(
            Notificacao.id == notificacao_id,
            Notificacao.usuario_id == usuario_id,
        )
    )


def destinatarios_admin(sessao: Session) -> list[Usuario]:
    """Todos os admins ativos (a equipe de TI)."""
    stmt = select(Usuario).where(Usuario.is_admin.is_(True), Usuario.is_active.is_(True))
    return list(sessao.scalars(stmt))


def destinatarios_prevencao_da_unidade(
    sessao: Session, unidade_id: int
) -> list[Usuario]:
    """Usuários de Prevenção ativos vinculados a uma unidade."""
    stmt = select(Usuario).where(
        Usuario.is_prevencao.is_(True),
        Usuario.is_active.is_(True),
        Usuario.unidade_id == unidade_id,
    )
    return list(sessao.scalars(stmt))