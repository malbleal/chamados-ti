"""Schemas Pydantic do sino de notificações."""
from datetime import datetime

from pydantic import BaseModel


class NotificacaoSaida(BaseModel):
    """Uma notificação do painel do sino."""

    id: int
    tipo: str
    titulo: str
    conteudo: str | None = None
    destino: str
    referencia_id: int | None = None
    lida: bool
    criado_em: datetime

    model_config = {"from_attributes": True}


class ContagemSaida(BaseModel):
    """Contador de não lidas para o badge do sino."""

    nao_lidas: int