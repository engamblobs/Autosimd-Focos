# -*- coding: utf-8 -*-
"""Figuras do matplotlib fora do pyplot (B5/B9 da auditoria de 28/11/2026, regra 10 do CLAUDE.md).

As figuras são criadas por ``core.graficos_base.nova_figura`` (``matplotlib.figure.Figure``): não entram no
registro global do pyplot, então nenhuma fica "aberta" no processo depois de gerar o PDF ou o pacote — nem
quando quem chama esquece de fechar, nem quando uma exceção interrompe a geração.
"""

import ast
from datetime import date

import matplotlib.pyplot as plt
import pandas as pd
import pytest

from core.config import RAIZ


@pytest.fixture(autouse=True)
def sem_figuras_antes():
    plt.close("all")
    yield
    plt.close("all")


def test_core_nao_cria_figuras_pelo_pyplot():
    usos = []
    for arquivo in sorted((RAIZ / "core").glob("*.py")):
        for no in ast.walk(ast.parse(arquivo.read_text(encoding="utf-8"))):
            if isinstance(no, ast.Attribute) and isinstance(no.value, ast.Name) and no.value.id == "plt" \
                    and no.attr in ("subplots", "figure", "subplot"):
                usos.append(f"{arquivo.name}:{no.lineno}")
    assert usos == []


def test_nenhuma_figura_aberta_depois_do_pdf_e_do_pacote():
    from core.diagnostico import diagnosticar_municipio
    from core.estatisticas import cobertura_base, estatisticas_territorio
    from core.focos import carregar_focos, focos_do_municipio
    from core.nowcast import nowcast_territorio
    from core.produto import figuras_territorio, pacote
    from core.territorios import areas_protegidas_no_territorio, areas_protegidas_padrao, estados_disponiveis
    from core.territorios import geometria_municipio
    df = carregar_focos()
    poligono = geometria_municipio(estados_disponiveis()["Pará"], "NOVO PROGRESSO")
    diag = diagnosticar_municipio(df, "Pará", "NOVO PROGRESSO", 2023, 2024, poligono,
                                  areas_protegidas_no_territorio(poligono, areas_protegidas_padrao()))
    cobertura = cobertura_base(df)
    est = estatisticas_territorio(diag.focos, diag.municipio, 2023, 2024, cobertura)
    nowcast = nowcast_territorio(focos_do_municipio(df, "Pará", "NOVO PROGRESSO"), diag.municipio,
                                 date(2024, 12, 31), cobertura[0])
    figuras = figuras_territorio(diag, est, nowcast)          # sem fechar_figuras de propósito
    assert len([f for f in figuras.values() if f is not None]) > 10
    assert plt.get_fignums() == []
    resultado = pacote(diag, figuras, est, nowcast)
    assert resultado.pdf.startswith(b"%PDF") and resultado.conteudo
    assert plt.get_fignums() == []


def test_nenhuma_figura_aberta_depois_do_pdf_do_cenario_e_da_vulnerabilidade():
    from core.cenario import cenario_atual
    from core.estatisticas import cobertura_base
    from core.focos import carregar_focos
    from core.panorama import TODAS, limite_da_regiao
    from core.relatorio_cenario import gerar_relatorio_cenario
    from core.territorios import estados_disponiveis
    df = carregar_focos()
    para = cenario_atual(df, "Pará", TODAS, date(2024, 12, 31), cobertura_base(df)[0])
    pdf, _ = gerar_relatorio_cenario(para, limite_da_regiao(estados_disponiveis()["Pará"], "PA", None))
    assert pdf.startswith(b"%PDF")
    assert plt.get_fignums() == []

    from core import vulnerabilidade as v
    from core.localidades import carregar_localidades
    from core.relatorio_vulnerabilidade import gerar_pdf_vulnerabilidade, pacote_vulnerabilidade
    from core.territorios import geometria_municipio
    geom = geometria_municipio(estados_disponiveis()["Pará"], "SÃO FÉLIX DO XINGU")
    loc = carregar_localidades("PA")
    loc = loc[loc["municipio"] == "São Félix do Xingu"].reset_index(drop=True)
    vazio = pd.DataFrame(columns=["lon", "lat", "data", "ano"])
    analise = v.analisar(loc, geom, vazio, "2024-12-31", vazio, list(range(2016, 2025)), None, None, None)
    pdf, nome, figuras = gerar_pdf_vulnerabilidade(analise, "SÃO FÉLIX DO XINGU", "Pará", geom, None, fundo=False)
    assert plt.get_fignums() == []
    pacote_vulnerabilidade(pdf, nome, analise, figuras)
    assert plt.get_fignums() == []
