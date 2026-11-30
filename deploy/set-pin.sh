#!/usr/bin/env bash
# Sets the PIN that the status page (and netmon, when pointed at the same file) asks for. Run on the server:
#   sudo /opt/server-status/deploy/set-pin.sh
set -euo pipefail
FILE=/etc/server-status/pin_hash
read -rsp "New PIN: " pin; echo
read -rsp "Again: " again; echo
[ "$pin" = "$again" ] || { echo "PINs differ"; exit 1; }
[ ${#pin} -ge 4 ] || { echo "PIN too short (4 characters minimum)"; exit 1; }
hash=$(printf '%s\n' "$pin" | python3 -c 'import sys; sys.path.insert(0, "/opt/server-status"); from serverstatus.auth import hash_pin; print(hash_pin(sys.stdin.readline().rstrip("\n")))')
install -m 0640 -o root -g serverstatus /dev/null "$FILE"
printf '%s\n' "$hash" > "$FILE"
systemctl restart server-status
systemctl is-active --quiet netmon 2>/dev/null && systemctl restart netmon
echo "PIN saved"
