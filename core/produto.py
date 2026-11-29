# -*- coding: utf-8 -*-
"""Figuras e pacote .zip do diagnóstico — município, UC ou TI (docs/10 §1).

``Diagnostico_<MUN|UC|TI>_<Territorio>_<ano1>_<ano2>.zip``:
    relatorio_diagnostico_<…>.pdf, estatisticas_<…>.xlsx, grade_10x10km_<…>.geojson
    (+ grade_<tam>x<tam>km_<…>.geojson proporcional),
    dados_<MUN|UC|TI>_<…>.csv, ranking_municipios/ucs/tis.csv, metadados.json,
    imagens/*.png (gráficos, mapas, estatísticas no modelo INPE e, no município, o cenário atual),
    estatisticas/*.csv (tabelas no modelo INPE), nowcast/*.csv (município),
    risco_de_recorrencia/*.kml + .geojson (4 classes de recorrência, por quartis, dissolvidas)

O pacote é montado em memória e baixado pelo navegador.
"""

import io
import json
import zipfile
from dataclasses import dataclass

import matplotlib.pyplot as plt
import pandas as pd
from shapely.geometry import mapping

from core.config import APP_NOME, APP_VERSAO, SIGLA_TIPO, TAMANHO_CELULA_KM, TIPO_MUNICIPIO
from core.diagnostico import MESES, DiagnosticoMunicipio, ranking_simples
from core.estatisticas import (
    EstatisticasMunicipio, extremos_por_coluna, notas, tabela_acumulado_exibicao, tabela_comparativo_exibicao,
    tabela_diaria_exibicao, tabela_mensal_exibicao,
)
from core.grade import grade_qgis, kml_risco, nota_grade, risco_de_recorrencia
from core.graficos import grafico_evolucao_tendencia, grafico_top_estado
from core.graficos_estatisticas import figuras_estatisticas, grafico_nowcast, grafico_nowcast_semanal
from core.anomalias import PERIODO_RELATORIO, TIPOS, calcular_anomalias
from core.mapas import (
    mapa_anomalia, mapa_densidade, mapa_dispersao, mapa_localizacao, mapa_recentes, mapa_recorrencia, mapa_trimestral,
)
from core.relatorio_pdf import DPI_FIGURAS, gerar_pdf
from core.territorios import area_km2, caminho_do_estado, municipios_simplificados
from core.texto import nome_arquivo, planilha_segura

DPI_PNG = 180
DIAS_MAPA_RELATORIO = 7          # mapa do cenário atual no PDF/pacote
# figura → nome do PNG no pacote (sem o sufixo _<alvo>.png)
NOMES_PNG = {
    "localizacao": "mapa_0_localizacao",
    "top_estado": "grafico_top5_estado",
    "evolucao": "grafico_evolucao_historica",
    "sazonalidade": "grafico_sazonalidade",
    "mapa_dispersao": "mapa_1_densidade_ano_final",
    "mapa_densidade": "mapa_2_densidade_acumulada",
    "mapa_recorrencia": "mapa_3_recorrencia",
    "mapa_trimestral": "mapa_4_sazonalidade_trimestral",
    "comparativo_mensal": "estatisticas_comparativo_mensal",
    "comparativo_semanal": "estatisticas_comparativo_semanal",
    "comparativo_semestre1": "estatisticas_comparativo_1o_semestre",
    "comparativo_semestre2": "estatisticas_comparativo_2o_semestre",
    "acumulado_mensal": "estatisticas_acumulado_mensal",
    "nowcast_diario": "cenario_atual_ultimos_30_dias",
    "nowcast_semanal": "cenario_atual_ultimas_13_semanas",
    "anomalia_quantidade": "mapa_5_anomalia_quantidade",
    "anomalia_localizacao": "mapa_6_anomalia_localizacao",
    "anomalia_combinada": "mapa_7_anomalia_combinada",
    "nowcast_mapa": "cenario_atual_mapa_focos_recentes",
}
COR_MINIMO = "FFD54F"     # destaque do INPE: menor valor da coluna em amarelo, maior em vermelho
COR_MAXIMO = "E53935"


@dataclass
class Pacote:
    nome: str
    conteudo: bytes
    pdf: bytes | None = None                 # diagnóstico completo (com o anexo da vulnerabilidade)
    pdf_resumido: bytes | None = None
    nome_pdf: str = ""
    nome_pdf_resumido: str = ""


# ------------------------------------------------------------------ Figuras

def _figuras_resumo(diag, est, nowcast, dias_mapa):
    caminho_estado = caminho_do_estado(diag.sigla_uf)
    return {"localizacao": mapa_localizacao(diag.sigla_uf, diag.poligono, diag.municipio.title(),
                                            municipios_simplificados(caminho_estado) if caminho_estado else ())}


def _figuras_cenario(diag, est, nowcast, dias_mapa):
    if nowcast is None:
        return {}
    areas = diag.areas if isinstance(diag, DiagnosticoMunicipio) else None
    return {"nowcast_diario": grafico_nowcast(nowcast), "nowcast_semanal": grafico_nowcast_semanal(nowcast),
            "nowcast_mapa": mapa_recentes(nowcast.recentes(dias_mapa), diag.poligono, diag.municipio,
                                          nowcast.ultimo_dia, dias_mapa, areas)}


def _figuras_graficos(diag, est, nowcast, dias_mapa):
    figuras = {"evolucao": grafico_evolucao_tendencia(diag.serie_anual), **figuras_estatisticas(est)}
    if isinstance(diag, DiagnosticoMunicipio):
        figuras["top_estado"] = grafico_top_estado(diag.top_acumulado, diag.municipio)
    return figuras


def _figuras_mapas(diag, est, nowcast, dias_mapa):
    areas = diag.areas if isinstance(diag, DiagnosticoMunicipio) else None
    focos_ano = diag.focos[diag.focos["ano"] == diag.ano_fim]
    return {
        "mapa_dispersao": mapa_dispersao(focos_ano, diag.poligono, diag.municipio, diag.ano_fim, areas),
        "mapa_densidade": mapa_densidade(diag.focos, diag.poligono, diag.municipio, diag.ano_inicio, diag.ano_fim),
        "mapa_recorrencia": mapa_recorrencia(diag.focos, diag.poligono, diag.ano_inicio, diag.ano_fim),
        "mapa_trimestral": mapa_trimestral(diag.focos, diag.poligono, diag.municipio, diag.ano_inicio, diag.ano_fim),
    }


def _figuras_anomalias(diag, est, nowcast, dias_mapa):
    return figuras_anomalias(anomalias_do_diagnostico(diag, est), diag.poligono, diag.municipio.title())


# Etapas na ordem das abas do diagnóstico: a tela gera cada uma quando chega na aba (o que já ficou pronto
# aparece enquanto o resto é gerado); o PDF e o pacote usam todas.
ETAPAS_FIGURAS = {"resumo": _figuras_resumo, "cenario": _figuras_cenario, "graficos": _figuras_graficos,
                  "mapas": _figuras_mapas, "anomalias": _figuras_anomalias}


def figuras_da_etapa(etapa: str, diag, est: EstatisticasMunicipio, nowcast=None,
                     dias_mapa: int = DIAS_MAPA_RELATORIO) -> dict:
    return ETAPAS_FIGURAS[etapa](diag, est, nowcast, dias_mapa)


def figuras_territorio(diag, est: EstatisticasMunicipio, nowcast=None, dias_mapa: int = DIAS_MAPA_RELATORIO) -> dict:
    """Todas as figuras do diagnóstico (as do cenário atual só com ``nowcast``)."""
    figuras = {}
    for etapa in ETAPAS_FIGURAS:
        figuras.update(figuras_da_etapa(etapa, diag, est, nowcast, dias_mapa))
    return figuras


def anomalias_do_diagnostico(diag, est: EstatisticasMunicipio):
    """Anomalias do período do relatório (``anomalias.PERIODO_RELATORIO``) no ano final × os anos completos
    anteriores do período da análise; None sem limite ou sem anos para comparar."""
    anos = [a for a in est.anos_estatistica if a < diag.ano_fim and a not in est.anos_parciais]
    if diag.poligono is None or len(anos) < 3:
        return None
    return calcular_anomalias(diag.focos, diag.poligono.bounds, diag.fim_dados, PERIODO_RELATORIO, anos)


def figuras_anomalias(an, poligono, nome: str) -> dict:
    if an is None:
        return {}
    return {f"anomalia_{tipo}": mapa_anomalia(an, tipo, poligono, nome) for tipo in TIPOS}


def fechar_figuras(figuras: dict):
    """Libera as figuras já usadas. Desde 28/11/2026 é opcional: as figuras do core são criadas fora do pyplot
    (``core.graficos_base.nova_figura``) e o coletor de lixo as libera; continua fechando no pyplot as que
    tenham sido criadas por ele (código de fora do core)."""
    for figura in figuras.values():
        if figura is not None:
            plt.close(figura)


def png(figura, dpi: int = DPI_PNG) -> bytes:
    buffer = io.BytesIO()
    figura.savefig(buffer, format="png", bbox_inches="tight", dpi=dpi)
    return buffer.getvalue()


# ----------------------------------------------------------------- Tabelas

def tabela_sazonalidade(est: EstatisticasMunicipio) -> pd.DataFrame:
    """Média mensal dos anos do período (sem o de referência), p10, p90 e o ano de referência."""
    p = est.parametros
    meses = est.mensal[list(range(1, 13))]
    base = meses.loc[[a for a in est.anos_estatistica if a in meses.index]]
    return pd.DataFrame({
        "Mês": MESES,
        "Média": base.mean().round(1).to_numpy(),
        f"p{p.percentil_inferior}": base.quantile(p.percentil_inferior / 100).round(1).to_numpy(),
        f"p{p.percentil_superior}": base.quantile(p.percentil_superior / 100).round(1).to_numpy(),
        str(est.ano_referencia): meses.loc[est.ano_referencia].to_numpy() if est.ano_referencia in meses.index
        else None,
    })


def tabelas_estatisticas(est: EstatisticasMunicipio) -> dict[str, pd.DataFrame]:
    """Aba/arquivo → tabela das estatísticas no modelo INPE (com o índice como 1ª coluna)."""
    return {
        "Focos_Mes_a_Mes": tabela_mensal_exibicao(est),
        "Focos_Dia_a_Dia": tabela_diaria_exibicao(est),
        "Comparativo_Mensal": tabela_comparativo_exibicao(est, "mensal").set_index("Mês"),
        "Comparativo_Semanal": tabela_comparativo_exibicao(est, "semanal").set_index("Semana"),
        "Comparativo_1o_Semestre": tabela_comparativo_exibicao(est, "semestre1").set_index("Semana do semestre"),
        "Comparativo_2o_Semestre": tabela_comparativo_exibicao(est, "semestre2").set_index("Semana do semestre"),
        "Acumulado_Mensal": tabela_acumulado_exibicao(est),
    }


def tabelas_nowcast(nowcast) -> dict[str, pd.DataFrame]:
    serie = nowcast.serie.assign(data=[d.strftime("%d/%m/%Y") for d in nowcast.serie["data"]]).rename(columns={
        "data": "Data", "focos": "Focos", "media": "Média do dia (anos anteriores)",
        "maximo": "Máximo do dia (anos anteriores)", "media_janela": "Média ±3 dias (anos anteriores)"})
    recentes = nowcast.focos.assign(data=[d.strftime("%d/%m/%Y") for d in nowcast.focos["data"]]).rename(
        columns={"data": "Data", "dias_atras": "Dias antes do último", "idade": "Idade", "lat": "Latitude",
                 "lon": "Longitude"})
    semanal = nowcast.semanal.assign(**{c: [d.strftime("%d/%m/%Y") for d in nowcast.semanal[c]]
                                         for c in ("inicio", "fim")}).rename(columns={
        "inicio": "Início", "fim": "Fim", "focos": "Focos", "media": "Média da semana (anos anteriores)",
        "maximo": "Máximo da semana (anos anteriores)"})
    indicadores = pd.DataFrame(list(nowcast.indicadores.items()), columns=["Indicador", "Valor"])
    return {"Nowcast_Ultimos_30_Dias": serie, "Nowcast_Ultimas_13_Semanas": semanal,
            "Nowcast_Focos_Recentes": recentes, "Nowcast_Indicadores": indicadores}


def _destacar_extremos(planilha, tabela: pd.DataFrame, linhas: list[str], recorde: str | None = None):
    """Pinta o menor (amarelo) e o maior (vermelho) valor de cada coluna, como no site do INPE."""
    from openpyxl.styles import Font, PatternFill

    posicao_linha = {nome: i + 2 for i, nome in enumerate(tabela.index)}
    for j, (minimos, maximos) in enumerate(extremos_por_coluna(tabela, linhas, recorde).values(), start=2):
        for nome in minimos:
            celula = planilha.cell(row=posicao_linha[nome], column=j)
            celula.fill, celula.font = PatternFill("solid", fgColor=COR_MINIMO), Font(bold=True)
        for nome in maximos:
            celula = planilha.cell(row=posicao_linha[nome], column=j)
            celula.fill, celula.font = PatternFill("solid", fgColor=COR_MAXIMO), Font(bold=True, color="FFFFFF")


def planilha_estatisticas(diag, est: EstatisticasMunicipio, nowcast=None) -> bytes:
    """Excel: evolução anual, sazonalidade, estatísticas no modelo INPE e, se houver, o cenário atual."""
    estatisticas = tabelas_estatisticas(est)
    abas = {"Evolucao_Historica": pd.DataFrame({"Ano": list(diag.serie_anual),
                                                "Focos": list(diag.serie_anual.values())}),
            "Sazonalidade_Mensal": tabela_sazonalidade(est),
            **estatisticas,
            "Notas_Estatisticas": pd.DataFrame({"Notas": notas(est)}),
            **(tabelas_nowcast(nowcast) if nowcast is not None else {})}
    anos = [str(a) for a in est.anos_estatistica]   # o ano de referência não é destacado
    return planilha_segura(abas, com_indice=set(estatisticas), ajustar=lambda escritor: _destacar_extremos(
        escritor.sheets["Focos_Mes_a_Mes"], tabela_mensal_exibicao(est), anos, str(est.ano_referencia)))


def json_metadados(campos: dict) -> bytes:
    """``metadados.json`` de qualquer pacote: os ``campos`` + ``gerado_por`` (programa e versão), no fim."""
    return json.dumps({**campos, "gerado_por": f"{APP_NOME} v{APP_VERSAO}"}, ensure_ascii=False,
                      indent=2).encode("utf-8")


def metadados(nome: str, tipo: str, ano_inicio: int, ano_fim: int, total_focos: int,
              extras: dict | None = None) -> bytes:
    return json_metadados({"nome_alvo": nome, "tipo_analise": tipo, "ano_inicio": ano_inicio, "ano_fim": ano_fim,
                           "total_focos": total_focos, **(extras or {})})


# ------------------------------------------------------------------- Pacote

def montar_zip(arquivos: dict[str, bytes]) -> bytes:
    """``.zip`` (deflate) com ``{caminho dentro do zip: conteúdo}``."""
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as z:
        for nome, conteudo in arquivos.items():
            z.writestr(nome, conteudo)
    return buffer.getvalue()


PASTA_RISCO = "risco_de_recorrencia"


def arquivos_risco(diag, alvo: str) -> dict[str, bytes]:
    """Pasta de risco de recorrência: 4 KML (baixo, moderado, alto, muito alto), um polígono dissolvido cada,
    e um GeoJSON com as 4 classes juntas."""
    risco = risco_de_recorrencia(diag.focos, diag.poligono)
    nota = nota_grade(risco["grade"]) if risco["grade"] is not None else ""
    periodo = f"{diag.ano_inicio}–{diag.ano_fim}"
    areas = [area_km2(c["geometria"]) if c["geometria"] is not None else None for c in risco["classes"]]
    arquivos = {
        f"{PASTA_RISCO}/risco_{n}_{classe['codigo']}_{alvo}.kml": kml_risco(
            classe, diag.municipio, periodo, risco["quartis"], nota, area).encode("utf-8")
        for n, (classe, area) in enumerate(zip(risco["classes"], areas), start=1)
    }
    # As 4 classes juntas, para o QGIS (P26); classes vazias ficam de fora
    q = risco["quartis"] or (None, None, None)
    feicoes = [{
        "type": "Feature",
        "properties": {"ordem": n, "classe": classe["codigo"], "rotulo": classe["rotulo"], "cor_hex": classe["cor"],
                       "anos_min": classe["anos"][0], "anos_max": classe["anos"][1], "celulas": classe["celulas"],
                       "area_km2": round(area, 1) if area else None, "q1": q[0], "q2": q[1], "q3": q[2]},
        "geometry": mapping(classe["geometria"]),
    } for n, (classe, area) in enumerate(zip(risco["classes"], areas), start=1) if classe["geometria"] is not None]
    arquivos[f"{PASTA_RISCO}/risco_recorrencia_classes_{alvo}.geojson"] = json.dumps({
        "type": "FeatureCollection", "name": f"risco_recorrencia_{alvo}",
        "descricao": f"{diag.municipio} — {periodo}. Classes pelos quartis da recorrência das células com foco. {nota}",
        "features": feicoes}, ensure_ascii=False).encode("utf-8")
    return arquivos


def pacote(diag, figuras: dict, est: EstatisticasMunicipio, nowcast=None, vulnerabilidade: dict | None = None) -> Pacote:
    """Pacote completo do diagnóstico (município, UC ou TI); ``figuras`` = ``figuras_territorio``.

    Dois PDFs (pedido de 27/11/2026): o resumido e o completo. ``vulnerabilidade`` = argumentos de
    ``relatorio_vulnerabilidade.historia_vulnerabilidade`` (análise, município, estado, polígono, dados ao vivo,
    último dia, fundo): o boletim vai anexado ao completo e também solto em ``vulnerabilidade/``, com os GeoJSON,
    a planilha e as imagens dele."""
    municipio = isinstance(diag, DiagnosticoMunicipio)
    tipo = TIPO_MUNICIPIO if municipio else diag.tipo
    sigla = SIGLA_TIPO[tipo]
    alvo = nome_arquivo(diag.municipio)
    periodo = f"{diag.ano_inicio}_{diag.ano_fim}"
    anexo, arquivos_vul = None, {}
    if vulnerabilidade is not None:
        anexo, arquivos_vul = _vulnerabilidade(vulnerabilidade)
    # cada figura desenhada uma vez para os dois PDFs (R6 da auditoria de 28/11/2026)
    imagens_pdf = {chave: None if figura is None else png(figura, dpi=DPI_FIGURAS) for chave, figura in figuras.items()}
    pdf = gerar_pdf(diag, imagens_pdf, est, nowcast, anexo=anexo)
    pdf_resumido = gerar_pdf(diag, imagens_pdf, est, nowcast, resumido=True)
    extras = ({"uf": diag.sigla_uf, "tipo_regiao": diag.tipo_regiao, "regiao": diag.regiao} if municipio
              else {"uf_predominante": diag.sigla_uf})
    if nowcast is not None:
        extras["nowcast_ate"] = nowcast.ultimo_dia.isoformat()
    # P31: grade de 10 km sempre (comparável entre territórios) + a proporcional (a do mapa 3 e do risco)
    grades = {TAMANHO_CELULA_KM: grade_qgis(diag.focos, diag.poligono, TAMANHO_CELULA_KM)}
    proporcional = grade_qgis(diag.focos, diag.poligono)
    grades.setdefault(proporcional.get("tamanho_celula_km", TAMANHO_CELULA_KM), proporcional)
    nome_pdf = f"relatorio_diagnostico_{alvo}_{periodo}.pdf"
    nome_resumido = f"relatorio_resumido_{alvo}_{periodo}.pdf"
    arquivos = {
        nome_pdf: pdf,
        nome_resumido: pdf_resumido,
        f"estatisticas_{alvo}_{periodo}.xlsx": planilha_estatisticas(diag, est, nowcast),
        f"dados_{sigla}_{alvo}.csv": diag.focos.to_csv(index=False).encode("utf-8"),
        "metadados.json": metadados(diag.municipio, tipo, diag.ano_inicio, diag.ano_fim, len(diag.focos), extras),
    }
    for km, grade in grades.items():
        arquivos[f"grade_{km:g}x{km:g}km_{alvo}.geojson"] = json.dumps(grade, indent=2, ensure_ascii=False).encode()
    focos_rankings = diag.focos_estado if municipio else diag.focos
    for coluna, nome in (("NM_MUN", "ranking_municipios.csv"), ("UC", "ranking_ucs.csv"), ("TI", "ranking_tis.csv")):
        arquivos[nome] = ranking_simples(focos_rankings, coluna, diag.fim_dados).to_csv(index=False).encode("utf-8")
    for chave, figura in figuras.items():
        if figura is not None:
            arquivos[f"imagens/{NOMES_PNG[chave]}_{alvo}.png"] = png(figura)
    for i, (nome, tabela) in enumerate(tabelas_estatisticas(est).items(), start=1):
        arquivos[f"estatisticas/{i:02d}_{nome}.csv"] = tabela.to_csv().encode("utf-8")
    if nowcast is not None:
        for nome, tabela in tabelas_nowcast(nowcast).items():
            arquivos[f"nowcast/{nome}.csv"] = tabela.to_csv(index=False).encode("utf-8")
    arquivos.update(arquivos_risco(diag, alvo))
    arquivos.update(arquivos_vul)
    return Pacote(f"Diagnostico_{sigla}_{alvo}_{periodo}.zip", montar_zip(arquivos), pdf, pdf_resumido, nome_pdf,
                  nome_resumido)


def _vulnerabilidade(argumentos: dict) -> tuple[list, dict]:
    """(anexo do PDF completo, arquivos em ``vulnerabilidade/``) do boletim das localidades sob risco."""
    from core.relatorio_vulnerabilidade import arquivos_vulnerabilidade, gerar_pdf_vulnerabilidade, historia_vulnerabilidade
    anexo, figuras = historia_vulnerabilidade(**argumentos, anexo=True)
    pdf, nome, figuras = gerar_pdf_vulnerabilidade(**argumentos, figuras=figuras)
    arquivos = arquivos_vulnerabilidade(pdf, nome, argumentos["analise"], figuras)     # fecha as figuras
    return anexo, {f"vulnerabilidade/{n}": conteudo for n, conteudo in arquivos.items()}
