# -*- coding: utf-8 -*-
"""Gera o arquivo de acesso da versão hospedada (docs/11): chave dos convites e hash da senha do administrador.

    python ferramentas/acesso_hospedado.py            # pede a senha e grava hospedagem/acesso.env
    python ferramentas/acesso_hospedado.py --nova-chave   # só troca a chave (cancela todos os convites)

O arquivo fica fora do git (.gitignore) e só o dono do computador lê (permissão 600). A senha não é gravada,
só o hash scrypt dela.
"""

import argparse
import getpass
import os
import secrets
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from core import acesso  # noqa: E402

ARQUIVO = Path(__file__).resolve().parent.parent / "hospedagem" / "acesso.env"


def _sem_aspas(valor: str) -> str:
    return valor[1:-1] if len(valor) >= 2 and valor[0] == valor[-1] == "'" else valor


def ler() -> dict:
    if not ARQUIVO.exists():
        return {}
    pares = (l.split("=", 1) for l in ARQUIVO.read_text().splitlines() if "=" in l and not l.startswith("#"))
    return {k: _sem_aspas(v) for k, v in pares}


def gravar(valores: dict):
    if any("'" in str(v) or "\n" in str(v) for v in valores.values()):
        sys.exit("Valor com aspas simples ou quebra de linha; nada foi gravado.")
    ARQUIVO.parent.mkdir(exist_ok=True)
    ARQUIVO.write_text("# Gerado por ferramentas/acesso_hospedado.py — NÃO publicar nem enviar a ninguém\n"
                       # aspas simples: o "$" do hash scrypt não pode ser expandido pelo bash (iniciar_hospedado.sh);
                       # o EnvironmentFile do systemd aceita o mesmo formato
                       + "".join(f"{k}='{v}'\n" for k, v in valores.items()))
    os.chmod(ARQUIVO, 0o600)
    print(f"✓ {ARQUIVO}")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--nova-chave", action="store_true", help="só troca a chave dos convites")
    parser.add_argument("--url", help="endereço público do site (ex.: https://focos.seudominio.com.br)")
    args = parser.parse_args()
    valores = ler()
    if args.nova_chave or "AUTOSIMD_FOCOS_CHAVE" not in valores:
        valores["AUTOSIMD_FOCOS_CHAVE"] = secrets.token_urlsafe(48)
    if not args.nova_chave:
        senha = getpass.getpass("Senha do administrador (mínimo 12 caracteres): ")
        if len(senha) < 12 or senha != getpass.getpass("Repita a senha: "):
            sys.exit("Senha curta ou diferente na repetição; nada foi gravado.")
        valores["AUTOSIMD_FOCOS_SENHA_ADMIN"] = acesso.hash_senha(senha)
    if args.url:
        valores["AUTOSIMD_FOCOS_URL_PUBLICA"] = args.url.rstrip("/")
    valores["AUTOSIMD_FOCOS_HOSPEDADO"] = "1"
    gravar(valores)


if __name__ == "__main__":
    main()
