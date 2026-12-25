# Custom Worker branch

This public fork tracks `ZJH233-tech/vpngate-clean-mihomo`. The `custom`
branch contains the deployed Worker's local changes on top of upstream
`main`. Upstream history stays intact so new upstream commits can be merged
into `custom` instead of overwriting the Worker code.

## Local changes

- Username/password form login with an HttpOnly session cookie.
- `clean-sub` subscription routes in YAML, TXT and JSON, protected by a
  subscription token and proxied from the VPS-generated files.
- A separate machine token for `GET /api/servers`.
- Last-good node-list caching with stale-while-revalidate and a KV fallback.
- Explicit clean-score and risk values in the node browser.
- Reverse proxying for the s-ui panel, including Origin, Referer and
  Location rewriting.

## Runtime configuration

No credentials or deployment-specific paths are stored in this repository.
Configure these Worker secrets/variables before deploying the `custom`
branch:

- `AUTH_USER`, `AUTH_PASS`: node-browser login.
- `SUB_TOKEN`: clean-sub subscription token.
- `API_TOKEN`: machine token for the node-list API.
- `SUI_PATH`: private s-ui panel path, including the leading slash.
- `UPSTREAM_ORIGIN`: HTTPS origin that serves the panel and subscription
  files.
- `PUBLIC_ORIGIN`: public HTTPS origin of this Worker.
- `CLEAN_SUB_PREFIX`: private subscription-file path prefix, without the
  `.yaml`, `.txt` or `.json` extension.
- `VPNGATE_CACHE`: KV namespace binding for the last-good node list.

Treat `SUI_PATH` and `CLEAN_SUB_PREFIX` as secrets. Do not commit their
values, screenshots containing them, or generated subscription URLs.

## Updating from upstream

1. Sync fork `main` with upstream `main`.
2. Merge `main` into `custom`; resolve conflicts by preserving the local
   changes listed above.
3. Scan the diff for credentials, private paths and deployment domains.
4. Export and back up the currently deployed Worker code.
5. Confirm every runtime secret/variable and the KV binding exists. If any
   required value is missing, stop before deployment.
6. Deploy `worker/worker.js` with existing secret bindings preserved.
7. Verify: login form returns 200; wrong password returns 401; missing or
   wrong subscription token returns 401; valid subscription returns 200
   with 11 nodes; machine-token API returns 200 and missing/wrong token
   returns 401; s-ui panel is reachable through its private path.
8. If any check fails, redeploy the backed-up Worker code immediately.
