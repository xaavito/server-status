import argparse
import json
import logging
import mimetypes
import tomllib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

from . import __version__, actions
from .auth import Guard
from .collector import Collector

STATIC = Path(__file__).parent / "static"
log = logging.getLogger("serverstatus")
DEFAULTS = {
    "web": {"host": "127.0.0.1", "port": 8090},
    "monitor": {"system_seconds": 5, "checks_seconds": 30, "updates_minutes": 60, "history_minutes": 60,
                "disks": ["/"]},
    "thresholds": {"memory_pct": 90, "disk_pct": 85, "temperature_c": 85},
    "actions": {"pin_file": ""},
    "services": [],
    "sites": [],
}


def load_config(path):
    with open(path, "rb") as f:
        user = tomllib.load(f)
    config = {key: (value | user.get(key, {})) if isinstance(value, dict) else user.get(key, value)
              for key, value in DEFAULTS.items()}
    return config


def serve(config, collector):
    # Update and reboot run as root, so they stay off until a PIN file is configured
    guard = Guard(config["actions"]["pin_file"], "server-status")
    actions_enabled = guard.pin_required()

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            path = urlparse(self.path).path
            if path == "/api/status":
                return self._json({**collector.status(), "actions": actions_enabled, "version": __version__})
            if path == "/healthz":
                # For an external heartbeat: 503 whenever the page would show a problem
                status = collector.status()
                return self._json({"ok": status["ok"], "problems": status["problems"]}, 200 if status["ok"] else 503)
            file = (STATIC / (path.lstrip("/") or "index.html")).resolve()
            if not file.is_relative_to(STATIC.resolve()) or not file.is_file():
                return self._json({"error": "not found"}, 404)
            self._send(file.read_bytes(), mimetypes.guess_type(file.name)[0] or "application/octet-stream")

        def do_POST(self):
            path = urlparse(self.path).path
            if path not in ("/api/actions/update", "/api/actions/reboot"):
                return self._json({"error": "not found"}, 404)
            if not actions_enabled:
                return self._json({"error": "actions are disabled: no pin_file in the config"}, 403)
            if self.headers.get("Content-Type", "").split(";")[0] != "application/json":
                return self._json({"error": "JSON body expected"}, 415)
            try:
                body = json.loads(self.rfile.read(min(int(self.headers.get("Content-Length") or 0), 4096)) or b"{}")
            except ValueError:
                return self._json({"error": "bad JSON"}, 400)
            ok, code, error = guard.check(self.headers, body.get("pin"))
            if not ok:
                log.warning("%s refused from %s: %s", path, self._client(), error)
                return self._json({"error": error}, code)
            log.warning("%s accepted from %s", path, self._client())
            if path == "/api/actions/update":
                if collector.update and collector.update["running"]:
                    return self._json({"error": "an update is already running"}, 409)
                try:
                    actions.start_update()
                    collector.refresh_update()
                except Exception as e:
                    return self._json({"error": f"could not start the update: {getattr(e, 'stderr', '') or e}"}, 500)
                return self._json({"ok": True})
            actions.reboot()
            return self._json({"ok": True})

        def _client(self):
            return self.headers.get("X-Real-IP") or self.client_address[0]

        def _json(self, payload, code=200):
            self._send(json.dumps(payload).encode(), "application/json", code)

        def _send(self, body, content_type, code=200):
            self.send_response(code)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args):
            pass

    server = ThreadingHTTPServer((config["web"]["host"], config["web"]["port"]), Handler)
    log.info("listening on %s:%s", config["web"]["host"], config["web"]["port"])
    server.serve_forever()


def main():
    parser = argparse.ArgumentParser(prog="serverstatus", description="Home server status page")
    parser.add_argument("-c", "--config", default="config.toml")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    config = load_config(args.config)
    collector = Collector(config)
    collector.start()
    serve(config, collector)


if __name__ == "__main__":
    main()
