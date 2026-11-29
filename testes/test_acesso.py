# -*- coding: utf-8 -*-
"""Versão hospedada: convites por QR code (30 min), senha do administrador e a tela de entrada."""

import pytest
from streamlit.testing.v1 import AppTest

from core import acesso
from core.config import RAIZ

SEGREDO = b"x" * 40
APP = str(RAIZ / "app.py")


def test_convite_vale_30_min():
    convite = acesso.gerar_convite(agora=1000, segredo=SEGREDO)
    assert acesso.validade_do_convite(convite, agora=1000, segredo=SEGREDO) == 1000 + 30 * 60
    assert acesso.validade_do_convite(convite, agora=1000 + 29 * 60, segredo=SEGREDO)
    assert acesso.validade_do_convite(convite, agora=1000 + 30 * 60, segredo=SEGREDO) is None


@pytest.mark.parametrize("estrago", ["", "abc", "a.b.c", "lixo.lixo"])
def test_convite_falso_nao_entra(estrago):
    assert acesso.validade_do_convite(estrago, agora=0, segredo=SEGREDO) is None


def test_convite_adulterado_ou_de_outra_chave_nao_entra():
    convite = acesso.gerar_convite(minutos=30, agora=0, segredo=SEGREDO)
    dados, assinatura = convite.split(".")
    mais_tempo = acesso._b64(b'{"v":99999999999,"n":"0"}')
    assert acesso.validade_do_convite(f"{mais_tempo}.{assinatura}", agora=0, segredo=SEGREDO) is None
    assert acesso.validade_do_convite(convite, agora=0, segredo=b"y" * 40) is None


def test_chave_curta_e_recusada(monkeypatch):
    monkeypatch.setenv("AUTOSIMD_FOCOS_CHAVE", "curta")
    with pytest.raises(RuntimeError):
        acesso.chave()


def test_senha_guardada_so_como_hash():
    h = acesso.hash_senha("senha-do-admin-123")
    assert "senha-do-admin" not in h and h.startswith("scrypt$")
    assert acesso.conferir_senha("senha-do-admin-123", h)
    assert not acesso.conferir_senha("outra", h)
    assert not acesso.conferir_senha("qualquer", "")


def test_bloqueio_depois_de_5_senhas_erradas(monkeypatch):
    monkeypatch.setattr(acesso, "_falhas", [])
    monkeypatch.setattr(acesso, "_bloqueado_ate", 0.0)
    h = acesso.hash_senha("certa-certa-certa")
    for _ in range(acesso.TENTATIVAS_ANTES_DO_BLOQUEIO):
        assert not acesso.tentar_login("errada", agora=100, armazenado=h)
    assert acesso.bloqueio_restante(agora=100) == acesso.BLOQUEIO_S
    assert not acesso.tentar_login("certa-certa-certa", agora=200, armazenado=h)     # nem a certa, bloqueado
    assert acesso.tentar_login("certa-certa-certa", agora=100 + acesso.BLOQUEIO_S + 1, armazenado=h)


def test_desligado_por_padrao(monkeypatch):
    monkeypatch.delenv("AUTOSIMD_FOCOS_HOSPEDADO", raising=False)
    assert not acesso.ativo()


# ------------------------------------------------------------------ app


@pytest.fixture
def hospedado(monkeypatch):
    monkeypatch.setenv("AUTOSIMD_FOCOS_HOSPEDADO", "1")
    monkeypatch.setenv("AUTOSIMD_FOCOS_CHAVE", SEGREDO.decode())
    monkeypatch.setenv("AUTOSIMD_FOCOS_SENHA_ADMIN", acesso.hash_senha("senha-do-admin-123"))
    monkeypatch.setattr(acesso, "_falhas", [])
    monkeypatch.setattr(acesso, "_bloqueado_ate", 0.0)


def _abrir(convite=None) -> AppTest:
    at = AppTest.from_file(APP, default_timeout=120)
    if convite:
        at.query_params["convite"] = convite
    at.run()
    assert not at.exception, at.exception
    return at


def test_sem_convite_so_a_tela_de_entrada(hospedado):
    at = _abrir()
    assert any("acesso restrito" in m.value for m in at.markdown)
    assert not at.sidebar.radio                                     # o programa não aparece
    assert not at.metric


def test_visitante_com_convite_entra(hospedado):
    at = _abrir(acesso.gerar_convite())
    assert at.sidebar.button(key="icone_pagina_0")                  # navegação (abre no dashboard, recolhido)
    assert any("Visitante — acesso até" in c.value for c in at.sidebar.caption)
    assert not [b for b in at.button if b.key == "botao_convite"]  # visitante não convida


def test_convite_vencido_avisa(hospedado):
    import time
    at = _abrir(acesso.gerar_convite(agora=time.time() - 31 * 60))
    assert not at.sidebar.radio
    assert any("acesso de visitante terminou" in w.value for w in at.warning)


def test_administrador_entra_e_gera_convite(hospedado):
    at = _abrir()
    at.text_input(key="senha_admin").input("errada")
    at.button[0].click().run()
    assert any("Senha incorreta" in e.value for e in at.error)
    at.text_input(key="senha_admin").input("senha-do-admin-123")
    at.button[0].click().run()
    assert not at.exception, at.exception
    assert at.sidebar.button(key="icone_pagina_0")
    at.button(key="botao_convite").click().run()
    link, vence = at.session_state["convite_atual"]
    assert "?convite=" in link
    assert acesso.validade_do_convite(link.split("convite=")[1]) == vence


def _ferramenta_acesso(tmp_path, monkeypatch):
    import importlib.util
    spec = importlib.util.spec_from_file_location("acesso_hospedado", RAIZ / "ferramentas" / "acesso_hospedado.py")
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    monkeypatch.setattr(modulo, "ARQUIVO", tmp_path / "acesso.env")
    return modulo


@pytest.mark.parametrize("sal", ["5a" * 16, "ab" * 16, "0f" * 16])
def test_acesso_env_carrega_no_bash(tmp_path, monkeypatch, sal):
    """B2: o hash ``scrypt$sal$hash`` vai entre aspas simples; sem elas o ``set -u`` do iniciar_hospedado.sh
    acusava variável não associada (ou o ``$0`` corrompia o hash) e o servidor não subia."""
    import shutil
    import subprocess
    if shutil.which("bash") is None:
        pytest.skip("sem bash")
    modulo = _ferramenta_acesso(tmp_path, monkeypatch)
    valores = {"AUTOSIMD_FOCOS_CHAVE": "x" * 64, "AUTOSIMD_FOCOS_SENHA_ADMIN": f"scrypt${sal}${'9c' * 32}",
               "AUTOSIMD_FOCOS_HOSPEDADO": "1"}
    modulo.gravar(valores)
    saida = subprocess.run(["bash", "-c", 'set -euo pipefail; set -a; . "$1"; set +a; '
                            'printf %s "$AUTOSIMD_FOCOS_SENHA_ADMIN"', "-", str(modulo.ARQUIVO)],
                           capture_output=True, text=True, check=True).stdout
    assert saida == valores["AUTOSIMD_FOCOS_SENHA_ADMIN"]
    assert modulo.ler() == valores                                    # regravar não acumula aspas


def test_hospedado_nao_mostra_traceback_ao_visitante():
    """S1: o padrão do Streamlit mostra o traceback (caminhos do servidor) a quem acessa."""
    script = (RAIZ / "hospedagem" / "iniciar_hospedado.sh").read_text(encoding="utf-8")
    assert "--client.showErrorDetails none" in script
