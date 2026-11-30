#!/usr/bin/env bash
# Installs or updates the app on the server. Usage: deploy/deploy.sh [ssh-host]
#   code   -> /opt/server-status (root-owned)
#   config -> /etc/server-status/config.toml (created from the example once, never overwritten)
#   runs as the system user "serverstatus", whose only root rights are in deploy/sudoers
set -euo pipefail
HOST="${1:-server}"
cd "$(dirname "$0")/.."

rsync -a --delete --exclude .git --exclude config.toml --exclude __pycache__ ./ "$HOST:/tmp/server-status-deploy/"
ssh "$HOST" "bash -s" <<'REMOTE'
set -euo pipefail
SRC=/tmp/server-status-deploy
id serverstatus >/dev/null 2>&1 || sudo useradd --system --no-create-home --shell /usr/sbin/nologin serverstatus
sudo rsync -a --delete --chown=root:root "$SRC/" /opt/server-status/
sudo install -d -m 0750 -o root -g serverstatus /etc/server-status
if [ ! -f /etc/server-status/config.toml ]; then
  # Earlier versions kept the config next to the code in the home directory
  if [ -f ~/server-status/config.toml ]; then sudo cp ~/server-status/config.toml /etc/server-status/config.toml
  else sudo cp "$SRC/config.example.toml" /etc/server-status/config.toml; fi
fi
sudo chown root:serverstatus /etc/server-status/config.toml && sudo chmod 0640 /etc/server-status/config.toml
sudo install -m 0440 -o root -g root "$SRC/deploy/sudoers" /tmp/server-status.sudoers
sudo visudo -cf /tmp/server-status.sudoers >/dev/null && sudo mv /tmp/server-status.sudoers /etc/sudoers.d/server-status
sudo install -m 0644 "$SRC/deploy/server-status.service" "$SRC/deploy/server-status-update.service" /etc/systemd/system/
rm -rf "$SRC"
sudo systemctl daemon-reload
sudo systemctl enable server-status >/dev/null 2>&1
sudo systemctl restart server-status
sleep 3
systemctl --no-pager --lines=5 status server-status
REMOTE
