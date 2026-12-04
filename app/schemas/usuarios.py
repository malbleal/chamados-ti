"""Schemas Pydantic para a gestão administrativa de usuários."""
from typing import Literal

from pydantic import BaseModel, Field


class UsuarioAdminCriacao(BaseModel):
    """Corpo usado pelo admin para criar uma conta.

    A senha inicial é opcional: se não for enviada, o sistema usa a senha
    padrão do .env (a mesma do reset). O colaborador será obrigado a trocá-la
    no primeiro login (must_change_password=True).
    """

    matricula: str = Field(min_length=1, max_length=50)
    nome: str = Field(min_length=1, max_length=150)
    cargo: str = Field(min_length=1, max_length=120)
    unidade_id: int
    tipo: Literal["comum", "gerente", "prevencao", "admin"]
    senha: str | None = Field(default=None, min_length=8, max_length=128)


class UsuarioAdminAtualizacao(BaseModel):
    """Corpo usado pelo admin para editar um usuário.

    Todos os campos são opcionais: só altera o que for enviado.
    A matrícula NÃO pode ser alterada (é o identificador do sistema).
    """

    nome: str | None = Field(default=None, min_length=1, max_length=150)
    cargo: str | None = Field(default=None, min_length=1, max_length=120)
    unidade_id: int | None = None
    tipo: Literal["comum", "gerente", "prevencao", "admin"] | None = None
    ativo: bool | None = None