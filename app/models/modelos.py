"""Models SQLAlchemy do sistema de chamados."""
from datetime import datetime
from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.db.base import Base


class Usuario(Base):
    __tablename__ = "usuarios"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    matricula: Mapped[str] = mapped_column(String(50), unique=True, index=True, nullable=False)
    nome: Mapped[str] = mapped_column(String(150), nullable=False)
    cargo: Mapped[str] = mapped_column(String(120), nullable=False)
    # A senha deve ser armazenada somente como hash bcrypt.
    senha_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    is_admin: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    # Perfil "Prevenção": acessa chamados e o chat de Prevenção.
    # Admin continua vendo tudo; os dois podem ser falso (usuário comum).
    is_prevencao: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    # Perfil "Gerente de Loja": SOMENTE LEITURA sobre chamados e movimentações
    # da própria loja (unidade_id); só cria chamados, sempre para a sua loja.
    is_gerente: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    must_change_password: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    criado_em: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    aprovado_por: Mapped[int | None] = mapped_column(ForeignKey("usuarios.id"), nullable=True)
    aprovado_em: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    # Unidade à qual o colaborador está vinculado (estrutura já existente).
    # Nulo apenas para contas antigas criadas antes dessa mudança.
    unidade_id: Mapped[int | None] = mapped_column(
        ForeignKey("unidades.id"), nullable=True, index=True
    )
    unidade: Mapped["Unidade | None"] = relationship(back_populates="usuarios")

    chamados: Mapped[list["Chamado"]] = relationship(back_populates="usuario")
    solicitacoes_revisadas: Mapped[list["SolicitacaoCadastro"]] = relationship(
        back_populates="revisor",
        foreign_keys="SolicitacaoCadastro.revisada_por",
    )


class SolicitacaoCadastro(Base):
    __tablename__ = "solicitacoes_cadastro"
    __table_args__ = (
        CheckConstraint(
            "status IN ('pendente', 'aprovada', 'recusada')",
            name="ck_solicitacoes_cadastro_status",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    matricula: Mapped[str] = mapped_column(String(50), index=True, nullable=False)
    nome: Mapped[str] = mapped_column(String(150), nullable=False)
    cargo: Mapped[str] = mapped_column(String(120), nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="pendente", nullable=False)
    solicitado_em: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    revisada_por: Mapped[int | None] = mapped_column(ForeignKey("usuarios.id"), nullable=True)
    revisada_em: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    revisor: Mapped[Usuario | None] = relationship(
        back_populates="solicitacoes_revisadas",
        foreign_keys=[revisada_por],
    )


class Unidade(Base):
    __tablename__ = "unidades"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    nome: Mapped[str] = mapped_column(String(120), unique=True, nullable=False)
    ativa: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    criado_em: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    chamados: Mapped[list["Chamado"]] = relationship(back_populates="unidade")
    usuarios: Mapped[list["Usuario"]] = relationship(back_populates="unidade")


class Chamado(Base):
    __tablename__ = "chamados"
    __table_args__ = (
        CheckConstraint(
            "status IN ('aberto', 'em_atendimento', 'resolvido')",
            name="ck_chamados_status",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    usuario_id: Mapped[int] = mapped_column(ForeignKey("usuarios.id"), nullable=False, index=True)
    titulo: Mapped[str] = mapped_column(String(200), nullable=False)
    descricao: Mapped[str] = mapped_column(Text, nullable=False)
    categoria: Mapped[str] = mapped_column(String(100), nullable=False)
    status: Mapped[str] = mapped_column(String(30), default="aberto", nullable=False)
    criado_em: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    fechado_em: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    unidade_id: Mapped[int | None] = mapped_column(
        ForeignKey("unidades.id"), nullable=True, index=True
    )
    # Nome de quem está fazendo a solicitação (campo "Seu Nome"); não é
    # necessariamente o nome do usuário logado. Nulo só nos chamados antigos.
    solicitante_nome: Mapped[str | None] = mapped_column(String(150), nullable=True)

    unidade: Mapped["Unidade | None"] = relationship(back_populates="chamados")
    usuario: Mapped[Usuario] = relationship(back_populates="chamados")
    mensagens: Mapped[list["ChamadoMensagem"]] = relationship(back_populates="chamado")
    eventos: Mapped[list["ChamadoEvento"]] = relationship(back_populates="chamado")
    fotos: Mapped[list["ChamadoFoto"]] = relationship(back_populates="chamado")


class ChamadoMensagem(Base):
    __tablename__ = "chamado_mensagens"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    chamado_id: Mapped[int] = mapped_column(ForeignKey("chamados.id"), nullable=False, index=True)
    autor_id: Mapped[int] = mapped_column(ForeignKey("usuarios.id"), nullable=False)
    mensagem: Mapped[str] = mapped_column(Text, nullable=False)
    criado_em: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    chamado: Mapped[Chamado] = relationship(back_populates="mensagens")
    autor: Mapped[Usuario] = relationship()


class ChamadoEvento(Base):
    __tablename__ = "chamado_eventos"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    chamado_id: Mapped[int] = mapped_column(ForeignKey("chamados.id"), nullable=False, index=True)
    evento: Mapped[str] = mapped_column(String(100), nullable=False)
    ator_id: Mapped[int] = mapped_column(ForeignKey("usuarios.id"), nullable=False)
    criado_em: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    chamado: Mapped[Chamado] = relationship(back_populates="eventos")
    ator: Mapped[Usuario] = relationship()


class ChamadoFoto(Base):
    __tablename__ = "chamado_fotos"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    chamado_id: Mapped[int] = mapped_column(ForeignKey("chamados.id"), nullable=False, index=True)
    # Nome gerado pelo servidor (número do chamado + sufixo) — nunca o nome do cliente.
    nome_arquivo: Mapped[str] = mapped_column(String(255), unique=True, nullable=False)
    # Nome original enviado, só para exibição/download.
    nome_original: Mapped[str | None] = mapped_column(String(255), nullable=True)
    enviada_por: Mapped[int] = mapped_column(ForeignKey("usuarios.id"), nullable=False)
    criado_em: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    chamado: Mapped[Chamado] = relationship(back_populates="fotos")
    autor: Mapped[Usuario] = relationship()


class PrevencaoMensagem(Base):
    __tablename__ = "prevencao_mensagens"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    usuario_id: Mapped[int] = mapped_column(ForeignKey("usuarios.id"), nullable=False, index=True)
    descricao: Mapped[str] = mapped_column(Text, nullable=False)
    # Nome gerado pelo servidor (convenção data/hora; nas movimentações,
    # prefixo "Origem para Destino") — nunca o nome do cliente.
    foto_arquivo: Mapped[str] = mapped_column(String(255), nullable=False)
    # Nome da convenção, também usado no download.
    foto_nome_original: Mapped[str | None] = mapped_column(String(255), nullable=True)
    criado_em: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    # Nome de quem está fazendo a solicitação (campo "Seu Nome"); não é
    # necessariamente o nome do usuário logado. Nulo só nas publicações antigas.
    solicitante_nome: Mapped[str | None] = mapped_column(String(150), nullable=True)

    # --- Movimentação entre unidades (Parte B) ---
    # Nulos = publicação normal. Preenchidos = movimentação De -> Para.
    unidade_origem_id: Mapped[int | None] = mapped_column(
        ForeignKey("unidades.id"), nullable=True, index=True
    )
    unidade_destino_id: Mapped[int | None] = mapped_column(
        ForeignKey("unidades.id"), nullable=True, index=True
    )
    # Controle do recebimento pela unidade de destino.
    recebida: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    recebida_em: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    recebida_por_id: Mapped[int | None] = mapped_column(ForeignKey("usuarios.id"), nullable=True)
    # Observação escrita pela unidade de destino após confirmar o recebimento.
    recebimento_observacao: Mapped[str | None] = mapped_column(Text, nullable=True)

    usuario: Mapped[Usuario] = relationship(foreign_keys=[usuario_id])
    unidade_origem: Mapped["Unidade | None"] = relationship(foreign_keys=[unidade_origem_id])
    unidade_destino: Mapped["Unidade | None"] = relationship(foreign_keys=[unidade_destino_id])
    recebida_por: Mapped["Usuario | None"] = relationship(foreign_keys=[recebida_por_id])


class Configuracao(Base):
    __tablename__ = "config"

    chave: Mapped[str] = mapped_column(String(100), primary_key=True)
    valor: Mapped[str] = mapped_column(Text, nullable=False)


class Notificacao(Base):
    """Notificação em-app do sino (Fase 3).

    Distinta do serviço SMTP/webhook: cada linha pertence a UM
    destinatário e aparece no painel do sino dele. `destino` diz ao
    frontend para onde levar o clique ("chamado" ou "prevencao") e
    `referencia_id` guarda o id do conteúdo na origem.
    """

    __tablename__ = "notificacoes"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    usuario_id: Mapped[int] = mapped_column(
        ForeignKey("usuarios.id"), nullable=False, index=True
    )
    tipo: Mapped[str] = mapped_column(String(50), nullable=False)
    titulo: Mapped[str] = mapped_column(String(200), nullable=False)
    conteudo: Mapped[str | None] = mapped_column(Text, nullable=True)
    destino: Mapped[str] = mapped_column(String(30), default="chamado", nullable=False)
    referencia_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    lida: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, index=True)
    criado_em: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    usuario: Mapped[Usuario] = relationship()


class IpAutorizado(Base):
    """IP ou faixa (CIDR) liberada para acessar o sistema.

    `valor` guarda o endereço como o servidor o enxerga: "10.10.20.5"
    (um IP) ou "10.10.20.0/24" (faixa). A restrição só vale quando a
    chave `acesso_ip_ativo` da tabela `config` estiver com valor "1".
    """

    __tablename__ = "ips_autorizados"
    __table_args__ = (UniqueConstraint("valor", name="uq_ips_autorizados_valor"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    valor: Mapped[str] = mapped_column(String(64), nullable=False)
    descricao: Mapped[str] = mapped_column(String(200), nullable=False)
    ativo: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    criado_em: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    criado_por: Mapped[int | None] = mapped_column(ForeignKey("usuarios.id"), nullable=True)

    autor: Mapped["Usuario | None"] = relationship(foreign_keys=[criado_por])