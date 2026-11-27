import argparse
import json
import logging
import mimetypes
import tomllib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

from .collector import Collector

STATIC = Path(__file__).parent / "static"
DEFAULTS = {
    "web": {"host": "127.0.0.1", "port": 8090},
    "monitor": {"system_seconds": 5, "checks_seconds": 30, "updates_minutes": 60, "history_minutes": 60,
                "disks": ["/"]},
    "thresholds": {"memory_pct": 90, "disk_pct": 85, "temperature_c": 85},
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
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            path = urlparse(self.path).path
            if path == "/api/status":
                return self._json(collector.status())
            if path == "/healthz":
                # For an external heartbeat: 503 whenever the page would show a problem
                status = collector.status()
                return self._json({"ok": status["ok"], "problems": status["problems"]}, 200 if status["ok"] else 503)
            file = (STATIC / (path.lstrip("/") or "index.html")).resolve()
            if not file.is_relative_to(STATIC.resolve()) or not file.is_file():
                return self._json({"error": "not found"}, 404)
            self._send(file.read_bytes(), mimetypes.guess_type(file.name)[0] or "application/octet-stream")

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
    logging.getLogger("serverstatus").info("listening on %s:%s", config["web"]["host"], config["web"]["port"])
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
