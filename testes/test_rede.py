# -*- coding: utf-8 -*-
"""Leitura de URLs externas com teto de bytes e prazo total (S4), contra um servidor local de teste
(127.0.0.1: os testes nunca acessam a internet)."""

import http.server
import threading
import time

import pytest


class _Servidor(http.server.BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        if self.path.startswith("/grande"):
            corpo = b"[" + b"1," * 50_000 + b"1]"
            self.send_response(200)
            self.send_header("Content-Length", str(len(corpo)))
            self.end_headers()
            self.wfile.write(corpo)
        elif self.path.startswith("/incompleta"):
            self.send_response(200)
            self.send_header("Content-Length", "1000")
            self.end_headers()
            self.wfile.write(b'{"a": 1')                 # fecha antes do tamanho anunciado
        elif self.path.startswith("/conta-gotas"):
            self.send_response(200)
            self.end_headers()
            try:
                for _ in range(40):                      # 1 byte a cada 0,1 s: nenhum recv passa do timeout
                    self.wfile.write(b" ")
                    self.wfile.flush()
                    time.sleep(0.1)
            except OSError:
                pass
        else:
            corpo = b'{"ok": true} <a href="focos_diario_br_20241231.csv">'
            self.send_response(200)
            self.send_header("Content-Length", str(len(corpo)))
            self.end_headers()
            self.wfile.write(corpo)


@pytest.fixture(scope="module")
def servidor():
    httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _Servidor)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{httpd.server_address[1]}"
    httpd.shutdown()


def test_json_normal(servidor):
    from core.rede import ler_url
    assert ler_url(f"{servidor}/ok", timeout=5, max_bytes=1000, prazo_s=5).startswith(b'{"ok"')


def test_resposta_maior_que_o_teto_e_recusada(servidor, monkeypatch):
    from core import rede
    monkeypatch.setattr(rede, "MAX_BYTES_JSON", 1000)
    with pytest.raises(rede.SemDadosAoVivo, match="maior"):
        rede.obter_json(f"{servidor}/grande", timeout=5)


def test_resposta_incompleta_vira_sem_dados(servidor):
    """``http.client.IncompleteRead`` não é ``OSError``: antes escapava e derrubava a página."""
    from core.rede import SemDadosAoVivo, obter_json
    with pytest.raises(SemDadosAoVivo):
        obter_json(f"{servidor}/incompleta", timeout=5)


def test_prazo_total_vale_para_a_leitura_inteira(servidor):
    from core.rede import ErroDeRede, ler_url
    inicio = time.monotonic()
    with pytest.raises(ErroDeRede, match="prazo"):
        ler_url(f"{servidor}/conta-gotas", timeout=2, max_bytes=10_000, prazo_s=0.5)
    assert time.monotonic() - inicio < 2


def test_inpe_listar_e_baixar_com_falhas(servidor, tmp_path, monkeypatch):
    from core import atualizacao
    assert atualizacao.listar(f"{servidor}/ok") == ["focos_diario_br_20241231.csv"]
    with pytest.raises(atualizacao.SemConexao):
        atualizacao.listar(f"{servidor}/incompleta")
    destino = tmp_path / "focos.csv"
    with pytest.raises(atualizacao.SemConexao):
        atualizacao.baixar(f"{servidor}/incompleta", destino)
    monkeypatch.setattr(atualizacao, "MAX_BYTES_CSV", 1000)
    with pytest.raises(atualizacao.SemConexao, match="maior"):
        atualizacao.baixar(f"{servidor}/grande", destino)
    assert list(tmp_path.iterdir()) == []                                # sem arquivo pela metade
    atualizacao.baixar(f"{servidor}/ok", destino)
    assert destino.read_bytes().startswith(b'{"ok"')


def test_tile_incompleto_deixa_o_mapa_sem_fundo(servidor, monkeypatch):
    from core import fundo_satelite
    monkeypatch.setattr(fundo_satelite, "URL_SATELITE", f"{servidor}/incompleta/{{z}}/{{x}}/{{y}}")
    monkeypatch.setattr(fundo_satelite, "_ultima_falha", [0.0])
    fundo_satelite._baixar_tile.cache_clear()
    monkeypatch.setattr(fundo_satelite.time, "monotonic", lambda: 1e9)
    assert fundo_satelite.mosaico((-52.0, -6.0, -51.9, -5.9)) is None
