# -*- coding: utf-8 -*-
"""Gravação de arquivos da pasta das bases sem deixar arquivo pela metade (temporário + ``os.replace``)."""

import os
from pathlib import Path


def gravar_atomico(caminho: Path, conteudo: bytes | str, encoding: str = "utf-8") -> None:
    """Grava ``conteudo`` num temporário ao lado e troca de uma vez: quem lê vê o arquivo antigo ou o novo."""
    caminho = Path(caminho)
    dados = conteudo.encode(encoding) if isinstance(conteudo, str) else conteudo
    temporario = caminho.with_name(f"{caminho.name}.{os.getpid()}.tmp")
    try:
        temporario.write_bytes(dados)
        os.replace(temporario, caminho)
    finally:
        temporario.unlink(missing_ok=True)
