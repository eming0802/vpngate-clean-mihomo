# vps-custom — VPS subscription layer (desensitized)

Local VPS-side scripts for the custom Worker deployment. No tokens,
private paths, subscription URLs or node UUIDs are stored here; runtime
values live only on the VPS (env files / restricted token files / state
JSON, none of which are in this repo).

## Layout

- `clean/` — slot coordinator (`coordinator.py`, cron every minute),
  subscription generation (`gen-clean-sub.py`), subscription sync
  (`sync_subscriptions.py`, cron every 5 minutes), container app scripts
  (`entrypoint.sh`, `bestip_refresh.py`, `pick_strict.sh`, `watchdog.sh`,
  `ovpn-up.sh`/`ovpn-down.sh`, `build_running.sh`, `Dockerfile`).
- `host/` — host slot agents (`slot-agent.sh`), sing-box config
  generation (`gen-singbox.py`), fwmark routing rules (`setup-rules.sh`).
- `console/` — optional token-protected local console (`console.py`,
  `run.py`, `make_report.py`); token read from a restricted file.
- `systemd/` — unit files (slot/tunnel templates, sing-box, host rules,
  console, cloudflared argo tunnel; tunnel token via `--token-file`).

## Runtime configuration (VPS only)

- `WORKER_API_URL` / `WORKER_SCAM_URL`: Worker machine-token API URLs
  (defaults are `example.com` placeholders).
- `SUB_SERVER`: subscription node server hostname (default
  `argo.example.com`).
- Machine token: restricted file (path in `coordinator.py` /
  `bestip_refresh.py`), never in argv/logs/repo.
- Slot state, UUIDs, WS paths, s-ui database, sing-box config and
  generated subscription files stay on the VPS only.

## Cron (example)

```cron
* * * * * python3 /opt/vpngate-clean/coordinator.py >/dev/null 2>&1
*/5 * * * * python3 /opt/vpngate-clean/sync_subscriptions.py >/dev/null 2>&1
```

## Deploy sketch

1. Copy `clean/` to `/opt/vpngate-clean/` (app scripts to `app/`),
   `host/` to `/opt/vpngate-host/bin/`, `console/` to
   `/opt/vpngate-console/`.
2. Install `systemd/*.service`, `systemctl daemon-reload`, enable the
   slot/tunnel instances you use.
3. Create the restricted token/env/state files on the VPS (600),
   set the env vars above, add the cron lines.
4. Verify slot agents active, subscription files generated, Worker
   clean/bemby subscriptions return the expected node counts.
