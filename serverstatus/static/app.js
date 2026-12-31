const REFRESH_MS = 5000;
const REFRESH_UPDATING_MS = 1000;
const $ = (id) => document.getElementById(id);

const el = (tag, attrs = {}, ...children) => {
  const node = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (k === "class") node.className = v;
    else node.setAttribute(k, v);
  }
  node.append(...children.filter((c) => c !== null && c !== undefined));
  return node;
};

const bytes = (n) => {
  const units = ["B", "KB", "MB", "GB", "TB"];
  let i = 0;
  while (n >= 1024 && i < units.length - 1) { n /= 1024; i++; }
  return `${n.toFixed(n >= 10 || i === 0 ? 0 : 1)} ${units[i]}`;
};

const duration = (seconds) => {
  const d = Math.floor(seconds / 86400), h = Math.floor((seconds % 86400) / 3600), m = Math.floor((seconds % 3600) / 60);
  return d ? `${d}d ${h}h` : h ? `${h}h ${m}m` : `${m}m`;
};

const ago = (epoch, now) => (epoch ? `${duration(Math.max(0, now - epoch))} ago` : "–");
const level = (pct, warn, bad) => (pct >= bad ? "bad" : pct >= warn ? "warn" : "");

function sparkline(svg, values, color) {
  const w = 300, h = 48;
  if (values.length < 2) { svg.innerHTML = ""; return; }
  const x = (i) => (i / (values.length - 1)) * w;
  const y = (v) => h - 2 - (Math.min(v, 100) / 100) * (h - 4);
  const line = values.map((v, i) => `${i ? "L" : "M"}${x(i).toFixed(1)},${y(v).toFixed(1)}`).join("");
  svg.innerHTML = `<path class="area" fill="${color}" d="${line}L${w},${h}L0,${h}Z"/>` +
    `<path class="line" stroke="${color}" d="${line}"/>`;
}

function render(s) {
  const sys = s.system;
  $("hostname").textContent = s.host.hostname;
  document.title = `${s.ok ? "" : "⚠ "}${s.host.hostname} status`;
  $("state").replaceChildren(el("span", { class: `dot ${s.ok ? "ok" : "bad"}` }), s.ok ? "OK" : "Problems");
  $("updated").textContent = `updated ${new Date(s.now * 1000).toLocaleTimeString()}`;
  $("version").textContent = s.version ? `v${s.version}` : "";
  $("headline").textContent = s.ok ? "Everything is running" : `${s.problems.length} problem${s.problems.length > 1 ? "s" : ""}`;
  $("problems").replaceChildren(...s.problems.map((p) => el("li", {}, p)));

  const host = [["OS", s.host.os], ["Kernel", s.host.kernel], ["CPU", `${s.host.cpu} (${s.host.cores} threads)`]];
  if (sys) host.push(["Uptime", duration(sys.uptime)]);
  const running = Boolean(s.update?.running);
  if (s.updates || s.actions) {
    const text = running ? "updating…" : s.updates ? `${s.updates.updates} pending (${s.updates.security} security)` : "unknown";
    const button = s.actions ? el("button", { class: "action small", id: "update-btn" }, running ? "Running…" : "Update") : null;
    if (button) {
      button.disabled = running;
      button.addEventListener("click", () => act("update", "Update all packages?",
        "Runs apt full-upgrade (keeping current config files) and refreshes snaps. Services restart if their packages change."));
    }
    host.push(["Updates", el("span", {}, text, button)]);
  }
  if (sys?.reboot_required) host.push(["Reboot", "required (unattended upgrades reboot at night)"]);
  $("host").replaceChildren(...host.flatMap(([k, v]) => [el("dt", {}, k), el("dd", {}, v)]));
  $("reboot-btn").hidden = !s.actions;
  renderUpdate(s.update, s.now);

  if (sys) {
    const css = getComputedStyle(document.documentElement);
    $("cpu").textContent = sys.cpu.toFixed(0);
    $("load").textContent = `load ${sys.load.map((l) => l.toFixed(2)).join(" ")}`;
    $("mem").textContent = sys.memory.percent.toFixed(0);
    $("mem-detail").textContent = `${bytes(sys.memory.used)} of ${bytes(sys.memory.total)}` +
      (sys.memory.swap_used ? ` · swap ${bytes(sys.memory.swap_used)}` : "");
    sparkline($("cpu-spark"), s.history.map((h) => h[1]), css.getPropertyValue("--series-1"));
    sparkline($("mem-spark"), s.history.map((h) => h[2]), css.getPropertyValue("--series-2"));

    $("disks").replaceChildren(...sys.disks.map((d) => el("div", {},
      el("div", { class: "bar-label" }, el("span", {}, d.mount),
        el("span", { class: "muted" }, `${bytes(d.used)} of ${bytes(d.total)} · ${d.percent.toFixed(0)}%`)),
      el("div", { class: "bar" }, el("span", { class: level(d.percent, 70, 85), style: `width:${d.percent}%` })))));

    $("temps").replaceChildren(...(sys.temperatures.length ? sys.temperatures.map((t) => el("div", { class: "temp" },
      el("div", { class: "muted" }, t.label), el("div", { class: "value" }, `${t.celsius.toFixed(0)}°`)))
      : [el("span", { class: "muted" }, "no sensors")]));
  }

  $("sites").replaceChildren(...s.sites.map((site) => el("li", {},
    el("span", { class: `dot ${site.ok ? "ok" : "bad"}` }),
    el("div", {},
      el("a", { class: "name", href: site.url }, site.name),
      el("div", { class: "desc" }, site.description || site.url.split("://")[1].replace(/\/$/, ""))),
    el("div", { class: "probes" }, el("span", { class: "chip", title: site.url },
      el("span", { class: `dot ${site.ok ? "ok" : "bad"}` }), site.detail,
      site.ok && site.ms !== null ? el("span", { class: "muted" }, `${site.ms.toFixed(0)} ms`) : null)))));

  $("checked").textContent = s.services_checked ? `checked ${ago(s.services_checked, s.now)}` : "checking…";
  $("services").replaceChildren(...s.services.map((svc) => el("li", {},
    el("span", { class: `dot ${svc.ok ? "ok" : "bad"}` }),
    el("div", {},
      svc.link ? el("a", { class: "name", href: svc.link }, svc.name) : el("span", { class: "name" }, svc.name),
      el("div", { class: "desc" }, svc.description),
      svc.unit_state ? el("div", { class: "unit-state" },
        `${svc.unit}: ${svc.unit_state.state}` + (svc.unit_state.active && svc.unit_state.since ? ` · up ${duration(s.now - svc.unit_state.since)}` : "")) : null,
      usage(svc.unit_state)),
    el("div", { class: "probes" }, ...svc.probes.map((p) => el("span", { class: "chip", title: p.detail },
      el("span", { class: `dot ${p.ok ? "ok" : "bad"}` }), p.label, p.ok && p.ms !== null ? el("span", { class: "muted" }, `${p.ms.toFixed(0)} ms`) : null))))));
}

function usage(unit) {
  if (!unit?.active) return null;
  const parts = [];
  if (unit.cpu !== null && unit.cpu !== undefined) parts.push(`CPU ${unit.cpu < 0.1 && unit.cpu > 0 ? "<0.1" : unit.cpu.toFixed(1)}%`);
  if (unit.memory !== null && unit.memory !== undefined) parts.push(`RAM ${bytes(unit.memory)}`);
  return parts.length ? el("div", { class: "usage" }, parts.join(" · ")) : null;
}

// Shows the last update run while it runs and for a day after it ends
function renderUpdate(update, now) {
  const recent = update && (update.running || (update.finished && now - update.finished < 86400));
  $("update-panel").hidden = !recent;
  if (!recent) return;
  const ok = update.result === "success";
  $("update-summary").replaceChildren(el("span", { class: `dot ${update.running ? "warn" : ok ? "ok" : "bad"}` }), " ",
    update.running ? `Update running since ${ago(update.started, now)}`
      : `Last update ${ok ? "finished" : "failed"} ${ago(update.finished, now)}`);
  const log = $("update-log");
  const atBottom = log.scrollTop + log.clientHeight >= log.scrollHeight - 4;
  log.textContent = update.log.join("\n");
  if (atBottom) log.scrollTop = log.scrollHeight;
}

const ACTIONS = {
  update: { button: "Update", done: "Update started. Progress shows under the status." },
  reboot: { button: "Restart", done: "Restarting. The page comes back in about a minute; DNS is down meanwhile." },
};

// PIN dialog; the request carries a custom header so only this page can make it
function act(action, title, text) {
  const dialog = $("confirm"), form = dialog.querySelector("form"), pin = $("confirm-pin"), error = $("confirm-error");
  $("confirm-title").textContent = title;
  $("confirm-text").textContent = text;
  $("confirm-ok").textContent = ACTIONS[action].button;
  pin.value = "";
  error.textContent = "";
  form.onsubmit = async (event) => {
    event.preventDefault();
    $("confirm-ok").disabled = true;
    try {
      const response = await fetch(`api/actions/${action}`, {
        method: "POST",
        headers: { "Content-Type": "application/json", "X-Requested-By": "server-status" },
        body: JSON.stringify({ pin: pin.value }),
      });
      const result = await response.json();
      if (!response.ok) { error.textContent = result.error || `HTTP ${response.status}`; pin.select(); return; }
      dialog.close();
      $("updated").textContent = ACTIONS[action].done;
      if (action === "update") showUpdateStarting();
      refresh();
    } catch (e) {
      error.textContent = `Request failed: ${e.message}`;
    } finally {
      $("confirm-ok").disabled = false;
    }
  };
  dialog.showModal();
  pin.focus();
}

// Feedback right away, before the first status that sees the unit running
function showUpdateStarting() {
  $("update-panel").hidden = false;
  $("update-summary").replaceChildren(el("span", { class: "dot warn" }), " Starting update…");
  $("update-log").textContent = "";
  const button = $("update-btn");
  if (button) { button.disabled = true; button.textContent = "Running…"; }
  updating = true;
  schedule();
}

$("confirm-cancel").addEventListener("click", () => $("confirm").close());

$("reboot-btn").addEventListener("click", () => act("reboot", "Restart the server?",
  "The house has no DNS for about a minute while it restarts. Every service comes back on its own."));

let updating = false, timer = null;

// Polls every second while an update runs, so its log streams; every 5 s otherwise
function schedule() {
  clearTimeout(timer);
  timer = setTimeout(refresh, updating ? REFRESH_UPDATING_MS : REFRESH_MS);
}

async function refresh() {
  try {
    const response = await fetch("api/status", { cache: "no-store" });
    const status = await response.json();
    updating = Boolean(status.update?.running);
    render(status);
  } catch (e) {
    $("state").replaceChildren(el("span", { class: "dot warn" }), "Unreachable");
    $("updated").textContent = `last error ${new Date().toLocaleTimeString()}`;
  } finally {
    schedule();
  }
}

refresh();
