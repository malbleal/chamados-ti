"""Schemas Pydantic do chat de Prevenção."""
from datetime import datetime

from pydantic import BaseModel, model_validator


class PapelPrevencaoEntrada(BaseModel):
    """Corpo usado pelo admin para marcar/desmarcar o perfil Prevenção."""

    is_prevencao: bool


class PrevencaoMensagemSaida(BaseModel):
    """Publicação exibida no chat de Prevenção."""

    id: int
    usuario_id: int
    usuario_nome: str | None = None
    foto_arquivo: str
    foto_nome_original: str | None = None
    descricao: str
    criado_em: datetime

    model_config = {"from_attributes": True}

    @model_validator(mode="before")
    @classmethod
    def incluir_nome_usuario(cls, dados):
        """Preenche usuario_nome a partir do relacionamento, quando houver."""
        usuario = getattr(dados, "usuario", None)
        if usuario is None:
            return dados
        return {
            "id": dados.id,
            "usuario_id": dados.usuario_id,
            "usuario_nome": usuario.nome,
            "foto_arquivo": dados.foto_arquivo,
            "foto_nome_original": dados.foto_nome_original,
            "descricao": dados.descricao,
            "criado_em": dados.criado_em,
        }