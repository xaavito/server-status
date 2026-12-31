import logging
import os
import threading
import time
from collections import deque
from concurrent.futures import ThreadPoolExecutor

from . import actions, checks, system

log = logging.getLogger("serverstatus")


class Collector:
    """Samples the host every few seconds and probes the services in the background; the web layer only reads."""

    def __init__(self, config):
        self.config = config
        cfg = config["monitor"]
        self.cpu = system.CpuSampler()
        self.history = deque(maxlen=int(cfg["history_minutes"] * 60 / cfg["system_seconds"]))
        self.host = system.host_info()
        self.system = None
        self.services = []
        self.sites = []
        self.services_checked = None
        self.updates = None
        self.update = None
        self.unit_cpu = {}
        self.pool = ThreadPoolExecutor(max_workers=8)
        self.stop = threading.Event()

    def start(self):
        for target in (self._system_loop, self._services_loop, self._updates_loop):
            threading.Thread(target=target, name=target.__name__.strip("_"), daemon=True).start()

    def _every(self, seconds, fn):
        while not self.stop.is_set():
            try:
                fn()
            except Exception:
                log.exception("%s failed", fn.__name__)
            self.stop.wait(seconds)

    def _system_loop(self):
        self._every(self.config["monitor"]["system_seconds"], self.sample_system)

    def _services_loop(self):
        self._every(self.config["monitor"]["checks_seconds"], self.check_services)

    def _updates_loop(self):
        # apt-check is slow and the answer changes at most daily
        self._every(self.config["monitor"]["updates_minutes"] * 60, self.check_updates)

    def sample_system(self):
        cpu = self.cpu.percent()
        memory = system.memory()
        self.system = {
            "cpu": cpu, "load": list(os.getloadavg()), "memory": memory,
            "disks": system.disks(self.config["monitor"]["disks"]), "temperatures": system.temperatures(),
            "uptime": system.uptime_seconds(), "failed_units": system.failed_units(),
            "reboot_required": system.reboot_required(),
        }
        self.history.append((round(time.time()), cpu, memory["percent"]))
        self.refresh_update()

    def refresh_update(self):
        was_running = bool(self.update and self.update["running"])
        self.update = actions.update_state()
        if was_running and not self.update["running"]:
            threading.Thread(target=self.check_updates, name="updates-after-run", daemon=True).start()

    def check_services(self):
        specs = self.config["services"]
        units = [s["unit"] for s in specs if s.get("unit")]
        states = checks.unit_states(units)
        probes = [(i, p) for i, s in enumerate(specs) for p in s.get("probes", [])]
        sites = self.config["sites"]
        site_jobs = [self.pool.submit(checks.http, site["url"]) for site in sites]
        results = list(self.pool.map(lambda item: checks.probe(item[1]), probes))
        self.sites = [{"name": site["name"], "url": site["url"], "description": site.get("description", ""),
                       **job.result()} for site, job in zip(sites, site_jobs)]
        self._unit_cpu_percent(states)
        services = []
        for i, spec in enumerate(specs):
            probe_results = [{"label": checks.probe_label(p), **r}
                             for (j, p), r in zip(probes, results) if j == i]
            unit = states.get(spec.get("unit"))
            ok = (unit is None or unit["active"]) and all(r["ok"] for r in probe_results)
            services.append({"name": spec["name"], "description": spec.get("description", ""),
                             "link": spec.get("link"), "unit": spec.get("unit"), "unit_state": unit,
                             "probes": probe_results, "ok": ok})
        self.services, self.services_checked = services, time.time()

    def _unit_cpu_percent(self, states):
        """CPU share of each unit since the previous check, as % of the whole machine (like the CPU tile)."""
        now, cores = time.monotonic(), os.cpu_count() or 1
        for unit, state in states.items():
            last, used = self.unit_cpu.get(unit), state["cpu_ns"]
            state["cpu"] = None
            if last and used is not None and used >= last[1] and now > last[0]:
                state["cpu"] = round(100 * (used - last[1]) / 1e9 / (now - last[0]) / cores, 1)
            self.unit_cpu[unit] = (now, used) if used is not None else None

    def check_updates(self):
        self.updates = system.pending_updates()

    def status(self):
        # A running update is read per request so its log streams faster than the sampling interval
        if self.update and self.update["running"]:
            self.refresh_update()
        limits = self.config["thresholds"]
        problems = [f"{s['name']} down" for s in self.services if not s["ok"]]
        problems += [f"site {s['name']} not answering ({s['detail']})" for s in self.sites if not s["ok"]]
        sysinfo = self.system or {}
        if sysinfo:
            if sysinfo["memory"]["percent"] >= limits["memory_pct"]:
                problems.append(f"memory at {sysinfo['memory']['percent']:.0f}%")
            problems += [f"disk {d['mount']} at {d['percent']:.0f}%" for d in sysinfo["disks"]
                         if d["percent"] >= limits["disk_pct"]]
            problems += [f"{t['label']} at {t['celsius']:.0f} °C" for t in sysinfo["temperatures"]
                         if t["celsius"] >= limits["temperature_c"]]
            problems += [f"failed unit {u}" for u in sysinfo["failed_units"]]
        return {"ok": not problems, "problems": problems, "host": self.host, "system": self.system,
                "services": self.services, "sites": self.sites, "services_checked": self.services_checked,
                "updates": self.updates, "update": self.update, "thresholds": limits,
                "history": list(self.history), "now": time.time()}
