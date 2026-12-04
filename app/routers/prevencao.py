# app/routers/prevencao.py
"""Chat de Prevenção: publicações com foto + descrição + movimentações.

Regras validadas NO SERVIDOR (não só na tela):
- Fiscal de Loja (usuário comum): sem acesso (403 em todas as rotas).
- Usuário de Prevenção: publica, vê as PRÓPRIAS mensagens e as
  movimentações destinadas à sua unidade (com as quais pode confirmar
  o recebimento e registrar a observação).
- Gerente de Loja: SOMENTE LEITURA. Vê todas as movimentações em que a
  sua loja é origem (saída) ou destino (entrada). Não publica, não
  confirma recebimento e não escreve observação.
- Admin de TI: vê todas as mensagens e baixa todas as fotos, mas NÃO
  confirma recebimento nem escreve observação — quem faz isso é a
  unidade de destino.

As fotos ficam em /uploads/prevencao e são servidas
APENAS por rota autenticada — nunca como pasta estática do FastAPI.

Nomenclatura dos arquivos:
- Publicação normal: "dd-mm-aaaa HHhMM" (ex.: 01-12-2026 14h35.jpg).
- Movimentação: prefixo "Origem para Destino"
  (ex.: Loja01 para Loja06 01-12-2026 14h35.jpg).
- "/" ":" ">" são proibidos em nomes de arquivo no Windows, por isso a
  data usa travessões e a hora usa "h". Colisões no mesmo minuto ganham
  sufixo (1), (2)... sem sobrescrever arquivos existentes.
"""

from datetime import datetime
from pathlib import Path

from fastapi import (
    APIRouter,
    Depends,
    File,
    Form,
    HTTPException,
    UploadFile,
    status,
)
from fastapi.responses import FileResponse
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.core.perfis import eh_gerente, exigir_vinculo_da_loja
from app.crud.notificacoes import (
    criar_notificacoes,
    destinatarios_admin,
    destinatarios_prevencao_da_unidade,
)
from app.db.sessao import obter_sessao
from app.models.modelos import PrevencaoMensagem, Unidade, Usuario
from app.routers.autenticacao import usuario_atual
from app.schemas.prevencao import ObservacaoEntrada, PrevencaoMensagemSaida

router = APIRouter(prefix="/prevencao", tags=["Prevenção"])

# Raiz do projeto: app/routers/prevencao.py -> sobe dois níveis.
PASTA_FOTOS = Path(__file__).resolve().parents[2] / "uploads" / "prevencao"
PASTA_FOTOS.mkdir(parents=True, exist_ok=True)

TAMANHO_MAXIMO_BYTES = 10 * 1024 * 1024  # 10 MB
TIPOS_ACEITOS = {
    "image/jpeg": ".jpg",
    "image/png": ".png",
    "image/webp": ".webp",
    "image/gif": ".gif",
}
EXTENSAO_PARA_TIPO = {ext: tipo for tipo, ext in TIPOS_ACEITOS.items()}

CARACTERES_PROIBIDOS_WINDOWS = '\\/:*?"<>|'


def limpar_para_arquivo(texto: str) -> str:
    """Remove do nome os caracteres que o Windows não aceita em arquivos."""
    limpo = texto
    for caractere in CARACTERES_PROIBIDOS_WINDOWS:
        limpo = limpo.replace(caractere, " ")
    return " ".join(limpo.split())


def gerar_nome_foto(extensao: str, prefixo: str | None = None) -> str:
    """Nome pelo relógio do servidor no instante do envio.

    Publicação normal: 01-12-2026 14h35.jpg
    Movimentação (prefixo): Loja01 para Loja06 01-12-2026 14h35.jpg
    Se já existir arquivo com o mesmo nome (duas fotos no mesmo minuto),
    acrescenta (1), (2)... antes da extensão, sem sobrescrever nada.
    """
    base = datetime.now().strftime("%d-%m-%Y %Hh%M")
    if prefixo:
        base = f"{limpar_para_arquivo(prefixo)} {base}"
    candidato = f"{base}{extensao}"
    contador = 1
    while (PASTA_FOTOS / candidato).exists():
        candidato = f"{base}({contador}){extensao}"
        contador += 1
    return candidato


def exigir_acesso_prevencao(usuario: Usuario) -> None:
    """Fiscal de Loja (comum) não entra; prevenção, gerente e admin passam."""
    if not usuario.is_prevencao and not usuario.is_admin and not eh_gerente(usuario):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Acesso restrito ao chat de Prevenção.",
        )
    exigir_vinculo_da_loja(usuario)


def marcar_permissao_observacao(
    mensagem: PrevencaoMensagem, usuario: Usuario
) -> PrevencaoMensagem:
    """Define `pode_observar`: só a unidade de destino, após o recebimento.

    O atributo é transitório (não vai para o banco); o schema o lê
    para a tela saber se mostra a caixa de texto editável.
    """
    mensagem.pode_observar = bool(
        usuario.is_prevencao
        and not usuario.is_admin
        and mensagem.recebida
        and mensagem.unidade_destino_id is not None
        and mensagem.unidade_destino_id == usuario.unidade_id
    )
    return mensagem


@router.get("/mensagens", response_model=list[PrevencaoMensagemSaida])
def listar_mensagens(
    usuario: Usuario = Depends(usuario_atual),
    sessao: Session = Depends(obter_sessao),
) -> list[PrevencaoMensagem]:
    """Prevenção vê as próprias publicações e as movimentações destinadas
    à sua unidade; Gerente de Loja vê as movimentações da sua loja
    (entrada e saída); admin vê todas."""
    exigir_acesso_prevencao(usuario)
    stmt = select(PrevencaoMensagem).order_by(PrevencaoMensagem.criado_em.desc())
    if usuario.is_admin:
        pass
    elif eh_gerente(usuario):
        stmt = stmt.where(
            or_(
                PrevencaoMensagem.unidade_origem_id == usuario.unidade_id,
                PrevencaoMensagem.unidade_destino_id == usuario.unidade_id,
            )
        )
    else:
        condicoes = [PrevencaoMensagem.usuario_id == usuario.id]
        # Sem unidade vinculada, "destino == None" casaria com TODAS as
        # publicações comuns; por isso só entra com unidade definida.
        if usuario.unidade_id is not None:
            condicoes.append(PrevencaoMensagem.unidade_destino_id == usuario.unidade_id)
        stmt = stmt.where(or_(*condicoes))
    mensagens = list(sessao.scalars(stmt))
    for m in mensagens:
        marcar_permissao_observacao(m, usuario)
    return mensagens


@router.post(
    "/mensagens",
    response_model=PrevencaoMensagemSaida,
    status_code=status.HTTP_201_CREATED,
)
async def publicar_mensagem(
    descricao: str = Form(...),
    solicitante_nome: str = Form(...),
    foto: UploadFile = File(...),
    eh_movimentacao: bool = Form(False),
    unidade_destino_id: int | None = Form(None),
    usuario: Usuario = Depends(usuario_atual),
    sessao: Session = Depends(obter_sessao),
) -> PrevencaoMensagem:
    """Publica uma foto com descrição (somente perfil Prevenção).

    Com eh_movimentacao=True, a origem é a unidade do perfil e o destino
    é informado — e a foto recebe o prefixo "Origem para Destino".
    """
    if not usuario.is_prevencao:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Somente usuários de Prevenção podem publicar.",
        )

    texto = (descricao or "").strip()
    if not texto:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="A descrição é obrigatória.",
        )

    solicitante = " ".join((solicitante_nome or "").split())
    if not solicitante:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Informe o campo 'Seu Nome'.",
        )
    if len(solicitante) > 150:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="O campo 'Seu Nome' aceita no máximo 150 caracteres.",
        )

    extensao = TIPOS_ACEITOS.get(foto.content_type or "")
    if extensao is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Formato não suportado. Envie JPG, PNG, WEBP ou GIF.",
        )

    conteudo = await foto.read()
    if len(conteudo) > TAMANHO_MAXIMO_BYTES:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail="A foto excede o limite de 10 MB.",
        )

    unidade_origem = None
    unidade_destino = None
    if eh_movimentacao:
        if usuario.unidade_id is None:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=(
                    "Seu perfil não está vinculado a nenhuma unidade. "
                    "Peça ao admin de TI para vincular sua unidade."
                ),
            )
        unidade_origem = sessao.get(Unidade, usuario.unidade_id)
        if unidade_origem is None:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Unidade de origem não encontrada.",
            )
        if unidade_destino_id is None:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Informe a unidade de destino da movimentação.",
            )
        unidade_destino = sessao.get(Unidade, unidade_destino_id)
        if unidade_destino is None:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Unidade de destino não encontrada.",
            )
        if not unidade_destino.ativa:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="A unidade de destino está inativa.",
            )
        if unidade_destino.id == unidade_origem.id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="A unidade de destino deve ser diferente da unidade de origem.",
            )

    # Nome pelo instante do envio; movimentação leva o prefixo das unidades.
    prefixo = None
    if eh_movimentacao:
        prefixo = f"{unidade_origem.nome} para {unidade_destino.nome}"
    nome_arquivo = gerar_nome_foto(extensao, prefixo)
    (PASTA_FOTOS / nome_arquivo).write_bytes(conteudo)

    mensagem = PrevencaoMensagem(
        usuario_id=usuario.id,
        solicitante_nome=solicitante,
        descricao=texto,
        foto_arquivo=nome_arquivo,
        foto_nome_original=nome_arquivo,
        unidade_origem_id=unidade_origem.id if unidade_origem else None,
        unidade_destino_id=unidade_destino.id if unidade_destino else None,
    )
    sessao.add(mensagem)
    sessao.commit()
    sessao.refresh(mensagem)

    # Sino (Fase 3): avisa quem pode VER o conteúdo, respeitando o
    # isolamento. Publicação normal: só os admins (prevenção não vê
    # publicação alheia). Movimentação: a unidade de destino (que
    # precisa confirmar o recebimento) e os admins.
    if eh_movimentacao and unidade_destino is not None:
        destinatarios = destinatarios_prevencao_da_unidade(
            sessao, unidade_destino.id
        ) + destinatarios_admin(sessao)
        tipo = "prevencao_movimentacao"
        titulo = f"Movimentação {unidade_origem.nome} para {unidade_destino.nome}"
    else:
        destinatarios = destinatarios_admin(sessao)
        tipo = "prevencao_publicacao"
        titulo = f"Nova publicação na Prevenção — {usuario.nome}"
    criar_notificacoes(
        sessao,
        destinatarios=destinatarios,
        tipo=tipo,
        titulo=titulo,
        conteudo=texto[:160],
        destino="prevencao",
        referencia_id=mensagem.id,
        excluir_usuario_id=usuario.id,
    )

    return marcar_permissao_observacao(mensagem, usuario)


@router.get("/fotos/{nome_arquivo}")
def baixar_foto(
    nome_arquivo: str,
    usuario: Usuario = Depends(usuario_atual),
    sessao: Session = Depends(obter_sessao),
) -> FileResponse:
    """Serve a foto ao autor, ao admin, à unidade de destino ou ao
    Gerente de uma das lojas da movimentação (JWT)."""
    exigir_acesso_prevencao(usuario)
    if "/" in nome_arquivo or "\\" in nome_arquivo or ".." in nome_arquivo:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Nome de arquivo inválido.",
        )
    mensagem = sessao.scalar(
        select(PrevencaoMensagem).where(PrevencaoMensagem.foto_arquivo == nome_arquivo)
    )
    if mensagem is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Publicação não encontrada.",
        )
    unidade = usuario.unidade_id
    pode_baixar = (
        mensagem.usuario_id == usuario.id
        or usuario.is_admin
        or (
            usuario.is_prevencao
            and unidade is not None
            and mensagem.unidade_destino_id == unidade
        )
        or (
            eh_gerente(usuario)
            and unidade is not None
            and unidade in (mensagem.unidade_origem_id, mensagem.unidade_destino_id)
        )
    )
    if not pode_baixar:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Esta foto não é sua.",
        )
    caminho = PASTA_FOTOS / nome_arquivo
    if not caminho.is_file():
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Arquivo não encontrado no servidor.",
        )
    tipo = EXTENSAO_PARA_TIPO.get(caminho.suffix.lower(), "application/octet-stream")
    return FileResponse(
        caminho,
        media_type=tipo,
        filename=mensagem.foto_nome_original or nome_arquivo,
    )


@router.post(
    "/mensagens/{mensagem_id}/receber",
    response_model=PrevencaoMensagemSaida,
)
def confirmar_recebimento(
    mensagem_id: int,
    usuario: Usuario = Depends(usuario_atual),
    sessao: Session = Depends(obter_sessao),
) -> PrevencaoMensagem:
    """Unidade de destino confirma o recebimento da movimentação."""
    if not usuario.is_prevencao:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Somente a unidade de destino pode confirmar o recebimento.",
        )
    mensagem = sessao.get(PrevencaoMensagem, mensagem_id)
    if mensagem is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Publicação não encontrada.",
        )
    if mensagem.unidade_destino_id is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Esta publicação não é uma movimentação entre unidades.",
        )
    if mensagem.unidade_destino_id != usuario.unidade_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Somente a unidade de destino pode confirmar o recebimento.",
        )
    if mensagem.recebida:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Esta movimentação já foi confirmada como recebida.",
        )
    mensagem.recebida = True
    mensagem.recebida_em = func.now()
    mensagem.recebida_por_id = usuario.id
    sessao.commit()
    sessao.refresh(mensagem)

    # Sino (Fase 3): o autor da movimentação e os admins ficam sabendo.
    autor = sessao.get(Usuario, mensagem.usuario_id)
    origem = (
        sessao.get(Unidade, mensagem.unidade_origem_id)
        if mensagem.unidade_origem_id
        else None
    )
    destino = (
        sessao.get(Unidade, mensagem.unidade_destino_id)
        if mensagem.unidade_destino_id
        else None
    )
    rota = (
        f"{origem.nome} para {destino.nome}"
        if origem is not None and destino is not None
        else f"#{mensagem.id}"
    )
    criar_notificacoes(
        sessao,
        destinatarios=([autor] if autor is not None else [])
        + destinatarios_admin(sessao),
        tipo="prevencao_recebimento",
        titulo=f"Movimentação {rota} recebida",
        conteudo=f"Recebimento confirmado por {usuario.nome}.",
        destino="prevencao",
        referencia_id=mensagem.id,
        excluir_usuario_id=usuario.id,
    )

    return marcar_permissao_observacao(mensagem, usuario)


@router.post(
    "/mensagens/{mensagem_id}/observacao",
    response_model=PrevencaoMensagemSaida,
)
def salvar_observacao_recebimento(
    mensagem_id: int,
    dados: ObservacaoEntrada,
    usuario: Usuario = Depends(usuario_atual),
    sessao: Session = Depends(obter_sessao),
) -> PrevencaoMensagem:
    """Unidade de destino registra (ou edita) a observação do recebimento.

    Só vale depois de confirmar o recebimento; admin e autor não escrevem.
    """
    if not usuario.is_prevencao or usuario.is_admin:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Somente a unidade de destino pode registrar a observação.",
        )
    mensagem = sessao.get(PrevencaoMensagem, mensagem_id)
    if mensagem is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Publicação não encontrada.",
        )
    if (
        mensagem.unidade_destino_id is None
        or mensagem.unidade_destino_id != usuario.unidade_id
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Somente a unidade de destino pode registrar a observação.",
        )
    if not mensagem.recebida:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Confirme o recebimento antes de escrever a observação.",
        )
    texto = dados.observacao.strip()
    if not texto:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="A observação não pode ficar em branco.",
        )
    mensagem.recebimento_observacao = texto
    sessao.commit()
    sessao.refresh(mensagem)
    return marcar_permissao_observacao(mensagem, usuario)