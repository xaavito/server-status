import os
import shutil
import subprocess
import time
from pathlib import Path

HWMON_LABELS = {"k10temp": "CPU", "coretemp": "CPU", "cpu_thermal": "CPU", "nvme": "SSD", "amdgpu": "GPU"}


class CpuSampler:
    """CPU busy % between consecutive calls, from /proc/stat."""

    def __init__(self):
        self.last = self._read()

    @staticmethod
    def _read():
        fields = [int(v) for v in Path("/proc/stat").read_text().split("\n", 1)[0].split()[1:]]
        idle = fields[3] + fields[4]  # idle + iowait
        return sum(fields), idle

    def percent(self):
        total, idle = self._read()
        d_total, d_idle = total - self.last[0], idle - self.last[1]
        self.last = (total, idle)
        return 0.0 if d_total <= 0 else round(100 * (d_total - d_idle) / d_total, 1)


def memory():
    info = {}
    for line in Path("/proc/meminfo").read_text().splitlines():
        key, value = line.split(":", 1)
        info[key] = int(value.split()[0]) * 1024
    total, available = info["MemTotal"], info["MemAvailable"]
    swap_used = info["SwapTotal"] - info["SwapFree"]
    return {"total": total, "used": total - available, "percent": round(100 * (total - available) / total, 1),
            "swap_total": info["SwapTotal"], "swap_used": swap_used}


def disks(mounts):
    result = []
    for mount in mounts:
        try:
            usage = shutil.disk_usage(mount)
        except OSError:
            continue
        result.append({"mount": mount, "total": usage.total, "used": usage.used,
                       "percent": round(100 * usage.used / usage.total, 1)})
    return result


def temperatures():
    result = []
    for hwmon in sorted(Path("/sys/class/hwmon").glob("hwmon*")):
        try:
            name = (hwmon / "name").read_text().strip()
            label = HWMON_LABELS.get(name)
            if label:
                result.append({"label": label, "celsius": int((hwmon / "temp1_input").read_text()) / 1000})
        except (OSError, ValueError):
            continue
    return result


def uptime_seconds():
    return float(Path("/proc/uptime").read_text().split()[0])


def host_info():
    os_name = ""
    for line in Path("/etc/os-release").read_text().splitlines():
        if line.startswith("PRETTY_NAME="):
            os_name = line.split("=", 1)[1].strip('"')
    cpu = next((line.split(":", 1)[1].strip() for line in Path("/proc/cpuinfo").read_text().splitlines()
                if line.startswith("model name")), "")
    return {"hostname": os.uname().nodename, "os": os_name, "kernel": os.uname().release,
            "cpu": cpu, "cores": os.cpu_count()}


def failed_units():
    out = subprocess.run(["systemctl", "--failed", "--no-legend", "--plain"], capture_output=True, text=True).stdout
    return [line.split()[0] for line in out.splitlines() if line.strip()]


def reboot_required():
    return Path("/var/run/reboot-required").exists()


def pending_updates():
    """(updates, security updates), or None where Ubuntu's apt-check is missing."""
    checker = Path("/usr/lib/update-notifier/apt-check")
    if not checker.exists():
        return None
    # apt-check prints "updates;security" on stderr
    out = subprocess.run([str(checker)], capture_output=True, text=True, timeout=120).stderr.strip()
    try:
        updates, security = (int(v) for v in out.split(";")[:2])
    except ValueError:
        return None
    return {"updates": updates, "security": security, "checked": time.time()}
