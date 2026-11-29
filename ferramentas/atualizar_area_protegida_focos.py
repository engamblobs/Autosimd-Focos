# -*- coding: utf-8 -*-
"""
Atualiza o campo TI ou UC da base de focos (bdqueimadas_consolidado.parquet)
cruzando cada foco (lon/lat) com os polígonos de uma base GeoJSON.

- Rótulo gravado: "NOME (CÓDIGO)" em maiúsculas (o código desambigua nomes repetidos).
- Foco fora de qualquer polígono recebe "NONE" (padrão da base).
- Foco dentro de mais de um polígono (áreas sobrepostas) fica com o de menor área.
- Antes de sobrescrever, a base atual é copiada para backup/bases/.
- Usa a mesma trava da atualização pelo INPE (``.atualizando.lock``) e grava num temporário trocado de uma vez:
  com o programa aberto, a thread de atualização não desfaz a coluna nova nem lê a base pela metade.
- Leitura dos polígonos, rótulo e cruzamento vêm do core (``carregar_areas_protegidas``,
  ``rotulo_area_protegida``, ``indice_por_poligono(..., menor_vence=True)``): os mesmos da atualização pelo INPE
  e da escolha da área na tela (docs/03 §3). ``--campo-nome``/``--campo-codigo`` ficaram só por compatibilidade.

Uso:
    python ferramentas/atualizar_area_protegida_focos.py TI BASES_GEOJSON/tiGEOJSON/TI-BR.geojson \
        --campo-nome terrai_nom --campo-codigo terrai_cod
"""

import argparse
import os
import shutil
import sys
import time
from datetime import datetime
from pathlib import Path

import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq
import shapely

PROJETO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJETO))

from core.atualizacao import ARQUIVO_TRAVA, _travar  # noqa: E402
from core.config import caminho_focos  # noqa: E402
from core.territorios import carregar_areas_protegidas, indice_por_poligono  # noqa: E402

PARQUET_PADRAO = caminho_focos()
VALOR_VAZIO = "NONE"


def _areas(campo: str, geojson: Path) -> list[dict]:
    """Polígonos do GeoJSON com o rótulo do core (``carregar_areas_protegidas`` → ``rotulo_area_protegida``)."""
    vazio = Path(os.devnull + ".nao-existe")
    uc, ti = (geojson, vazio) if campo == "UC" else (vazio, geojson)
    return [a for a in carregar_areas_protegidas(uc, ti) if a["tipo"] == campo]


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("campo", choices=["TI", "UC"], help="coluna da base de focos a atualizar")
    parser.add_argument("geojson", type=Path, help="base de polígonos (GeoJSON)")
    parser.add_argument("--campo-nome", help="ignorado: os campos vêm de core.territorios.CAMPOS_ROTULO")
    parser.add_argument("--campo-codigo", help="ignorado: os campos vêm de core.territorios.CAMPOS_ROTULO")
    parser.add_argument("--parquet", type=Path, default=PARQUET_PADRAO)
    args = parser.parse_args()

    inicio = time.time()
    pasta_bases = args.parquet.resolve().parent
    if not _travar(pasta_bases):
        sys.exit(f"ERRO: outra atualização da base está em andamento ({pasta_bases / ARQUIVO_TRAVA}). "
                 "Feche o programa ou espere a busca no INPE terminar e rode de novo.")
    try:
        gravar_campo(args, inicio)
    finally:
        (pasta_bases / ARQUIVO_TRAVA).unlink(missing_ok=True)


def gravar_campo(args, inicio: float):
    print(f"Lendo polígonos de {args.geojson.name}...")
    poligonos = _areas(args.campo, args.geojson)
    print(f"  {len(poligonos)} polígonos")

    print(f"Lendo focos de {args.parquet.name}...")
    tabela = pq.read_table(args.parquet)
    lon = tabela.column("lon").to_numpy()
    lat = tabela.column("lat").to_numpy()
    antes = tabela.column(args.campo).to_pandas()
    print(f"  {len(lon):,} focos".replace(",", "."))

    print("Cruzando pontos × polígonos...")
    geometrias = [p["geom"] for p in poligonos]
    indice = indice_por_poligono(lon, lat, geometrias, menor_vence=True)
    i_ponto, _ = shapely.STRtree(geometrias).query(shapely.points(lon, lat), predicate="intersects") \
        if geometrias else (np.array([], dtype=np.int64), None)
    sobrepostos = int((np.bincount(i_ponto, minlength=len(lon)) > 1).sum())
    rotulos = np.array([p["nome"].upper() for p in poligonos] + [VALOR_VAZIO], dtype=object)
    novo = rotulos[indice]  # índice -1 aponta para VALOR_VAZIO (último)

    backup = PROJETO / "backup" / "bases" / (
        f"{args.parquet.stem}_antes_{args.campo}_{datetime.now():%Y%m%d_%H%M%S}.parquet"
    )
    backup.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(args.parquet, backup)
    print(f"Backup da base anterior: {backup}")

    pos = tabela.schema.get_field_index(args.campo)
    tabela = tabela.set_column(pos, tabela.schema.field(pos), pa.array(novo, type=pa.string()))
    temporario = args.parquet.with_name(args.parquet.name + ".novo")
    pq.write_table(tabela, temporario, compression="snappy")
    os.replace(temporario, args.parquet)

    em_area_antes = int((antes != VALOR_VAZIO).sum())
    em_area_depois = int((indice >= 0).sum())
    print()
    print(f"Campo {args.campo} atualizado em {time.time() - inicio:.0f}s")
    print(f"  focos em alguma {args.campo}: antes {em_area_antes:,} → depois {em_area_depois:,}".replace(",", "."))
    print(f"  {args.campo}s com pelo menos 1 foco: {len(set(indice[indice >= 0])):,}".replace(",", "."))
    print(f"  focos em áreas sobrepostas (atribuídos à menor): {sobrepostos:,}".replace(",", "."))


if __name__ == "__main__":
    main()
