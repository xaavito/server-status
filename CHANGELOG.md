# Changelog

Versions are git tags (`v0.1.0`, ...); up to 0.2.1 they were tagged after the fact, on the commit that closed each
stage. The running version shows at the bottom of the page and in `GET /api/status`.

## 0.4.1 (2026-12-31)

- fix: the header shows the state again next to the name ("Online", "Warnings", "Problems"), with the date and time of the last check, like net-monitor

## 0.4.0 (2026-12-31)

- feat: checklist layout: a verdict on top, a traffic light on every meter (yellow 15 points before the limit, red at it), services and sites folded into one row with one light, and a maintenance block; the earlier layout is tagged `classic-ui`
- feat: `/api/status` includes the configured thresholds

## 0.3.1 (2026-12-31)

- fix: Update shows "Starting update…" at once and its log streams every second, instead of seeming idle for up to 10 s
- fix: Enter in the PIN dialog confirms the action instead of cancelling it

## 0.3.0 (2026-12-26)

- feat: the running version shows at the bottom of the page and in `/api/status`
- docs: architecture image, and a screenshot of a made-up server served by `scripts/demo.py`

## 0.2.1 (2026-12-05)

- fix: the page fits phone screens: one column below 640 px, long names and URLs wrap
- docs: MIT license; sites in the config and the PIN shared with net-monitor in the README

## 0.2.0 (2026-11-30)

- feat: Update and Restart buttons behind a PIN, accepted only from the page itself on a LAN name
- feat: CPU share and memory per service, from systemd's accounting
- fix: a memory leak in the collector

## 0.1.0 (2026-11-26)

- feat: status page for the home server: CPU, memory, disks, temperatures, uptime, pending updates, each service's unit and probes, and each site
- feat: `/healthz` for an external heartbeat; deploy script, systemd unit and nginx block
