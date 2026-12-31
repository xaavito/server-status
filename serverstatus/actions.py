import subprocess
import threading
import time
from pathlib import Path

# Both commands are the only ones the service user may run as root (deploy/sudoers)
UPDATE_UNIT = "server-status-update.service"
UPDATE_LOG = Path("/var/log/server-status-update.log")
SYSTEMCTL = "/usr/bin/systemctl"


def update_state():
    out = subprocess.run([SYSTEMCTL, "show", "--timestamp=unix", "-p",
                          "ActiveState,Job,Result,ExecMainStartTimestamp,ExecMainExitTimestamp", UPDATE_UNIT],
                         capture_output=True, text=True).stdout
    props = dict(line.split("=", 1) for line in out.splitlines() if "=" in line)
    stamp = lambda key: int(props[key].lstrip("@")) if props.get(key, "").lstrip("@").isdigit() else None
    # Job is set while the start is still queued, before ActiveState moves
    running = props.get("ActiveState") in ("active", "activating") or bool(props.get("Job"))
    return {"running": running, "result": None if running else props.get("Result"),
            "started": stamp("ExecMainStartTimestamp"), "finished": None if running else stamp("ExecMainExitTimestamp"),
            "log": log_tail()}


def log_tail(lines=15):
    try:
        return UPDATE_LOG.read_text(errors="replace").splitlines()[-lines:]
    except OSError:
        return []


def start_update():
    subprocess.run(["sudo", "-n", SYSTEMCTL, "start", "--no-block", UPDATE_UNIT],
                   capture_output=True, text=True, check=True, timeout=15)


def reboot(delay=2):
    # Delayed so the HTTP answer reaches the browser first
    def run():
        time.sleep(delay)
        subprocess.run(["sudo", "-n", SYSTEMCTL, "reboot"], capture_output=True)
    threading.Thread(target=run, name="reboot", daemon=True).start()
