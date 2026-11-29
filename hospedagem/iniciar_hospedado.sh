#!/usr/bin/env bash
# Versão hospedada do AutoSIMD-FOCOS (docs/11). Escuta só em 127.0.0.1: quem publica na internet é o túnel
# (Cloudflare Tunnel) ou o proxy com HTTPS — nunca abra esta porta direto no roteador.
set -euo pipefail
cd "$(dirname "$0")/.."
ENV=hospedagem/acesso.env
[ -f "$ENV" ] || { echo "Falta $ENV: rode  python ferramentas/acesso_hospedado.py"; exit 1; }
set -a; . "$ENV"; set +a
PY="${PYTHON:-python3}"
exec "$PY" -m streamlit run app.py \
    --server.address 127.0.0.1 --server.port "${PORTA:-8601}" --server.headless true \
    --client.toolbarMode viewer --client.showErrorDetails none --browser.gatherUsageStats false
