# Documento Técnico 06 — Dicionário de Dados

Baseado nas bases reais de `BASES_GEOJSON/` (21/10/2026).

## 1. Base de focos — `bdqueimadas_consolidado.parquet`

| Coluna | Tipo | Regra |
|---|---|---|
| `lon`, `lat` | float | Coordenadas WGS 84 do foco |
| `ano` | int | 2002–2025; não numérico → 0 (ignorado) |
| `mes` | int | 1–12; fora disso o foco não entra no mapa trimestral |
| `data` | texto `AAAA-MM-DD` | Só usado na página Bases de dados (foco mais recente) |
| `NM_MUN` | texto | Município, MAIÚSCULAS com acento (`SÃO FÉLIX DO XINGU`); `NONE` em 157 focos sem município |
| `NM_UF` | texto | Estado por extenso, MAIÚSCULAS (`PARÁ`) |
| `SIGLA_UF` | texto | `PA`; `NONE` nos focos sem município |
| `UC` | texto | `NOME (CÓDIGO)` da UC (CNUC `NOME_UC1`/`ID_UC0`) ou `NONE` |
| `TI` | texto | `NOME (CÓDIGO)` da TI (FUNAI `terrai_nom`/`terrai_cod`), MAIÚSCULAS, ou `NONE` |

O estado é escolhido pelo nome do arquivo de limites (`NM_UF_Pará.geojson` → `PARÁ`) e casado com `NM_UF` ou `SIGLA_UF`.

### 1.0 Nowcast — `nowcast.json`

`{"ligado": true|false}` — gravado pelo toggle da barra lateral; ausente = desligado.

### 1.1 Controle da atualização — `atualizacao_inpe.json`

Arquivo corrompido (edição manual, disco cheio) = lido como vazio, com aviso e cópia em `atualizacao_inpe.json.corrompido`; as telas usam a própria base e a próxima busca refaz o controle (28/11/2026).

| Campo | Conteúdo |
|---|---|
| `ultimo_dia` | Último dia (ISO) com arquivo do INPE incorporado |
| `provisorios` | Dias (ISO) a baixar de novo: baixados antes de fechar ou que falharam |
| `dias_diarios` | Dias (ISO) que vieram de arquivos diários e ainda serão trocados pelo mensal consolidado (P17) |
| `ultima_busca` | Data/hora (UTC) da última consulta ao servidor — decide a busca automática do dia |
| `historico` | Até 50 registros: `em`, `arquivos`, `dias`, `de`, `ate`, `focos_novos`, `total` |

### 1.2 Vento — `vento.parquet` e `vento.json` (P40)

`vento.json`: `{"ligado": bool, "estado": "Pará", "estados": ["Pará", "Amazonas"]}` (chave Vento; ausente = desligada; `estados` = estados em análise nas sessões abertas, do mais antigo ao mais recente, no máximo 3; `estado` = o mais recente; o formato antigo, só com `estado`, continua aceito). `vento.parquet` (gravado por `core/vento.py`, 30 dias):

| Coluna | Tipo | Conteúdo |
|---|---|---|
| `sigla_uf` | texto | UF da coleta |
| `lon`, `lat` | float | centro da quadrícula de 0,25° |
| `hora` | datetime (UTC, sem fuso) | hora da previsão |
| `velocidade_kmh`, `rajada_kmh` | float | vento e rajada a 10 m |
| `direcao_graus` | float | de onde o vento vem (0 = norte, sentido horário) |
| `coletado_em` | datetime (UTC) | quando foi buscado; a coleta mais nova substitui a mesma quadrícula e hora |

## 2. Limites

| Base | Campos usados |
|---|---|
| `NM_UF_<Estado>.geojson` (IBGE) | `NM_MUN` (caixa mista, ex.: `São Félix do Xingu`); geometria |
| `UC-BR.geojson` (CNUC) | `NOME_UC1`, `ID_UC0`; geometria |
| `TI-BR.geojson` (FUNAI) | `terrai_nom`, `terrai_cod`; geometria |

O campo `AREA_KM2` do IBGE não é usado: a área é calculada no elipsoide WGS 84 (`territorios.area_km2`); em São Félix do Xingu dá 84.213 km² × 84.212,9 km² do IBGE.

## 3. Referência — `referencia/municipios_br.csv` (P4)

UTF-8, `;`: `cd_mun; nm_mun; nm_uf; sigla_uf; cd_rgi; regiao_imediata; cd_rgint; regiao_intermediaria; regiao_integracao` — 5.573 linhas (5.570 municípios + Boa Esperança do Norte-MT + as duas lagoas do RS, que não têm região). Nomes como nos limites do IBGE (a grafia de `NM_MUN`); regiões do IBGE 2017 (`referencia/fontes/regioes_geograficas_composicao_por_municipios_2017_20180911.xls`), ligadas pelo código; `regiao_integracao` só no Pará. Gerada por `ferramentas/gerar_municipios_br.py`.

## 3.0 Referência — `referencia/limites_uf.geojson`

FeatureCollection (WGS 84) com os 27 estados: `NM_UF` (nome como no arquivo `NM_UF_<Estado>.geojson`), `SIGLA_UF`; geometria = união dos municípios do IBGE simplificada a 0,01° (~1 km), ~340 KB. Gerada por `ferramentas/gerar_limites_uf.py`; usada no mapa de localização e para achar o arquivo do estado pela sigla (`territorios.caminho_do_estado`).

## 3.1 Referência — `referencia/municipios_pa.csv`

UTF-8, `;`: `ibge; nome_oficial; variacoes; regiao_integracao; regiao_geografica_intermediaria` — 144 municípios, 12 Regiões de Integração. `variacoes` = outras grafias aceitas, separadas por `|` (hoje vazia). Mesma tabela do AutoSIMD-DESASTRE; substitui o antigo `core/dicionario_municipios-regioes.py` (conteúdo idêntico, conferido nos 144 municípios).

## 4. Arquivos do pacote

| Arquivo | Colunas / campos |
|---|---|
| `dados_<MUN|UC|TI>_<alvo>.csv` | As 10 colunas da base, só os focos do território no período (UTF-8, `,`) |
| `ranking_municipios.csv`, `ranking_ucs.csv`, `ranking_tis.csv` | `NM_MUN`/`UC`/`TI`; `Focos de Calor` — município: focos do **estado** no período; UC/TI: focos **da área** |
| `estatisticas_<…>.xlsx` | Aba `Evolucao_Historica` (`Ano`, `Focos`); aba `Sazonalidade_Mensal` (`Mês`, `Média`, `pXX`, `pYY`, `<ano de referência>`) |
| `grade_10x10km_<alvo>.geojson` (sempre) e `grade_<L>x<L>km_<alvo>.geojson` (grade proporcional, quando L ≠ 10; P31, `docs/07` §4) | Polígonos das células com foco: `cell_id`, `focos_acumulados`, `recorrencia_anos` (WGS 84) |
| `estatisticas_<…>.xlsx`, abas das estatísticas | `Focos_Mes_a_Mes` (Ano × Janeiro…Dezembro, Total; linhas Mínimo/Média/Máximo; menor valor diferente de 0 da coluna em amarelo, maior em vermelho; zero não é destacado), `Focos_Dia_a_Dia` (Mês/Ano × 1…31, Total), `Comparativo_Mensal`/`_Semanal`/`_1o_Semestre`/`_2o_Semestre` (mês, semana do ano ou semana do semestre; ano de referência; Mínimo; Média; Máximo), `Acumulado_Mensal` (Ano × Jan…Dez; linhas pXX, pYY, Média), `Notas_Estatisticas`; no município, `Nowcast_Ultimos_30_Dias` (Data, Focos, Média e Máximo do dia, Média ±3 dias), `Nowcast_Focos_Recentes` (Data, Dias antes do último, Idade, Latitude, Longitude, UC, TI), `Nowcast_Indicadores` |
| `nowcast/*.csv` | As quatro abas do nowcast, uma por arquivo: `Nowcast_Ultimos_30_Dias`, `Nowcast_Ultimas_13_Semanas` (`Início`, `Fim`, `Focos`, `Média da semana (anos anteriores)`, `Máximo da semana (anos anteriores)`), `Nowcast_Focos_Recentes`, `Nowcast_Indicadores` |
| `Cenario_Completo_<alvo>_<AAAAMMDD>.zip` (Panorama) | `Cenario_Focos_<alvo>_<AAAAMMDD>.pdf`; `imagens/<figura>.png` (todas as do PDF, inclusive `sazonalidade_<Município>.png` dos municípios acima da máxima no mês e as anomalias); `tabelas/municipios_ultima_semana.csv`, `areas_protegidas_ultima_semana.csv`, `focos_ultimas_24h.csv`, `municipios_acima_da_maxima_no_mes.csv`; `focos_ultima_semana_<alvo>.geojson` (mesmos campos do GeoJSON abaixo); `metadados.json` (`territorio`, `estado`, `passagem`, `semana`, `focos_24h`, `focos_semana`, `gerado_por`) |
| `Focos_<Estado ou Região>_<AAAAMMDD>_<AAAAMMDD>.geojson` (Panorama, P29) | Pontos WGS 84 (CRS84), um por foco do estado/região no intervalo: `id`, `data`, `ano`, `mes`, `latitude`, `longitude`, `municipio`, `uf`, `sigla_uf`, `regiao`, `tipo_regiao`, `unidade_conservacao`, `terra_indigena` (`null` = fora), `satelite` (AQUA_M-T), `fonte`; `descricao` no topo. Até 200.000 focos por arquivo |
| `estatisticas/01_…07_*.csv` | As mesmas 7 tabelas, uma por arquivo (UTF-8, `,`; vazio = sem cobertura da base) |
| `metadados.json` | `nome_alvo`, `tipo_analise`, `ano_inicio`, `ano_fim`, `total_focos`, `gerado_por`; município: `uf`, `tipo_regiao`, `regiao`, `nowcast_ate`; UC/TI: `uf_predominante` |
| `grade_…km_<alvo>.geojson` (`descricao`, `tamanho_celula_km`) | Observação do tamanho e do ajuste da grade à latitude (P8); tamanho da célula em km |
| `risco_de_recorrencia/risco_<n>_<classe>_<alvo>.kml` | 4 arquivos (1 baixo, 2 moderado, 3 alto, 4 muito alto). Mais `risco_recorrencia_classes_<alvo>.geojson`: as classes com células numa FeatureCollection (`ordem`, `classe`, `rotulo`, `cor_hex`, `anos_min`, `anos_max`, `celulas`, `area_km2`, `q1`, `q2`, `q3`). Cada KML: `Document` com nome, descrição (território, período, nº de células, recorrência em anos, área, quartis Q1–Q3, nota da grade), estilo na cor da classe e **um** `Placemark` com a `MultiGeometry` das células da classe dissolvidas (nenhum se a classe ficou vazia). WGS 84 |

## 9. Localidades — `localidades/localidades_ibge_2022.parquet` e `localidades/territorios_quilombolas_2022.parquet`

Geradas por `ferramentas/importar_localidades.py` a partir dos KML do IBGE (`docs/03` §7). Base ausente = `BaseLocalidadesAusente` com o comando que a gera.

| Coluna | Tipo | Conteúdo |
|---|---|---|
| `cd_localidade` | texto | código IBGE da localidade (único; a sede municipal usa o código do município) |
| `nome` | texto | nome da localidade |
| `categoria` | categoria | Cidade, Vila, Núcleo Urbano, Povoado, Núcleo Rural, Lugarejo, Outras Localidades, Localidade Indígena, Localidade Quilombola, Agrovila do PA, Regiões Administrativas do Distrito Federal, Distrito Estadual de Fernando de Noronha |
| `indigena`, `quilombola`, `agrovila_pa` | bool | a localidade também está na pasta indígena / quilombola / agrovila de assentamento do KML |
| `cd_mun` | int32 | código IBGE do município |
| `municipio` | categoria | nome do município (grafia do IBGE, a mesma de `NM_MUN` dos limites) |
| `sigla_uf` | categoria | UF |
| `lon`, `lat` | float | ponto do KML (WGS 84) |

Territórios quilombolas: `codigo` (int, `COD_TQ` do IBGE), `nome` (`NOM_TQ`), `geometria` (WKB; `carregar_territorios_quilombolas` devolve objetos shapely).


### 9.1 Localidades analisadas (`vulnerabilidade.analisar` → `AnaliseVulnerabilidade.localidades`)

Além das colunas da base: `ponto` (posição original, a do PM2,5 hora a hora), `dist_sede_km`, `recorrencia` (fração dos anos com foco a 5 km), `vulnerabilidade` (1–3), `criterios` (soma bruta tipo + isolada + recorrente, pode passar de 3 — só descreve, P46), `perfil` (texto: indígena/quilombola, comunidade rural ou área urbana · isolada · fogo recorrente), `foco_24h_km`, `foco_7d_km`, `focos_7d_10km`, `evento_fogo`, `eta_fogo_h`, `evento_fumaca`, `eta_fumaca_h`, `pm25_max` (µg/m³, máximo das próximas 24 h), `qualidade_ar` (Boa, Moderada, Ruim, Muito ruim, Péssima — IQAR da CONAMA 491/2018, P45), `exposicao` (0–3), `motivo` (critério que deu a nota de exposição, com distância, horas ou PM2,5), `risco` = exposição × vulnerabilidade, `classe`.

Busca ao vivo (`buscar_dados_ao_vivo`): `eventos`, `vento_eventos`, `pm25`, `passagens` (indicadores por passagem, para o gráfico de severidade do boletim), `avisos`, `tempos`, `buscado_em`.
