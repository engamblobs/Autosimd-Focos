# -*- coding: utf-8 -*-
"""Leitura de URLs externas e consultas JSON aos serviços públicos de dados ao vivo (Painel do Fogo, Open-Meteo).

``ler_url`` é a única porta de saída para a internet (INPE, tiles de satélite, serviços ao vivo): teto de bytes,
prazo total (o ``timeout`` do ``urlopen`` vale por operação de rede: um servidor que manda um byte por vez
seguraria a thread sem fim) e ``http.client.HTTPException`` (``IncompleteRead``…) convertida em ``ErroDeRede``,
que é um ``OSError`` — quem já trata falta de internet trata também esses casos.

Sem internet ou resposta inesperada nos dados ao vivo = ``SemDadosAoVivo`` com mensagem clara; quem chama decide
o aviso.
"""

import http.client
import json
import time
import urllib.parse
import urllib.request
from contextlib import contextmanager

import shapely.errors

from core.config import APP_NOME, APP_VERSAO

TEMPO_REDE_S = 40
PRAZO_TOTAL_JSON_S = 120
MAX_BYTES_JSON = 50 * 1024 ** 2         # o Painel do Fogo devolve até 10 mil feições com geometria
BLOCO = 1 << 16


class ErroDeRede(OSError):
    """Falha de rede, resposta incompleta, maior que o teto ou fora do prazo total."""


class SemDadosAoVivo(Exception):
    pass


# erros de leitura de uma resposta fora do formato esperado (campo faltando, tipo errado, geometria inválida)
ERROS_DE_FORMATO = (KeyError, IndexError, TypeError, ValueError, AttributeError, shapely.errors.ShapelyError)


@contextmanager
def formato_esperado(servico: str):
    """Converte erro de leitura da resposta de ``servico`` em ``SemDadosAoVivo`` (aviso, não traceback)."""
    try:
        yield
    except SemDadosAoVivo:
        raise
    except ERROS_DE_FORMATO as erro:
        raise SemDadosAoVivo(f"Resposta inesperada de {servico} ({type(erro).__name__}: {erro}).") from erro


def ler_url(url: str, timeout: float, max_bytes: int, prazo_s: float, destino=None) -> bytes | None:
    """GET ``url``: devolve o corpo (ou grava em ``destino``, um arquivo aberto em "wb", e devolve None).

    ``timeout`` = por operação de rede; ``prazo_s`` = para a leitura inteira; ``max_bytes`` = teto do corpo.
    Qualquer falha = ``ErroDeRede`` (subclasse de ``OSError``).
    """
    inicio = time.monotonic()
    pedido = urllib.request.Request(url, headers={"User-Agent": f"{APP_NOME}/{APP_VERSAO}"})
    partes, total = [], 0
    try:
        with urllib.request.urlopen(pedido, timeout=timeout) as resposta:
            declarado = resposta.headers.get("Content-Length")
            if declarado and declarado.isdigit() and int(declarado) > max_bytes:
                raise ErroDeRede(f"resposta maior que o teto ({int(declarado):,} > {max_bytes:,} bytes)")
            ler = getattr(resposta, "read1", resposta.read)     # read1 volta a cada pedaço recebido
            while bloco := ler(BLOCO):
                total += len(bloco)
                if total > max_bytes:
                    raise ErroDeRede(f"resposta maior que o teto ({max_bytes:,} bytes)")
                if time.monotonic() - inicio > prazo_s:
                    raise ErroDeRede(f"prazo de {prazo_s:g} s esgotado ({total:,} bytes recebidos)")
                if destino is None:
                    partes.append(bloco)
                else:
                    destino.write(bloco)
            if declarado and declarado.isdigit() and total < int(declarado):    # read1 não acusa o corte
                raise ErroDeRede(f"resposta interrompida ({total:,} de {int(declarado):,} bytes)")
    except http.client.HTTPException as erro:
        raise ErroDeRede(f"resposta interrompida ({type(erro).__name__})") from erro
    return None if destino is not None else b"".join(partes)


def obter_json(url: str, parametros: dict | None = None, timeout: int = TEMPO_REDE_S):
    """GET ``url?parametros`` e devolve o JSON. Parâmetros com valores já prontos (texto)."""
    endereco = url + ("?" + urllib.parse.urlencode(parametros, safe=",:()'") if parametros else "")
    try:
        corpo = ler_url(endereco, timeout, MAX_BYTES_JSON, max(PRAZO_TOTAL_JSON_S, 3 * timeout))
    except OSError as erro:
        raise SemDadosAoVivo(f"Não foi possível acessar {url.split('?')[0]}: {erro}") from erro
    try:
        return json.loads(corpo)
    except ValueError as erro:
        raise SemDadosAoVivo(f"Resposta inesperada de {url.split('?')[0]} (não é JSON).") from erro
