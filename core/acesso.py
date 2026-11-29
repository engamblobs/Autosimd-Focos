# -*- coding: utf-8 -*-
"""Acesso à versão hospedada (pedido de 28/11/2026): só o administrador e visitantes convidados por QR code.

Desligado por padrão: o programa no Windows e o desenvolvimento não mudam. Liga com
``AUTOSIMD_FOCOS_HOSPEDADO=1``, e então precisa de:

- ``AUTOSIMD_FOCOS_CHAVE`` — segredo que assina os convites (trocar a chave cancela todos os convites);
- ``AUTOSIMD_FOCOS_SENHA_ADMIN`` — hash scrypt da senha do administrador (nunca a senha em si);
- ``AUTOSIMD_FOCOS_URL_PUBLICA`` (opcional) — endereço do site para o link do QR; sem ele, usa o endereço
  pelo qual o administrador abriu a página.

``python ferramentas/acesso_hospedado.py`` gera a chave e o hash da senha (docs/11).

Convite = ``base64url(dados).base64url(HMAC-SHA256)``: não fica guardado em lugar nenhum, o servidor só confere
a assinatura e o vencimento. Quem tiver o link durante os 30 min entra; depois disso, nem o link nem a sessão
aberta valem mais.
"""

import base64
import hashlib
import hmac
import json
import os
import secrets
import threading
import time

MINUTOS_VISITANTE = 30
TENTATIVAS_ANTES_DO_BLOQUEIO = 5        # senhas erradas (no servidor todo) dentro da janela abaixo
JANELA_TENTATIVAS_S = 10 * 60
BLOQUEIO_S = 10 * 60

_trava = threading.Lock()
_falhas: list[float] = []               # horários das senhas erradas
_bloqueado_ate = 0.0


def ativo() -> bool:
    return os.environ.get("AUTOSIMD_FOCOS_HOSPEDADO", "0") == "1"


def chave() -> bytes:
    valor = os.environ.get("AUTOSIMD_FOCOS_CHAVE", "")
    if len(valor) < 32:
        raise RuntimeError("AUTOSIMD_FOCOS_CHAVE ausente ou curta (mínimo 32 caracteres): veja docs/11")
    return valor.encode()


def url_publica() -> str:
    return os.environ.get("AUTOSIMD_FOCOS_URL_PUBLICA", "").rstrip("/")


def _b64(dados: bytes) -> str:
    return base64.urlsafe_b64encode(dados).rstrip(b"=").decode()


def _de_b64(texto: str) -> bytes:
    return base64.urlsafe_b64decode(texto + "=" * (-len(texto) % 4))


def gerar_convite(minutos: int = MINUTOS_VISITANTE, agora: float | None = None, segredo: bytes | None = None) -> str:
    agora = time.time() if agora is None else agora
    dados = _b64(json.dumps({"v": int(agora + minutos * 60), "n": secrets.token_hex(4)},
                            separators=(",", ":")).encode())
    assinatura = _b64(hmac.new(segredo or chave(), dados.encode(), hashlib.sha256).digest())
    return f"{dados}.{assinatura}"


def validade_do_convite(convite: str | None, agora: float | None = None, segredo: bytes | None = None) -> float | None:
    """Horário (epoch) em que o convite vence, ou None se for falso, malformado ou vencido."""
    if not convite or convite.count(".") != 1:
        return None
    dados, assinatura = convite.split(".")
    esperada = _b64(hmac.new(segredo or chave(), dados.encode(), hashlib.sha256).digest())
    if not hmac.compare_digest(esperada, assinatura):
        return None
    try:
        vence = float(json.loads(_de_b64(dados))["v"])
    except (ValueError, KeyError, TypeError):
        return None
    agora = time.time() if agora is None else agora
    return vence if vence > agora else None


def hash_senha(senha: str) -> str:
    sal = secrets.token_bytes(16)
    h = hashlib.scrypt(senha.encode(), salt=sal, n=2 ** 14, r=8, p=1)
    return f"scrypt${sal.hex()}${h.hex()}"


def conferir_senha(senha: str, armazenado: str | None = None) -> bool:
    armazenado = os.environ.get("AUTOSIMD_FOCOS_SENHA_ADMIN", "") if armazenado is None else armazenado
    try:
        tipo, sal, esperado = armazenado.split("$")
    except ValueError:
        return False
    if tipo != "scrypt":
        return False
    h = hashlib.scrypt(senha.encode(), salt=bytes.fromhex(sal), n=2 ** 14, r=8, p=1)
    return hmac.compare_digest(h.hex(), esperado)


def bloqueio_restante(agora: float | None = None) -> float:
    """Segundos até liberar o login (0 = liberado). Contagem no servidor todo, para valer entre sessões."""
    agora = time.time() if agora is None else agora
    with _trava:
        return max(0.0, _bloqueado_ate - agora)


def tentar_login(senha: str, agora: float | None = None, armazenado: str | None = None) -> bool:
    global _bloqueado_ate
    agora = time.time() if agora is None else agora
    if bloqueio_restante(agora):
        return False
    if conferir_senha(senha, armazenado):
        return True
    with _trava:
        _falhas[:] = [t for t in _falhas if agora - t < JANELA_TENTATIVAS_S] + [agora]
        if len(_falhas) >= TENTATIVAS_ANTES_DO_BLOQUEIO:
            _bloqueado_ate, _falhas[:] = agora + BLOQUEIO_S, []
    return False


def link_do_convite(base: str, convite: str) -> str:
    return f"{base.rstrip('/')}/?convite={convite}"


def qr_svg(texto: str) -> str | None:
    """QR code em SVG (biblioteca segno, só na versão hospedada); None se ela não estiver instalada."""
    try:
        import segno
    except ImportError:
        return None
    return segno.make(texto, error="m").svg_inline(scale=6, border=2, dark="#1D2B23")
