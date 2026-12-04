# app/routers/chamados.py
"""Rotas de chamados: abertura, listagem, detalhe, chat, status e fotos.

Perfis:
- Dono do chamado: vê e conversa nos PRÓPRIOS chamados.
- Admin: vê e gerencia todos.
- Gerente de Loja: SOMENTE LEITURA. Vê todos os chamados da sua loja
  (qualquer autor) e pode ABRIR chamados, sempre para a sua loja. Não
  envia mensagens, não altera status e só anexa fotos em chamado que ele
  mesmo acabou de abrir.
"""

from datetime import datetime, timedelta, timezone
from pathlib import Path

from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    File,
    HTTPException,
    UploadFile,
    status,
)
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.perfis import eh_gerente, exigir_vinculo_da_loja
from app.servicos.notificacoes import notificar
from app.crud.chamados import (
    adicionar_mensagem,
    alterar_status,
    buscar_chamado_por_id,
    criar_chamado,
    listar_chamados_da_loja,
    listar_chamados_do_usuario,
    listar_eventos_do_chamado,
    listar_mensagens_do_chamado,
    listar_todos_chamados,
    registrar_evento,
)
from app.crud.notificacoes import criar_notificacoes, destinatarios_admin
from app.db.sessao import obter_sessao
from app.models.modelos import Chamado, ChamadoFoto, ChamadoMensagem, Unidade, Usuario
from app.routers.autenticacao import usuario_atual
from app.routers.admin import exigir_admin
from app.schemas.chamados import ChamadoEntrada, ChamadoSaida, FotoSaida, StatusEntrada
from app.schemas.eventos import EventoSaida
from app.schemas.mensagens import MensagemEntrada, MensagemSaida

router = APIRouter(prefix="/chamados", tags=["Chamados"])

# Raiz do projeto: app/routers/chamados.py -> sobe dois níveis.
# Mesmo padrão da Prevenção: servida APENAS por rota autenticada.
PASTA_FOTOS = Path(__file__).resolve().parents[2] / "uploads" / "chamados"
PASTA_FOTOS.mkdir(parents=True, exist_ok=True)

TAMANHO_MAXIMO_BYTES = 10 * 1024 * 1024  # 10 MB
TIPOS_ACEITOS = {
    "image/jpeg": ".jpg",
    "image/png": ".png",
    "image/webp": ".webp",
    "image/gif": ".gif",
}
EXTENSAO_PARA_TIPO = {ext: tipo for tipo, ext in TIPOS_ACEITOS.items()}

# O fluxo da tela abre o chamado e envia as fotos logo depois. Para o
# Gerente de Loja (somente leitura), anexar foto só vale nessa janela.
JANELA_ANEXO_GERENTE = timedelta(minutes=15)


def proximo_nome_arquivo(chamado_id: int, extensao: str) -> str:
    """Nome no padrão 1500.jpg, 1500(1).jpg, 1500(2).jpg — sem sobrescrever."""
    if not (PASTA_FOTOS / f"{chamado_id}{extensao}").exists():
        return f"{chamado_id}{extensao}"
    numero = 1
    while (PASTA_FOTOS / f"{chamado_id}({numero}){extensao}").exists():
        numero += 1
    return f"{chamado_id}({numero}){extensao}"


def listar_fotos_do_chamado(sessao: Session, chamado_id: int) -> list[ChamadoFoto]:
    stmt = (
        select(ChamadoFoto)
        .where(ChamadoFoto.chamado_id == chamado_id)
        .order_by(ChamadoFoto.id)
    )
    return list(sessao.scalars(stmt))


def obter_chamado_permitido(
    chamado_id: int, usuario: Usuario, sessao: Session
) -> Chamado:
    """Carrega o chamado e garante o acesso: dono, admin ou Gerente da loja."""
    chamado = buscar_chamado_por_id(sessao, chamado_id)
    if chamado is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Chamado não encontrado."
        )
    if usuario.is_admin or chamado.usuario_id == usuario.id:
        return chamado
    if eh_gerente(usuario):
        exigir_vinculo_da_loja(usuario)
        if chamado.unidade_id == usuario.unidade_id:
            return chamado
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Este chamado não pertence à sua loja.",
        )
    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail="Este chamado não pertence a você.",
    )


@router.post("", response_model=ChamadoSaida, status_code=status.HTTP_201_CREATED)
def abrir_chamado(
    dados: ChamadoEntrada,
    background_tasks: BackgroundTasks,
    usuario: Usuario = Depends(usuario_atual),
    sessao: Session = Depends(obter_sessao),
) -> Chamado:
    """Qualquer usuário ativo pode abrir um chamado, sempre com uma unidade.

    Gerente de Loja só abre chamado para a PRÓPRIA loja (validado aqui,
    não apenas na tela).
    """
    if eh_gerente(usuario):
        exigir_vinculo_da_loja(usuario)
        if dados.unidade_id != usuario.unidade_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Gerente de Loja só pode abrir chamados para a própria loja.",
            )

    unidade = sessao.get(Unidade, dados.unidade_id)
    if unidade is None or not unidade.ativa:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Unidade inválida ou inativa.",
        )
    chamado = criar_chamado(sessao, usuario.id, dados)
    chamado.unidade_id = dados.unidade_id
    sessao.commit()
    sessao.refresh(chamado)
    registrar_evento(sessao, chamado.id, "chamado_aberto", usuario.id)
    background_tasks.add_task(
        notificar,
        f"Novo chamado #{chamado.id}: {chamado.titulo}",
        f"Aberto por {usuario.nome} (matrícula {usuario.matricula}).\n"
        f"Solicitante: {chamado.solicitante_nome}\n"
        f"Categoria: {chamado.categoria}\nUnidade: {unidade.nome}\n"
        f"Descrição: {chamado.descricao}",
    )
    # Sino (Fase 3): a abertura interessa à equipe de TI (admins).
    criar_notificacoes(
        sessao,
        destinatarios=destinatarios_admin(sessao),
        tipo="chamado_novo",
        titulo=f"Novo chamado #{chamado.id}: {chamado.titulo}",
        conteudo=(
            f"Solicitante: {chamado.solicitante_nome} "
            f"(aberto por {usuario.nome}, matrícula {usuario.matricula}). "
            f"Categoria: {chamado.categoria} · Unidade: {unidade.nome}"
        ),
        destino="chamado",
        referencia_id=chamado.id,
        excluir_usuario_id=usuario.id,
    )
    return chamado


@router.get("/meus", response_model=list[ChamadoSaida])
def meus_chamados(
    usuario: Usuario = Depends(usuario_atual),
    sessao: Session = Depends(obter_sessao),
) -> list[Chamado]:
    """Chamados do usuário; para o Gerente de Loja, todos os da sua loja."""
    if eh_gerente(usuario):
        exigir_vinculo_da_loja(usuario)
        return listar_chamados_da_loja(sessao, usuario.unidade_id, usuario.id)
    return listar_chamados_do_usuario(sessao, usuario.id)


@router.get("/todos", response_model=list[ChamadoSaida])
def todos_chamados(
    admin: Usuario = Depends(exigir_admin),
    sessao: Session = Depends(obter_sessao),
) -> list[Chamado]:
    """Painel do admin: todos os chamados."""
    return listar_todos_chamados(sessao)


# Atenção: /meus e /todos vêm ANTES de /{chamado_id} para o FastAPI
# não interpretar "meus"/"todos" como id.
@router.get("/{chamado_id}")
def detalhar_chamado(
    chamado_id: int,
    usuario: Usuario = Depends(usuario_atual),
    sessao: Session = Depends(obter_sessao),
) -> dict:
    """Detalhe do chamado com fotos, chat (mensagens) e histórico (eventos)."""
    chamado = obter_chamado_permitido(chamado_id, usuario, sessao)
    return {
        "chamado": ChamadoSaida.model_validate(chamado),
        "fotos": [
            FotoSaida.model_validate(f)
            for f in listar_fotos_do_chamado(sessao, chamado_id)
        ],
        "mensagens": [
            MensagemSaida.model_validate(m)
            for m in listar_mensagens_do_chamado(sessao, chamado_id)
        ],
        "eventos": [
            EventoSaida.model_validate(e)
            for e in listar_eventos_do_chamado(sessao, chamado_id)
        ],
    }


@router.post(
    "/{chamado_id}/fotos",
    response_model=FotoSaida,
    status_code=status.HTTP_201_CREATED,
)
async def enviar_foto(
    chamado_id: int,
    foto: UploadFile = File(...),
    usuario: Usuario = Depends(usuario_atual),
    sessao: Session = Depends(obter_sessao),
) -> ChamadoFoto:
    """Anexa uma foto ao chamado (somente quem o abriu, antes de resolvido)."""
    chamado = obter_chamado_permitido(chamado_id, usuario, sessao)
    if chamado.usuario_id != usuario.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Somente quem abriu o chamado pode anexar fotos.",
        )
    if chamado.status == "resolvido":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Chamado resolvido não recebe novas fotos.",
        )
    if eh_gerente(usuario):
        criado_em = chamado.criado_em
        if criado_em.tzinfo is None:
            criado_em = criado_em.replace(tzinfo=timezone.utc)
        if datetime.now(timezone.utc) - criado_em > JANELA_ANEXO_GERENTE:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=(
                    "Gerente de Loja tem acesso somente leitura: fotos só podem "
                    "ser anexadas logo após a abertura do chamado."
                ),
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

    nome_arquivo = proximo_nome_arquivo(chamado_id, extensao)
    (PASTA_FOTOS / nome_arquivo).write_bytes(conteudo)

    registro = ChamadoFoto(
        chamado_id=chamado_id,
        nome_arquivo=nome_arquivo,
        nome_original=(foto.filename or "")[:255] or None,
        enviada_por=usuario.id,
    )
    sessao.add(registro)
    sessao.commit()
    sessao.refresh(registro)
    return registro


@router.get("/{chamado_id}/fotos/{nome_arquivo}")
def baixar_foto(
    chamado_id: int,
    nome_arquivo: str,
    usuario: Usuario = Depends(usuario_atual),
    sessao: Session = Depends(obter_sessao),
) -> FileResponse:
    """Serve a foto ao dono, ao admin ou ao Gerente da loja (rota exige JWT)."""
    obter_chamado_permitido(chamado_id, usuario, sessao)
    if "/" in nome_arquivo or "\\" in nome_arquivo or ".." in nome_arquivo:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Nome de arquivo inválido.",
        )
    registro = sessao.scalar(
        select(ChamadoFoto).where(
            ChamadoFoto.chamado_id == chamado_id,
            ChamadoFoto.nome_arquivo == nome_arquivo,
        )
    )
    if registro is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Foto não encontrada.",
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
        filename=registro.nome_original or nome_arquivo,
    )


@router.post("/{chamado_id}/mensagens", response_model=MensagemSaida)
def enviar_mensagem(
    chamado_id: int,
    dados: MensagemEntrada,
    usuario: Usuario = Depends(usuario_atual),
    sessao: Session = Depends(obter_sessao),
) -> ChamadoMensagem:
    """Chatbox do chamado: dono e admin conversam.

    Chamado resolvido NÃO recebe novas mensagens (de ninguém). A
    reabertura acontece quando o admin muda o status de volta para
    aberto/em_atendimento — aí o chat volta a aceitar mensagens.

    Gerente de Loja é somente leitura: não escreve no chat.
    """
    chamado = obter_chamado_permitido(chamado_id, usuario, sessao)
    if eh_gerente(usuario):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Gerente de Loja tem acesso somente leitura aos chamados.",
        )
    if chamado.status == "resolvido":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                "Chamado resolvido não recebe novas mensagens. "
                "Peça ao admin de TI para reabri-lo (mudando o status)."
            ),
        )
    mensagem_criada = adicionar_mensagem(sessao, chamado_id, usuario.id, dados.mensagem)

    # Sino (Fase 3): quem recebe é o OUTRO lado da conversa —
    # a mensagem do dono interessa aos admins; a do admin, ao dono.
    if usuario.id == chamado.usuario_id:
        destinatarios = destinatarios_admin(sessao)
    else:
        dono = sessao.get(Usuario, chamado.usuario_id)
        destinatarios = [dono] if dono is not None else []
    criar_notificacoes(
        sessao,
        destinatarios=destinatarios,
        tipo="chamado_mensagem",
        titulo=f"Nova mensagem no chamado #{chamado.id}",
        conteudo=f"{usuario.nome}: {mensagem_criada.mensagem[:160]}",
        destino="chamado",
        referencia_id=chamado.id,
        excluir_usuario_id=usuario.id,
    )
    return mensagem_criada


@router.post("/{chamado_id}/status", response_model=ChamadoSaida)
def mudar_status(
    chamado_id: int,
    dados: StatusEntrada,
    background_tasks: BackgroundTasks,
    admin: Usuario = Depends(exigir_admin),
    sessao: Session = Depends(obter_sessao),
) -> Chamado:
    """Admin muda o status; o CRUD grava o evento de auditoria."""
    chamado = buscar_chamado_por_id(sessao, chamado_id)
    if chamado is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Chamado não encontrado."
        )
    status_antigo = chamado.status
    try:
        resultado = alterar_status(sessao, chamado, dados.novo_status, admin.id)
    except ValueError as erro:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(erro))
    background_tasks.add_task(
        notificar,
        f"Chamado #{chamado.id}: status alterado",
        f'"{chamado.titulo}" passou de "{status_antigo}" para "{resultado.status}" '
        f"por {admin.nome}.",
    )
    # Sino (Fase 3): a mudança de status interessa ao dono do chamado.
    dono = sessao.get(Usuario, resultado.usuario_id)
    criar_notificacoes(
        sessao,
        destinatarios=[dono] if dono is not None else [],
        tipo="chamado_status",
        titulo=f"Chamado #{resultado.id}: {resultado.status}",
        conteudo=(
            f'"{resultado.titulo}" passou de "{status_antigo}" para '
            f'"{resultado.status}" por {admin.nome}.'
        ),
        destino="chamado",
        referencia_id=resultado.id,
        excluir_usuario_id=admin.id,
    )
    return resultado