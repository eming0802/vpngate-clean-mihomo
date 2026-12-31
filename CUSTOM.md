# Custom Worker branch

This public fork tracks `ZJH233-tech/vpngate-clean-mihomo`. The `custom`
branch contains the deployed Worker's local changes on top of upstream
`main`. Upstream history stays intact so new upstream commits can be merged
into `custom` instead of overwriting the Worker code.

## Local changes

- Username/password form login with an HttpOnly session cookie.
- `clean-sub` subscription routes in YAML, TXT and JSON, protected by a
  subscription token and proxied from the VPS-generated files.
- A separate machine token for `GET /api/servers` and `GET /api/scam`
  (egress fraud-score lookup for slot candidates).
- `bemby-sub` subscription routes (YAML/TXT/JSON) with their own token,
  alongside `clean-sub`.
- The s-ui subdomain root (`SUI_HOST`) 307-redirects to the private
  panel path.
- Short Cache API caching only (90s API / 120s raw); no KV, no stale fallback — upstream failure returns 502 with an empty list.
- Explicit clean-score and risk values in the node browser.
- Reverse proxying for the s-ui panel, including Origin, Referer and
  Location rewriting.

## Runtime configuration

No credentials or deployment-specific paths are stored in this repository.
Configure these Worker secrets/variables before deploying the `custom`
branch:

- `AUTH_USER`, `AUTH_PASS`: node-browser login.
- `SUB_TOKEN`: clean-sub subscription token.
- `BEMBY_SUB_TOKEN`: bemby-sub subscription token.
- `API_TOKEN`: machine token for the node-list / scam-score APIs.
- `SUI_PATH`: private s-ui panel path, including the leading slash.
- `SUI_HOST`: optional s-ui subdomain hostname; its root redirects to
  `SUI_PATH`. Unset disables the redirect.
- `UPSTREAM_ORIGIN`: HTTPS origin that serves the panel and subscription
  files.
- `PUBLIC_ORIGIN`: deprecated, never read by the Worker (it uses the
  origin actually being accessed); do not set it.
- `CLEAN_SUB_PREFIX` / `BEMBY_SUB_PREFIX`: private subscription-file
  path prefixes, without the `.yaml`, `.txt` or `.json` extension.

Treat `SUI_PATH`, `CLEAN_SUB_PREFIX`, `BEMBY_SUB_PREFIX` and
`UPSTREAM_ORIGIN` as secrets. Do not commit their values, screenshots
containing them, or generated subscription URLs. Prefixes must start
with `/`, have no trailing slash and no file extension (the Worker
concatenates `origin + prefix + '.yaml'` verbatim). Note: if you set
`SUI_HOST`, its root 307-redirect publicly reveals `SUI_PATH` in the
`Location` header, and the s-ui proxy branch runs before Worker login —
panel security then rests entirely on the s-ui admin password. If the
path must stay secret, do not set `SUI_HOST` or bind that hostname.

## Deploying from scratch (custom branch)

The custom deployment has three parts that must agree with each other:

1. **Worker** (`worker/worker.js`) — node browser behind login,
   token-protected `clean-sub` / `bemby-sub` subscriptions, machine-token
   APIs (`/api/servers`, `/api/scam`), and reverse proxying of the s-ui
   panel under a private path.
2. **VPS subscription layer** (`vps-custom/`) — per-slot OpenVPN tunnels
   to clean VPNGate exits, a coordinator that keeps slots bound to
   countries, sing-box VLESS+WS inbounds per slot, and generation of the
   subscription files the Worker serves.
3. **Origin** — an HTTPS origin the Worker fetches from
   (`UPSTREAM_ORIGIN`). It serves the generated subscription files under
   the private prefixes and the s-ui panel under `SUI_PATH`. It is
   normally a Cloudflare Tunnel (or reverse proxy) to the VPS; it must
   **not** be the same hostname as the public Worker hostname, or the
   Worker would fetch from itself.

`s-ui` itself is a third-party project and is **not in this repository**;
you install it yourself (step 2) — this repo does not generate its outbound
configuration — the coordinator only syncs the titles/order of outbounds
you pre-create by hand (step 2) — and the Worker proxies its panel.

### Step 0 — plan hostnames and secrets

Pick four hostnames on a Cloudflare-managed domain (all examples below
are placeholders):

| Hostname | Purpose |
|---|---|
| `sub.example.com` | Public Worker hostname (login, subscriptions, APIs) |
| `sui.example.com` | Optional s-ui hostname (`SUI_HOST`); root 307-redirects to the private panel path |
| `argo.example.com` | Subscription node server (`SUB_SERVER`); Cloudflare Tunnel to the VPS sing-box inbounds |
| `origin.example.com` | `UPSTREAM_ORIGIN`; tunnel/reverse proxy to the VPS static subscription files + s-ui panel. Keep it unguessable and do not publish it |

Generate every token/password yourself, e.g. `openssl rand -hex 32` for
tokens, private paths/prefixes and WS paths (at least 32 hex chars;
WS paths should stick to `[A-Za-z0-9_-]` so tunnel path rules match
exactly), and a long random password for `AUTH_PASS`. Origin hostnames
can be enumerated via DNS/certificate-transparency logs — the real
barrier is prefix/path entropy, not the hostname. You need:
`AUTH_USER` / `AUTH_PASS`, `SUB_TOKEN`, `BEMBY_SUB_TOKEN`, `API_TOKEN`,
plus a private `SUI_PATH` (e.g. `/panel-<random>`) and private
subscription prefixes `CLEAN_SUB_PREFIX` / `BEMBY_SUB_PREFIX`
(e.g. `/sub-<random>/clean`, `/sub-<random>/bemby`, no file extension).
Treat the path/prefix values as secrets: the Worker fetches
`UPSTREAM_ORIGIN + <prefix>.yaml|.txt|.json` without further auth, so
anyone who learns the origin hostname **and** a prefix can read that
subscription file. Never commit real values.

### Step 1 — deploy the Worker first

The VPS layer needs the Worker's machine-token API, so deploy the
Worker before the VPS slots; subscriptions will return 500/502 until the
origin exists, which is expected at this stage.

```bash
cd worker
cp wrangler.toml.example wrangler.toml   # set name, routes, [vars]
wrangler login
# secrets (never put these in wrangler.toml):
wrangler secret put AUTH_USER
wrangler secret put AUTH_PASS
wrangler secret put SUB_TOKEN
wrangler secret put BEMBY_SUB_TOKEN
wrangler secret put API_TOKEN
wrangler secret put SUI_PATH
wrangler secret put CLEAN_SUB_PREFIX
wrangler secret put BEMBY_SUB_PREFIX
wrangler secret put UPSTREAM_ORIGIN
wrangler deploy
```

Only `SUI_HOST` (a public hostname) goes in `[vars]` in
`wrangler.toml` (see `wrangler.toml.example`); `UPSTREAM_ORIGIN` is a
secret so a committed `wrangler.toml` cannot leak the origin.
`PUBLIC_ORIGIN` is deprecated — the Worker never reads it. Bind the public
hostname(s) to the same Worker, either as `custom_domain` routes in
`wrangler.toml` or in the dashboard (Workers → your Worker → Domains &
Routes); DNS records are created/proxied by Cloudflare for custom
domains. Verify: `https://sub.example.com/` shows the login form,
wrong password returns 401, and
`curl -H "X-API-Token: <API_TOKEN>" https://sub.example.com/api/servers`
returns JSON (401 without the header).

### Step 2 — prepare the VPS and install s-ui yourself

Debian 12 with root is assumed. Install dependencies and s-ui
(third-party, not in this repo):

```bash
apt-get update
apt-get install -y openvpn python3 curl iproute2 procps \
  ca-certificates sqlite3 util-linux openssl
# sing-box (standalone binary; the unit expects /usr/local/bin/sing-box)
# and cloudflared: install from their official releases/packages.
# s-ui panel (embedded sing-box + web UI):
curl -Ls https://raw.githubusercontent.com/alireza0/s-ui/master/install.sh -o /tmp/sui.sh
bash /tmp/sui.sh   # interactive installer: run it in a terminal, set a strong admin login when asked
```

Then lock s-ui down and align it with the Worker:

- First, while the panel is still reachable, change the admin
  username/password to a strong one. (After locking it to loopback,
  reach it via SSH tunnel: `ssh -L 2095:127.0.0.1:2095 root@<vps>`.)
- Then bind panel **and** subscription service to loopback and set the
  web path to your private `SUI_PATH` (s-ui `webPath` usually carries a
  trailing slash, e.g. `/panel-<random>/`, while the Worker `SUI_PATH`
  is `/panel-<random>` without it — keep them corresponding):
  `sqlite3 /usr/local/s-ui/db/s-ui.db "INSERT OR REPLACE INTO settings(key,value) VALUES('webListen','127.0.0.1'),('subListen','127.0.0.1'),('webPath','<SUI_PATH>/');"`
  then `systemctl restart s-ui`, and verify with `ss -lntp` that the
  panel port (default 2095) and subscription port (default 2096) listen
  on loopback only. The coordinator expects the database at
  `/usr/local/s-ui/db/s-ui.db` and the service named `s-ui`.
- After `slots.json` exists (step 3), create one VLESS+WS **outbound**
  per self-use slot, in slot order, each with that slot's `uuid`, WS
  `path`, server `argo.example.com`, port 443, TLS on, and WS `Host`
  header + TLS SNI both set to `argo.example.com` (matching the
  generated subscription nodes, or tunnel hostname routing may reject
  them). The coordinator matches outbounds to slots **by WS
  path** and rewrites their titles/order in the database (extra
  outbounds after the slot ones are left untouched). Writing s-ui BLOB
  columns (`links`/`inbounds`) as TEXT breaks its subscription API with
  400 — cast to BLOB if you edit them by hand.

### Step 3 — configure slots and the VPS layer

Follow `vps-custom/README.md` for file layout, dependency details,
`slots.json` / `slot-map.json` formats, env/token/state files, and
systemd/cron setup. In short: copy `clean/` to `/opt/vpngate-clean/`,
`host/` to `/opt/vpngate-host/bin/`, create the slot directories and
config files (600), generate the sing-box config, install the systemd
units, and enable the slot instances (not the tunnel instances — the slot agent
starts those) plus the coordinator and
subscription-sync cron jobs. Note the current scripts assume 10 self-use slots (JP main, KR main,
8 multi-region) plus 21 bemby slots, 31 host slots total
(`host/setup-rules.sh` installs fwmark tables for slots 0–30);
changing the slot count means editing those scripts consistently.
Docker is not required on the host path. One script gap to patch
locally first: per-slot `dev vpnm<i>` / `setenv MARK/TABLE` injection
into `running.ovpn` (see `vps-custom/README.md`) — without it only
slot 0 routes and health-checks correctly.

### Step 4 — build the origin

The origin must serve, over HTTPS, exactly what the Worker fetches:

- `UPSTREAM_ORIGIN + CLEAN_SUB_PREFIX + .yaml|.txt|.json` and the
  `BEMBY_SUB_PREFIX` equivalents — the files generated by
  `gen-clean-sub.py` into `/www/wwwroot/vpngate-sub/` (file base names
  come from `subfile` / `bemby_subfile` in `slots.json`). Map your
  chosen prefixes onto that directory with your static server/tunnel
  ingress rewrites, e.g. prefix `/sub-<random>/clean` →
  `/www/wwwroot/vpngate-sub/clean.yaml` etc.
- `UPSTREAM_ORIGIN + SUI_PATH + ...` → the s-ui panel on
  `127.0.0.1:<webPort>`, path preserved (the panel's `webPath` is the
  same `SUI_PATH`).

A Cloudflare Tunnel to a local reverse proxy (nginx/Caddy/OpenResty)
that does both mappings is the usual shape. **Never serve
`/www/wwwroot/vpngate-sub/` as a document root** — the generated files
have fixed names (`clean.yaml` etc.) and would be readable at
`origin/clean.yaml`, bypassing the private prefixes. Allow only the
exact prefix paths, everything else 404, e.g. nginx:

```nginx
server {
    listen 127.0.0.1:18080;   # loopback only; the tunnel connects here
    server_name origin.example.com;
location = /sub-<random>/clean.yaml { alias /www/wwwroot/vpngate-sub/clean.yaml; }
location = /sub-<random>/clean.txt  { alias /www/wwwroot/vpngate-sub/clean.txt; }
location = /sub-<random>/clean.json { alias /www/wwwroot/vpngate-sub/clean.json; }
# same three for the bemby prefix; then:
location <SUI_PATH>/ { proxy_pass http://127.0.0.1:2095; }
location / { return 404; }
}
```

One tunnel can carry both hostnames (`argo.example.com` for node
traffic, `origin.example.com` for the reverse proxy) as two public
hostnames, or use two tunnels (that means writing a second unit + token
file yourself; only one ships). The shipped unit's `--token-file` form
is a **remotely-managed tunnel**: ingress rules live in the Cloudflare
Dashboard (Zero Trust → Networks → Tunnels → your tunnel → Public
Hostnames); a local `config.yml` ingress section has no effect. There,
add: hostname `origin.example.com` → `http://127.0.0.1:18080` (the
nginx above); and for `argo.example.com` one rule per slot — hostname
`argo.example.com`, path `^/<ws-path-i>$` → `http://127.0.0.1:18090+i`
— plus a catch-all `argo.example.com` rule → `http_status:404`. The
dashboard flow creates the proxied CNAME DNS records for you. Keep
tunnel tokens in restricted files, never in this repo.

### Step 5 — verify end to end

1. Worker login works; wrong password 401.
2. Subscriptions (token is a query parameter; keep URLs secret):
   `https://sub.example.com/clean-sub.yaml?token=<SUB_TOKEN>` and
   `https://sub.example.com/bemby-sub.yaml?token=<BEMBY_SUB_TOKEN>`
   (`.txt` / `.json` variants likewise). Without token 401; with token
   200 and the expected node counts (clean = number of self-use slots;
   bemby = self-use slots − 1 + bemby slots, minus disabled external
   slots). Before the origin exists these return 500/502 — expected
   until step 4.
3. `/api/servers` and `/api/scam` with machine token 200, without 401.
4. If you enabled the sui hostname: `https://sui.example.com/`
   307-redirects to the private panel path and the panel loads through
   the Worker.
5. A client using the subscription actually exits via the slot
   countries (check egress IP/country per node), and slot health files
   on the VPS show `ok:1`.

## Updating from upstream

1. Sync fork `main` with upstream `main`.
2. Merge `main` into `custom`; resolve conflicts by preserving the local
   changes listed above.
3. Scan the diff for credentials, private paths and deployment domains.
4. Export and back up the currently deployed Worker code.
5. Confirm every runtime secret/variable exists (no KV binding needed). If any
   required value is missing, stop before deployment.
6. Deploy `worker/worker.js` with existing secret bindings preserved.
7. Verify: login form returns 200; wrong password returns 401; missing or
   wrong subscription token returns 401; valid clean/bemby subscriptions return 200
   with the expected node counts; machine-token API returns 200 and missing/wrong token
   returns 401; s-ui panel is reachable through its private path and the `SUI_HOST`
   root redirects to it.
8. If any check fails, redeploy the backed-up Worker code immediately.

## VPS side

`vps-custom/` contains the desensitized VPS subscription-layer scripts
(coordinator, subscription generation, host slot agents, TG console,
systemd units). See `vps-custom/README.md`. No tokens, private paths or
subscription URLs are stored there; runtime values come from env/files
on the VPS only.
