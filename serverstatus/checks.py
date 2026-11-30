import random
import socket
import ssl
import struct
import subprocess
import time
import urllib.request

USER_AGENT = "server-status/1.0"
# One shared context: a new one per request leaks ~0.7 MB each through urlopen (seen on Python 3.14 / OpenSSL 3.5)
SSL_CONTEXT = ssl.create_default_context()


def unit_states(units):
    """systemd state of each unit: {unit: {"active": bool, "state": "active (running)", "since": epoch}}."""
    if not units:
        return {}
    out = subprocess.run(["systemctl", "show", "--timestamp=unix", "-p",
                          "Id,ActiveState,SubState,ActiveEnterTimestamp,MemoryCurrent,CPUUsageNSec", *units],
                         capture_output=True, text=True).stdout
    number = lambda value: int(value) if value.isdigit() else None  # "[not set]" when accounting is off
    states = {}
    # One block per unit, in order, separated by a blank line
    for unit, block in zip(units, out.strip().split("\n\n")):
        props = dict(line.split("=", 1) for line in block.splitlines() if "=" in line)
        states[unit] = {"active": props.get("ActiveState") == "active",
                        "state": f"{props.get('ActiveState', '?')} ({props.get('SubState', '?')})",
                        "since": number(props.get("ActiveEnterTimestamp", "").lstrip("@")),
                        "memory": number(props.get("MemoryCurrent", "")),
                        "cpu_ns": number(props.get("CPUUsageNSec", ""))}
    return states


def _result(ok, start, detail=""):
    return {"ok": ok, "ms": round((time.perf_counter() - start) * 1000, 1) if ok else None, "detail": detail}


def tcp(host, port, timeout=3):
    start = time.perf_counter()
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return _result(True, start, f"{host}:{port} open")
    except OSError as e:
        return _result(False, start, f"{host}:{port} {e or 'timeout'}")


def http(url, timeout=8):
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    start = time.perf_counter()
    try:
        with urllib.request.urlopen(request, timeout=timeout, context=SSL_CONTEXT) as response:
            response.read(65536)
            return _result(response.status < 400, start, f"HTTP {response.status}")
    except urllib.error.HTTPError as e:
        e.close()
        return _result(False, start, f"HTTP {e.code}")
    except Exception as e:
        return _result(False, start, str(getattr(e, "reason", e))[:150])


def dns(host, name, timeout=3):
    query_id = random.randint(0, 0xFFFF)
    packet = struct.pack(">HHHHHH", query_id, 0x0100, 1, 0, 0, 0)
    packet += b"".join(bytes([len(p)]) + p.encode() for p in name.split(".")) + b"\x00" + struct.pack(">HH", 1, 1)
    start = time.perf_counter()
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        sock.settimeout(timeout)
        try:
            sock.sendto(packet, (host, 53))
            while True:
                data, _ = sock.recvfrom(4096)
                if len(data) >= 12 and struct.unpack(">H", data[:2])[0] == query_id:
                    break
        except OSError as e:
            return _result(False, start, f"{name}: {e or 'timeout'}")
    flags, _, answers = struct.unpack(">HHH", data[2:8])
    ok = flags & 0x0F == 0 and answers > 0
    return _result(ok, start, name if ok else f"{name}: rcode={flags & 0x0F}")


def probe(spec):
    kind = spec["type"]
    if kind == "tcp":
        return tcp(spec.get("host", "127.0.0.1"), spec["port"])
    if kind == "http":
        return http(spec["url"])
    if kind == "dns":
        return dns(spec.get("host", "127.0.0.1"), spec.get("name", "google.com"))
    return {"ok": False, "ms": None, "detail": f"unknown probe type {kind!r}"}


def probe_label(spec):
    if spec["type"] == "tcp":
        return f"TCP {spec['port']}"
    if spec["type"] == "dns":
        return f"DNS {spec.get('name', 'google.com')}"
    return spec["url"].split("://", 1)[-1].rstrip("/")
