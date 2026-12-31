# vps-custom — VPS subscription layer (desensitized)

Local VPS-side scripts for the custom Worker deployment. No tokens,
private paths, subscription URLs or node UUIDs are stored here; runtime
values live only on the VPS (env files / restricted token files / state
JSON, none of which are in this repo). For the overall deployment order
(Worker, hostnames, origin, s-ui), see [`../CUSTOM.md`](../CUSTOM.md).

## Layout

- `clean/` — slot coordinator (`coordinator.py`, cron every minute),
  subscription generation (`gen-clean-sub.py`), subscription sync
  (`sync_subscriptions.py`, cron every 5 minutes), container app scripts
  (`entrypoint.sh`, `bestip_refresh.py`, `pick_strict.sh`, `watchdog.sh`,
  `ovpn-up.sh`/`ovpn-down.sh`, `build_running.sh`, `Dockerfile`).
- `host/` — host slot agents (`slot-agent.sh`), sing-box config
  generation (`gen-singbox.py`), fwmark routing rules (`setup-rules.sh`).
- `console/` — optional token-protected local console (legacy: assumes
  the Docker container path — it reads the pool file from the container
  volume path, talks to a local Clash API, and its unit is ordered
  `After=docker.service`; on a Docker-less host it will not work as
  shipped, skip it) (`console.py`,
  `run.py`, `make_report.py`); token read from a restricted file.
- `systemd/` — unit files (slot/tunnel templates, sing-box, host rules,
  console, cloudflared argo tunnel; tunnel token via `--token-file`).

Installed layout on the VPS:

```text
/opt/vpngate-clean/     coordinator.py, gen-clean-sub.py, sync_subscriptions.py,
                        slots.json, slot-map.json, coordinator-state.json,
                        coordinator.log, app/ (container app scripts)
/opt/vpngate-host/bin/  slot-agent.sh, gen-singbox.py, setup-rules.sh
/opt/vpngate-host/slots/<i>/   per-slot workdir (see below)
/opt/vpngate-host/sing-box.json  generated sing-box config (600)
/opt/vpngate-console/   optional console + token.txt (600)
/etc/vpngate-clean/env            runtime env (600)
/etc/vpngate-clean/worker-api-token   Worker machine token (600)
/etc/cloudflared/vpngate-argo.token   tunnel token (600)
/www/wwwroot/vpngate-sub/         generated subscription files (served via origin)
```

## Dependencies

Debian 12, root. The scripts assume these exact locations; adjust the
units/scripts consistently if you install elsewhere.

```bash
apt-get update
apt-get install -y openvpn python3 curl iproute2 procps \
  ca-certificates sqlite3 util-linux openssl
```

- **Docker is not required** for the host deployment described here:
  slot agents and the coordinator run scripts directly on the host
  (the coordinator's `docker_exec` is just a name). `clean/Dockerfile`,
  `clean/entrypoint.sh` and `clean/watchdog.sh` are the legacy
  single-slot container path (fixed port/mark, needs a self-supplied
  `app/mihomo` binary) and are not used by the host units.
- **OpenVPN (host)** — `vpngate-tunnel@.service` runs
  `/usr/sbin/openvpn --config /opt/vpngate-host/slots/%i/running.ovpn`.
- **sing-box** — standalone binary at `/usr/local/bin/sing-box`
  (`vpngate-singbox.service`), one VLESS+WS inbound per slot on
  `127.0.0.1:18090+i`, each routed out via fwmark `354+i`.
- **cloudflared** — `/usr/bin/cloudflared`, runs as user/group
  `cloudflared`, token from `/etc/cloudflared/vpngate-argo.token`.
  Create them yourself:
  `groupadd -r cloudflared && useradd -r -g cloudflared -s /usr/sbin/nologin cloudflared`,
  then `chown cloudflared:cloudflared /etc/cloudflared/vpngate-argo.token`
  with mode 600 (a root-owned 600 file is unreadable by the service).
  Ingress must dispatch each slot WS path to its sing-box inbound port
  (see `../CUSTOM.md` step 4).
- **s-ui** — third-party panel, **not in this repo**; install it
  yourself (see `../CUSTOM.md` step 2). The coordinator expects service
  `s-ui` and database `/usr/local/s-ui/db/s-ui.db`.
- **python3** — standard library only for coordinator/gen/console.

Current scripts assume **31 host slots total**: 10 self-use slots
(JP main + KR main + 8 multi-region, ports 18090–18099) and 21 bemby
slots (ports 18100–18120). Clean subscription nodes = 10; bemby nodes
= 9 (self-use minus JP main) + 21 = 30, minus disabled external slots.
`host/setup-rules.sh` installs fwmark policy-routing tables for slots
0–30 (marks 354–384, tables 100–130, unreachable defaults). Changing
the slot count means editing `setup-rules.sh`, slot config, and
sing-box generation consistently. Initial country binding is yours to
choose in `slot-map.json` (the coordinator rebinds multi-region slots
over time, keeps KR at ≥4 slots, and never releases the JP/KR mains);
stagger same-country slots with different `SLOT_OFFSET` values, and set
`BEMBY_FALLBACK=1` only on slots allowed to accept score 55–99 exits.

## Runtime configuration (VPS only)

`/etc/vpngate-clean/env` (600, `KEY=value` lines; loaded by
`coordinator.py` and `gen-clean-sub.py`):

```ini
WORKER_API_URL=https://sub.example.com/api/servers
WORKER_SCAM_URL=https://sub.example.com/api/scam
SUB_SERVER=argo.example.com
```

- `WORKER_API_URL` / `WORKER_SCAM_URL`: Worker machine-token API URLs
  (script defaults are `example.com` placeholders).
- `SUB_SERVER`: subscription node server hostname (default
  `argo.example.com`); per-slot `server` in `slots.json` overrides it.
- Machine token: `/etc/vpngate-clean/worker-api-token` (600, token
  only). It must equal the Worker's `API_TOKEN` secret.
  `bestip_refresh.py` reads `WORKER_API_TOKEN_FILE`, whose script
  default (`/opt/vpngate/data/worker-api-token`) is a legacy container
  absolute path — set `WORKER_API_TOKEN_FILE=/etc/vpngate-clean/worker-api-token`
  in every slot's `vpngate.env` so slots reuse the same file.
- Console token: `/opt/vpngate-console/token.txt` (600), only if you
  run the optional console.

### `slots.json` (`/opt/vpngate-clean/slots.json`, 600)

Entrance credentials per slot. `slots` is the self-use set (JP main,
KR main, then multi-region, in that order; 10 entries), `bemby_slots`
the second subscription's extra set (21 entries). `port` must be
`18090 + slot index`, and container name / `slot` field / port must
all carry the same index. Example below is an excerpt — repeat the
entry shape for every slot.

```json
{
  "subfile": "clean.yaml",
  "slots": [
    {"uuid": "<uuid>", "path": "/<random-ws-path>", "port": 18090},
    {"uuid": "<uuid>", "path": "/<random-ws-path>", "port": 18091,
     "server": "argo.example.com"}
  ],
  "bemby_subfile": "bemby.yaml",
  "bemby_slots": [
    {"uuid": "<uuid>", "path": "/<random-ws-path>", "port": 18100}
  ]
}
```

Generate UUIDs with `uuidgen` (package `uuid-runtime`, or
`python3 -c 'import uuid;print(uuid.uuid4())'`) and WS paths as unguessable random
strings. `subfile` / `bemby_subfile` base names decide the generated
files (`/www/wwwroot/vpngate-sub/clean.{yaml,txt,json}` etc.); the
Worker's `CLEAN_SUB_PREFIX` / `BEMBY_SUB_PREFIX` must map onto them at
the origin (see `../CUSTOM.md` step 4).

### `slot-map.json` (`/opt/vpngate-clean/slot-map.json`, 600)

Country binding per slot. `main` is the JP main slot, `main_kr` the KR
main slot, `slots` the 8 multi-region slots, `bemby_slots` the 21
second-set slots (excerpt below, same shape repeated). `container` naming is load-bearing: `vpngate-clean` is slot
index 0, `vpngate-clean<N>` is index `N-1`, and the index selects
`/opt/vpngate-host/slots/<index>/`.

```json
{
  "main":    {"container": "vpngate-clean",  "country": "JP", "slot": 0},
  "main_kr": {"container": "vpngate-clean2", "country": "KR", "slot": 1},
  "slots": [
    {"container": "vpngate-clean3", "country": "KR", "slot": 2}
  ],
  "bemby_slots": [
    {"container": "vpngate-clean11", "country": "JP", "slot": 10}
  ]
}
```

Optional per-slot fields: `name_override` (fixed node name in the
generated subscriptions only — s-ui title sync does not read it, so
panel titles may differ),
`source: "vpnbook"` (external-source slot; a `disabled` file in its
slot dir excludes it from the bemby subscription). The coordinator
rebinds multi-region slots to other countries over time and rewrites
this file — treat it as state, not static config, and back it up.

### Per-slot directory (`/opt/vpngate-host/slots/<i>/`)

Copy the host-path app scripts (`bestip_refresh.py`, `pick_strict.sh`,
`build_running.sh`, `ovpn-up.sh`, `ovpn-down.sh`) into each slot dir
(real copies, `chmod +x` them; do not bind-mount a shared dir over a
slot dir — it would shadow per-slot env/state). Each slot dir holds:

- `vpngate.env` (600): `VPNGATE_CC=<bound country>`,
  `SLOT_OFFSET=<candidate offset>`, optional `BEMBY_FALLBACK=1`,
  `VPNGATE_WORKER=https://sub.example.com/api/servers` (the full API
  URL, not the origin), `WORKER_API_TOKEN_FILE=/etc/vpngate-clean/worker-api-token`,
  `POOL=<candidate count>`. The coordinator rewrites
  `VPNGATE_CC`/`SLOT_OFFSET` on rebind.

**Required per-slot tunnel wiring (script gap, patch locally):** the
shipped `build_running.sh` does not inject the slot's device/mark/table
into `running.ovpn`, and `ovpn-up.sh`/`ovpn-down.sh` fall back to slot
0's mark/table without them — every slot would collide on table 100
and health checks (which look for device `vpnm<i>`) would fail. Patch
your copy of `build_running.sh` so the generated `running.ovpn` also
contains, for slot index `i`:

```text
dev vpnm<i>
setenv MARK <354+i>
setenv TABLE <100+i>
```

(`MARK` decimal equals the fwmark `setup-rules.sh` installs; slot 0 is
354/100.) Likewise make `pick_strict.sh` verify egress on `vpnm<i>`
specifically, not the first `tun*` device. Until this wiring exists,
only slot 0 behaves as documented. Relatedly, `ovpn-down.sh` flushes
the slot table **and deletes the fwmark rule** (`ovpn-up.sh` had
replaced the priority-1000+i rule from `setup-rules.sh` with its own
priority-101 rule; down deletes that one), so after a tunnel drops no
fwmark rule points at the table at all and marked traffic leaks via
the main route. Restoring table defaults alone does not fix this: for
true fail-closed, patch your `ovpn-down.sh` to also re-add the v4+v6
fwmark rules (priority 1000+i, table 100+i) and the
unreachable/blackhole table defaults — or make down not delete the
rule in the first place.
- Generated/state files (do not commit): `running.ovpn`, `auth.txt`
  (600), `candidates.tsv`, `pool-state.json`, `health-state.json`,
  `release.json`, `pick-state.json`, `egress.txt`, `exit_cc.txt`,
  `score.txt`, `current.idx`, `last-pick-attempt.ts`, `data/`
  (exclusion list, rebind lock, machine token copy), logs.

Coordinator state (`coordinator-state.json`, `coordinator.log`) and
generated subscription files also stay on the VPS only.

## s-ui database integration

s-ui itself is installed separately (see `../CUSTOM.md` step 2). The
coordinator only syncs outbound **titles/order** in
`/usr/local/s-ui/db/s-ui.db`:

- Pre-create one VLESS+WS outbound per self-use slot, in slot order,
  with each slot's `uuid`/`path`, server `SUB_SERVER`, port 443, TLS.
- Sync matches outbounds to slots by WS `path` in the outbound
  `options` JSON, moves whole options with their titles, and restarts
  `s-ui` only when something changed. Extra outbounds after the slot
  ones are left untouched.
- If counts or paths don't match, sync is skipped and logged — check
  `coordinator.log` after first run.
- s-ui BLOB columns (`links`/`inbounds`) must stay BLOB; writing TEXT
  makes its subscription API return 400 (`CAST(... AS BLOB)`).

## Cron (example)

```cron
* * * * * python3 /opt/vpngate-clean/coordinator.py >/dev/null 2>&1
*/5 * * * * python3 /opt/vpngate-clean/sync_subscriptions.py >/dev/null 2>&1
```

## Deploy sketch

1. Install dependencies and s-ui (above + `../CUSTOM.md` step 2).
2. Copy `clean/` to `/opt/vpngate-clean/` (app scripts also to each
   slot dir / `app/`), `host/` to `/opt/vpngate-host/bin/`, `console/`
   to `/opt/vpngate-console/`. `chmod +x` every `.sh`/`.py` you copy —
   the host units exec `setup-rules.sh`/`slot-agent.sh` directly, and a
   lost execute bit fails the unit with 203/EXEC. Create slot dirs
   `0..30`.
3. Create `/etc/vpngate-clean/env`, the token files, `slots.json`,
   `slot-map.json`, per-slot `vpngate.env` (all 600), and
   `/www/wwwroot/vpngate-sub/`.
4. Generate sing-box config:
   `python3 /opt/vpngate-host/bin/gen-singbox.py` (writes
   `/opt/vpngate-host/sing-box.json`, 600), then
   `/usr/local/bin/sing-box check -c /opt/vpngate-host/sing-box.json`
   before starting.
5. Install `systemd/*.service`, `systemctl daemon-reload`, enable
   `vpngate-host-rules`, `vpngate-singbox`, the `vpngate-slot@<i>`
   instances you use, `cloudflared-vpngate-argo`, and optionally
   `vpngate-console`. Do not enable `vpngate-tunnel@<i>` at boot
   (`running.ovpn` may not exist yet; the slot agent starts it after
   refreshing candidates). Host rules must be up before
   sing-box/slots (units already order this).
6. Add the cron lines. Run `sync_subscriptions.py` once by hand and
   confirm subscription files appear in `/www/wwwroot/vpngate-sub/`.
7. Verify slot agents active, per-slot `health-state.json` shows
   `ok:1` with the bound country, Worker clean/bemby subscriptions
   return the expected node counts, and a client actually exits via
   the slot countries.
