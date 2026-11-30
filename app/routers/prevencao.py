# app/routers/prevencao.py
"""Chat de Prevenção: publicações com foto + descrição.

Regras validadas NO SERVIDOR (não só na tela):
- Usuário comum: sem acesso (403 em todas as rotas).
- Usuário de Prevenção: publica e vê SOMENTE as próprias mensagens.
- Admin de TI: vê todas as mensagens e baixa todas as fotos.

As fotos ficam em <raiz do projeto>/uploads/prevencao e são servidas
APENAS por rota autenticada — nunca como pasta estática do FastAPI.
"""
import uuid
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
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.sessao import obter_sessao
from app.models.modelos import PrevencaoMensagem, Usuario
from app.routers.autenticacao import usuario_atual
from app.schemas.prevencao import PrevencaoMensagemSaida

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


def exigir_acesso_prevencao(usuario: Usuario) -> None:
    """Usuário comum não entra; prevenção e admin passam."""
    if not usuario.is_prevencao and not usuario.is_admin:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Acesso restrito ao chat de Prevenção.",
        )


@router.get("/mensagens", response_model=list[PrevencaoMensagemSaida])
def listar_mensagens(
    usuario: Usuario = Depends(usuario_atual),
    sessao: Session = Depends(obter_sessao),
) -> list[PrevencaoMensagem]:
    """Prevenção vê só as próprias publicações; admin vê todas."""
    exigir_acesso_prevencao(usuario)
    stmt = select(PrevencaoMensagem).order_by(PrevencaoMensagem.criado_em.desc())
    if not usuario.is_admin:
        stmt = stmt.where(PrevencaoMensagem.usuario_id == usuario.id)
    return list(sessao.scalars(stmt))


@router.post(
    "/mensagens",
    response_model=PrevencaoMensagemSaida,
    status_code=status.HTTP_201_CREATED,
)
async def publicar_mensagem(
    descricao: str = Form(...),
    foto: UploadFile = File(...),
    usuario: Usuario = Depends(usuario_atual),
    sessao: Session = Depends(obter_sessao),
) -> PrevencaoMensagem:
    """Publica uma foto com descrição (somente perfil Prevenção)."""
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
    # Nome aleatório no servidor evita conflito e caminhos maliciosos.
    nome_arquivo = f"{uuid.uuid4().hex}{extensao}"
    (PASTA_FOTOS / nome_arquivo).write_bytes(conteudo)
    mensagem = PrevencaoMensagem(
        usuario_id=usuario.id,
        descricao=texto,
        foto_arquivo=nome_arquivo,
        foto_nome_original=(foto.filename or "")[:255] or None,
    )
    sessao.add(mensagem)
    sessao.commit()
    sessao.refresh(mensagem)
    return mensagem


@router.get("/fotos/{nome_arquivo}")
def baixar_foto(
    nome_arquivo: str,
    usuario: Usuario = Depends(usuario_atual),
    sessao: Session = Depends(obter_sessao),
) -> FileResponse:
    """Serve a foto apenas ao autor ou ao admin (rota exige JWT)."""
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
    if mensagem.usuario_id != usuario.id and not usuario.is_admin:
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