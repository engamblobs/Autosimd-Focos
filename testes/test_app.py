# -*- coding: utf-8 -*-
"""Interface Streamlit (roda o app.py sem navegador, com a amostra de amostras/bases)."""

import pytest
from streamlit.testing.v1 import AppTest

from core import config
from core.config import RAIZ

APP = str(RAIZ / "app.py")
TEMPO = 120


DIAGNOSTICO = "🔥 Diagnóstico"


BASES = "🗂️ Bases de dados"


def rodar(pagina=DIAGNOSTICO) -> AppTest:
    """Abre o programa (página inicial = Panorama do Estado), passa para o legado (o programa abre no dashboard
    desde 29/11/2026; os testes do legado partem dele) e vai para ``pagina``."""
    at = AppTest.from_file(APP, default_timeout=TEMPO).run()
    if at.sidebar.button(key="botao_modo").proto.icon == ":material/browser_updated:":
        at.sidebar.button(key="botao_modo").click().run()
    if pagina == BASES:                         # pedido de 28/11/2026: Bases de dados fica dentro do ⋯
        at.sidebar.button(key="botao_bases").click().run()
    elif pagina:                                # páginas = botões do painel (pedido de 28/11/2026)
        at.sidebar.button(key=f"menu_pagina_{['🏠 Panorama do Estado', DIAGNOSTICO].index(pagina)}").click().run()
    assert not at.exception, at.exception
    return at


def textos(at) -> str:
    partes = [m.value for m in at.markdown] + [c.value for c in at.caption] + [i.value for i in at.info]
    return "\n".join(str(p) for p in partes)


def processar(at) -> AppTest:
    """Pedido de 28/11/2026: sem botão de processar; escolher o território já processou o diagnóstico."""
    assert not at.exception, at.exception
    assert at.session_state["analise"], "a escolha do território devia processar o diagnóstico"
    return at


def test_tela_inicial():
    at = rodar()
    assert at.sidebar.radio(key="diag_tipo").value == config.TIPO_MUNICIPIO
    assert at.sidebar.selectbox[0].value == "Pará"                  # estado padrão
    assert at.sidebar.slider[0].value == (2023, 2024)
    assert at.sidebar.selectbox[1].value is None                    # espera a escolha do município
    assert "o diagnóstico é processado sozinho" in textos(at)
    assert not any("Processar" in b.label for b in at.sidebar.button)
    assert at.sidebar.checkbox[0].value is False                    # baixar sozinho só se pedir


def test_diagnostico_municipio():
    at = rodar()
    at.sidebar.selectbox[1].set_value("SÃO FÉLIX DO XINGU").run()
    at.sidebar.checkbox[0].uncheck().run()                          # sem download automático
    processar(at)
    metricas = {m.label: m.value for m in at.metric}
    assert metricas["Focos em 2024"] == "7.356"
    assert metricas["Posição no país — 2024"] == "1º de 157"
    assert metricas["Posição no estado — 2024"] == "1º de 141"
    assert metricas["Variação 2024 vs. 2023"] == "+153,8%"
    assert metricas["Densidade média anual (focos/km²/ano)"] == "0,061"
    assert "Comparativo na Região Araguaia (2024)" in textos(at)
    assert any("Diagnóstico concluído com sucesso" in s.value for s in at.success)
    assert at.get("download_button")


def test_diagnostico_municipio_com_download_automatico():
    at = rodar()
    at.sidebar.checkbox[0].check().run()
    at.sidebar.selectbox[1].set_value("NOVO PROGRESSO").run()
    processar(at)
    assert any("download do pacote completo" in t.value for t in at.toast)


def test_municipio_fora_do_para_usa_a_regiao_imediata():
    at = rodar()
    at.sidebar.selectbox[0].set_value("Amapá").run()
    at.sidebar.selectbox[1].set_value("OIAPOQUE").run()
    at.sidebar.checkbox[0].uncheck().run()
    processar(at)
    assert "Comparativo na Região Geográfica Imediata de Oiapoque (2024)" in textos(at)
    assert "Top 5 2024 - Estado" in textos(at)


def test_municipio_sem_limite_avisa():
    at = rodar()
    at.sidebar.selectbox[1].set_value("BELÉM").run()                # fora do recorte de amostra
    processar(at)
    assert any("não encontrado" in w.value for w in at.warning)


def test_diagnostico_terra_indigena():
    at = rodar()
    at.sidebar.radio(key="diag_tipo").set_value(config.TIPO_TI).run()
    at.sidebar.checkbox[0].check().run()                            # baixar sozinho (opcional desde 28/11/2026)
    at.sidebar.selectbox[0].set_value("KAYAPÓ (23001)").run()
    processar(at)
    metricas = {m.label: m.value for m in at.metric}
    assert metricas["Focos em 2024"] == "3.259"
    assert metricas["Total no Período"] == "3.398"
    assert metricas["Posição entre as TIs do estado (PA)"] == "1º de 46"
    assert "Cenário Atual (nowcast diário)" in textos(at)                                       # P23
    assert "Estatísticas de Focos Ativos (modelo Programa Queimadas/INPE)" in textos(at)      # P14
    assert any("download do pacote completo" in t.value for t in at.toast)                    # P7
    assert at.get("download_button")


@pytest.mark.parametrize("tipo", [config.TIPO_UC, config.TIPO_TI])
def test_opcoes_de_areas_protegidas(tipo):
    at = rodar()
    at.sidebar.radio(key="diag_tipo").set_value(tipo).run()
    assert not at.exception
    assert "NONE" not in at.sidebar.selectbox[0].options


def test_pagina_bases():
    at = rodar("🗂️ Bases de dados")
    situacao = at.dataframe[0].value
    assert len(situacao) == 4 and set(situacao[""]) == {"✅"}
    assert {m.label: m.value for m in at.metric}["Focos"] == "102.371"


def test_base_ausente(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "BASES_DIR", tmp_path)
    at = AppTest.from_file(APP, default_timeout=TEMPO).run()
    assert not at.exception
    assert any("Nenhum dado de foco encontrado" in e.value for e in at.error)


def test_estatisticas_do_municipio():
    at = rodar()
    at.sidebar.selectbox[1].set_value("SÃO FÉLIX DO XINGU").run()
    at.sidebar.checkbox[0].uncheck().run()
    processar(at)
    assert "Estatísticas de Focos Ativos (modelo Programa Queimadas/INPE)" in textos(at)
    assert at.selectbox(key="est_ano").value == 2024
    graficos = at.get("vega_lite_chart")
    assert len(graficos) == 6               # nowcast + comparativos mensal, semanal, 2 semestres + acumulado
    assert any("O relatório PDF e o pacote usam estes parâmetros" in c.value for c in at.caption)

    # ajustar um parâmetro não perde o diagnóstico e oferece aplicar ao relatório
    at.selectbox(key="est_ano").set_value(2023).run()
    assert not at.exception
    assert {m.label: m.value for m in at.metric}["Focos em 2024"] == "7.356"
    assert any("ainda usam os parâmetros anteriores" in i.value for i in at.info)
    at.button(key="est_aplicar").click().run()
    assert not at.exception
    assert any("O relatório PDF e o pacote usam estes parâmetros" in c.value for c in at.caption)
    assert at.selectbox(key="est_ano").value == 2023


def test_resultado_continua_na_tela_e_some_ao_mudar_o_territorio():
    at = rodar()
    at.sidebar.selectbox[1].set_value("NOVO PROGRESSO").run()
    at.sidebar.checkbox[0].uncheck().run()
    processar(at)
    at.run()                                                        # outra interação qualquer
    assert {m.label: m.value for m in at.metric}["Focos em 2024"] == "4.787"
    at.sidebar.selectbox[1].set_value("ALTAMIRA").run()               # outro município: processa sozinho
    assert not at.exception, at.exception
    assert at.session_state["analise"][2] == "ALTAMIRA"
    assert {m.label: m.value for m in at.metric}["Focos em 2024"] != "4.787"
    at.sidebar.slider[0].set_value((2024, 2024)).run()                # mudar o período refaz o diagnóstico
    assert at.session_state["analise"][3:] == (2024, 2024)


def test_nowcast_e_painel_da_base():
    at = rodar()
    assert any("Dados até **31/12/2024**" in m.value for m in at.sidebar.markdown)
    at.sidebar.selectbox[1].set_value("SÃO FÉLIX DO XINGU").run()
    at.sidebar.checkbox[0].uncheck().run()
    processar(at)
    assert "Cenário Atual (nowcast diário)" in textos(at)
    metricas = {m.label: m.value for m in at.metric}
    assert "Últimos 7 dias" in metricas and "No ano até 31/12" in metricas
    at.select_slider(key="nowcast_dias").set_value(30).run()
    assert not at.exception


@pytest.fixture
def bases_temporarias(tmp_path, monkeypatch):
    import shutil
    destino = tmp_path / "bases"
    shutil.copytree(config.AMOSTRAS_BASES, destino)
    monkeypatch.setattr(config, "BASES_DIR", destino)
    return destino


def test_abre_com_a_base_local_sem_esperar_a_busca(bases_temporarias, monkeypatch):
    """A busca no INPE roda em segundo plano: a tela abre enquanto ela ainda não terminou."""
    import threading
    from core import atualizacao
    entrou, liberar = threading.Event(), threading.Event()

    def servidor_lento(url):
        entrou.set()
        liberar.wait(20)
        raise atualizacao.SemConexao("rede indisponível")
    monkeypatch.setattr(atualizacao, "listar", servidor_lento)
    monkeypatch.setattr(config, "ATUALIZACAO_AUTOMATICA", True)
    try:
        at = rodar(None)                                             # Panorama abre com a base local
        assert any("Dados até **31/12/2024**" in m.value for m in at.sidebar.markdown)
        assert entrou.wait(10)                                       # a busca começou e continua presa
        at.run()
        assert not at.exception
        assert any("⏳" in c.value for c in at.sidebar.caption)      # "busca em andamento" no painel
    finally:
        liberar.set()


def test_toggle_nowcast_liga_e_busca(bases_temporarias, monkeypatch):
    import time
    from core import atualizacao
    chamadas = []

    def sem_rede(url):
        chamadas.append(url)
        raise atualizacao.SemConexao("rede indisponível")
    monkeypatch.setattr(atualizacao, "listar", sem_rede)
    at = rodar(None)
    toggle = at.sidebar.toggle(key="toggle_nowcast")
    assert toggle.value is False and "4 h" in toggle.label
    toggle.set_value(True).run()
    assert not at.exception
    assert atualizacao.nowcast_ligado(bases_temporarias)
    for _ in range(50):                                              # a thread busca na hora
        if chamadas:
            break
        time.sleep(0.1)
    assert chamadas
    assert not any(b.label.startswith("🔄 Buscar") for b in at.sidebar.button)   # o botão antigo saiu


def test_panorama_do_estado():
    at = rodar(None)
    assert at.session_state["navegacao"] == "🏠 Panorama do Estado"
    assert at.sidebar.button(key="menu_pagina_0").label == "Panorama do Estado"
    assert at.selectbox(key="pan_estado").value == "Pará"
    metricas = {m.label: m.value for m in at.metric}
    assert metricas["Focos em 2024"] == "56.069"
    assert metricas["Mesmo período de 2023"] == "41.713"
    at.selectbox(key="pan_regiao").set_value("Região Xingu").run()
    assert not at.exception
    assert "Região Xingu — focos de calor em 2024" in textos(at)
    assert "Estatísticas de Focos Ativos (modelo Programa Queimadas/INPE)" in textos(at)


def test_cenario_atual_no_panorama_e_pdf():
    at = rodar(None)
    assert any("Pará: focos nas últimas 24 horas e na última semana" in m.value for m in at.markdown)
    # indicadores e boletim em HTML (fichas), com a fonte da base no rodapé do boletim
    assert any('class="ficha"' in m.value and "Últimas 24 h — passagem de 31/12/2024" in m.value for m in at.markdown)
    assert any("Boletim de 31/12/2024" in m.value and "BDQueimadas/INPE" in m.value for m in at.markdown)
    assert not at.get("download_button")
    at.button(key="cenario_gerar").click().run()
    assert not at.exception
    assert at.get("download_button")                                 # PDF pronto para baixar
    at.selectbox(key="pan_regiao").set_value("Região Xingu").run()   # outro recorte: o PDF antigo some
    assert not at.exception and not at.get("download_button")


def test_exportar_focos_em_geojson():
    """P29: focos do estado entre duas datas, em GeoJSON."""
    import json as json_
    from datetime import date as date_
    at = rodar(None)
    at.date_input(key="geo_inicio").set_value(date_(2024, 9, 1))
    at.date_input(key="geo_fim").set_value(date_(2024, 9, 7)).run()
    at.button(key="geo_gerar").click().run()
    assert not at.exception
    baixar = [d for d in at.get("download_button") if "GeoJSON" in d.proto.label]
    assert baixar and "focos (GeoJSON)" in baixar[0].proto.label
    chave, dados, n = at.session_state["geo_focos"]
    assert json_.loads(dados)["type"] == "FeatureCollection" and len(json_.loads(dados)["features"]) == n > 0


def test_base_regravada_nao_perde_o_clique():
    """O nowcast regrava a base em segundo plano; o clique que chega junto não pode ser descartado."""
    at = rodar(None)
    at.session_state["versao_base_vista"] = -1                       # base mudou desde a última vez
    at.button(key="cenario_gerar").click().run()
    assert not at.exception and at.get("download_button")
    assert at.session_state["versao_base_vista"] != -1


def test_vulnerabilidade_no_diagnostico(monkeypatch):
    """P42: aba do protótipo — primeiro só com a base; depois com eventos, vento e PM2,5 (respostas gravadas)."""
    import json as json_
    from core import rede
    from test_vulnerabilidade import repetidor
    usadas = []
    monkeypatch.setattr(rede, "obter_json", repetidor(usadas))
    monkeypatch.setattr(config, "DADOS_AO_VIVO", True)
    at = rodar()
    at.sidebar.selectbox[1].set_value("SÃO FÉLIX DO XINGU").run()
    at.sidebar.checkbox[0].uncheck().run()
    processar(at)
    assert "Localidades vulneráveis a fogo e fumaça — São Félix Do Xingu" in textos(at)
    assert any("Localidades analisadas" in m.value for m in at.markdown)
    assert any(t.label == "Vulnerabilidade (protótipo)" for t in at.tabs)
    at.button(key="vul_buscar").click().run()
    assert not at.exception, at.exception
    _esperar_busca_ao_vivo(at)                       # B6: o botão refaz a busca em segundo plano
    assert "Eventos de fogo perto do município (Painel do Fogo)" in textos(at)
    assert len(set(usadas)) == 5                                  # eventos, frentes, passagens, vento, PM2,5
    assert any(d.proto.label.endswith("Cones em GeoJSON") for d in at.get("download_button"))
    # pedido de 27/11/2026: sem botão próprio do boletim; ele vai no pacote e anexado ao PDF completo
    assert not any(b.key == "vul_gerar_pdf" for b in at.button)
    rotulos = {d.proto.label: d for d in at.sidebar.get("download_button")}
    assert {"Diagnóstico resumido (PDF)", "Diagnóstico completo (PDF)", "Pacote completo (.zip)"} <= set(rotulos)
    import io
    import zipfile
    pacote_ = at.session_state["figuras_cache"]["pacote"][1]
    assert pacote_.pdf_resumido.startswith(b"%PDF")
    assert len(pacote_.pdf) > len(pacote_.pdf_resumido)                # o completo leva o boletim anexado
    arquivos = set(zipfile.ZipFile(io.BytesIO(pacote_.conteudo)).namelist())
    assert pacote_.nome_pdf_resumido in arquivos and pacote_.nome_pdf in arquivos
    assert any(n.startswith("vulnerabilidade/localidades_risco_fogo_") and n.endswith(".pdf") for n in arquivos)
    assert "vulnerabilidade/localidades.geojson" in arquivos


def test_modo_dashboard_do_municipio():
    """Pedido de 27/11/2026: diagnóstico de município num painel (TV), painel esquerdo recolhido com ícones."""
    at = rodar()
    at.sidebar.button(key="botao_modo").click().run()
    assert not at.exception, at.exception
    assert at.session_state["modo_dashboard"] is True
    # recolhido (pedido de 27/11/2026): só a coluna de botões-ícone, sem caixas nem bolinhas de seleção
    # pedido de 28/11/2026: seta », páginas (Bases de dados fica no ⋯), dashboard ⇄ legado; sem o 🚀
    icones = [(b.key, b.label, b.proto.icon) for b in at.sidebar.button][:3]
    assert icones == [("botao_lateral", "", ":material/keyboard_double_arrow_right:"),
                      ("icone_pagina_0", "", ":material/home:"),
                      ("icone_pagina_1", "", ":material/local_fire_department:")]
    # pedido de 29/11/2026: dashboard ⇄ legado no rodapé, depois do download e antes do ⋯
    assert at.sidebar.button(key="botao_modo").proto.icon == ":material/browser_updated:"
    assert any(b.key == "botao_bases" for b in at.sidebar.button)
    assert not any("Processar" in b.label or b.label == "🚀" for b in at.sidebar.button)
    assert not at.sidebar.radio and not at.sidebar.selectbox and not at.sidebar.slider
    at.sidebar.button(key="botao_lateral").click().run()             # abre o painel
    assert at.sidebar.button(key="botao_lateral").proto.icon == ":material/keyboard_double_arrow_left:"
    assert at.sidebar.button(key="botao_modo").label == "Visualização legado"
    assert not at.sidebar.selectbox                                   # estado e município ficam no título
    at.sidebar.button(key="botao_lateral").click().run()             # recolhe de novo
    # título = caixas de seleção: escolher o município já processa o diagnóstico (sem baixar o pacote)
    assert at.selectbox(key="diag_estado").value == "Pará"
    assert at.selectbox(key="diag_municipio").value is None           # esperando a escolha
    at.selectbox(key="diag_municipio").set_value("SÃO FÉLIX DO XINGU").run()
    assert not at.exception, at.exception
    assert at.session_state["analise"][2] == "SÃO FÉLIX DO XINGU"
    caixa = {d.proto.label for d in at.get("download_button")}            # caixa de downloads (no lugar da vermelha)
    assert {"Diagnóstico resumido (PDF)", "Diagnóstico completo (PDF)", "Pacote completo (.zip)"} <= caixa
    # pacote no rodapé do painel esquerdo (acima do ⋯), com o ícone de download
    assert any(d.proto.icon == ":material/download:" for d in at.sidebar.get("download_button"))
    assert {m.label: m.value for m in at.metric}["Focos em 2024"] == "7.356"
    assert "Comparativo na Região Araguaia (2024)" in textos(at)
    assert at.button(key="botao_densidade")
    assert any("Anomalias indisponíveis" in c.value for c in at.caption)     # amostra: só 2023–2024
    assert not any(t.label == "Vulnerabilidade (protótipo)" for t in at.tabs)       # sem as abas do legado
    at.button(key="botao_densidade").click().run()                   # alterna o mapa de densidade
    assert not at.exception, at.exception
    assert at.session_state["dash_densidade"] == 1
    assert any("Estatísticas (modelo INPE)" in m.value for m in at.markdown)
    at.sidebar.button(key="botao_modo").click().run()                 # volta ao legado
    assert any(t.label == "Vulnerabilidade (protótipo)" for t in at.tabs)
    assert at.sidebar.button(key="botao_modo").proto.icon == ":material/dashboard:"
    assert at.sidebar.selectbox(key="diag_municipio").value == "SÃO FÉLIX DO XINGU"   # a escolha continua
    at.sidebar.button(key="botao_modo").click().run()                 # dashboard de novo, recolhido
    at.sidebar.button(key="icone_pagina_0").click().run()             # os ícones navegam
    assert at.session_state["navegacao"] == "🏠 Panorama do Estado"


def test_nome_proprio():
    from core.texto import nome_proprio
    assert nome_proprio("SÃO FÉLIX DO XINGU") == "São Félix do Xingu"
    assert nome_proprio("DOM ELISEU") == "Dom Eliseu"


def test_modo_dashboard_do_panorama():
    """Pedido de 27/11/2026: Panorama do Estado em painel único, no modelo do diagnóstico de município."""
    at = rodar(pagina=None)
    at.sidebar.button(key="botao_modo").click().run()
    assert not at.exception, at.exception
    assert [b.key for b in at.sidebar.button][:3] == ["botao_lateral", "icone_pagina_0", "icone_pagina_1"]
    assert at.selectbox(key="pan_estado_tv").value == "Pará"
    assert at.selectbox(key="pan_regiao_tv").value == "Todas as regiões"
    assert not at.tabs or not any(t.label == "Cenário atual" for t in at.tabs)       # sem as abas do legado
    t = textos(at)
    assert "Municípios com focos na última semana" in t and "Relatório do cenário (PDF)" in t
    assert any("Estatísticas (modelo INPE)" in m.value for m in at.markdown)
    # pedido de 28/11/2026: downloads num botão do painel esquerdo; sem o semanal do último trimestre (o
    # comparativo semanal das estatísticas mostra as semanas com data); acima da máxima à esquerda, compacto
    assert at.sidebar.get("popover") and "Relatório do cenário (PDF)" in " ".join(
        m.value for m in at.sidebar.markdown)
    assert not any("último trimestre" in str(g.proto.spec) for g in at.get("vega_lite_chart"))
    assert any("janela_semanas" in str(g.proto.spec) for g in at.get("vega_lite_chart"))
    assert any("Municípios acima da máxima histórica" in m.value for m in at.markdown)
    at.selectbox(key="pan_regiao_tv").set_value(at.selectbox(key="pan_regiao_tv").options[1]).run()
    assert not at.exception, at.exception
    assert at.session_state["pan_regiao"] != "Todas as regiões"                    # o título filtra a região
    at.sidebar.button(key="botao_modo").click().run()                             # volta ao legado, mesma região
    assert at.selectbox(key="pan_regiao").value == at.session_state["pan_regiao"]


def test_logo_do_rodape_volta_ao_inicio():
    at = rodar()
    assert any('class="logo-inicio"' in m.value for m in at.markdown)


def test_painel_recolhido_no_legado_e_nas_bases():
    """Pedido de 28/11/2026: a seta » / « vale também no legado e em Bases de dados; recolhido, só ícones."""
    at = rodar()
    at.sidebar.radio(key="diag_tipo").set_value(config.TIPO_TI).run()
    at.sidebar.button(key="botao_lateral").click().run()               # recolhe
    assert not at.exception, at.exception
    assert not at.sidebar.radio and not at.sidebar.selectbox and not at.sidebar.slider
    assert at.sidebar.button(key="botao_lateral").proto.icon == ":material/keyboard_double_arrow_right:"
    assert at.sidebar.button(key="botao_modo").proto.icon == ":material/dashboard:"
    at.sidebar.button(key="botao_lateral").click().run()               # abre de novo: o nível continua TI
    assert at.sidebar.radio(key="diag_tipo").value == config.TIPO_TI
    at.sidebar.button(key="botao_bases").click().run()                 # Bases de dados, pelo ⋯
    assert at.session_state["navegacao"] == BASES
    at.sidebar.button(key="botao_lateral").click().run()
    assert not at.exception, at.exception
    assert not any(b.key == "menu_pagina_0" for b in at.sidebar.button)
    assert at.dataframe                                                 # a página continua na tela


def _decoradores_de_fragmento() -> dict[str, list[str]]:
    import ast
    arvore = ast.parse((RAIZ / "app.py").read_text(encoding="utf-8"))
    return {no.name: [ast.unparse(d) for d in no.decorator_list if "fragment" in ast.unparse(d)]
            for no in arvore.body if isinstance(no, ast.FunctionDef)}


def test_painel_da_base_se_atualiza_sozinho():
    """B3: o painel "Base de focos (INPE)" é o fragmento que se reexecuta (abre/recolhe sozinho e recarrega a
    página quando a base muda); o botão "Bases de dados" não precisa reexecutar a cada 2 s."""
    fragmentos = _decoradores_de_fragmento()
    assert any("run_every" in d for d in fragmentos["painel_atualizacao"]), fragmentos["painel_atualizacao"]
    assert not fragmentos["botao_bases_de_dados"], fragmentos["botao_bases_de_dados"]


def _esperar_busca_ao_vivo(at):
    for futuro, _ in at.session_state["buscas_ao_vivo"].values():
        try:
            futuro.result(timeout=TEMPO)
        except Exception:
            pass
    return at.run()


def test_buscar_de_novo_nunca_derruba_a_pagina(monkeypatch):
    """B6: "Buscar de novo agora" só descarta os dados ao vivo; a busca roda em segundo plano, e uma resposta
    fora do formato (KeyError, por exemplo) vira aviso, não traceback."""
    from core import rede, vulnerabilidade
    from test_vulnerabilidade import repetidor
    monkeypatch.setattr(rede, "obter_json", repetidor([]))
    monkeypatch.setattr(config, "DADOS_AO_VIVO", True)
    original = vulnerabilidade.buscar_dados_ao_vivo
    chamadas = []

    def busca(*args, **kwargs):
        chamadas.append(1)
        if len(chamadas) > 1:
            raise KeyError("id_evento")
        return original(*args, **kwargs)
    monkeypatch.setattr(vulnerabilidade, "buscar_dados_ao_vivo", busca)
    at = rodar()
    at.sidebar.selectbox[1].set_value("SÃO FÉLIX DO XINGU").run()
    at.sidebar.checkbox[0].uncheck().run()
    processar(at)
    _esperar_busca_ao_vivo(at)
    assert "Eventos de fogo perto do município (Painel do Fogo)" in textos(at)
    at.button(key="vul_buscar").click().run()
    assert not at.exception, at.exception
    _esperar_busca_ao_vivo(at)
    assert not at.exception, at.exception
    assert len(chamadas) == 2
    assert any("Não foi possível buscar os dados ao vivo" in w.value for w in at.warning)


def test_base_de_localidades_sem_coluna_vira_aviso(bases_temporarias):
    """B11: base de localidades com coluna faltando = mensagem clara na seção (regra 4), não traceback."""
    import pandas as pd
    from core.localidades import NOME_LOCALIDADES
    caminho = config.pasta_localidades(bases_temporarias) / NOME_LOCALIDADES
    pd.read_parquet(caminho).drop(columns=["categoria"]).to_parquet(caminho)
    at = rodar()
    at.sidebar.selectbox[1].set_value("SÃO FÉLIX DO XINGU").run()
    processar(at)
    assert not at.exception, at.exception
    assert "Base de localidades sem as colunas ['categoria']" in textos(at)


def test_abre_no_dashboard_com_o_botao_no_rodape():
    """Pedido de 29/11/2026: o programa abre no dashboard; dashboard ⇄ legado fica no rodapé do painel."""
    at = AppTest.from_file(APP, default_timeout=TEMPO).run()
    assert not at.exception, at.exception
    assert at.selectbox(key="pan_estado_tv").value == "Pará"                     # Panorama em dashboard
    botoes = [b.key for b in at.sidebar.button]
    assert botoes.index("botao_modo") > botoes.index("icone_pagina_1")           # depois das páginas
    # Panorama do estado: sem os comparativos de semestre; acumulado chamado de anual
    rotulos = [t.label for t in at.tabs]
    assert "Acumulado anual" in rotulos and "Acumulado mensal" not in rotulos
    assert not any("semestre" in r for r in rotulos)
    assert rotulos.index("Comparativo semanal") < rotulos.index("Comparativo mensal")
