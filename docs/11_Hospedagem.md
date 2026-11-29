# 11 — Versão hospedada (acesso por QR code)

Pedido de 28/11/2026: uma versão no navegador, de uso só do administrador (Bruno) e de visitantes autorizados por ele. O administrador entra com senha, mostra um QR code e o visitante usa o programa por **30 minutos**.

Situação: a **trava de acesso está pronta e testada** (`core/acesso.py`, `testes/test_acesso.py`). Falta escolher onde hospedar (pendência P48) e fazer a primeira publicação.

## 1. Como funciona o acesso

| Quem | Como entra | Até quando |
|---|---|---|
| Administrador | Senha na tela de entrada (expansor **Administrador**) | Enquanto a aba estiver aberta. Recarregar a página pede a senha de novo |
| Visitante | Lê o QR code (link `…/?convite=<código>`) | 30 min **contados a partir da geração do QR code**. Depois disso, a página volta à tela de entrada sozinha, mesmo sem ninguém clicar |

- **Gerar o QR code:** depois de entrar, clique em **🔑 Convidar visitante** no rodapé do painel esquerdo e depois em **Gerar QR code (30 min)**. A tela mostra o QR, a hora em que ele vence e o link, que também pode ser enviado por mensagem.
- **O convite não fica guardado no servidor.** É um código assinado (HMAC-SHA256) com a hora em que vence. Sem a chave, ninguém consegue fabricar um convite nem esticar o prazo. Quem tiver o link entra até a hora marcada: não mande o link para um grupo.
- **Cancelar todos os convites na hora:** rode `python ferramentas/acesso_hospedado.py --nova-chave` e reinicie o programa.
- **Senha:** fica guardada só como hash scrypt. Depois de 5 senhas erradas em 10 minutos (contando todos os acessos ao servidor), o login fica bloqueado por 10 minutos.
- **Fora da versão hospedada nada muda.** A trava só liga com `AUTOSIMD_FOCOS_HOSPEDADO=1`, e o pacote Windows não define essa variável.

## 2. Configurar (uma vez)

```bash
python ferramentas/acesso_hospedado.py --url https://<endereço do site>
```

O comando pede a senha do administrador (12 caracteres no mínimo) e grava `hospedagem/acesso.env`, com a chave dos convites, o hash da senha e o endereço. O arquivo fica fora do git e só o dono do computador consegue ler. **Nunca envie esse arquivo a ninguém.**

Variáveis do arquivo:

| Variável | Para quê |
|---|---|
| `AUTOSIMD_FOCOS_HOSPEDADO=1` | Liga a trava de acesso |
| `AUTOSIMD_FOCOS_CHAVE` | Assina os convites (trocar a chave cancela todos) |
| `AUTOSIMD_FOCOS_SENHA_ADMIN` | Hash scrypt da senha |
| `AUTOSIMD_FOCOS_URL_PUBLICA` | Endereço que vai no QR code. Sem ele, o programa usa o endereço pelo qual o administrador abriu a página |

Para aparecer o QR code (e não só o link), instale a biblioteca do QR no servidor: `pip install -r hospedagem/requirements-hospedagem.txt` (segno, sem dependências).

## 3. Rodar

```bash
hospedagem/iniciar_hospedado.sh          # porta 8601 (PORTA=… para outra), só em 127.0.0.1
```

O programa escuta **só no próprio computador**. Quem leva o site para a internet, com HTTPS, é o túnel ou o proxy (seção 4). **Não abra a porta no roteador:** sem HTTPS, a senha e os convites passariam pela rede sem criptografia.

## 4. Onde hospedar (P48)

| Opção | Custo | Prós | Contras |
|---|---|---|---|
| **A. O seu computador + Cloudflare Tunnel** (recomendada para começar) | Grátis | As bases (~770 MB) e a atualização automática do INPE já estão nele. HTTPS automático. Nenhuma porta aberta no roteador. Fica pronto em uma tarde | O site só funciona com o computador ligado e conectado. Para ter um endereço fixo, é preciso um domínio na Cloudflare. Sem domínio, o túnel rápido (`trycloudflare.com`) muda de endereço a cada início, mas o QR acompanha |
| **B. Servidor na nuvem (VPS)** + Docker + Caddy (HTTPS) | Hetzner/Contabo ≈ R$ 30–40/mês. Oracle Cloud tem uma opção grátis (ARM, 4 núcleos, 24 GB) | Fica ligado 24 h e não depende do computador da sala | É preciso cuidar de atualização, cópia de segurança e firewall. A primeira subida das bases leva tempo |
| C. Streamlit Community Cloud / Hugging Face Spaces | Grátis | Publica direto do GitHub | Não serve: limite de 1 GB de memória no Streamlit Cloud, as bases não estão no repositório e o disco do Spaces não é permanente no plano grátis |

**Passos da opção A (Linux):**

1. Instale o `cloudflared` (pacote oficial da Cloudflare).
2. Teste sem domínio: `cloudflared tunnel --url http://127.0.0.1:8601`. Ele mostra um endereço `https://….trycloudflare.com`.
3. Com domínio na Cloudflare:
   - rode `cloudflared tunnel login` e `cloudflared tunnel create autosimd-focos`;
   - aponte o nome (ex.: `focos.<domínio>`) com `cloudflared tunnel route dns autosimd-focos focos.<domínio>`;
   - deixe o túnel rodando como serviço (`cloudflared service install`).
4. Rode `hospedagem/iniciar_hospedado.sh` e gere o QR code.

## 5. O que ainda falta

- Escolher a opção de hospedagem (P48) e, se for o caso, o domínio (P49).
- Iniciar sozinho junto com o computador (serviço do systemd), quando a hospedagem estiver escolhida.
- Decidir se o visitante pode baixar os PDFs e o pacote (P50). Hoje pode.
- Lembrar que a versão hospedada atende poucas pessoas ao mesmo tempo. Cada diagnóstico usa a memória do servidor, por isso a ideia é servir o administrador e alguns visitantes.
