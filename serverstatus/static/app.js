const REFRESH_MS = 5000;
const REFRESH_UPDATING_MS = 1000;
const $ = (id) => document.getElementById(id);

const el = (tag, attrs = {}, ...children) => {
  const node = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (k === "class") node.className = v;
    else node.setAttribute(k, v);
  }
  node.append(...children.filter((c) => c !== null && c !== undefined && c !== false));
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

const stamp = (epoch) => new Date(epoch * 1000).toLocaleString([], { month: "short", day: "numeric", hour: "2-digit", minute: "2-digit", second: "2-digit" });
const STATE_LABELS = { ok: "Online", warn: "Warnings", bad: "Problems", stale: "Unreachable" };

function setState(lvl, title = "") {
  $("state").className = `state s-${lvl}`;
  $("state").textContent = STATE_LABELS[lvl];
  $("state").title = title;
}

const ago = (epoch, now) => (epoch ? `${duration(Math.max(0, now - epoch))} ago` : "–");

const RANK = { ok: 0, warn: 1, bad: 2 };
const worst = (levels) => levels.reduce((a, b) => (RANK[b] > RANK[a] ? b : a), "ok");
// Yellow starts 15 points (or 15 °C) before the configured limit, red at the limit
const level = (value, limit) => (value >= limit ? "bad" : value >= limit - 15 ? "warn" : "ok");
const CPU_LIMIT = 90;

function sparkline(values, cls) {
  const w = 300, h = 24;
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  svg.setAttribute("viewBox", `0 0 ${w} ${h}`);
  svg.setAttribute("preserveAspectRatio", "none");
  svg.setAttribute("class", `spark ${cls}`);
  if (values.length < 2) return svg;
  const x = (i) => (i / (values.length - 1)) * w;
  const y = (v) => h - 1 - (Math.min(v, 100) / 100) * (h - 2);
  const line = values.map((v, i) => `${i ? "L" : "M"}${x(i).toFixed(1)},${y(v).toFixed(1)}`).join("");
  svg.innerHTML = `<path class="area" d="${line}L${w},${h}L0,${h}Z"/><path class="line" d="${line}"/>`;
  return svg;
}

// One checklist row: light, name, gauge or sparkline with a hint, value
function row(lvl, name, hint, value, { pct = null, spark = null } = {}) {
  const graphic = spark ? sparkline(spark, lvl)
    : pct !== null ? el("div", { class: "gauge" }, el("span", { class: lvl, style: `width:${Math.min(Math.max(pct, 0), 100)}%` }))
      : null;
  return el("div", { class: "r" },
    el("span", { class: `dot lg ${lvl}` }),
    el("span", { class: "k" }, name),
    el("div", { class: "mid" }, graphic, hint ? el("span", { class: "hint" }, hint) : null),
    el("span", { class: `v ${lvl}` }, value));
}

function meters(s) {
  const sys = s.system, t = s.thresholds;
  return [
    { name: "CPU", value: sys.cpu, unit: "%", lvl: level(sys.cpu, CPU_LIMIT), spark: s.history.map((h) => h[1]),
      hint: `${s.host.cores} threads` },
    { name: "Memory", value: sys.memory.percent, unit: "%", lvl: level(sys.memory.percent, t.memory_pct),
      spark: s.history.map((h) => h[2]),
      hint: `${bytes(sys.memory.used)} of ${bytes(sys.memory.total)}` + (sys.memory.swap_used ? ` · swap ${bytes(sys.memory.swap_used)}` : "") },
    ...sys.disks.map((d) => ({ name: `Disk ${d.mount}`, value: d.percent, unit: "%", lvl: level(d.percent, t.disk_pct), pct: d.percent,
      hint: `${bytes(d.used)} of ${bytes(d.total)}` })),
    ...sys.temperatures.map((x) => ({ name: `${x.label} temp`, value: x.celsius, unit: "°C", lvl: level(x.celsius, t.temperature_c),
      pct: (x.celsius / t.temperature_c) * 100, hint: `limit ${t.temperature_c} °C` })),
  ];
}

function checks(s) {
  return [
    ...s.services.map((svc) => ({ ...svc, kind: "service" })),
    ...s.sites.map((site) => ({ ...site, kind: "site", link: site.url, probes: [{ ok: site.ok, label: site.detail, ms: site.ms, detail: site.url }] })),
  ];
}

function checkItem(x, now) {
  const unit = x.unit_state;
  return el("li", {},
    el("span", { class: `dot ${x.ok ? "ok" : "bad"}` }),
    el("div", {},
      x.link ? el("a", { class: "name", href: x.link }, x.name) : el("span", { class: "name" }, x.name), " ",
      el("span", { class: "kind" }, x.kind),
      el("div", { class: "desc" }, x.description || (x.kind === "site" ? x.url.split("://")[1].replace(/\/$/, "") : "")),
      unit ? el("div", { class: "unit-state" },
        `${x.unit}: ${unit.state}` + (unit.active && unit.since ? ` · up ${duration(now - unit.since)}` : "")) : null,
      usage(unit)),
    el("div", { class: "probes" }, ...x.probes.map((p) => el("span", { class: "chip", title: p.detail || "" },
      el("span", { class: `dot ${p.ok ? "ok" : "bad"}` }), p.label,
      p.ok && p.ms !== null && p.ms !== undefined ? el("span", { class: "muted" }, `${p.ms.toFixed(0)} ms`) : null))));
}

function usage(unit) {
  if (!unit?.active) return null;
  const parts = [];
  if (unit.cpu !== null && unit.cpu !== undefined) parts.push(`CPU ${unit.cpu < 0.1 && unit.cpu > 0 ? "<0.1" : unit.cpu.toFixed(1)}%`);
  if (unit.memory !== null && unit.memory !== undefined) parts.push(`RAM ${bytes(unit.memory)}`);
  return parts.length ? el("div", { class: "usage" }, parts.join(" · ")) : null;
}

function render(s) {
  const sys = s.system;
  const ms = sys ? meters(s) : [];
  const list = checks(s);
  const down = list.filter((x) => !x.ok);
  const running = Boolean(s.update?.running);
  const updatesLvl = s.updates?.security || sys?.reboot_required ? "warn" : "ok";
  const warnings = [
    ...ms.filter((m) => m.lvl === "warn").map((m) => `${m.name} at ${m.value.toFixed(0)}${m.unit === "%" ? "%" : " °C"}`),
    ...(s.updates?.security ? [`${s.updates.security} security update${s.updates.security > 1 ? "s" : ""}`] : []),
    ...(sys?.reboot_required ? ["reboot required"] : []),
  ];
  const lvl = s.ok ? (warnings.length ? "warn" : "ok") : "bad";

  $("hostname").textContent = s.host.hostname;
  document.title = `${lvl === "bad" ? "⚠ " : ""}${s.host.hostname} status`;
  setState(lvl, [...s.problems, ...warnings].join("\n"));
  $("updated").textContent = `checked ${stamp(s.now)}`;
  $("version").textContent = s.version ? `v${s.version}` : "";
  $("reboot-btn").hidden = !s.actions;

  $("hero").className = `card hero tint-${lvl}`;
  $("hero-icon").className = `hero-icon ${lvl}`;
  $("hero-icon").textContent = lvl === "ok" ? "✓" : "!";
  $("headline").textContent = lvl === "bad" ? `${s.problems.length} problem${s.problems.length > 1 ? "s" : ""}`
    : lvl === "warn" ? "Running, with warnings" : "Everything is running";
  $("hero-sub").textContent = lvl === "bad" ? [...s.problems, ...warnings].join(" · ")
    : lvl === "warn" ? warnings.join(" · ") : `${list.length} services & sites up · all meters normal`;

  if (sys) {
    $("load").textContent = `load ${sys.load.map((l) => l.toFixed(2)).join(" ")}`;
    $("system").replaceChildren(...ms.map((m) => row(m.lvl, m.name, m.hint, `${m.value.toFixed(0)} ${m.unit}`,
      { pct: m.pct ?? null, spark: m.spark })));
  }

  $("checks-summary").replaceChildren(row(down.length ? "bad" : "ok", "Services & sites",
    down.length ? down.map((x) => `${x.name} down`).join(", ")
      : s.services_checked ? `all answering · checked ${ago(s.services_checked, s.now)}` : "checking…",
    `${list.length - down.length}/${list.length}`));
  $("checks").replaceChildren(...list.map((x) => checkItem(x, s.now)));

  const maintenance = [];
  if (s.updates || s.actions) {
    const text = running ? "updating…" : s.updates ? (s.updates.updates ? `${s.updates.updates} pending` + (s.updates.security ? ` · ${s.updates.security} security` : "") : "up to date") : "unknown";
    const button = s.actions ? el("button", { class: "action small", id: "update-btn" }, running ? "Running…" : "Update") : null;
    if (button) {
      button.disabled = running;
      button.addEventListener("click", () => act("update", "Update all packages?",
        "Runs apt full-upgrade (keeping current config files) and refreshes snaps. Services restart if their packages change."));
    }
    maintenance.push(row(running ? "warn" : updatesLvl, "Updates",
      sys?.reboot_required ? "reboot required (unattended upgrades reboot at night)" : s.updates ? `checked ${ago(s.updates.checked, s.now)}` : "",
      el("span", { class: "with-button" }, text, button)));
  }
  if (sys) {
    maintenance.push(row(sys.failed_units.length ? "bad" : "ok", "Systemd",
      sys.failed_units.length ? `failed: ${sys.failed_units.join(", ")}` : "no failed units",
      el("span", { class: "plain" }, `up ${duration(sys.uptime)}`)));
  }
  maintenance.push(row("ok", "Host", `${s.host.os} · ${s.host.cpu}`, el("span", { class: "plain" }, s.host.kernel)));
  $("maintenance").replaceChildren(...maintenance);
  renderUpdate(s.update, s.now);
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
  update: { button: "Update", done: "Update started. Progress shows under Maintenance." },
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

// The services list stays open across reloads if it was left open
const group = $("checks-group");
group.open = localStorage.getItem("checks-open") === "1";
group.addEventListener("toggle", () => localStorage.setItem("checks-open", group.open ? "1" : "0"));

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
    $("hero").className = "card hero tint-warn";
    $("hero-icon").className = "hero-icon warn";
    $("hero-icon").textContent = "?";
    $("headline").textContent = "Unreachable";
    $("hero-sub").textContent = "The status service does not answer";
    setState("stale", "The status service does not answer");
    $("updated").textContent = `last error ${stamp(Date.now() / 1000)}`;
  } finally {
    schedule();
  }
}

refresh();
