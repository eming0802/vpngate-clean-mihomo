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
- `PUBLIC_ORIGIN`: legacy fallback only; the Worker normally uses the
  origin actually being accessed for Origin/Referer/Location rewriting.
- `CLEAN_SUB_PREFIX` / `BEMBY_SUB_PREFIX`: private subscription-file
  path prefixes, without the `.yaml`, `.txt` or `.json` extension.

Treat `SUI_PATH`, `CLEAN_SUB_PREFIX` and `BEMBY_SUB_PREFIX` as secrets. Do not commit their
values, screenshots containing them, or generated subscription URLs.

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
