# app/routers/acesso_ip.py
"""Rotas do admin para a lista de IPs/faixas autorizados."""
from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.sessao import obter_sessao
from app.models.modelos import Configuracao, IpAutorizado, Usuario
from app.routers.admin import exigir_admin
from app.servicos import acesso_ip as servico

router = APIRouter(
    prefix="/admin/acesso-ip",
    tags=["Acesso por IP"],
    dependencies=[Depends(exigir_admin)],
)


class IpEntrada(BaseModel):
    valor: str = Field(min_length=1, max_length=64)
    descricao: str = Field(min_length=1, max_length=200)


class IpAtualizacao(BaseModel):
    ativo: bool | None = None
    descricao: str | None = Field(default=None, min_length=1, max_length=200)


class EstadoEntrada(BaseModel):
    ativo: bool


def _ip_do_cliente(request: Request) -> str:
    return request.client.host if request.client else ""


def _ip_do_servidor(request: Request) -> str | None:
    servidor = request.scope.get("server")
    return servidor[0] if servidor else None


def _admin_continua_com_acesso(sessao: Session, request: Request) -> bool:
    """Confere, com o estado já alterado na sessão, se o admin ainda entra."""
    ip = _ip_do_cliente(request)
    if servico.ip_sempre_permitido(ip, _ip_do_servidor(request)):
        return True
    ativo, redes = servico.carregar_estado(sessao)
    if not ativo:
        return True
    return servico.ip_em_redes(ip, redes)


def _erro_bloqueio(request: Request) -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_400_BAD_REQUEST,
        detail=(
            f"Operação cancelada: seu IP ({_ip_do_cliente(request)}) ficaria "
            "sem acesso. Inclua a faixa da sua rede antes."
        ),
    )


@router.get("")
def ver_acesso_ip(request: Request, sessao: Session = Depends(obter_sessao)) -> dict:
    ativo, redes = servico.carregar_estado(sessao)
    ip = _ip_do_cliente(request)
    liberado = (
        (not ativo)
        or servico.ip_sempre_permitido(ip, _ip_do_servidor(request))
        or servico.ip_em_redes(ip, redes)
    )
    itens = sessao.scalars(
        select(IpAutorizado).order_by(IpAutorizado.criado_em.desc(), IpAutorizado.id.desc())
    )
    return {
        "ativo": ativo,
        "meu_ip": ip,
        "meu_ip_liberado": liberado,
        "ips": [
            {
                "id": i.id,
                "valor": i.valor,
                "descricao": i.descricao,
                "ativo": i.ativo,
                "criado_em": i.criado_em,
                "criado_por_nome": i.autor.nome if i.autor else None,
            }
            for i in itens
        ],
        "bloqueados": servico.listar_bloqueios(),
    }


@router.post("/ips", status_code=status.HTTP_201_CREATED)
def adicionar_ip(
    dados: IpEntrada,
    admin: Usuario = Depends(exigir_admin),
    sessao: Session = Depends(obter_sessao),
) -> dict:
    try:
        valor = servico.normalizar_valor(dados.valor)
    except ValueError as erro:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(erro))
    descricao = dados.descricao.strip()
    if not descricao:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="Informe uma descrição."
        )
    existente = sessao.scalar(select(IpAutorizado).where(IpAutorizado.valor == valor))
    if existente is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Esse IP/faixa já está cadastrado.",
        )
    sessao.add(
        IpAutorizado(valor=valor, descricao=descricao, ativo=True, criado_por=admin.id)
    )
    sessao.commit()
    servico.invalidar_cache()
    servico.esquecer_bloqueios_em(valor)
    return {"mensagem": f"{valor} liberado ({descricao})."}


@router.put("/ips/{ip_id}")
def atualizar_ip(
    ip_id: int,
    dados: IpAtualizacao,
    request: Request,
    sessao: Session = Depends(obter_sessao),
) -> dict:
    item = sessao.get(IpAutorizado, ip_id)
    if item is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="IP/faixa não encontrado."
        )
    alteracoes = dados.model_dump(exclude_unset=True)
    if alteracoes.get("descricao") is not None:
        texto = alteracoes["descricao"].strip()
        if not texto:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST, detail="Informe uma descrição."
            )
        item.descricao = texto
    if alteracoes.get("ativo") is not None:
        item.ativo = alteracoes["ativo"]
    sessao.flush()
    if not _admin_continua_com_acesso(sessao, request):
        sessao.rollback()
        raise _erro_bloqueio(request)
    sessao.commit()
    servico.invalidar_cache()
    if item.ativo:
        servico.esquecer_bloqueios_em(item.valor)
    return {"mensagem": f"{item.valor} atualizado."}


@router.delete("/ips/{ip_id}")
def remover_ip(
    ip_id: int,
    request: Request,
    sessao: Session = Depends(obter_sessao),
) -> dict:
    item = sessao.get(IpAutorizado, ip_id)
    if item is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="IP/faixa não encontrado."
        )
    valor = item.valor
    sessao.delete(item)
    sessao.flush()
    if not _admin_continua_com_acesso(sessao, request):
        sessao.rollback()
        raise _erro_bloqueio(request)
    sessao.commit()
    servico.invalidar_cache()
    return {"mensagem": f"{valor} removido da lista."}


@router.put("/estado")
def definir_estado(
    dados: EstadoEntrada,
    request: Request,
    sessao: Session = Depends(obter_sessao),
) -> dict:
    if dados.ativo:
        ativos = sessao.scalar(
            select(func.count())
            .select_from(IpAutorizado)
            .where(IpAutorizado.ativo.is_(True))
        )
        if not ativos:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Cadastre ao menos um IP/faixa ativo antes de ligar a restrição.",
            )
    cfg = sessao.get(Configuracao, servico.CHAVE_ATIVO)
    novo_valor = "1" if dados.ativo else "0"
    if cfg is None:
        sessao.add(Configuracao(chave=servico.CHAVE_ATIVO, valor=novo_valor))
    else:
        cfg.valor = novo_valor
    sessao.flush()
    if dados.ativo and not _admin_continua_com_acesso(sessao, request):
        sessao.rollback()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                f"Seu IP ({_ip_do_cliente(request)}) não está na lista. "
                "Ligar agora bloquearia você; cadastre a sua rede antes."
            ),
        )
    sessao.commit()
    servico.invalidar_cache()
    return {
        "mensagem": "Restrição por IP LIGADA." if dados.ativo else "Restrição por IP desligada."
    }