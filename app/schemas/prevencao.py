"""Schemas Pydantic do chat de Prevenção."""

from datetime import datetime

from pydantic import BaseModel, Field, model_validator


class PapelPrevencaoEntrada(BaseModel):
    """Corpo usado pelo admin para marcar/desmarcar o perfil Prevenção."""

    is_prevencao: bool


class ObservacaoEntrada(BaseModel):
    """Observação escrita pela unidade de destino após o recebimento."""

    observacao: str = Field(min_length=1, max_length=1000)


class PrevencaoMensagemSaida(BaseModel):
    """Publicação exibida no chat de Prevenção."""

    id: int
    usuario_id: int
    usuario_nome: str | None = None
    # "Seu Nome": quem fez a solicitação (nulo nas publicações antigas).
    solicitante_nome: str | None = None
    foto_arquivo: str
    foto_nome_original: str | None = None
    descricao: str
    criado_em: datetime
    # Movimentação entre unidades (nulos = publicação normal).
    unidade_origem_id: int | None = None
    unidade_origem_nome: str | None = None
    unidade_destino_id: int | None = None
    unidade_destino_nome: str | None = None
    recebida: bool = False
    recebida_em: datetime | None = None
    recebida_por_nome: str | None = None
    # Observação do recebimento e permissão de edição (calculada no router).
    recebimento_observacao: str | None = None
    pode_observar: bool = False

    model_config = {"from_attributes": True}

    @model_validator(mode="before")
    @classmethod
    def incluir_nomes_relacionados(cls, dados):
        """Preenche os nomes a partir dos relacionamentos, quando houver."""
        if isinstance(dados, dict):
            return dados
        usuario = getattr(dados, "usuario", None)
        origem = getattr(dados, "unidade_origem", None)
        destino = getattr(dados, "unidade_destino", None)
        recebedor = getattr(dados, "recebida_por", None)
        return {
            "id": dados.id,
            "usuario_id": dados.usuario_id,
            "usuario_nome": usuario.nome if usuario else None,
            "solicitante_nome": dados.solicitante_nome,
            "foto_arquivo": dados.foto_arquivo,
            "foto_nome_original": dados.foto_nome_original,
            "descricao": dados.descricao,
            "criado_em": dados.criado_em,
            "unidade_origem_id": dados.unidade_origem_id,
            "unidade_origem_nome": origem.nome if origem else None,
            "unidade_destino_id": dados.unidade_destino_id,
            "unidade_destino_nome": destino.nome if destino else None,
            "recebida": dados.recebida,
            "recebida_em": dados.recebida_em,
            "recebida_por_nome": recebedor.nome if recebedor else None,
            "recebimento_observacao": dados.recebimento_observacao,
            "pode_observar": getattr(dados, "pode_observar", False),
        }