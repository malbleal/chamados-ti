"""Controle de acesso por IP: lista de IPs/faixas liberados pelo admin.

Regras:
- Desligado (padrão): qualquer IP passa.
- Ligado: só passam IPs dentro de alguma faixa ATIVA da lista.
- Sempre passam: loopback e o próprio servidor (acesso pela máquina
  dele), para que o admin nunca perca o caminho de recuperação.
"""
import ipaddress
import time
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.sessao import SessaoLocal
from app.models.modelos import Configuracao, IpAutorizado

CHAVE_ATIVO = "acesso_ip_ativo"
TTL_CACHE_SEGUNDOS = 10
MAX_BLOQUEIOS = 50

_cache: dict = {"expira": 0.0, "ativo": False, "redes": None}
_bloqueios: dict[str, dict] = {}


# ---- Validação ----
def normalizar_valor(texto: str) -> str:
    """Valida IP/CIDR e devolve a forma padronizada (IP simples sem /32)."""
    bruto = (texto or "").strip()
    if not bruto:
        raise ValueError("Informe um IP ou uma faixa.")
    try:
        rede = ipaddress.ip_network(bruto, strict=False)
    except ValueError:
        raise ValueError(
            "Valor inválido. Use um IP (ex.: 10.10.20.5) ou uma faixa (ex.: 10.10.20.0/24)."
        )
    if rede.prefixlen == 0:
        raise ValueError("A faixa /0 libera a internet inteira e não é permitida.")
    texto_rede = str(rede)
    if rede.num_addresses == 1:
        texto_rede = str(rede.network_address)
    return texto_rede


# ---- Estado (banco + cache curto) ----
def carregar_estado(sessao: Session) -> tuple[bool, list]:
    """Lê direto do banco: (restrição ligada?, redes ativas)."""
    cfg = sessao.get(Configuracao, CHAVE_ATIVO)
    ativo = cfg is not None and cfg.valor == "1"
    valores = sessao.scalars(
        select(IpAutorizado.valor).where(IpAutorizado.ativo.is_(True))
    )
    redes = [ipaddress.ip_network(v, strict=False) for v in valores]
    return ativo, redes


def invalidar_cache() -> None:
    _cache["expira"] = 0.0


def _estado_em_cache() -> tuple[bool, list]:
    agora = time.monotonic()
    if _cache["redes"] is not None and agora < _cache["expira"]:
        return _cache["ativo"], _cache["redes"]
    try:
        with SessaoLocal() as sessao:
            ativo, redes = carregar_estado(sessao)
    except Exception:
        # Banco indisponível: mantém o último estado conhecido; sem
        # estado nenhum, não derruba o sistema por causa da lista.
        if _cache["redes"] is not None:
            return _cache["ativo"], _cache["redes"]
        return False, []
    _cache.update(
        {"expira": agora + TTL_CACHE_SEGUNDOS, "ativo": ativo, "redes": redes}
    )
    return ativo, redes


# ---- Decisão ----
def _como_ip(texto: str):
    ip = ipaddress.ip_address(texto)
    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped:
        return ip.ipv4_mapped
    return ip


def ip_em_redes(ip_texto: str, redes: list) -> bool:
    try:
        ip = _como_ip(ip_texto)
    except ValueError:
        return False
    return any(ip in rede for rede in redes)


def ip_sempre_permitido(ip_texto: str, servidor_ip: str | None) -> bool:
    """Loopback e o próprio servidor nunca são bloqueados."""
    try:
        ip = _como_ip(ip_texto)
    except ValueError:
        return False
    if ip.is_loopback:
        return True
    if servidor_ip:
        try:
            if ip == _como_ip(servidor_ip):
                return True
        except ValueError:
            pass
    return False


def ip_permitido(ip_texto: str, servidor_ip: str | None = None) -> bool:
    if ip_sempre_permitido(ip_texto, servidor_ip):
        return True
    ativo, redes = _estado_em_cache()
    if not ativo:
        return True
    return ip_em_redes(ip_texto, redes)


# ---- Registro de bloqueios recentes (em memória) ----
def registrar_bloqueio(ip_texto: str) -> None:
    agora = datetime.now(timezone.utc)
    item = _bloqueios.get(ip_texto)
    if item:
        item["tentativas"] += 1
        item["ultima_vez"] = agora
        return
    if len(_bloqueios) >= MAX_BLOQUEIOS:
        mais_antigo = min(_bloqueios, key=lambda k: _bloqueios[k]["ultima_vez"])
        del _bloqueios[mais_antigo]
    _bloqueios[ip_texto] = {"ip": ip_texto, "tentativas": 1, "ultima_vez": agora}


def listar_bloqueios() -> list[dict]:
    return sorted(_bloqueios.values(), key=lambda b: b["ultima_vez"], reverse=True)


def esquecer_bloqueios_em(valor: str) -> None:
    """Remove da lista de bloqueados os IPs cobertos por um IP/faixa liberado."""
    rede = ipaddress.ip_network(valor, strict=False)
    for chave in list(_bloqueios):
        if ip_em_redes(chave, [rede]):
            del _bloqueios[chave]