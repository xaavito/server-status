#!/usr/bin/env bash
# Copies the app to the server and (re)installs the systemd service. Usage: deploy/deploy.sh [ssh-host]
set -euo pipefail
HOST="${1:-server}"
DIR=server-status
cd "$(dirname "$0")/.."

rsync -a --delete --exclude .git --exclude config.toml --exclude __pycache__ ./ "$HOST:$DIR/"
ssh "$HOST" "bash -s" <<REMOTE
set -euo pipefail
cd ~/$DIR
# config.toml lives only on the server; created once from the example
[ -f config.toml ] || cp config.example.toml config.toml
sed -e "s|__USER__|\$(whoami)|" -e "s|__DIR__|\$(pwd)|" deploy/server-status.service | sudo tee /etc/systemd/system/server-status.service > /dev/null
sudo systemctl daemon-reload
sudo systemctl enable server-status > /dev/null 2>&1
sudo systemctl restart server-status
sleep 3
systemctl --no-pager --lines=5 status server-status
REMOTE
