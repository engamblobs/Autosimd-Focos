# -*- coding: utf-8 -*-
"""Figuras do matplotlib fora do pyplot (regra 10 do CLAUDE.md).

``nova_figura`` cria a figura com ``matplotlib.figure.Figure``, e não com ``plt.subplots``: ela não entra no
registro global do pyplot (``Gcf``), então o coletor de lixo a libera quando ninguém mais a usa — inclusive
quando uma sessão do Streamlit termina ou quando uma exceção interrompe o PDF. Também não há estado global
compartilhado entre as threads das sessões. ``produto.fechar_figuras`` continua existindo, mas é opcional.
"""

from matplotlib.figure import Figure


def nova_figura(nrows: int = 1, ncols: int = 1, figsize=None, dpi=None, **kwargs):
    """O mesmo que ``plt.subplots(nrows, ncols, figsize=…, dpi=…, **kwargs)``: devolve ``(figura, eixos)``."""
    figura = Figure(figsize=figsize, dpi=dpi)
    return figura, figura.subplots(nrows, ncols, **kwargs)
