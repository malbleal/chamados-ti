# app/routers/admin.py
"""Rotas administrativas: configuração (chave -> valor), gestão de usuários e métricas."""
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import Integer, cast, func, select
from sqlalchemy.orm import Session

from app.core.config import configuracoes
from app.core.seguranca import hash_senha, validar_nova_senha
from app.crud.configuracao import definir_valor, listar_configuracoes
from app.crud.usuarios import buscar_usuario_por_matricula
from app.db.sessao import obter_sessao
from app.models.modelos import Chamado, ChamadoEvento, Unidade, Usuario
from app.routers.autenticacao import usuario_atual
from app.schemas.configuracao import (
    ConfiguracaoAtualizacaoEntrada,
    ConfiguracaoItemSaida,
)
from app.schemas.prevencao import PapelPrevencaoEntrada
from app.schemas.usuarios import UsuarioAdminAtualizacao, UsuarioAdminCriacao


def exigir_admin(usuario: Usuario = Depends(usuario_atual)) -> Usuario:
    """Proteção extra: só deixa passar administrador.

    Antes morava em app/routers/cadastro.py (que será excluído);
    chamados.py também a usa e passa a importar daqui.
    """
    if not usuario.is_admin:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Apenas administradores podem fazer isso.",
        )
    return usuario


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


def _tipo_do_usuario(usuario: Usuario) -> str:
    """Deriva o tipo lógico a partir das flags do banco.

    "comum" = Fiscal de Loja; "gerente" = Gerente de Loja.
    """
    if usuario.is_admin:
        return "admin"
    if usuario.is_prevencao:
        return "prevencao"
    if usuario.is_gerente:
        return "gerente"
    return "comum"


def _aplicar_tipo(usuario: Usuario, tipo: str) -> None:
    """Grava as flags correspondentes ao tipo escolhido (tipos exclusivos)."""
    usuario.is_admin = tipo == "admin"
    usuario.is_prevencao = tipo == "prevencao"
    usuario.is_gerente = tipo == "gerente"


@router.get("/usuarios")
def listar_usuarios(
    admin: Usuario = Depends(exigir_admin),
    sessao: Session = Depends(obter_sessao),
) -> list[dict]:
    """Lista todos os usuários (ativos e inativos) para gestão de perfis.

    Ordem: não-admins primeiro e administradores SEMPRE por último;
    dentro de cada grupo, ordem alfabética por nome.
    """
    usuarios = list(
        sessao.scalars(
            select(Usuario).order_by(Usuario.is_admin, Usuario.nome)
        )
    )
    return [
        {
            "id": u.id,
            "matricula": u.matricula,
            "nome": u.nome,
            "cargo": u.cargo,
            "is_admin": u.is_admin,
            "is_prevencao": u.is_prevencao,
            "is_gerente": u.is_gerente,
            "is_active": u.is_active,
            "tipo": _tipo_do_usuario(u),
            "unidade_id": u.unidade_id,
            "unidade_nome": u.unidade.nome if u.unidade else None,
            "must_change_password": u.must_change_password,
            "criado_em": u.criado_em,
        }
        for u in usuarios
    ]


@router.post("/usuarios", status_code=status.HTTP_201_CREATED)
def criar_usuario(
    dados: UsuarioAdminCriacao,
    admin: Usuario = Depends(exigir_admin),
    sessao: Session = Depends(obter_sessao),
) -> dict:
    """Cria a conta diretamente pelo admin: matrícula, dados, unidade e tipo.

    Sem senha informada, usa a senha padrão do .env. Em ambos os casos o
    colaborador é obrigado a trocar a senha no primeiro login.
    """
    if buscar_usuario_por_matricula(sessao, dados.matricula) is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Já existe um usuário com esse Login.",
        )

    unidade = sessao.get(Unidade, dados.unidade_id)
    if unidade is None or not unidade.ativa:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Unidade inválida ou inativa.",
        )

    senha_inicial = dados.senha or configuracoes.default_password
    try:
        validar_nova_senha(senha_inicial, dados.matricula)
    except ValueError as erro:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(erro))

    novo = Usuario(
        matricula=dados.matricula,
        nome=dados.nome,
        cargo=dados.cargo,
        senha_hash=hash_senha(senha_inicial),
        must_change_password=False,
        is_active=True,
        unidade_id=unidade.id,
        aprovado_por=admin.id,
        aprovado_em=datetime.now(timezone.utc),
    )
    _aplicar_tipo(novo, dados.tipo)
    sessao.add(novo)
    sessao.commit()
    sessao.refresh(novo)
    return {
        "id": novo.id,
        "mensagem": (
            f"Usuário {novo.nome} criado como {_tipo_do_usuario(novo)} "
            f"na unidade {unidade.nome}."
        ),
    }


@router.put("/usuarios/{usuario_id}")
def editar_usuario(
    usuario_id: int,
    dados: UsuarioAdminAtualizacao,
    admin: Usuario = Depends(exigir_admin),
    sessao: Session = Depends(obter_sessao),
) -> dict:
    """Edita nome, cargo, unidade, tipo e situação do usuário."""
    alvo = sessao.get(Usuario, usuario_id)
    if alvo is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Usuário não encontrado.",
        )

    alteracoes = dados.model_dump(exclude_unset=True)

    # Gerente de Loja precisa de loja vinculada: sem ela o filtro ficaria vazio.
    if alteracoes.get("tipo") == "gerente":
        unidade_final = alteracoes.get("unidade_id") or alvo.unidade_id
        if unidade_final is None:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Gerente de Loja precisa estar vinculado a uma unidade.",
            )

    if "unidade_id" in alteracoes:
        unidade = sessao.get(Unidade, alteracoes["unidade_id"])
        if unidade is None or not unidade.ativa:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Unidade inválida ou inativa.",
            )
        alvo.unidade_id = unidade.id

    if alteracoes.get("tipo"):
        if alvo.id == admin.id and alteracoes["tipo"] != "admin":
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Você não pode remover seu próprio perfil de administrador.",
            )
        _aplicar_tipo(alvo, alteracoes["tipo"])

    if alteracoes.get("ativo") is False and alvo.id == admin.id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Você não pode bloquear seu próprio acesso.",
        )
    if "ativo" in alteracoes and alteracoes["ativo"] is not None:
        alvo.is_active = alteracoes["ativo"]

    if alteracoes.get("nome"):
        alvo.nome = alteracoes["nome"]
    if alteracoes.get("cargo"):
        alvo.cargo = alteracoes["cargo"]

    sessao.commit()
    return {"mensagem": f"Usuário {alvo.nome} atualizado."}


@router.post("/usuarios/{usuario_id}/bloquear")
def bloquear_usuario(
    usuario_id: int,
    admin: Usuario = Depends(exigir_admin),
    sessao: Session = Depends(obter_sessao),
) -> dict:
    """Impede novos acessos sem excluir a conta nem o histórico."""
    alvo = sessao.get(Usuario, usuario_id)
    if alvo is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Usuário não encontrado.",
        )
    if alvo.id == admin.id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Você não pode bloquear seu próprio acesso.",
        )
    alvo.is_active = False
    sessao.commit()
    return {"mensagem": f"{alvo.nome} foi bloqueado e não pode mais entrar."}


@router.post("/usuarios/{usuario_id}/desbloquear")
def desbloquear_usuario(
    usuario_id: int,
    admin: Usuario = Depends(exigir_admin),
    sessao: Session = Depends(obter_sessao),
) -> dict:
    """Reativa o acesso de um usuário bloqueado."""
    alvo = sessao.get(Usuario, usuario_id)
    if alvo is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Usuário não encontrado.",
        )
    alvo.is_active = True
    sessao.commit()
    return {"mensagem": f"Acesso de {alvo.nome} reativado."}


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
    # Tipos são exclusivos: admin deixa de ser Gerente de Loja.
    alvo.is_gerente = False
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
    if alvo.is_gerente and dados.is_prevencao:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                "Gerente de Loja não pode ser usuário de Prevenção. "
                "Altere o tipo do usuário antes."
            ),
        )
    alvo.is_prevencao = dados.is_prevencao
    sessao.commit()
    if dados.is_prevencao:
        return {"mensagem": f"{alvo.nome} agora é usuário de Prevenção."}
    return {"mensagem": f"{alvo.nome} não é mais usuário de Prevenção."}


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


# ---- Métricas mensais (abertos e resolvidos por mês) ----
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