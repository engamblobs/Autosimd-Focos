# -*- coding: utf-8 -*-
"""Funções únicas que substituíram código repetido (A2 da reorganização de 28/11/2026, auditoria §2)."""

import numpy as np
import pandas as pd
import pytest
from shapely.geometry import MultiPolygon, box


# R1 — geometria em Web Mercator
def test_para_mercator():
    from core.fundo_satelite import lonlat_para_mercator, para_mercator
    geom = para_mercator(box(-52, -7, -51, -6))
    x, y = lonlat_para_mercator(np.array([-52, -51]), np.array([-7, -6]))
    assert np.allclose(geom.bounds, (x[0], y[0], x[1], y[1]))


# R2 — polígono preenchido
def test_preencher_poligono():
    from core.graficos_base import nova_figura
    from core.mapas import preencher_poligono
    _, ax = nova_figura()
    preencher_poligono(ax, MultiPolygon([box(0, 0, 1, 1), box(2, 2, 3, 3)]), facecolor="red")
    assert len(ax.patches) == 2


# R3 — mapa sobre satélite (limites + margem, imagem, contorno, eixos em graus, crédito)
def test_eixos_sobre_satelite_sem_internet():
    from core.graficos_base import nova_figura
    from core.mapas import eixos_sobre_satelite, finalizar_mapa_satelite
    from core.fundo_satelite import para_mercator
    fig, ax = nova_figura()
    geom = para_mercator(box(-52, -7, -51, -6))
    imagem = eixos_sobre_satelite(ax, geom, margem=0.05, fundo=False, cor_sem_imagem="#F1F3EE")
    assert imagem is None and len(ax.lines) == 1
    x0, y0, x1, y1 = geom.bounds
    assert np.isclose(ax.get_xlim()[0], x0 - (x1 - x0) * 0.05)
    finalizar_mapa_satelite(fig, ax, imagem)
    assert any("indisponível" in t.get_text() for t in fig.texts)
    from core.fundo_satelite import lonlat_para_mercator
    assert ax.xaxis.get_major_formatter()(float(lonlat_para_mercator(-51.5, -6.5)[0]), 0) == "-51.5"


# R4 — imagem do PDF limitada pela altura
def test_imagem_limitada():
    from core.graficos_base import nova_figura
    from core.relatorio_pdf import imagem_limitada
    fig, _ = nova_figura(figsize=(2, 6), dpi=50)
    imagem = imagem_limitada(fig, 300, 200)
    assert imagem.drawHeight == pytest.approx(200) and imagem.drawWidth < 300
    larga = imagem_limitada(nova_figura(figsize=(6, 2), dpi=50)[0], 300, 200)
    assert larga.drawWidth == pytest.approx(300)


# R6 — no pacote, cada figura é desenhada uma vez para os dois PDFs (e uma para o PNG)
def test_imagem_figura_aceita_png_pronto():
    from core.graficos_base import nova_figura
    from core.produto import png
    from core.relatorio_pdf import DPI_FIGURAS, imagem_figura
    fig, _ = nova_figura(figsize=(4, 2), dpi=50)
    pronta = imagem_figura(png(fig, dpi=DPI_FIGURAS), 200)
    direta = imagem_figura(fig, 200)
    assert (pronta.drawWidth, pronta.drawHeight) == pytest.approx((direta.drawWidth, direta.drawHeight))


def test_pacote_desenha_cada_figura_no_maximo_duas_vezes(monkeypatch):
    from collections import Counter
    from datetime import date

    from matplotlib.figure import Figure

    from core.diagnostico import diagnosticar_municipio
    from core.estatisticas import cobertura_base, estatisticas_territorio
    from core.focos import carregar_focos, focos_do_municipio
    from core.nowcast import nowcast_territorio
    from core.produto import figuras_territorio, pacote
    from core.territorios import estados_disponiveis, geometria_municipio
    df = carregar_focos()
    poligono = geometria_municipio(estados_disponiveis()["Pará"], "NOVO PROGRESSO")
    diag = diagnosticar_municipio(df, "Pará", "NOVO PROGRESSO", 2023, 2024, poligono, [])
    cobertura = cobertura_base(df)
    est = estatisticas_territorio(diag.focos, diag.municipio, 2023, 2024, cobertura)
    nowcast = nowcast_territorio(focos_do_municipio(df, "Pará", "NOVO PROGRESSO"), diag.municipio,
                                 date(2024, 12, 31), cobertura[0])
    figuras = figuras_territorio(diag, est, nowcast)
    contagem = Counter()
    original = Figure.savefig

    def contar(self, *a, **k):
        contagem[id(self)] += 1
        return original(self, *a, **k)
    monkeypatch.setattr(Figure, "savefig", contar)
    resultado = pacote(diag, figuras, est, nowcast)
    assert resultado.pdf.startswith(b"%PDF") and resultado.pdf_resumido.startswith(b"%PDF")
    assert contagem and max(contagem.values()) <= 2, contagem


# R5 — montagem do .zip; R7 — JSON de metadados com "gerado_por"
def test_montar_zip_e_json_metadados():
    import io
    import json
    import zipfile

    from core.config import APP_NOME, APP_VERSAO
    from core.produto import json_metadados, metadados, montar_zip
    conteudo = montar_zip({"a.txt": b"1", "pasta/b.json": json_metadados({"x": 1})})
    with zipfile.ZipFile(io.BytesIO(conteudo)) as z:
        assert z.namelist() == ["a.txt", "pasta/b.json"]
        assert json.loads(z.read("pasta/b.json")) == {"x": 1, "gerado_por": f"{APP_NOME} v{APP_VERSAO}"}
    assert list(json.loads(metadados("X", "Município", 2023, 2024, 5, {"uf": "PA"}))) == [
        "nome_alvo", "tipo_analise", "ano_inicio", "ano_fim", "total_focos", "uf", "gerado_por"]


def test_arquivos_da_vulnerabilidade_sem_reabrir_o_zip():
    from core import vulnerabilidade as v
    from core.localidades import carregar_localidades
    from core.relatorio_vulnerabilidade import arquivos_vulnerabilidade, pacote_vulnerabilidade
    from core.territorios import estados_disponiveis, geometria_municipio
    geom = geometria_municipio(estados_disponiveis()["Pará"], "SÃO FÉLIX DO XINGU")
    loc = carregar_localidades("PA")
    loc = loc[loc["municipio"] == "São Félix do Xingu"].reset_index(drop=True)
    vazio = pd.DataFrame(columns=["lon", "lat", "data", "ano"])
    analise = v.analisar(loc, geom, vazio, "2024-12-31", vazio, list(range(2016, 2025)), None, None, None)
    arquivos = arquivos_vulnerabilidade(b"%PDF", "boletim.pdf", analise, {})
    assert {"boletim.pdf", "localidades.geojson", "localidades_e_eventos.xlsx"} <= set(arquivos)
    conteudo, nome = pacote_vulnerabilidade(b"%PDF", "boletim.pdf", analise, {})
    assert nome == "boletim.zip" and conteudo.startswith(b"PK")


# R8 — documento A4 com as margens, o título e o rodapé "Página X de Y" de todos os relatórios
def test_montar_pdf():
    from reportlab.platypus import Paragraph

    from core.relatorio_pdf import estilos_pdf, montar_pdf
    pdf = montar_pdf([Paragraph("Olá", estilos_pdf()["nota"])], "Título de teste")
    assert pdf.startswith(b"%PDF") and b"T\\355tulo de teste" in pdf or b"Title" in pdf
    assert b"/Count 1" in pdf


# R10 — uma lista dos meses só (os nomes antigos continuam como apelidos, para quem os importa)
def test_meses_em_um_lugar():
    from core import cenario, diagnostico, estatisticas, graficos_estatisticas, mapas
    from core.texto import MESES, MESES_MINUSCULOS
    assert len(MESES) == 12 and MESES[2] == "Março" and MESES_MINUSCULOS[2] == "março"
    assert diagnostico.MESES is MESES and estatisticas.MESES_TABELA is MESES
    assert graficos_estatisticas.MESES_FAIXA is MESES
    assert mapas.MESES_NOME is MESES_MINUSCULOS and cenario.MESES_EXTENSO is MESES_MINUSCULOS


# R11 — UF predominante (regra 5: "NONE" e vazios nunca contam)
def test_uf_predominante():
    from core.focos import uf_predominante
    focos = pd.DataFrame({"SIGLA_UF": ["NONE", "NONE", "NONE", "PA", "PA", "AP"]})
    assert uf_predominante(focos) == "PA"
    vazio = pd.DataFrame({"SIGLA_UF": ["NONE"]})
    assert uf_predominante(vazio) is None and uf_predominante(vazio, "pa") == "PA"
    assert uf_predominante(vazio, "Pará") is None


# R13 — gravação atômica única (controle, chave do nowcast, chave e tabela do vento)
def test_arquivos_das_bases_gravados_de_uma_vez(tmp_path, monkeypatch):
    from core import atualizacao, vento
    from core.arquivos import gravar_atomico
    gravados = []

    def espiao(caminho, conteudo, *a, **k):
        gravados.append(caminho.name)
        return gravar_atomico(caminho, conteudo, *a, **k)
    monkeypatch.setattr(atualizacao, "gravar_atomico", espiao)
    monkeypatch.setattr(vento, "gravar_atomico", espiao)
    atualizacao.gravar_controle({"ultimo_dia": "2024-12-31"}, tmp_path)
    atualizacao.gravar_nowcast(True, tmp_path)
    vento.gravar_chave_vento(True, "Pará", tmp_path)
    linha = pd.DataFrame({"sigla_uf": ["PA"], "lon": [-52.0], "lat": [-6.0], "hora": [pd.Timestamp("2026-11-25")],
                          "velocidade_kmh": [1.0], "direcao_graus": [90.0], "rajada_kmh": [2.0],
                          "coletado_em": [pd.Timestamp("2026-11-25")]})
    vento.gravar_vento(linha, tmp_path, pd.Timestamp("2026-11-25", tz="UTC"))
    assert gravados == [atualizacao.ARQUIVO_CONTROLE, atualizacao.ARQUIVO_NOWCAST, vento.ARQUIVO_CHAVE_VENTO,
                        vento.ARQUIVO_VENTO]
    assert atualizacao.ler_controle(tmp_path) == {"ultimo_dia": "2024-12-31"} and atualizacao.nowcast_ligado(tmp_path)
    assert len(vento.carregar_vento(tmp_path)) == 1
    assert sorted(p.name for p in tmp_path.iterdir()) == sorted(gravados)


# R21 — retângulo de busca ao redor do município (eventos, focos e vento até ~55 km fora dele)
def test_retangulo_de_busca():
    from core.vulnerabilidade import MARGEM_BUSCA_GRAUS, no_retangulo, retangulo_de_busca
    m = MARGEM_BUSCA_GRAUS
    assert retangulo_de_busca(box(0, 0, 1, 1)) == (-m, -m, 1 + m, 1 + m)
    pontos = pd.DataFrame({"lon": [0.5, 1 + m / 2, 3], "lat": [0.5, 0.5, 0.5]})
    assert pontos[no_retangulo(pontos, retangulo_de_busca(box(0, 0, 1, 1)))].index.tolist() == [0, 1]


# R14–R20 — textos e blocos da tela escritos uma vez só no app.py (o comportamento é coberto por test_app.py)
@pytest.mark.parametrize("trecho, vezes", [
    ('class="ficha"', 1),                                   # R14: fichas_html
    ('.partition(" (")', 1),                                # R14: separar_nota
    ('"Downloads do cenário"', 1),                          # R15
    ('st.markdown(f"<style>.st-key-{', 1),                  # R16: realce da página aberta
    ('"Diagnóstico resumido (PDF)"', 1),                    # R17: ROTULOS_DOWNLOAD
    ('"Diagnóstico completo (PDF)"', 1),
    ('"Pacote completo (.zip)"', 1),
    ("Anomalias indisponíveis", 0),                         # R18: core.anomalias.AVISO_SEM_ANOMALIAS
    ("Região do município não identificada", 1),            # R19: tabela_da_regiao
    ("Nenhum dado de foco encontrado", 1),                  # R20: aviso_base_ausente
    ("MARGEM_BUSCA_GRAUS", 0),                              # R21: vulnerabilidade.retangulo_de_busca
])
def test_app_sem_repeticoes(trecho, vezes):
    from core.config import RAIZ
    assert (RAIZ / "app.py").read_text(encoding="utf-8").count(trecho) == vezes


def test_aviso_de_anomalias_indisponiveis():
    from core.anomalias import AVISO_SEM_ANOMALIAS
    assert AVISO_SEM_ANOMALIAS.startswith("Anomalias indisponíveis: são precisos pelo menos 3 anos completos")
