"""Rotas administrativas: configuração (chave -> valor), gestão de usuários e métricas."""
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import Integer, cast, func, select
from sqlalchemy.orm import Session

from app.core.config import configuracoes
from app.core.seguranca import hash_senha
from app.crud.configuracao import definir_valor, listar_configuracoes
from app.db.sessao import obter_sessao
from app.models.modelos import Chamado, ChamadoEvento, Usuario
from app.routers.cadastro import exigir_admin
from app.schemas.configuracao import (
    ConfiguracaoAtualizacaoEntrada,
    ConfiguracaoItemSaida,
)
from app.schemas.prevencao import PapelPrevencaoEntrada

# Toda rota deste router exige admin (que por si só já exige JWT válido)
router = APIRouter(
    prefix="/admin", tags=["Administração"], dependencies=[Depends(exigir_admin)]
)


@router.get("/config", response_model=list[ConfiguracaoItemSaida])
def ver_configuracao(sessao: Session = Depends(obter_sessao)) -> list:
    """Lista todos os pares chave -> valor gravados."""
    return listar_configuracoes(sessao)


@router.put("/config")
def gravar_configuracao(
    dados: ConfiguracaoAtualizacaoEntrada,
    sessao: Session = Depends(obter_sessao),
) -> dict:
    """Cria/atualiza um ou vários valores de uma vez; recusa chaves proibidas."""
    gravadas = []
    for chave, valor in dados.valores.items():
        try:
            item = definir_valor(sessao, chave, valor)
        except ValueError as erro:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST, detail=str(erro)
            )
        gravadas.append(item.chave)
    return {"mensagem": f"Configurações gravadas: {', '.join(gravadas)}."}


@router.get("/usuarios")
def listar_usuarios(
    admin: Usuario = Depends(exigir_admin),
    sessao: Session = Depends(obter_sessao),
) -> list[dict]:
    """Lista todos os usuários (ativos e inativos) para gestão de perfis."""
    usuarios = list(sessao.scalars(select(Usuario).order_by(Usuario.nome)))
    return [
        {
            "id": u.id,
            "matricula": u.matricula,
            "nome": u.nome,
            "cargo": u.cargo,
            "is_admin": u.is_admin,
            "is_prevencao": u.is_prevencao,
            "is_active": u.is_active,
        }
        for u in usuarios
    ]


@router.post("/usuarios/{usuario_id}/promover")
def promover_admin(
    usuario_id: int,
    admin: Usuario = Depends(exigir_admin),
    sessao: Session = Depends(obter_sessao),
) -> dict:
    """Concede is_admin a um usuário ativo."""
    alvo = sessao.get(Usuario, usuario_id)
    if alvo is None or not alvo.is_active:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Usuário não encontrado ou inativo.",
        )
    if alvo.is_admin:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Esse usuário já é administrador.",
        )
    alvo.is_admin = True
    sessao.commit()
    return {"mensagem": f"{alvo.nome} agora é administrador."}


@router.post("/usuarios/{usuario_id}/prevencao")
def definir_prevencao(
    usuario_id: int,
    dados: PapelPrevencaoEntrada,
    admin: Usuario = Depends(exigir_admin),
    sessao: Session = Depends(obter_sessao),
) -> dict:
    """Marca ou desmarca o perfil Prevenção de um usuário ativo."""
    alvo = sessao.get(Usuario, usuario_id)
    if alvo is None or not alvo.is_active:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Usuário não encontrado ou inativo.",
        )
    if alvo.is_admin:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Administrador já tem acesso a todas as mensagens.",
        )
    alvo.is_prevencao = dados.is_prevencao
    sessao.commit()
    if dados.is_prevencao:
        return {"mensagem": f"{alvo.nome} agora é usuário de Prevenção."}
    return {"mensagem": f"{alvo.nome} não é mais usuário de Prevenção."}


# NOVO: reset de senha para a senha padrão do .env
@router.post("/usuarios/{usuario_id}/resetar-senha")
def resetar_senha_usuario(
    usuario_id: int,
    admin: Usuario = Depends(exigir_admin),
    sessao: Session = Depends(obter_sessao),
) -> dict:
    """Redefine a senha para a padrão do .env e exige a troca no próximo login."""
    alvo = sessao.get(Usuario, usuario_id)
    if alvo is None or not alvo.is_active:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Usuário não encontrado ou inativo.",
        )
    if alvo.is_admin:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A senha de um administrador não pode ser resetada para a padrão.",
        )
    alvo.senha_hash = hash_senha(configuracoes.default_password)
    alvo.must_change_password = True
    sessao.commit()
    return {
        "mensagem": (
            f"Senha de {alvo.nome} resetada para a senha padrão. "
            "A pessoa será obrigada a trocar a senha no próximo login."
        )
    }
# FIM NOVO


# ---- Passo C: métricas mensais (abertos e resolvidos por mês) ----
@router.get("/metricas")
def metricas_mensais(
    ano: int | None = None,
    admin: Usuario = Depends(exigir_admin),
    sessao: Session = Depends(obter_sessao),
) -> list[dict]:
    """Conta aberturas e resoluções por mês; com ?ano=AAAA, filtra só um ano.

    - abertos: chamados criados no mês (data de criação do chamado);
    - resolvidos: eventos de resolução registrados no mês. Conta tanto
      "status_resolvido" quanto o legado "status_fechado" (gravado antes da
      migração 91bb3517c07d, que converteu "fechado" em "resolvido") — sem
      isso, resoluções antigas ficavam de fora da contagem.
    """
    ano_abertura = cast(func.extract("year", Chamado.criado_em), Integer)
    mes_abertura = cast(func.extract("month", Chamado.criado_em), Integer)
    consulta_abertos = (
        select(
            ano_abertura.label("ano"),
            mes_abertura.label("numero_mes"),
            func.count(Chamado.id).label("total"),
        )
        .group_by(ano_abertura, mes_abertura)
        .order_by(ano_abertura, mes_abertura)
    )
    if ano is not None:
        consulta_abertos = consulta_abertos.where(ano_abertura == ano)

    ano_resolucao = cast(func.extract("year", ChamadoEvento.criado_em), Integer)
    mes_resolucao = cast(func.extract("month", ChamadoEvento.criado_em), Integer)
    consulta_resolvidos = (
        select(
            ano_resolucao.label("ano"),
            mes_resolucao.label("numero_mes"),
            func.count(ChamadoEvento.id).label("total"),
        )
        .where(ChamadoEvento.evento.in_(["status_resolvido", "status_fechado"]))
        .group_by(ano_resolucao, mes_resolucao)
        .order_by(ano_resolucao, mes_resolucao)
    )
    if ano is not None:
        consulta_resolvidos = consulta_resolvidos.where(ano_resolucao == ano)

    totais: dict[tuple[int, int], dict] = {}
    for linha_ano, linha_mes, total in sessao.execute(consulta_abertos):
        chave = (int(linha_ano), int(linha_mes))
        totais[chave] = {
            "mes": f"{chave[0]:04d}-{chave[1]:02d}",
            "abertos": int(total),
            "resolvidos": 0,
        }
    for linha_ano, linha_mes, total in sessao.execute(consulta_resolvidos):
        chave = (int(linha_ano), int(linha_mes))
        if chave not in totais:
            totais[chave] = {
                "mes": f"{chave[0]:04d}-{chave[1]:02d}",
                "abertos": 0,
                "resolvidos": 0,
            }
        totais[chave]["resolvidos"] = int(total)
    return [totais[chave] for chave in sorted(totais)]