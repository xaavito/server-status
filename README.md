# server-status

Status page for a small home server: CPU, memory, disks, temperatures, uptime, pending updates, and the
state of each exposed service (its systemd unit plus TCP / HTTP / DNS probes), and every published site
checked by the address people use (public domain or LAN name), so DNS, nginx and the tunnel are on the path.
LAN only.

Pure Python 3.11+ standard library, no dependencies. Linux only (reads `/proc`, `/sys` and `systemctl`).

## Run

```bash
cp config.example.toml config.toml   # list your services there
python3 -m serverstatus -c config.toml
```

The page is on `http://127.0.0.1:8090`. Host metrics refresh every 5 s, service probes every 30 s and
`apt-check` (Ubuntu) every hour.

- `GET /api/status`: everything the page shows, as JSON.
- `GET /healthz`: `200` when there are no problems, `503` with the list otherwise. Meant for an external
  heartbeat (healthchecks.io, Uptime Kuma).

A problem is a service whose unit is not active or whose probe fails, a site that does not answer, a failed systemd unit, or memory,
disk or temperature above the `[thresholds]`.

## Deploy to the server

```bash
deploy/deploy.sh          # ssh host "server" by default
```

Copies the app with rsync and installs/restarts the `server-status` systemd service. `config.toml` is
created on the server from the example only the first time and never overwritten.

The app listens on localhost only; nginx publishes it by name on port 80. Add the block in
`deploy/nginx-server-status.conf` to the nginx site, and point the names at the server in the LAN DNS
(on Pi-hole: a local DNS record for `server.lan` and a CNAME `status.lan` → `server.lan`).

Logs: `journalctl -u server-status -f`.
