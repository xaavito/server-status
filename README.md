# server-status

Status page for a small home server: CPU, memory, disks, temperatures, uptime, pending updates, and the
state of each exposed service (its systemd unit plus TCP / HTTP / DNS probes), and every published site
checked by the address people use (public domain or LAN name), so DNS, nginx and the tunnel are on the path.
LAN only. The page reads like a checklist: a verdict on top, then one row per meter with a traffic light (yellow
15 points or 15 °C before the configured limit, red at it), services and sites folded into one row with their own
light, and maintenance (updates, failed units). It follows the system's dark or light theme, and on a phone each row
puts its gauge under the name.

Pure Python 3.11+ standard library, no dependencies. Linux only (reads `/proc`, `/sys` and `systemctl`).

<img src="docs/screenshots/status.png" alt="Status page" width="640"> <img src="docs/screenshots/status-phone.png" alt="Status page on a phone" width="200">

The screenshot shows a made-up server from `scripts/demo.py`, which serves the real page over fake data on any OS;
`scripts/screenshots.sh` regenerates it and the architecture image. The running version shows at the bottom of the
page, and [CHANGELOG.md](CHANGELOG.md) lists what each one added.

### Previous layout

Up to 0.3.1 the page had cards (CPU and memory with sparklines, disks, temperatures) and separate Sites and Services
lists. It is tagged `classic-ui`; to go back to it, restore only the page (the API still serves what it needs):

```sh
git checkout classic-ui -- serverstatus/static && deploy/deploy.sh
```

## Architecture

[![Architecture](docs/architecture.png)](docs/architecture.html)

[The architecture page](docs/architecture.html) also walks through how a problem shows up, the update and the restart.

## Run

```bash
cp config.example.toml config.toml   # list your [[services]] and [[sites]] there
python3 -m serverstatus -c config.toml
```

The page is on `http://127.0.0.1:8090`. Host metrics refresh every 5 s, service probes every 30 s and
`apt-check` (Ubuntu) every hour.

- `GET /api/status`: everything the page shows, as JSON.
- `GET /healthz`: `200` when there are no problems, `503` with the list otherwise. Meant for an external
  heartbeat (healthchecks.io, Uptime Kuma).

A problem is a service whose unit is not active or whose probe fails, a site that does not answer, a failed systemd unit, or memory,
disk or temperature above the `[thresholds]`.

Each service also shows its CPU share and memory, from systemd's own accounting (`CPUUsageNSec`,
`MemoryCurrent`).

## Update and Restart buttons

With `[actions] pin_file` set, the page shows an **Update** button next to the pending updates (runs
`apt-get full-upgrade` keeping current config files, then `snap refresh`, as the `server-status-update`
unit; its log streams to the page, refreshed every second while it runs) and a **Restart server** button. There is no shutdown button on purpose:
a box without power-restore stays off until someone presses its button.

Both ask for a PIN. Set it on the server with `sudo /opt/server-status/deploy/set-pin.sh`, which stores a
PBKDF2 hash in `/etc/server-status/pin_hash`. Five wrong PINs lock the actions for five minutes.

Requests are accepted only from the page itself: they need a custom header (other sites can't send it
without a CORS preflight, which the app never grants), a matching `Origin`, and a LAN-only host name (IP,
`localhost`, a single label or `*.lan`), which also blocks DNS rebinding. The app runs as the system user
`serverstatus`, whose only root rights are the two commands in `deploy/sudoers`.

[net-monitor](https://github.com/xaavito/net-monitor) can point its `[web] pin_file` at the same hash, so
its "Reboot modem" button asks for the same PIN.

## Deploy to the server

```bash
deploy/deploy.sh          # ssh host "server" by default
```

Installs the code in `/opt/server-status`, the config in `/etc/server-status/config.toml` (created from
the example only the first time, never overwritten), the `serverstatus` user, its sudoers rule and both
systemd units, then restarts the service.

The app listens on localhost only; nginx publishes it by name on port 80. Add the block in
`deploy/nginx-server-status.conf` to the nginx site, and point the names at the server in the LAN DNS
(on Pi-hole: a local DNS record for `server.lan` and a CNAME `status.lan` → `server.lan`).

Logs: `journalctl -u server-status -f`.

## License

MIT.
