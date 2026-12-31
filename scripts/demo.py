"""Serves the real status page over a made-up server, for screenshots and trying the UI on any OS.

Nothing is read from this machine and the action buttons do nothing. Usage: python3 scripts/demo.py [port] (default 8091)
"""
import math
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from serverstatus import __main__ as app  # noqa: E402

GB = 1024**3


class DemoCollector:
    def __init__(self):
        self.started = time.time()
        self.update = {"running": False, "result": "", "started": None, "finished": None, "log": []}

    def status(self):
        now = time.time()
        history = [[round(now - (360 - i) * 10), round(8 + 6 * math.sin(i / 25) + (i % 7), 1),
                    round(41 + 3 * math.sin(i / 60), 1)] for i in range(360)]
        unit = lambda mem, cpu, days: {"active": True, "state": "active", "since": round(now - days * 86400),  # noqa: E731
                                       "memory": mem, "cpu_ns": 0, "cpu": cpu}
        probe = lambda label, ms, detail: {"label": label, "ok": True, "ms": ms, "detail": detail}  # noqa: E731
        services = [
            {"name": "Pi-hole", "description": "DNS and ad blocking for the house", "link": "http://pihole.lan/admin",
             "unit": "pihole-FTL.service", "unit_state": unit(95 * 1024**2, 0.4, 12),
             "probes": [probe("DNS", 1.8, "example.com"), probe("HTTP", 6.2, "200")], "ok": True},
            {"name": "Home Assistant", "description": "Home automation", "link": "http://home.lan",
             "unit": "docker.service", "unit_state": unit(612 * 1024**2, 2.1, 12),
             "probes": [probe("HTTP", 24.0, "200")], "ok": True},
            {"name": "Mosquitto", "description": "MQTT broker for the devices", "link": "",
             "unit": "mosquitto.service", "unit_state": unit(9 * 1024**2, 0.1, 30),
             "probes": [probe("TCP 1883", 0.6, "open")], "ok": True},
            {"name": "net-monitor", "description": "Internet health dashboard", "link": "http://netmon.lan",
             "unit": "netmon.service", "unit_state": unit(48 * 1024**2, 0.8, 1),
             "probes": [probe("HTTP", 4.1, "200")], "ok": True},
            {"name": "Backups", "description": "Nightly copy to the external disk", "link": "",
             "unit": "backup.service", "unit_state": {"active": False, "state": "failed", "since": 0, "memory": 0,
                                                      "cpu_ns": 0, "cpu": 0.0},
             "probes": [], "ok": False},
        ]
        sites = [
            {"name": "Personal site", "url": "https://example.com", "description": "through the tunnel",
             "ok": True, "ms": 182.0, "detail": "200"},
            {"name": "Status page", "url": "http://status.lan", "description": "this page, by its LAN name",
             "ok": True, "ms": 3.1, "detail": "200"},
        ]
        return {
            "ok": False,
            "problems": ["Backups: backup.service is failed", "1 failed systemd unit"],
            "host": {"hostname": "homeserver", "os": "Ubuntu 26.04 LTS", "kernel": "7.0.0-generic",
                     "cpu": "AMD Ryzen 5 5560U", "cores": 12},
            "system": {
                "cpu": history[-1][1], "load": [0.42, 0.51, 0.47],
                "memory": {"total": 16 * GB, "used": round(6.6 * GB), "percent": history[-1][2],
                           "swap_total": 4 * GB, "swap_used": round(0.1 * GB)},
                "disks": [{"mount": "/", "total": 475 * GB, "used": 118 * GB, "percent": 24.8},
                          {"mount": "/mnt/backup", "total": 931 * GB, "used": 702 * GB, "percent": 75.4}],
                "temperatures": [{"label": "CPU", "celsius": 47.5}, {"label": "NVMe", "celsius": 39.9}],
                "uptime": 12 * 86400 + 5 * 3600, "failed_units": ["backup.service"], "reboot_required": True,
            },
            "services": services,
            "sites": sites,
            "services_checked": now - 12,
            "updates": {"updates": 7, "security": 2, "checked": now - 1800},
            "thresholds": {"memory_pct": 90, "disk_pct": 85, "temperature_c": 85},
            "update": self.update,
            "history": history,
            "now": now,
        }


def main():
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8091
    config = {**app.DEFAULTS, "web": {"host": "127.0.0.1", "port": port}}
    print(f"demo status page on http://127.0.0.1:{port}", flush=True)
    app.serve(config, DemoCollector())


if __name__ == "__main__":
    main()
